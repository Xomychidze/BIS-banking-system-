"""Один запуск вместо шести шагов: python scripts/dev.py

  1. создаёт .env из .env.example, если его нет
  2. поднимает Postgres в Docker и ждёт, пока он готов (пропусти флагом --no-docker)
  3. создаёт роли и базы (повторный запуск безопасен), права на схему
  4. применяет миграции bank и identity под owner-ролью
  5. запускает bank (:8001) и identity (:8002); Ctrl+C останавливает оба

Флаги: --front (+ фронтенд на :4200), --no-docker (свой Postgres), --no-run (только БД и миграции), --reset (стереть данные БД).
Нужны: Python 3.11+, pip install -e libs/py-common -r services/bank/requirements.txt, Docker Desktop.
Не нужны: psql, bash, make, WSL.
"""
import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parent.parent
SERVICES = {"bank": 8001, "identity": 8002}


def load_env() -> dict[str, str]:
    env_file = ROOT / ".env"
    if not env_file.exists():
        shutil.copy(ROOT / ".env.example", env_file)
        print("создан .env из .env.example (пароли change-me: для локальной разработки это нормально)")
    cfg: dict[str, str] = {}
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, _, v = line.partition("=")
            cfg[k.strip()] = v.strip().strip("'\"")
    return {**cfg, **{k: v for k, v in os.environ.items() if k in cfg}}


def run(cmd, **kw):
    kw.setdefault("cwd", ROOT)
    return subprocess.run(cmd, check=True, **kw)


def pg_alive(cfg) -> bool:
    try:
        with psycopg.connect(superuser_dsn(cfg), connect_timeout=2):
            return True
    except psycopg.OperationalError:
        return False


def docker_ready() -> bool:
    try:
        return subprocess.run(["docker", "info"], capture_output=True, timeout=20).returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def ensure_docker():
    """Docker Desktop должен быть запущен. На Windows пробуем запустить его сами и ждём до 2 минут."""
    if docker_ready():
        return
    if shutil.which("docker") is None:
        sys.exit("Docker не установлен. Поставь Docker Desktop или запусти свой Postgres и используй: python scripts/dev.py --no-docker")
    exe = next(
        (Path(base) / "Docker" / "Docker" / "Docker Desktop.exe"
         for var in ("ProgramFiles", "ProgramW6432") if (base := os.environ.get(var))
         if (Path(base) / "Docker" / "Docker" / "Docker Desktop.exe").exists()),
        None,
    )
    if sys.platform == "win32" and exe:
        print("Docker Desktop не запущен, запускаю (до 2 минут, при первом старте может попросить принять соглашение)...")
        subprocess.Popen([str(exe)])
        deadline = time.time() + 120
        while time.time() < deadline:
            if docker_ready():
                return
            time.sleep(3)
    sys.exit(
        "Docker не запущен. Открой Docker Desktop, дождись зелёного значка «Engine running» и запусти команду снова.\n"
        "Если Docker не нужен (свой Postgres): python scripts/dev.py --no-docker"
    )


def wait_for_pg(cfg, timeout=40):
    deadline = time.time() + timeout
    while True:
        try:
            with psycopg.connect(superuser_dsn(cfg), connect_timeout=2):
                return
        except psycopg.OperationalError as e:
            if time.time() > deadline:
                sys.exit(f"Postgres не отвечает на {cfg.get('DB_HOST', 'localhost')}:{cfg.get('DB_PORT', '5432')}: {e}")
            time.sleep(0.5)


def superuser_dsn(cfg, dbname="postgres"):
    return (
        f"host={cfg.get('DB_HOST', 'localhost')} port={cfg.get('DB_PORT', '5432')} "
        f"user={cfg.get('PG_SUPERUSER', 'postgres')} password={cfg.get('PG_SUPERPASSWORD', 'postgres')} dbname={dbname}"
    )


