"""B4 supplemental security smoke checks for the team's local test services.
Run: python scripts/smoke_endterm_security.py
Only disposable fixtures, loopback HTTP, at most 100 sequential rate-test requests.
Run existing smoke_security.py separately for baseline JWT/security checks.
"""
import base64
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ID = 'http://127.0.0.1:8002/api/v1'
BANK = 'http://127.0.0.1:8001/api/v1'
PASSWORD = 'correct-horse-battery'
results = []


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


# Зөвхөн локал туршилтын сервер рүү хүсэлт явуулна.
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())


def call(base, path, body=None, token=None, *, method='GET', cookie=None):
    headers = {'Content-Type': 'application/json', 'Idempotency-Key': 'b4-' + uuid.uuid4().hex}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    if cookie:
        headers['Cookie'] = cookie
    data = json.dumps(body, ensure_ascii=False).encode() if body is not None else None
    req = urllib.request.Request(base + path, data=data, headers=headers, method=method)
    try:
        with OPENER.open(req, timeout=15) as r:
            status, raw, h = r.status, r.read(), r.headers
    except urllib.error.HTTPError as e:
        status, raw, h = e.code, e.read(), e.headers
    except OSError as e:
        return 0, {'transport_error': str(e)}, {}
    try:
        parsed = json.loads(raw) if raw else None
    except (ValueError, UnicodeError):
        parsed = None
    return status, parsed, h


def post(base, path, body, token=None, cookie=None):
    return call(base, path, body, token, method='POST', cookie=cookie)


def info(r):
    s, d, h = r
    d = d if isinstance(d, dict) else {}
    # Токен, нууц үг, картын дугаар болон хувийн өгөгдөл хэвлэхгүй.
    return f'HTTP={s} code={d.get("code", "-")} correlation={d.get("correlation_id", "-")} transport={d.get("transport_error", "-")}'


def record(state, name, detail=''):
    results.append((state, name))
    print(f'{state:5} {name} {detail}', flush=True)


def check(name, ok, detail=''):
    record('PASS' if ok else 'FAIL', name, detail)


def expect(r, status, label):
    if r[0] != status:
        raise RuntimeError(f'{label}: expected {status}; {info(r)}')
    return r[1]


def reject(name, r, status):
    s, d, h = r
    check(name, s == status and isinstance(d, dict) and d.get('status') == s
          and h.get('Content-Type', '').split(';')[0].strip().lower() == 'application/problem+json', info(r))


def email():
    return f'b4-{uuid.uuid4().hex[:16]}@example.com'


def manage(*args, extra=None):
    subprocess.run([sys.executable, 'manage.py', *args], cwd=ROOT / 'services/identity',
                   env={**os.environ, **(extra or {})}, check=True, capture_output=True)


def login(mail, pw=PASSWORD):
    r = post(ID, '/auth/login', {'email': mail, 'password': pw})
    data = expect(r, 200, 'login fixture')
    cookie = r[2].get('Set-Cookie', '').split(';', 1)[0]
    return data['access_token'], cookie, r[2]


def client(approved=True):
    mail = email()
    expect(post(ID, '/auth/register', {'email':mail, 'password':PASSWORD, 'full_name':'Security Test'}), 201, 'register fixture')
    if approved:
        manage('set_kyc', '--email', mail, '--status', 'approved')
    return mail, *login(mail)


def operator():
    mail, pw = email(), 'operator-password-123'
    manage('create_staff', '--email', mail, '--role', 'operator', extra={'STAFF_PASSWORD':pw})
    return login(mail, pw)[0]


def money(n):
    return {'amount_minor':n, 'currency':'KZT'}


def account(token):
    return expect(post(BANK, '/accounts', {'currency':'KZT'}, token), 201, 'account fixture')['id']


def fund(acc, token, n):
    expect(post(BANK, f'/accounts/{acc}/topup', {'amount':money(n)}, token), 201, 'topup fixture')


def balance(acc, token):
    d = expect(call(BANK, f'/accounts/{acc}', token=token), 200, 'balance fixture')
    return d['balance']['amount_minor'], d['hold']['amount_minor']


def card(acc, token):
    return expect(post(BANK, '/cards', {'account_id':acc, 'holder_name':'SECURITY TEST'}, token), 201, 'card fixture')


