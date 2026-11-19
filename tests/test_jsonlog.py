"""Тесты-ловушки для py_common/jsonlog.py (этап А, шаг 1). Без БД и без Django.

Ожидаемые имена в py_common/jsonlog.py:
  JsonFormatter(service), CorrelationIdFilter, RequestLogMiddleware, build_logging_config(service)
Логгер запросов называется "py_common.request".
"""
import contextlib
import io
import json
import logging
import logging.config
from datetime import datetime
from types import SimpleNamespace

from py_common.correlation import HEADER, CorrelationIdMiddleware
from py_common.jsonlog import (
    CorrelationIdFilter,
    JsonFormatter,
    RequestLogMiddleware,
    build_logging_config,
)


@contextlib.contextmanager
def captured(name="test.jsonlog"):
    """Логгер name -> StringIO через ТОТ ЖЕ formatter и filter, что в проде."""
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter(service="bank"))
    handler.addFilter(CorrelationIdFilter())
    logger = logging.getLogger(name)
    logger.handlers[:] = [handler]
    logger.propagate = False
    logger.setLevel(logging.DEBUG)
    try:
        yield logger, stream
    finally:
        logger.handlers[:] = []


def lines(stream):
    return [json.loads(x) for x in stream.getvalue().splitlines() if x.strip()]


class Resp(dict):
    def __init__(self, status_code=200):
        super().__init__()
        self.status_code = status_code


def make_request(**kw):
    base = dict(method="GET", path="/health", headers={}, body=b"", get_full_path=lambda: "/health")
    base.update(kw)
    return SimpleNamespace(**base)


# ---------- формат строки ----------

def test_line_is_one_json_object_with_required_fields():
    with captured() as (log, out):
        log.info("hello")
    assert out.getvalue().count("\n") == 1
    body = lines(out)[0]
    for key in ("ts", "level", "service", "logger", "message", "correlation_id"):
        assert key in body
    assert body["level"] == "INFO"
    assert body["service"] == "bank"
    assert body["logger"] == "test.jsonlog"
    assert body["message"] == "hello"


def test_ts_is_iso_utc_with_z():
    with captured() as (log, out):
        log.info("x")
    ts = lines(out)[0]["ts"]
    assert ts.endswith("Z")
    assert datetime.fromisoformat(ts.replace("Z", "+00:00")).utcoffset().total_seconds() == 0


def test_standard_logrecord_noise_is_not_leaked():
    with captured() as (log, out):
        log.info("x")
    body = lines(out)[0]
    for noisy in ("pathname", "msecs", "args", "levelno", "process", "thread", "exc_info"):
        assert noisy not in body


def test_extra_fields_are_included():
    with captured() as (log, out):
        log.info("x", extra={"status": 200, "method": "GET"})
    body = lines(out)[0]
    assert body["status"] == 200 and body["method"] == "GET"


def test_non_serializable_extra_does_not_crash():
    with captured() as (log, out):
        log.info("x", extra={"obj": object()})
    assert "obj" in lines(out)[0]


def test_non_ascii_message_roundtrips_and_line_is_ascii():
    # на Windows-консоли с cp1251/cp866 не-ASCII в логе ломает вывод
    with captured() as (log, out):
        log.info("Ошибка перевода")
    assert out.getvalue().isascii()
    assert lines(out)[0]["message"] == "Ошибка перевода"


def test_exception_stays_on_one_line():
    with captured() as (log, out):
        try:
            raise ValueError("boom")
        except ValueError:
            log.exception("failed")
    assert out.getvalue().count("\n") == 1
    assert "ValueError" in lines(out)[0]["exc"]


# ---------- correlation_id ----------

def test_correlation_id_is_null_outside_request():
    with captured() as (log, out):
        log.info("x")
    assert lines(out)[0]["correlation_id"] is None