def setup_db(cfg, prefix, default):
    db = cfg.get(f"{prefix}_DB_NAME", default)
    owner = cfg.get(f"{prefix}_DB_OWNER_USER", f"{default}_owner")
    owner_pw = cfg[f"{prefix}_DB_OWNER_PASSWORD"]
    app = cfg.get(f"{prefix}_DB_USER", f"{default}_app")
    app_pw = cfg[f"{prefix}_DB_PASSWORD"]
    I, L = sql.Identifier, sql.Literal

    with psycopg.connect(superuser_dsn(cfg), autocommit=True) as c:
        for role, pw in ((owner, owner_pw), (app, app_pw)):
            exists = c.execute("select 1 from pg_roles where rolname=%s", (role,)).fetchone()
            verb = "ALTER" if exists else "CREATE"
            c.execute(sql.SQL(f"{verb} ROLE {{}} LOGIN PASSWORD {{}}").format(I(role), L(pw)))
        if not c.execute("select 1 from pg_database where datname=%s", (db,)).fetchone():
            c.execute(sql.SQL("CREATE DATABASE {} OWNER {}").format(I(db), I(owner)))
    with psycopg.connect(superuser_dsn(cfg, db), autocommit=True) as c:
        for stmt in (
            "REVOKE ALL ON DATABASE {db} FROM PUBLIC",
            "GRANT CONNECT ON DATABASE {db} TO {app}",
            "ALTER SCHEMA public OWNER TO {owner}",
            "GRANT USAGE ON SCHEMA public TO {app}",
            "ALTER DEFAULT PRIVILEGES FOR ROLE {owner} IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {app}",
            "ALTER DEFAULT PRIVILEGES FOR ROLE {owner} IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO {app}",
        ):
            c.execute(sql.SQL(stmt).format(db=I(db), app=I(app), owner=I(owner)))
    print(f"БД готова: {db} (owner={owner}, app={app})")


def migrate(cfg):
    env = {**os.environ, **cfg, "DB_MIGRATE_AS_OWNER": "1"}
    for svc in SERVICES:
        run([sys.executable, "manage.py", "migrate", "--no-input", "-v", "0"], cwd=ROOT / "services" / svc, env=env)
        print(f"миграции {svc}: ок")


def start_front():
    front = next((ROOT / n for n in ("frontend-ng", "frontend") if (ROOT / n / "package.json").exists()), None)
    if front is None:
        print("папка фронта не найдена (ищу frontend-ng/package.json), пропускаю")
        return None
    npm = shutil.which("npm") or shutil.which("npm.cmd")
    if npm is None:
        print("npm не найден: поставь Node.js 20+ и перезапусти терминал")
        return None
    if not (front / "node_modules").exists():
        print("первый запуск фронта: npm install (1-3 минуты)...")
        subprocess.run([npm, "install"], cwd=front, check=True)
    return subprocess.Popen([npm, "start"], cwd=front)


def serve(cfg, front=False):
    env = {**os.environ, **cfg, "DJANGO_DEBUG": cfg.get("DJANGO_DEBUG", "1")}
    procs = [
        subprocess.Popen([sys.executable, "manage.py", "runserver", str(port)], cwd=ROOT / "services" / svc, env=env)
        for svc, port in SERVICES.items()
    ]
    if front and (fp := start_front()):
        procs.append(fp)
        print("\nфронт http://localhost:4200 (запросы /api/v1 идут на бэкенд; моки: ?mocks=0 / ?mocks=1)")
    print("\nbank http://localhost:8001/health | identity http://localhost:8002/health | Ctrl+C: стоп\n")
    try:
        while all(p.poll() is None for p in procs):
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        for p in procs:
            p.terminate()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-docker", action="store_true")
    ap.add_argument("--no-run", action="store_true")
    ap.add_argument("--front", action="store_true", help="запустить ещё и фронтенд (npm start)")
    ap.add_argument("--reset", action="store_true", help="удалить том с данными и начать с нуля")
    a = ap.parse_args()
    cfg = load_env()
    if not a.no_docker:
        if pg_alive(cfg) and not a.reset:
            print(f"Postgres уже отвечает на порту {cfg.get('DB_PORT', '5432')}, Docker не трогаю")
        else:
            ensure_docker()
            if a.reset:
                run(["docker", "compose", "down", "-v"])
            run(["docker", "compose", "up", "-d", "--wait", "db"])
    wait_for_pg(cfg)
    setup_db(cfg, "BANK", "bank")
    setup_db(cfg, "IDENTITY", "identity")
    migrate(cfg)
    if not a.no_run:
        serve(cfg, a.front)


if __name__ == "__main__":
    main()