def auth_checks(token, headers):
    print('\n=== JWT / REFRESH / HEADERS ===')
    # Жинхэнэ тест токены гарын үсгийн нэг битийг өөрчилнө.
    a, b, sig = token.split('.')
    binary = bytearray(base64.urlsafe_b64decode(sig + '=' * (-len(sig) % 4)))
    binary[0] ^= 1
    changed = base64.urlsafe_b64encode(binary).decode().rstrip('=')
    tampered = '.'.join((a,b,changed))
    for base, path in ((ID,'/auth/me'), (BANK,'/fx/rates')):
        expect(call(base, path, token=token), 200, 'valid JWT control')
        reject('Tampered signature ' + path, call(base,path,token=tampered), 401)
    _, session, cookie, _ = client(False)
    if not cookie:
        record('BLOCKED', 'Revoked refresh cookie', 'login did not return Set-Cookie')
    else:
        # Эхлээд refresh ажиллаж байгааг баталж, шинэ cookie-г logout хийж хүчингүй болгоно.
        refreshed = post(ID, '/auth/refresh', {}, cookie=cookie)
        if refreshed[0] != 200:
            record('BLOCKED', 'Refresh valid control', info(refreshed))
        else:
            check('Valid refresh control', True)
            active_cookie = refreshed[2].get('Set-Cookie','').split(';',1)[0] or cookie
            data = refreshed[1] or {}
            logout = post(ID, '/auth/logout', {}, data.get('access_token',session), cookie=active_cookie)
            check('Logout control', logout[0] == 204, info(logout))
            reject('Revoked refresh cookie replay', post(ID,'/auth/refresh',{},cookie=active_cookie),401)
    check('Login Cache-Control no-store', 'no-store' in headers.get('Cache-Control','').lower())
    check('Login X-Content-Type-Options', headers.get('X-Content-Type-Options','').lower() == 'nosniff')
    check('Login X-Frame-Options', headers.get('X-Frame-Options','').upper() in {'DENY','SAMEORIGIN'})


def ownership(alice, bob, outsider, op, a, b, c, dep, case):
    print('\n=== OBJECT OWNERSHIP / ROLE ===')
    for path in (f'/accounts/{a}', f'/accounts/{a}/statement', f'/cards/{c}', f'/deposits/{dep}'):
        expect(call(BANK,path,token=alice),200,'owner control '+path)
        reject('Foreign object '+path,call(BANK,path,token=outsider),404)
    before = balance(a,alice)
    for path, body in ((f'/accounts/{a}/topup',{'amount':money(100)}),
                       (f'/cards/{c}/freeze',{}),(f'/cards/{c}/close',{}),
                       (f'/deposits/{dep}/close',{}),
                       ('/transfers',{'from_account_id':a,'to_account_id':b,'amount':money(100)})):
        reject('Foreign mutation '+path,post(BANK,path,body,outsider),404)
    check('Foreign mutations: balance and hold unchanged',balance(a,alice)==before)
    owner_card = expect(call(BANK,f'/cards/{c}',token=alice),200,'card state')
    owner_dep = expect(call(BANK,f'/deposits/{dep}',token=alice),200,'deposit state')
    check('Foreign mutations: card active',owner_card.get('status')=='active')
    check('Foreign mutations: deposit active',owner_dep.get('status')=='active')
    # Fraud нь operator/admin-д зориулсан API; client-д 403 гэж гэрээнд заасан.
    reject('Client cannot list fraud cases',call(BANK,'/backoffice/fraud/cases',token=outsider),403)
    for action in ('release','reject'):
        reject('Client cannot '+action+' foreign fraud case',post(BANK,f'/backoffice/fraud/cases/{case}/{action}',{'note':'B4 fixture'},outsider),403)
    reject('Operator missing fraud case',post(BANK,f'/backoffice/fraud/cases/{uuid.uuid4()}/release',{'note':'B4 fixture'},op),404)
    # Өөрийн үүсгэсэн test case-г оператороор хааж, өмнөх хүсэлт төлөв өөрчлөөгүйг шалгана.
    r = post(BANK,f'/backoffice/fraud/cases/{case}/reject',{'note':'B4 fixture cleanup'},op)
    check('Fraud case remained pending until operator decision',r[0]==200 and isinstance(r[1],dict) and r[1].get('status')=='rejected',info(r))
    record('BLOCKED','Foreign fraud case client GET -> 404','No client fraud-detail route in current OpenAPI; role tests above')
    record('BLOCKED','Foreign loan / goal objects','No /loans or /goals in current OpenAPI; retest after merge')


