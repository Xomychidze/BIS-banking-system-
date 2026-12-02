"""B6: browser E2E smoke against local NurBank (real API, not mocks).
Run from repo root: python scripts/smoke_e2e.py [--headed]
Creates synthetic clients/staff/accounts in the dev database; never resets data.
Unimplemented UI flows are BLOCKED, not PASS. Exit 0=complete, 1=fail, 2=partial.
"""
import argparse
import math
import os
import re
import signal
import subprocess
import sys
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parent.parent
UI = 'http://localhost:4200'
IDENTITY = 'http://127.0.0.1:8002/api/v1'
BANK = 'http://127.0.0.1:8001/api/v1'
PASSWORD = 'E2e-Local-Test-2026!'
PASS = []
BLOCKED = {
    'Fraud operator release': 'no fraud queue / decision UI in supplied frontend',
    'Safe Mode and limit': 'no verified UI/API integration',
    'Goal': 'no verified goal UI/API integration',
    'Deposit opening': 'open() only displays a future-version message',
    'Demo clock and deposit interest': 'clock route is a Placeholder',
    'Break the bank / integrity': 'no verified integrity UI',
}
CURRENT = 'setup'


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def stage(name):
    global CURRENT
    CURRENT = name
    print(f'RUN  {name}', flush=True)


def passed(name):
    PASS.append(name)
    print(f'PASS {name}', flush=True)


def money(n):
    return {'amount_minor': n, 'currency': 'KZT'}


def fmt(n):
    return f'{n // 100:,}'.replace(',', ' ') + f',{n % 100:02d} ₸'


def email():
    return f'b6-{uuid.uuid4().hex[:20]}@example.com'


# Хариуны токен, нууц үг, картын бүтэн дугаар зэргийг хэвлэхгүй.
def checked(response, expected, label):
    try:
        data = response.json()
    except Exception:
        data = {}
    require(response.status in expected,
            f'{label}: HTTP {response.status}, expected {expected}, '
            f'code={data.get("code", "-") if isinstance(data, dict) else "-"}, '
            f'correlation={data.get("correlation_id", "-") if isinstance(data, dict) else "-"}')
    require(isinstance(data, dict), f'{label}: expected JSON object')
    return data


def api(ctx, base, path, status, token=None, data=None):
    headers = {'Authorization': 'Bearer ' + token} if token else {}
    if data is not None:
        headers['Idempotency-Key'] = 'b6-' + uuid.uuid4().hex
    kwargs = {'headers': headers, 'timeout': 6000, 'max_redirects': 0}
    if data is not None:
        kwargs['data'] = data
    res = ctx.fetch(base + path, method='POST' if data is not None else 'GET', **kwargs)
    return checked(res, (status,), path)


def manage(*args, extra=None):
    result = subprocess.run([sys.executable, 'manage.py', *args],
        cwd=ROOT / 'services/identity', env={**os.environ, **(extra or {})},
        capture_output=True, text=True, timeout=15)
    require(result.returncode == 0, f'Fixture command {args[0]} failed (exit {result.returncode})')


def goto(page, path):
    page.goto(UI + path + '?mocks=0', wait_until='domcontentloaded', timeout=10000)


# UI үйлдлээс гарсан жинхэнэ HTTP хариуг барьж шалгана.
def action(page, path, click, statuses=(200,), method='POST'):
    with page.expect_response(lambda r: urlsplit(r.url).path == '/api/v1' + path
                              and r.request.method == method, timeout=10000) as event:
        click()
    return checked(event.value, statuses, path)


def login(page, who):
    goto(page, '/login')
    page.locator('input[formControlName="email"]').fill(who)
    page.locator('input[formControlName="password"]').fill(PASSWORD)
    data = action(page, '/auth/login', page.locator('form button[type=submit]').click)
    require(isinstance(data.get('access_token'), str), 'Login token missing')
    return data['access_token']