def test_correlation_id_comes_from_current_request():
    with captured() as (log, out):
        def view(request):
            log.info("inside")
            return Resp()
        CorrelationIdMiddleware(view)(SimpleNamespace(headers={HEADER: "abc-123"}))
    assert lines(out)[0]["correlation_id"] == "abc-123"


def test_correlation_id_does_not_leak_after_request():
    with captured() as (log, out):
        CorrelationIdMiddleware(lambda r: Resp())(SimpleNamespace(headers={HEADER: "abc-123"}))
        log.info("after")
    assert lines(out)[0]["correlation_id"] is None


# ---------- секреты ----------

def test_secrets_in_extra_are_masked_even_nested():
    with captured() as (log, out):
        log.info("x", extra={"password": "hunter2", "ctx": {"headers": {"Authorization": "Bearer abc.def"}}})
    raw = out.getvalue()
    assert "hunter2" not in raw
    assert "abc.def" not in raw
    assert "***" in raw


def test_secrets_in_message_args_are_masked():
    with captured() as (log, out):
        log.info("payload=%s", {"email": "a@b.kz", "password": "hunter2"})
        log.info("payload=%s", [{"refresh_token": "r-777"}])
        log.info("%s %s", "user", {"api_key": "k-999"})
    raw = out.getvalue()
    for secret in ("hunter2", "r-777", "k-999"):
        assert secret not in raw
    assert "a@b.kz" in raw  # маскируем секреты, а не всё подряд


# ---------- лог запроса ----------

def test_request_line_has_method_path_status_duration():
    with captured("py_common.request") as (_, out):
        mw = RequestLogMiddleware(lambda r: Resp(201))
        mw(make_request(method="POST", path="/api/v1/transfers"))
    body = lines(out)[0]
    assert body["method"] == "POST"
    assert body["path"] == "/api/v1/transfers"
    assert body["status"] == 201
    assert isinstance(body["duration_ms"], (int, float)) and body["duration_ms"] >= 0


def test_request_log_never_contains_body_or_query_string():
    request = make_request(
        method="POST",
        path="/api/v1/auth/login",
        body=b'{"password": "hunter2"}',
        get_full_path=lambda: "/api/v1/auth/login?token=qqq",
        headers={"Authorization": "Bearer zzz", "Cookie": "refresh=yyy"},
    )
    with captured("py_common.request") as (_, out):
        RequestLogMiddleware(lambda r: Resp(200))(request)
    raw = out.getvalue()
    for secret in ("hunter2", "qqq", "zzz", "yyy"):
        assert secret not in raw


def test_request_log_level_depends_on_status():
    got = {}
    for status in (200, 404, 500):
        with captured("py_common.request") as (_, out):
            RequestLogMiddleware(lambda r, s=status: Resp(s))(make_request())
        got[status] = lines(out)[0]["level"]
    assert got == {200: "INFO", 404: "WARNING", 500: "ERROR"}


def test_request_line_carries_same_correlation_id_as_response_header():
    # порядок в MIDDLEWARE: CorrelationId снаружи, RequestLog внутри
    with captured("py_common.request") as (_, out):
        chain = CorrelationIdMiddleware(RequestLogMiddleware(lambda r: Resp(200)))
        request = make_request(headers={HEADER: "trace-42"})
        response = chain(request)
    assert response[HEADER] == "trace-42"
    assert lines(out)[0]["correlation_id"] == "trace-42"


# ---------- сборка конфигурации ----------

def test_build_logging_config_works_with_dictconfig_and_sets_service():
    buf = io.StringIO()
    root = logging.getLogger()
    saved = root.handlers[:], root.level
    try:
        with contextlib.redirect_stdout(buf):  # handler берёт sys.stdout в момент dictConfig
            logging.config.dictConfig(build_logging_config("identity"))
            logging.getLogger("some.module").info("via config")
        body = json.loads(buf.getvalue().splitlines()[-1])
    finally:
        root.handlers[:], root.level = saved
    assert body["service"] == "identity"
    assert body["message"] == "via config"
    assert "correlation_id" in body