def input_checks(op, alice, a, b, alice_email):
    print('\n=== SQL INPUT HANDLING ===')
    # Зөвхөн хиймэл өгөгдөл: хайлт өргөжихгүй, SQL алдаа гаргахгүй байхыг шалгана.
    q = urllib.parse.urlencode({'q':alice_email})
    control = expect(call(ID,'/backoffice/clients?'+q,token=op),200,'client search control')
    items = control.get('items',[])
    check('Client search returns known fixture',any(isinstance(i,dict) and i.get('email')==alice_email for i in items))
    probe = 'b4-' + uuid.uuid4().hex + "' OR '1'='1"
    q = urllib.parse.urlencode({'q':probe})
    r = call(ID,'/backoffice/clients?'+q,token=op)
    s,d,_ = r
    check('Search q: no unexpected rows / no 500', (s==200 and isinstance(d,dict) and d.get('items')==[]) or (s in {400,422} and isinstance(d,dict) and d.get('status')==s),info(r))
    r = post(ID,'/auth/login',{'email':probe+'@example.com','password':PASSWORD})
    check('Login email: no authenticated session / no 500',r[0] in {400,401,422} and isinstance(r[1],dict) and 'access_token' not in r[1],info(r))
    comment = "B4 literal: O'Reilly; ' OR '1'='1"
    r = post(BANK,'/transfers',{'from_account_id':a,'to_account_id':b,'amount':money(10000),'comment':comment},alice)
    s,d,_ = r
    if s==201 and isinstance(d,dict):
        detail=call(BANK,f'/transfers/{d["id"]}',token=alice)
        check('Transfer comment stored literally',detail[0]==200 and isinstance(detail[1],dict) and detail[1].get('comment')==comment,info(detail))
    elif s in {400,422} and isinstance(d,dict) and d.get('code')=='validation_error':
        record('OBS','Transfer comment explicitly rejected',info(r))
    else:
        check('Transfer comment stored literally',False,info(r))


def rate_checks():
    print('\n=== TRANSFER RATE LIMIT ===')
    # 100 дараалсан, бага дүнтэй, тусдаа test хэрэглэгчийн хүсэлт. Зэрэгцээ ачаалал үүсгэхгүй.
    _, sender, _, _ = client()
    _, receiver, _, _ = client()
    a,b = account(sender),account(receiver)
    fund(a,sender,1_000_000)
    pan=card(b,receiver)['pan']
    payload={'from_account_id':a,'to_card_number':pan,'amount':money(1000)}
    statuses=Counter()
    first_limit=None
    first_status=None
    invalid_response=False
    for i in range(1,101):
        r=post(BANK,'/transfers',payload,sender)
        statuses[r[0]]+=1
        if i==1:
            first_status=r[0]
        if r[0]==429 and first_limit is None:
            first_limit=i
        if r[0] not in {201,202,422,429}:
            invalid_response=True
        if r[0] in {0} or r[0]>=500:
            print('Stopped on transport/server failure:',info(r),flush=True)
            break
    check('Card transfer initial valid control',first_status in {201,202},f'first_status={first_status}')
    check('Card transfer rate limit 429 within 100 requests',first_limit is not None and first_status in {201,202} and not invalid_response and sum(statuses.values())==100,
          f'requests={sum(statuses.values())} statuses={dict(statuses)} first_429={first_limit}')
    record('BLOCKED','Email recipient rate limit','Email destination field not verified in current transfer contract; card test only')


def run():
    mail, alice, _, headers = client()
    _, bob, _, _ = client()
    _, outsider, _, _ = client()
    op=operator()
    auth_checks(alice,headers)
    a,b=account(alice),account(bob)
    fund(a,alice,9_000_000_00)
    c=card(a,alice)['id']
    dep=expect(post(BANK,'/deposits',{'account_id':a,'amount':money(100_000_00),'term_days':30},alice),201,'deposit fixture')['id']
    expect(post(BANK,'/transfers',{'from_account_id':a,'to_account_id':b,'amount':money(10_000_00)},alice),201,'ordinary transfer fixture')
    case=expect(post(BANK,'/transfers',{'from_account_id':a,'to_account_id':b,'amount':money(1_500_000_00)},alice),202,'fraud fixture')['id']
    ownership(alice,bob,outsider,op,a,b,c,dep,case)
    input_checks(op,alice,a,b,mail)
    rate_checks()
    record('BLOCKED','Deployment security headers / external internal routes','No deployed test URL supplied; local ports are not an external gateway')


def main():
    try:
        run()
    except (RuntimeError, KeyError, TypeError, ValueError, OSError, subprocess.CalledProcessError) as e:
        record('BLOCKED','Fixture / execution error',str(e) if not isinstance(e,subprocess.CalledProcessError) else f'management command exit={e.returncode}')
    counts=Counter(s for s,_ in results)
    print('\n'+'='*64)
    for state in ('PASS','FAIL','OBS','BLOCKED'):
        print(f'{state}: {counts[state]}')
    print(f'TOTAL: {counts["PASS"]}/{counts["PASS"]+counts["FAIL"]} scored checks')
    for state,name in results:
        if state!='PASS':
            print(f'{state}: {name}')
    print('='*64)
    return 1 if counts['FAIL'] else (2 if counts['BLOCKED'] else 0)


if __name__=='__main__':
    sys.exit(main())