def account_state(ctx, token, account, balance, hold=0):
    d = api(ctx, BANK, '/accounts/' + account, 200, token)
    require(d['balance']['amount_minor'] == balance and d['hold']['amount_minor'] == hold,
            f'Balance/hold mismatch: expected {(balance, hold)}, got '
            f'{(d["balance"]["amount_minor"], d["hold"]["amount_minor"])}')
    return d


def calculator(page):
    goto(page, '/')
    page.get_by_role('button', name=re.compile('Калькулятор')).click()
    dialog = page.locator('app-calculator-dialog')
    dialog.get_by_role('tab', name=re.compile('Кредит')).click()
    dialog.locator('#l-amount').fill('1200000')
    dialog.locator('#l-months').fill('12')
    dialog.locator('#l-rate').fill('12')
    dialog.get_by_role('button', name='Аннуитетные', exact=True).click()
    expected = 1200000 * .01 / (1 - (1.01) ** -12)
    value = math.floor(expected + .5)
    pattern = re.compile(r'^' + r'\s*'.join(f'{value:,}'.split(',')) + r'\s*₸$')
    expect(dialog.locator('.result .big')).to_have_text(pattern)
    # Хүүгүй зээлийн хилийн тохиолдол.
    dialog.locator('#l-rate').fill('0')
    expect(dialog.locator('.result .big')).to_have_text(re.compile(r'^100\s*000\s*₸$'))
    dialog.get_by_role('button', name='Закрыть', exact=True).click()


