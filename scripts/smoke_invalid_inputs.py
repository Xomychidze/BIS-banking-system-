"""B3 — invalid input smoke tests, local development services only.
Run: python scripts/smoke_invalid_inputs.py
Creates disposable test users/accounts. No schema changes, no data deletion.
Optional-body endpoints may ignore a malformed body: reported separately.
"""
import json
import os
import re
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
MALFORMED = b'{"broken":'
HUGE = 'x' * (128 * 1024)
results = []
covered = set()


def key():
    return 'b3-' + uuid.uuid4().hex


def email():
    return f'b3-{uuid.uuid4().hex[:16]}@example.com'


def money(amount, currency='KZT'):
    return {'amount_minor': amount, 'currency': currency}


# HTTP статус, JSON болон Content-Type-г тусад нь хадгална.
def call(base, path, body=None, token=None, *, raw=None, method='POST', cookie=None):
    headers = {'Content-Type': 'application/json', 'Idempotency-Key': key()}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    if cookie:
        headers['Cookie'] = cookie
    payload = None if method == 'GET' else (raw if raw is not None else json.dumps(body, ensure_ascii=False).encode('utf-8'))
    req = urllib.request.Request(base + path, data=payload, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            status, data, h = r.status, r.read(), r.headers
    except urllib.error.HTTPError as e:
        status, data, h = e.code, e.read(), e.headers
    except (OSError, TimeoutError) as e:
        return 0, {'transport_error': str(e)}, {}
    try:
        parsed = json.loads(data) if data else None
    except (ValueError, UnicodeError):
        parsed = None
    return status, parsed, h


def describe(response):
    status, data, headers = response
    d = data if isinstance(data, dict) else {}
    # Нууц үг, токен, картын дугаар болон том body-г хэвлэхгүй.
    return (f'HTTP={status} type={headers.get("Content-Type", "-")} '
            f'code={str(d.get("code", "-"))[:100]} '
            f'correlation={str(d.get("correlation_id", "-"))[:80]} '
            f'transport={str(d.get("transport_error", "-"))[:160]}')


def expect(response, status, label):
    if response[0] != status:
        raise RuntimeError(f'{label}: expected={status}; {describe(response)}')
    return response[1]


def record(outcome, label, detail=''):
    results.append((outcome, label))
    print(f'{outcome:5} {label} {detail}', flush=True)


def problem(response, allowed=None):
    status, data, headers = response
    content_type = headers.get('Content-Type', '').split(';', 1)[0].strip().lower()
    return (400 <= status < 500 and (allowed is None or status in allowed)
            and content_type == 'application/problem+json'
            and isinstance(data, dict) and data.get('status') == status)


# Зөвхөн буруу өгөгдөлд 4xx + problem+json шаардана.
def negative(base, route, path, name, body=None, token=None, *, raw=None, allowed=None, cookie=None):
    covered.add(route)
    response = call(base, path, body, token, raw=raw, cookie=cookie)
    record('PASS' if problem(response, allowed) else 'FAIL', f'POST {route} | {name}', describe(response))
    return response


def optional_body(base, route, path, token=None, *, cookie=None, success=(200, 204)):
    # Body шаарддаггүй API: хоосон body-г алдаа гэж үзэхгүй.
    covered.add(route)
    response = call(base, path, {}, token, raw=MALFORMED, cookie=cookie)
    status = response[0]
    if status in success:
        record('OBS', f'POST {route} | malformed optional body ignored', describe(response))
    else:
        record('PASS' if problem(response, {400, 415, 422}) else 'FAIL',
               f'POST {route} | malformed optional body', describe(response))


def control(base, route, path, body, token=None, *, status=201, cookie=None):
    covered.add(route)
    response = call(base, path, body, token, cookie=cookie)
    record('PASS' if response[0] == status else 'FAIL', f'POST {route} | valid control', describe(response))
    return response


def required_body(base, route, path, token=None):
    for name, body, raw in [('empty JSON', {}, None), ('JSON null', None, None),
                            ('JSON array', [], None), ('malformed JSON', None, MALFORMED),
                            ('non-JSON text', None, b'not-json')]:
        negative(base, route, path, name, body, token, raw=raw, allowed={400, 415, 422})


def manage(*args, extra=None):
    subprocess.run([sys.executable, 'manage.py', *args], cwd=ROOT / 'services/identity',
                   env={**os.environ, **(extra or {})}, check=True, capture_output=True)


def login(mail, password=PASSWORD):
    response = call(ID, '/auth/login', {'email': mail, 'password': password})
    data = expect(response, 200, 'Login fixture')
    cookie = response[2].get('Set-Cookie', '').split(';', 1)[0]
    return data['access_token'], cookie


def client(approved=True):
    mail = email()
    expect(call(ID, '/auth/register', {'email': mail, 'password': PASSWORD, 'full_name': 'B3 Test'}), 201, 'Register fixture')
    if approved:
        manage('set_kyc', '--email', mail, '--status', 'approved')
    return login(mail)


def operator():
    mail = email()
    pw = 'operator-password-123'
    manage('create_staff', '--email', mail, '--role', 'operator', extra={'STAFF_PASSWORD': pw})
    return login(mail, pw)[0]


def account(token):
    return expect(call(BANK, '/accounts', {'currency': 'KZT'}, token), 201, 'Account fixture')['id']


def balance(acc, token):
    data = expect(call(BANK, f'/accounts/{acc}', token=token, method='GET'), 200, 'Read account')
    return data['balance']['amount_minor'], data['hold']['amount_minor']


def invalid_amounts(route, path, body, token):
    for name, amount in [('zero', 0), ('negative', -1000), ('int64 overflow', 9223372036854775808),
                         ('decimal', 10.5), ('string', 'abc'), ('null', None), ('boolean', True)]:
        negative(BANK, route, path, name, {**body, 'amount': money(amount)}, token, allowed={400, 422})
    negative(BANK, route, path, 'unknown currency', {**body, 'amount': money(10000, 'XYZ')}, token, allowed={400, 422})
    negative(BANK, route, path, 'missing amount', {k: v for k, v in body.items() if k != 'amount'}, token, allowed={400, 422})
    negative(BANK, route, path, 'large invalid amount string (128 KiB)', {**body, 'amount': money(HUGE)}, token, allowed={400, 413, 422})


def run():
    # Бүх fixture зөв ажилласан үед л үндсэн тест эхэлнэ.
    alice, _ = client()
    bob, _ = client()
    kyc_client, _ = client(False)
    auth_client, cookie = client(False)
    op = operator()
    a, b = account(alice), account(bob)
    expect(call(BANK, f'/accounts/{a}/topup', {'amount': money(9_000_000_00)}, alice), 201, 'Fund fixture')
    print('\n=== AUTH ===')
    required_body(ID, '/auth/register', '/auth/register')
    for name, mail, pw in [('bad email', 'not-an-email', PASSWORD), ('null email', None, PASSWORD),
                            ('short password', email(), 'x'), ('huge password (128 KiB)', email(), HUGE)]:
        negative(ID, '/auth/register', '/auth/register', name, {'email': mail, 'password': pw, 'full_name': 'B3'}, allowed={400, 413, 422})
    # Login-ийн буруу утга нь 401 эсвэл validation 4xx байж болно.
    for name, body, raw in [('empty JSON', {}, None), ('null', None, None), ('malformed JSON', None, MALFORMED),
                            ('missing password', {'email': email()}, None), ('invalid password type', {'email': email(), 'password': 123}, None)]:
        negative(ID, '/auth/login', '/auth/login', name, body, raw=raw, allowed={400, 401, 415, 422})
    negative(ID, '/auth/refresh', '/auth/refresh', 'missing refresh cookie', {}, allowed={401})
    if cookie and '=' in cookie:
        negative(ID, '/auth/refresh', '/auth/refresh', 'invalid refresh cookie', {}, cookie=cookie.split('=', 1)[0]+'=invalid', allowed={401})
    # Logout нь хоосон body зөвшөөрдөг; тусдаа тест хэрэглэгчийн session-д л нөлөөлнө.
    optional_body(ID, '/auth/logout', '/auth/logout', auth_client, cookie=cookie, success=(204,))

    print('\n=== ACCOUNTS / MONEY ===')
    required_body(BANK, '/accounts', '/accounts', alice)
    for currency in ('XYZ', None, 123, [], HUGE):
        name = 'huge currency' if currency == HUGE else f'invalid currency {currency!r}'
        negative(BANK, '/accounts', '/accounts', name, {'currency': currency}, alice, allowed={400, 413, 422})
    before_a, before_b = balance(a, alice), balance(b, bob)
    topup_route, topup_path = '/accounts/{accountId}/topup', f'/accounts/{a}/topup'
    required_body(BANK, topup_route, topup_path, alice)
    invalid_amounts(topup_route, topup_path, {'amount': money(10000)}, alice)
    negative(BANK, topup_route, '/accounts/not-a-uuid/topup', 'invalid path UUID', {'amount': money(10000)}, alice, allowed={400, 404, 422})
    tr = {'from_account_id': a, 'to_account_id': b, 'amount': money(10_000_00)}
    required_body(BANK, '/transfers', '/transfers', alice)
    invalid_amounts('/transfers', '/transfers', tr, alice)
    for field in ('from_account_id', 'to_account_id'):
        negative(BANK, '/transfers', '/transfers', 'invalid UUID '+field, {**tr, field:'not-a-uuid'}, alice, allowed={400, 422})
    for name, comment in [('comment too long', 'x'*141), ('huge comment (128 KiB)', HUGE), ('comment wrong type', 123), ('null comment', None)]:
        negative(BANK, '/transfers', '/transfers', name, {**tr, 'comment':comment}, alice, allowed={400, 413, 422})
    record('PASS' if (balance(a, alice), balance(b, bob)) == (before_a, before_b) else 'FAIL', 'Invalid topups/transfers | balances and holds unchanged')
    # Unicode/emoji нь зөв утга: 4xx гэж шаардахгүй.
    response = control(BANK, '/transfers', '/transfers', {**tr,'comment':'Қазақша Монгол 😊'}, alice)
    if response[0] == 201:
        data = response[1] or {}
        record('PASS' if data.get('comment') == 'Қазақша Монгол 😊' else 'FAIL', 'Unicode/emoji | exact comment round-trip')

    print('\n=== DEPOSITS ===')
    dep = {'account_id': a, 'amount': money(100_000_00), 'term_days': 30}
    before = balance(a, alice)
    required_body(BANK, '/deposits', '/deposits', alice)
    invalid_amounts('/deposits', '/deposits', dep, alice)
    negative(BANK, '/deposits', '/deposits', 'invalid account UUID', {**dep, 'account_id':'not-a-uuid'}, alice, allowed={400,422})
    for term in (0, -1, 366, 10.5, 'abc', None):
        negative(BANK, '/deposits', '/deposits', f'invalid term {term!r}', {**dep, 'term_days':term}, alice, allowed={400,422})
    record('PASS' if balance(a, alice) == before else 'FAIL', 'Invalid deposits | balance and hold unchanged')
    dep_id = expect(call(BANK, '/deposits', dep, alice), 201, 'Deposit fixture')['id']
    route = '/deposits/{depositId}/close'
    negative(BANK, route, '/deposits/not-a-uuid/close', 'invalid path UUID', {}, alice, allowed={400,404,422})
    negative(BANK, route, f'/deposits/{uuid.uuid4()}/close', 'missing deposit', {}, alice, allowed={404})
    optional_body(BANK, route, f'/deposits/{dep_id}/close', alice, success=(200,))

    print('\n=== CARDS ===')
    required_body(BANK, '/cards', '/cards', alice)
    for name, body in [('invalid account UUID', {'account_id':'not-a-uuid'}), ('invalid brand', {'account_id':a, 'brand':'XYZ'}),
                       ('huge holder name', {'account_id':a,'holder_name':HUGE})]:
        negative(BANK, '/cards', '/cards', name, body, alice, allowed={400,413,422})
    card_id = expect(call(BANK, '/cards', {'account_id':a,'holder_name':'B3 TEST'.replace('3','')}, alice), 201, 'Card fixture')['id']
    for action in ('freeze','unfreeze','close'):
        route = '/cards/{cardId}/'+action
        negative(BANK, route, f'/cards/not-a-uuid/{action}', 'invalid path UUID', {}, alice, allowed={400,404,422})
        negative(BANK, route, f'/cards/{uuid.uuid4()}/{action}', 'missing card', {}, alice, allowed={404})
        # Бодит test card дээр body байхгүй бол зөв хүсэлт.
        optional_body(BANK, route, f'/cards/{card_id}/{action}', alice, success=(200,))

    print('\n=== KYC ===')
    required_body(ID, '/kyc/applications', '/kyc/applications', kyc_client)
    kyc = {'full_name':'B3 Test','iin':f'{uuid.uuid4().int % 10**12:012d}','birth_date':'1995-05-20','document_number':'n1234567'}
    for field, bad in [('iin','abc'), ('birth_date','not-a-date'), ('full_name',HUGE)]:
        negative(ID, '/kyc/applications', '/kyc/applications', f'invalid {field}', {**kyc,field:bad}, kyc_client, allowed={400,413,422})
    # Use an independent client so an unexpectedly accepted invalid KYC cannot mask decision testing.
    decision_client, _ = client(False)
    kyc['iin'] = f'{uuid.uuid4().int % 10**12:012d}'
    app = expect(call(ID, '/kyc/applications', kyc, decision_client), 201, 'KYC fixture')
    route = '/kyc/applications/{applicationId}/decision'
    path = f'/kyc/applications/{app["id"]}/decision'
    required_body(ID, route, path, op)
    negative(ID, route, path, 'invalid decision', {'decision':'unknown'}, op, allowed={400,422})
    negative(ID, route, '/kyc/applications/not-a-uuid/decision', 'invalid path UUID', {'decision':'approved'}, op, allowed={400,404,422})

    print('\n=== FRAUD ===')
    # Хоёр тусдаа pending case үүсгэнэ: release ба reject тестүүд бие биеэс хамаарахгүй.
    fa, _ = client()
    fb, _ = client()
    sa, sb = account(fa), account(fb)
    expect(call(BANK, f'/accounts/{sa}/topup', {'amount':money(9_000_000_00)}, fa), 201, 'Fraud funds fixture')
    base_tr = {'from_account_id':sa,'to_account_id':sb,'amount':money(10_000_00)}
    expect(call(BANK, '/transfers', base_tr, fa), 201, 'Warmup transfer')
    for action, amount in [('release',1_500_000_00),('reject',1_200_000_00)]:
        case = expect(call(BANK, '/transfers', {**base_tr,'amount':money(amount)}, fa), 202, 'Fraud fixture')
        route = '/backoffice/fraud/cases/{caseId}/'+action
        path = f'/backoffice/fraud/cases/{case["id"]}/{action}'
        for name, note in [('note too long','x'*256),('note invalid type',123),('note null',None),('huge note',HUGE)]:
            negative(BANK, route, path, name, {'note':note}, op, allowed={400,413,422})
        negative(BANK, route, path, 'malformed JSON', token=op, raw=MALFORMED, allowed={400,415,422})
        negative(BANK, route, f'/backoffice/fraud/cases/not-a-uuid/{action}', 'invalid path UUID', {}, op, allowed={400,404,422})
        # Valid empty note: close the fixture, without counting it as a negative test.
        control(BANK, route, path, {}, op, status=200)

    print('\n=== CLOCK / FX ===')
    route = '/demo/clock/advance'
    required_body(BANK, route, route, op)
    for days in (0,-1,367,10.5,'abc',None):
        negative(BANK, route, route, f'invalid days {days!r}', {'days':days}, op, allowed={400,422})
    # Reset нь бүх local demo цагт нөлөөлнө. Бусад тестийг зэрэг ажиллуулахгүй.
    optional_body(BANK, '/demo/clock/reset', '/demo/clock/reset', op, success=(200,))
    required_body(BANK, '/fx/convert', '/fx/convert', alice)
    # FX-ийн бүрэн request schema нь одоогийн өгөгдөлд байхгүй; талбарын тусгай тестийг дараа батална.


def contract_posts():
    # Одоогийн OpenAPI-ийн POST замуудыг илрүүлж, хамрах хүрээг харуулна.
    path = None
    found = set()
    for line in (ROOT / 'openapi.yaml').read_text(encoding='utf-8').splitlines():
        match = re.match(r'^  (/[^:]+):\s*$', line)
        if match:
            path = match.group(1)
        elif re.match(r'^\S', line):
            path = None
        elif path and re.match(r'^    post:\s*$', line):
            found.add(path)
    return found


def main():
    failed_setup = False
    try:
        run()
    except Exception as exc:
        failed_setup = True
        print(f'\nBLOCKED: {type(exc).__name__}: {exc}', file=sys.stderr)
    counts = Counter(outcome for outcome, _ in results)
    posts = contract_posts()
    missing = posts - covered
    print('\n' + '='*64)
    print(f'PASS: {counts["PASS"]}\nFAIL: {counts["FAIL"]}\nOBS: {counts["OBS"]}')
    print(f'TOTAL: {counts["PASS"]}/{counts["PASS"]+counts["FAIL"]} scored checks')
    print(f'POST coverage: {len(posts & covered)}/{len(posts)} routes attempted')
    if missing:
        print('NOT COVERED:', ', '.join(sorted(missing)))
    for outcome, label in results:
        if outcome == 'FAIL':
            print('FAILED CASE:', label)
    print('='*64)
    return 1 if failed_setup or counts['FAIL'] or missing else 0


if __name__ == '__main__':
    sys.exit(main())
