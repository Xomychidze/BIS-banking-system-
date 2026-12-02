"""B5: randomized API operation sequences + read-only PostgreSQL reconciliation.
Local dev/test environment only. Creates disposable clients and financial fixtures.
Run: python scripts/smoke_random_operations.py --sequences 200 --seed 42
Loans/goals require the corresponding merged API contract; they are not covered yet.
"""
import argparse
import json
import os
import random
import subprocess
import sys
import urllib.error
import urllib.request
import uuid
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ID = 'http://127.0.0.1:8002/api/v1'
BANK = 'http://127.0.0.1:8001/api/v1'
PASSWORD = 'correct-horse-battery'
counts = Counter()
trace = []

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())


def require(ok, message):
    if not ok:
        raise AssertionError(message)


def money(n):
    return {'amount_minor': n, 'currency': 'KZT'}


# Зөвхөн локал сервер рүү хүсэлт илгээнэ; нууц мэдээлэл хэвлэхгүй.
def call(base, path, token=None, body=None):
    headers = {'Content-Type': 'application/json'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    if body is not None:
        headers['Idempotency-Key'] = 'b5-' + uuid.uuid4().hex
    req = urllib.request.Request(base + path, headers=headers,
        data=json.dumps(body).encode() if body is not None else None,
        method='POST' if body is not None else 'GET')
    try:
        with OPENER.open(req, timeout=20) as r:
            status, raw = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, raw = e.code, e.read()
    except OSError as e:
        raise RuntimeError(f'{path}: transport failure: {e}') from e
    try:
        data = json.loads(raw) if raw else {}
    except ValueError:
        data = {}
    return status, data


def expect(r, status, label):
    s, d = r
    require(s == status and isinstance(d, dict),
            f'{label}: expected={status} actual={s} code={d.get("code") if isinstance(d, dict) else "-"} correlation={d.get("correlation_id") if isinstance(d, dict) else "-"}')
    return d


def manage(*args, extra=None):
    p = subprocess.run([sys.executable, 'manage.py', *args],
        cwd=ROOT / 'services/identity', env={**os.environ, **(extra or {})},
        capture_output=True, text=True)
    require(p.returncode == 0, f'Identity fixture command failed: {args[0]} (exit {p.returncode})')


def new_user(operator=False):
    email = f'b5-{uuid.uuid4().hex[:18]}@example.com'
    pw = 'operator-password-1' if operator else PASSWORD
    if operator:
        manage('create_staff', '--email', email, '--role', 'operator', extra={'STAFF_PASSWORD':pw})
    else:
        expect(call(ID, '/auth/register', body={'email':email,'password':pw,'full_name':'B5 Test'}), 201, 'Register')
        manage('set_kyc', '--email', email, '--status', 'approved')
    return expect(call(ID, '/auth/login', body={'email':email,'password':pw}), 200, 'Login')['access_token']


class Scenario:
    # Шинэ дансууд: өмнөх smoke тестийн өгөгдөлд нөлөөлөхгүй.
    def __init__(self, op):
        self.op = op
        self.tokens = [new_user(), new_user()]
        self.ids = [expect(call(BANK, '/accounts', t, {'currency':'KZT'}), 201, 'Account')['id'] for t in self.tokens]
        self.balance = [0, 0]
        self.hold = [0, 0]
        self.deposits = {}
        for i in range(2):
            self.topup(i, 900_000_000, fixture=True)

    def topup(self, i, n, fixture=False):
        trace.append(f'topup account={i} amount={n}')
        expect(call(BANK, f'/accounts/{self.ids[i]}/topup', self.tokens[i], {'amount':money(n)}), 201, 'Topup')
        self.balance[i] += n
        if not fixture:
            counts['topup'] += 1

    def transfer(self, i, n, action, must_flag=False, conn=None):
        j = 1-i
        trace.append(f'transfer {i}->{j} amount={n} decision={action}')
        s, d = call(BANK, '/transfers', self.tokens[i], {'from_account_id':self.ids[i], 'to_account_id':self.ids[j], 'amount':money(n)})
        if s == 201:
            require(d.get('status') == 'completed', 'Invalid completed transfer status')
            self.balance[i] -= n
            self.balance[j] += n
            counts['transfer_completed'] += 1
            require(not must_flag, 'High-value transfer did not enter fraud review')
        elif s == 202:
            require(d.get('status') == 'flagged', 'Invalid fraud transfer status')
            self.hold[i] += n
            counts['transfer_flagged'] += 1
            # Fraud шийдвэрийн өмнө болон дараа үлдэгдэл, hold-ийг шалгана.
            self.check_api()
            trace.append(f'fraud {action} case={d["id"]}')
            case = expect(call(BANK, f'/backoffice/fraud/cases/{d["id"]}/{action}', self.op, {'note':'B5 randomized test'}), 200, 'Fraud decision')
            require(case.get('status') == ('released' if action == 'release' else 'rejected'), 'Incorrect fraud decision status')
            self.hold[i] -= n
            if action == 'release':
                self.balance[i] -= n
                self.balance[j] += n
            counts['fraud_'+action] += 1
        elif s == 422 and isinstance(d, dict) and d.get('code') == 'fraud_denied':
            # Fraud систем зөвшөөрөхгүй бол мөнгө болон hold өөрчлөгдөх ёсгүй.
            # Энэ нь операторын reject шийдвэр биш: тусад нь тоолно.
            trace.append(f'fraud_denied amount={n} correlation={d.get("correlation_id", "-")}')
            self.check_api()
            if conn is not None:
                self.check_db(conn)
            counts['transfer_denied'] += 1
            if must_flag:
                counts['high_transfer_denied'] += 1
            print(f'OBS fraud_denied: amount={n} correlation={d.get("correlation_id", "-")}; balances/holds unchanged', flush=True)
        else:
            expect((s,d), 201, 'Transfer (expected 201, 202 or 422 fraud_denied)')

    def open_deposit(self, i, n, days):
        trace.append(f'deposit open account={i} amount={n} days={days}')
        d = expect(call(BANK, '/deposits', self.tokens[i], {'account_id':self.ids[i], 'amount':money(n), 'term_days':days}), 201, 'Deposit open')
        require(d.get('status') == 'active' and d['amount']['amount_minor'] == n, 'Incorrect deposit creation')
        self.balance[i] -= n
        self.deposits[d['id']] = (i,n,d['rate_bps'])
        counts['deposit_open'] += 1
        return d['id']

    def close_deposit(self, dep):
        i,n,bps = self.deposits[dep]
        trace.append(f'deposit close id={dep}')
        d = expect(call(BANK, f'/deposits/{dep}/close', self.tokens[i], {}), 200, 'Deposit close')
        days = d['days_elapsed']
        require(type(days) is int and 0 <= days <= d['term_days'], 'Invalid deposit elapsed days')
        # SQL-ийн хүүгийн томъёог Python дээр тусад нь тооцно.
        interest = (2*n*bps*days + 10000*365)//(2*10000*365)
        payout = n + interest
        require(d.get('status') == 'closed' and d['payout']['amount_minor'] == payout, f'Deposit payout mismatch: expected={payout}')
        self.balance[i] += payout
        del self.deposits[dep]
        counts['deposit_close'] += 1

    def check_api(self):
        for i in range(2):
            d = expect(call(BANK, f'/accounts/{self.ids[i]}', self.tokens[i]), 200, 'Get balance')
            actual = (d['balance']['amount_minor'], d['hold']['amount_minor'])
            expected = (self.balance[i], self.hold[i])
            require(actual == expected, f'Account {self.ids[i]} expected balance/hold={expected} actual={actual}')
            require(0 <= actual[1] <= actual[0], 'Negative available balance or hold')

    def check_db(self, conn):
        # Тестийн дансны баланс = бүх postings-ийн нийлбэр; SQL бичилт хийхгүй.
        ids = [uuid.UUID(x) for x in self.ids]
        rows = conn.execute('''SELECT a.id, a.balance_minor, a.hold_minor,
            COALESCE(SUM(p.amount_minor),0) FROM accounts a
            LEFT JOIN postings p ON p.account_id=a.id WHERE a.id=ANY(%s)
            GROUP BY a.id,a.balance_minor,a.hold_minor''', (ids,)).fetchall()
        require(len(rows)==2, 'Fixture accounts missing in database')
        for acc,b,h,s in rows:
            i = self.ids.index(str(acc))
            require((b,h)==(self.balance[i],self.hold[i]) and b==s,
                    f'Ledger reconciliation mismatch account={acc} balance={b} hold={h} postings={s}')
        bad = conn.execute('''SELECT entry_id,currency,SUM(amount_minor) FROM postings
            WHERE entry_id IN (SELECT entry_id FROM postings WHERE account_id=ANY(%s))
            GROUP BY entry_id,currency HAVING SUM(amount_minor)<>0''',(ids,)).fetchall()
        require(not bad, f'Unbalanced journal entries: {bad[:5]}')
        active = conn.execute("SELECT id,amount_minor FROM deposits WHERE account_id=ANY(%s) AND status='active'", (ids,)).fetchall()
        require({str(k):v for k,v in active} == {k:v[1] for k,v in self.deposits.items()}, 'Active deposits mismatch')


def report(conn):
    rows = conn.execute('SELECT check_name,ok,diff_minor FROM bank_integrity_report()').fetchall()
    require(bool(rows), 'bank_integrity_report returned no rows')
    return rows


def run(args):
    sys.path.insert(0, str(ROOT/'tests_db'))
    from support import connect
    rng = random.Random(args.seed)
    conn = connect('app')
    conn.autocommit = True
    conn.execute('SET default_transaction_read_only = on')
    done = official = 0
    has_report = False
    blocked = ['Loan / loan payment / goal API coverage (not implemented in this test version)']
    try:
        has_report = conn.execute("SELECT to_regprocedure('bank_integrity_report()') IS NOT NULL").fetchone()[0]
        if not has_report:
            blocked.append('Official bank_integrity_report() is missing; scoped reconciliation only')
        else:
            bad = [r for r in report(conn) if r[1] is not True]
            require(not bad, f'Existing global integrity failure before fixtures: {bad}')
        print(f'SEED={args.seed} SEQUENCES={args.sequences} OFFICIAL_REPORT={has_report}', flush=True)
        op = new_user(operator=True)
        for seq in range(1,args.sequences+1):
            trace.clear()
            # 10 дараалал тутам шинэ хос данс үүсгэнэ.
            if (seq-1)%10 == 0:
                scene = Scenario(op)
            actions = ['topup','transfer','deposit']
            if (seq-1)%10 == 0:
                actions.append('high_transfer')
            rng.shuffle(actions)
            for action in actions:
                i = rng.randrange(2)
                if action=='topup':
                    scene.topup(i,rng.randint(100_000,500_000))
                elif action=='transfer':
                    scene.transfer(i,rng.randint(10_000,50_000),rng.choice(['release','reject']),conn=conn)
                elif action=='high_transfer':
                    decision = 'release' if ((seq-1)//10)%2==0 else 'reject'
                    scene.transfer(i,1_000_000,decision,conn=conn)
                    scene.transfer(i,150_000_000,decision,must_flag=True,conn=conn)
                else:
                    dep = scene.open_deposit(i,rng.randint(10_000_000,20_000_000),rng.choice([30,60,90]))
                    if rng.choice([True,False]):
                        scene.topup(1-i,rng.randint(100_000,500_000))
                    # Хадгаламж нээсэн төлөвийг хаахаас өмнө шалгана.
                    scene.check_api()
                    scene.check_db(conn)
                    scene.close_deposit(dep)
            scene.check_api()
            scene.check_db(conn)
            if has_report:
                bad = [r for r in report(conn) if r[1] is not True]
                require(not bad, f'Official integrity report failed: {bad}')
                official += 1
            done += 1
            print(f'PASS sequence {seq}/{args.sequences} scoped reconciliation' + (' + official report' if has_report else ''), flush=True)
        print('OPERATION COUNTS:',dict(counts))
        if args.sequences >= 20:
            require(all(counts[k]>0 for k in ['topup','transfer_completed','deposit_open','deposit_close','fraud_release','fraud_reject']), 'Required operation coverage missing')
        print(f'PASS: {done}/{args.sequences} sequences; FAIL: 0')
        print(f'OFFICIAL REPORT: {official}/{args.sequences} sequences')
        for item in blocked:
            print('BLOCKED:',item)
        print('B5 STATUS: PARTIAL (full loan/goal coverage pending)')
        return 0
    except Exception as e:
        print(f'FAIL/STOP: completed={done}/{args.sequences} seed={args.seed}: {e}',file=sys.stderr)
        print('LAST SEQUENCE TRACE:',*trace,sep='\n',file=sys.stderr)
        print('OPERATION COUNTS:',dict(counts),file=sys.stderr)
        return 1
    finally:
        conn.close()


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--sequences',type=int,default=200)
    p.add_argument('--seed',type=int,default=42)
    args=p.parse_args()
    if not 1<=args.sequences<=200:
        p.error('--sequences must be between 1 and 200')
    sys.exit(run(args))