def run(p, headed):
    browser = p.chromium.launch(headless=not headed)
    ctx = p.request.new_context()
    client_ctx = browser.new_context(viewport={'width': 1440, 'height': 1000}, service_workers='block')
    staff_ctx = browser.new_context(viewport={'width': 1440, 'height': 1000}, service_workers='block')
    page, operator = client_ctx.new_page(), staff_ctx.new_page()
    for tab in (page, operator):
        tab.set_default_timeout(7000)
    try:
        stage('Loan calculator (UI)')
        calculator(page)
        passed('Loan calculator (UI)')

        stage('Registration')
        who, staff = email(), email()
        goto(page, '/register')
        page.locator('input[formControlName="fullName"]').fill('QA Browser Test')
        page.locator('input[formControlName="email"]').fill(who)
        page.locator('input[formControlName="password"]').fill(PASSWORD)
        registered = action(page, '/auth/register', page.locator('form button[type=submit]').click, (201,))
        require(registered.get('email') == who, 'Registration email mismatch')
        expect(page.locator('app-login h1')).to_have_text('Вход')
        passed('Registration')

        stage('Client login / real backend')
        token = login(page, who)
        me = api(ctx, IDENTITY, '/auth/me', 200, token)
        require(me['email'] == who and me['role'] == 'client' and me['id'] == registered['id'], 'Real backend identity mismatch')
        expect(page.locator('app-home h1')).to_contain_text('Здравствуйте')
        passed('Client login / real backend')

        stage('KYC submission')
        goto(page, '/kyc')
        page.locator('#k-name').fill('QA Browser Test')
        page.locator('#k-iin').fill(f'{uuid.uuid4().int % 10**12:012d}')
        page.locator('#k-birth').fill('1998-05-12')
        page.locator('#k-doc').fill('N' + uuid.uuid4().hex[:10].upper())
        app = action(page, '/kyc/applications', page.locator('app-kyc form button[type=submit]').click, (201,))
        require(app['status'] == 'pending' and app['user_id'] == me['id'], 'KYC application mismatch')
        expect(page.get_by_role('heading', name='Заявка на проверке')).to_be_visible()
        passed('KYC submission')

        stage('Operator KYC approval')
        # Операторын туршилтын бүртгэлийг өмнөх smoke тестийн fixture командаар үүсгэнэ.
        manage('create_staff', '--email', staff, '--role', 'operator', extra={'STAFF_PASSWORD': PASSWORD})
        staff_token = login(operator, staff)
        require(api(ctx, IDENTITY, '/auth/me', 200, staff_token)['role'] == 'operator', 'Operator role mismatch')
        expect(operator.get_by_role('heading', name='Очередь KYC')).to_be_visible()
        row = operator.get_by_role('row').filter(has_text=who)
        row.get_by_role('button', name='Рассмотреть').click()
        review = operator.locator('app-kyc-review-dialog')
        result = action(operator, f'/kyc/applications/{app["id"]}/decision', review.get_by_role('button', name='Одобрить', exact=True).click)
        require(result['id'] == app['id'] and result['status'] == 'approved', 'KYC approval mismatch')
        page.get_by_role('button', name=re.compile('Обновить статус')).click()
        expect(page.get_by_role('heading', name='Личность подтверждена')).to_be_visible()
        require(api(ctx, IDENTITY, '/auth/me', 200, token)['kyc_status'] == 'approved', 'Backend KYC not approved')
        passed('Operator KYC approval')

        stage('Open account')
        goto(page, '/')
        page.locator('app-home .section-row').get_by_role('button', name=re.compile('Открыть счёт')).click()
        dlg = page.locator('app-open-account-dialog')
        dlg.get_by_role('button', name=re.compile('KZT')).click()
        acc = action(page, '/accounts', dlg.get_by_role('button', name='Открыть', exact=True).click, (201,))
        account = acc['id']
        require(acc['currency'] == 'KZT' and acc['status'] == 'active', 'Account currency/status mismatch')
        account_state(ctx, token, account, 0)
        article = page.locator('app-home article.acc').filter(has_text=(acc.get('number') or account)[-4:])
        expect(article.locator('.balance')).to_have_text(fmt(0))
        passed('Open account')

        stage('Topup')
        article.get_by_role('button', name='Пополнить', exact=True).click()
        page.locator('#topup-amount').fill('9000000')
        d = action(page, f'/accounts/{account}/topup', page.locator('app-topup-dialog button.go').click, (201,))
        require(d['id'] == account and d['balance']['amount_minor'] == 900_000_000, 'Topup response mismatch')
        account_state(ctx, token, account, 900_000_000)
        expect(article.locator('.balance')).to_have_text(fmt(900_000_000))
        passed('Topup')

        stage('Card issue')
        goto(page, '/cards')
        page.locator('#c-acc').select_option(account)
        page.locator('#c-holder').fill('QA BROWSER TEST')
        card = action(page, '/cards', page.get_by_role('button', name=re.compile('Выпустить карту')).click, (201,))
        require(card['account_id'] == account and card['status'] == 'active', 'Issued card mismatch')
        expect(page.locator('app-cards .fresh')).to_contain_text('Карта выпущена')
        page.get_by_role('button', name='Я сохранил(а), скрыть').click()
        expect(page.locator('app-cards .fresh')).to_have_count(0)
        expect(page.locator('app-cards article.card-item').filter(has_text=card['last4'])).to_be_visible()
        require(any(c['id'] == card['id'] for c in api(ctx, BANK, '/cards', 200, token)['items']), 'Card missing in real backend')
        passed('Card issue')

        stage('Recipient fixture (API only, not UI coverage)')
        recipient = email()
        api(ctx, IDENTITY, '/auth/register', 201, data={'email':recipient,'password':PASSWORD,'full_name':'QA Recipient'})
        manage('set_kyc', '--email', recipient, '--status', 'approved')
        recipient_token = api(ctx, IDENTITY, '/auth/login', 200, data={'email':recipient,'password':PASSWORD})['access_token']
        target = api(ctx, BANK, '/accounts', 201, recipient_token, {'currency':'KZT'})['id']
        recipient_card = api(ctx, BANK, '/cards', 201, recipient_token, {'account_id':target,'brand':'visa','holder_name':'QA RECIPIENT'})
        pan = recipient_card['pan']
        require(len(pan.replace(' ', '')) == 16, 'Recipient fixture card invalid')
        print('SETUP recipient ready (API fixture)', flush=True)

        stage('Transfer completed')
        goto(page, '/transfer')
        page.get_by_role('button', name=re.compile('На карту')).click()
        page.locator('#t-card').fill(pan)
        page.locator('#t-amount').fill('1000')
        page.locator('#t-comment').fill('B6 browser transfer')
        t = action(page, '/transfers', page.locator('app-transfer form button[type=submit]').click, (201,))
        require(t['status'] == 'completed' and t['from_account_id'] == account and t['to_account_id'] == target and t['amount'] == money(100_000), 'Completed transfer mismatch')
        expect(page.locator('app-transfer .receipt')).to_contain_text('Перевод выполнен')
        account_state(ctx, token, account, 899_900_000)
        account_state(ctx, recipient_token, target, 100_000)
        passed('Transfer completed')

        stage('High-value transfer / fraud hold')
        page.get_by_role('button', name=re.compile('Новый перевод')).click()
        page.locator('#t-card').fill(pan)
        page.locator('#t-amount').fill('1500000')
        t = action(page, '/transfers', page.locator('app-transfer form button[type=submit]').click, (202,))
        require(t['status'] == 'flagged' and t['from_account_id'] == account and t['to_account_id'] == target and t['amount'] == money(150_000_000), 'Flagged transfer mismatch')
        expect(page.locator('app-transfer .receipt')).to_contain_text('Перевод задержан на проверку')
        account_state(ctx, token, account, 899_900_000, 150_000_000)
        account_state(ctx, recipient_token, target, 100_000)
        passed('High-value transfer / fraud hold')
        # UI байхгүй учир API release-ийг E2E PASS гэж бүртгэхгүй.
        # Зөвхөн өөрийн үүсгэсэн кейсийг цэвэрхэн дуусгах fixture ажиллагаа.
        stage('Fraud fixture cleanup (API only)')
        case = api(ctx, BANK, f'/backoffice/fraud/cases/{t["id"]}/release', 200, staff_token, {'note':'B6 local fixture cleanup'})
        require(case['status'] == 'released', 'Fixture release status mismatch')
        account_state(ctx, token, account, 749_900_000)
        account_state(ctx, recipient_token, target, 150_100_000)
        print('SETUP own fraud case released via API; UI release remains BLOCKED', flush=True)
    finally:
        # Нууц мэдээлэл агуулсан trace/screenshot хадгалахгүй.
        client_ctx.close()
        staff_ctx.close()
        ctx.dispose()
        browser.close()


def timeout_handler(*_):
    raise TimeoutError('B6 time budget exceeded (175 seconds)')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--headed', action='store_true')
    args = parser.parse_args()
    start = time.monotonic()
    error = None
    signal.signal(signal.SIGALRM, timeout_handler)
    signal.alarm(175)
    try:
        with sync_playwright() as p:
            run(p, args.headed)
    except Exception as exc:
        error = exc
        # Playwright-ийн дэлгэрэнгүй locator log нь нууц өгөгдөл агуулж болох тул хэвлэхгүй.
        msg = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
        print(f'FAIL {CURRENT}: {type(exc).__name__}: {msg}', flush=True)
    finally:
        signal.alarm(0)
    for name, reason in BLOCKED.items():
        print(f'BLOCKED {name}: {reason}')
    elapsed = time.monotonic() - start
    print(f'PASS: {len(PASS)}; FAIL: {int(error is not None)}; BLOCKED: {len(BLOCKED)}; TIME: {elapsed:.1f}s')
    print('B6 STATUS: ' + ('FAIL/STOP (remaining steps not run)' if error else 'PARTIAL (missing UI flows)'))
    return 1 if error or elapsed >= 180 else 2


if __name__ == '__main__':
    sys.exit(main())
