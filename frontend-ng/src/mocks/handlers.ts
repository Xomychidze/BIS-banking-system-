import { http, HttpResponse } from 'msw';

const ACC_KZT = '11111111-1111-4111-8111-111111111111';
const ACC_USD = '22222222-2222-4222-8222-222222222222';
const ACC_EUR = '33333333-3333-4333-8333-333333333333';
const SESSION_KEY = 'mock_session';

type Role = 'client' | 'operator';

const readSession = (): { role: Role; email: string } | null => {
  try {
    return JSON.parse(localStorage.getItem(SESSION_KEY) ?? 'null');
  } catch {
    return null;
  }
};

const tokenFor = (role: Role) => `fake-access-token-${role}`;

const roleFromAuth = (req: Request): Role | null => {
  const m = (req.headers.get('Authorization') ?? '').match(
    /^Bearer fake-access-token-(client|operator)$/,
  );
  return (m?.[1] as Role) ?? null;
};

const problem = (
  status: number,
  code: string,
  title: string,
  detail?: string,
  errors?: { field: string; message: string }[],
) =>
  HttpResponse.json(
    {
      type: 'about:blank',
      title,
      status,
      detail,
      code,
      errors,
      correlation_id: crypto.randomUUID(),
    },
    {
      status,
      headers: { 'Content-Type': 'application/problem+json' },
    },
  );


type Cur = 'KZT' | 'USD' | 'EUR';
type MockAccount = {
  id: string; number: string; currency: Cur;
  balance: { amount_minor: number; currency: Cur }; hold: { amount_minor: number; currency: Cur };
  status: 'active' | 'frozen' | 'closed'; created_at: string;
};
const newAccount = (currency: Cur, minor: number, id: string = crypto.randomUUID(), status: MockAccount['status'] = 'active', created = new Date().toISOString()): MockAccount => ({
  id, number: String(Math.floor(1e15 + Math.random() * 9e15)), currency,
  balance: { amount_minor: minor, currency }, hold: { amount_minor: 0, currency }, status, created_at: created,
});
const luhnDigit = (base: string) => {
  let sum = 0;
  for (let i = 0; i < base.length; i++) {
    let n = Number(base[base.length - 1 - i]);
    if (i % 2 === 0) { n *= 2; if (n > 9) n -= 9; }
    sum += n;
  }
  return String((10 - (sum % 10)) % 10);
};

/** Состояние моков живёт в памяти вкладки: перезагрузка страницы сбрасывает его. */
const db = {
  accounts: [
    newAccount('KZT', 150_000_000, ACC_KZT, 'active', '2026-01-15T09:00:00Z'),
    newAccount('USD', 250_000, ACC_USD, 'active', '2026-02-01T09:00:00Z'),
    newAccount('EUR', 0, ACC_EUR, 'frozen', '2026-03-10T09:00:00Z'),
  ],
  cards: [] as {
    id: string; account_id: string; brand: 'visa' | 'mastercard'; last4: string; masked_number: string;
    expiry: string; holder_name: string; status: 'active' | 'frozen' | 'closed'; created_at: string;
  }[],
  pans: new Map<string, string>(),
  kyc: [
    { id: 'a1111111-1111-4111-8111-111111111111', user_id: 'b1', email: 'aruzhan@example.com', full_name: 'Аружан Сейткали', iin: '950101300111', birth_date: '1995-01-01', document_number: 'N1000001', status: 'pending', reason: '', submitted_at: '2026-11-04T09:00:00Z', decided_at: null },
    { id: 'a2222222-2222-4222-8222-222222222222', user_id: 'b2', email: 'daniyar@example.com', full_name: 'Данияр Ахметов', iin: '900202300222', birth_date: '1990-02-02', document_number: 'N1000002', status: 'pending', reason: '', submitted_at: '2026-11-03T09:00:00Z', decided_at: null },
    { id: 'a3333333-3333-4333-8333-333333333333', user_id: 'b3', email: 'aigerim@example.com', full_name: 'Айгерим Нурлан', iin: '880303300333', birth_date: '1988-03-03', document_number: 'N1000003', status: 'approved', reason: '', submitted_at: '2026-11-02T09:00:00Z', decided_at: '2026-11-02T12:00:00Z' },
    { id: 'a4444444-4444-4444-8444-444444444444', user_id: 'b4', email: 'erlan@example.com', full_name: 'Ерлан Бекмуратов', iin: '870404300444', birth_date: '1987-04-04', document_number: 'N1000004', status: 'rejected', reason: 'Фото документа нечитаемо', submitted_at: '2026-11-01T09:00:00Z', decided_at: '2026-11-01T12:00:00Z' },
  ] as { id: string; user_id: string; email: string; full_name: string; iin: string; birth_date: string; document_number: string; status: 'pending' | 'approved' | 'rejected'; reason: string; submitted_at: string; decided_at: string | null }[],
};

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const TAKEN_EMAILS = ['taken@example.com'];

const fraudCases = [
  {
    id: 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', status: 'pending', from_account_id: ACC_KZT, to_account_id: ACC_USD,
    owner_id: '99999999-9999-4999-8999-999999999999', amount: { amount_minor: 1_500_000_00, currency: 'KZT' },
    comment: 'Покупка авто', score: 70,
    reasons: [{ code: 'amount_high', message: 'Крупная сумма перевода' }, { code: 'new_recipient_large', message: 'Первый крупный перевод новому получателю' }],
    transfer_id: null, decided_by: null, decision_note: '', created_at: new Date().toISOString(), decided_at: null as string | null,
  },
] as Array<{ id: string; status: 'pending' | 'released' | 'rejected'; [k: string]: unknown; decided_at: string | null }>;

let clockOffsetDays = 0;
const clockOut = () => ({
  now: new Date(Date.now() + clockOffsetDays * 86400000).toISOString(),
  real_now: new Date().toISOString(),
  offset_days: clockOffsetDays,
  offset_seconds: clockOffsetDays * 86400,
});
const bankNowMs = () => Date.now() + clockOffsetDays * 86400000;

// ---------- проводки (для выписки) ----------
type EntryKind = 'transfer_in' | 'transfer_out' | 'topup' | 'fx' | 'interest' | 'fee' | 'reversal';
type MockEntry = {
  seq: number; account_id: string; id: string; created_at: string; kind: EntryKind;
  amount: { amount_minor: number; currency: Cur }; balance_after: { amount_minor: number; currency: Cur }; description: string;
};
const ledger: MockEntry[] = [];
let ledgerSeq = 0;
const tail4 = (a: MockAccount) => a.number.slice(-4);

/** Двигает баланс и пишет строку выписки (как Posting в бэкенде: balance_after после операции). */
function post(acc: MockAccount, delta: number, kind: EntryKind, description: string, at = new Date(bankNowMs()).toISOString()) {
  acc.balance.amount_minor += delta;
  ledgerSeq += 1;
  ledger.push({
    seq: ledgerSeq, account_id: acc.id, id: String(ledgerSeq), created_at: at, kind, description,
    amount: { amount_minor: Math.abs(delta), currency: acc.currency },
    balance_after: { amount_minor: acc.balance.amount_minor, currency: acc.currency },
  });
}

// История по счетам: стартовые балансы собираются из проводок, поэтому остатки в выписке сходятся.
(() => {
  const [kzt, usd] = db.accounts;
  kzt.balance.amount_minor = 0;
  usd.balance.amount_minor = 0;
  post(kzt, 120_000_000, 'topup', 'Пополнение счёта', '2026-11-01T09:15:00Z');
  post(kzt, 50_000_000, 'transfer_in', 'Перевод от Данияр А.', '2026-11-10T14:02:00Z');
  post(kzt, -15_000_000, 'transfer_out', 'Перевод на карту •••• 1234', '2026-11-15T18:40:00Z');
  post(kzt, -4_500_000, 'transfer_out', 'Перевод по email a***@example.com', '2026-11-20T11:05:00Z');
  post(kzt, -500_000, 'transfer_out', 'Перевод на счёт •••• 7781', '2026-11-20T11:30:00Z');
  post(usd, 250_000, 'topup', 'Пополнение счёта', '2026-11-02T10:00:00Z');
})();

// ---------- казино: таблица выплат и формулы как в services/bank/apps/casino (бросок здесь просто случайный) ----------
type MockBet = {
  id: string; game: 'dice' | 'slots'; reels?: string[]; multiplier?: number; amount: { amount_minor: number; currency: 'KZT' };
  target: number; roll: number; roll_hundredths: number; win: boolean; payout: { amount_minor: number; currency: 'KZT' };
  net: { amount_minor: number; currency: 'KZT' }; nonce: number; seed_hash: string; client_seed: string; server_seed: string | null; created_at: string;
};
const CASINO = { minBet: 100_00, maxBet: 100_000_00, maxPayout: 5_000_000_00, dailyLoss: 200_000_00 };
const SLOT_SYMBOLS = ['cherry', 'lemon', 'bell', 'diamond', 'seven'];
const SLOT_TABLE: [upto: number, multHundredths: number, name: string][] = [
  [20, 5000, 'three_seven'], [70, 2000, 'three_diamond'], [220, 1000, 'three_bell'], [520, 500, 'three_lemon'],
  [1020, 300, 'three_cherry'], [2220, 150, 'two_cherry'], [3220, 140, 'pair'],
];
const slotOutcome = (roll: number) => SLOT_TABLE.find(([upto]) => roll < upto) ?? [0, 0, 'lose'] as const;
const slotReels = (roll: number): number[] => {
  const name = slotOutcome(roll)[2];
  const triple: Record<string, number> = { three_seven: 4, three_diamond: 3, three_bell: 2, three_lemon: 1, three_cherry: 0 };
  if (name in triple) return [triple[name], triple[name], triple[name]];
  const odd = Math.floor(roll / 20) % 3;
  if (name === 'two_cherry') { const o = [0, 0, 0]; o[odd] = 1 + (Math.floor(roll / 3) % 4); return o; }
  if (name === 'pair') { const v = 1 + (roll % 4); const o = [v, v, v]; o[odd] = (v + 1 + (Math.floor(roll / 4) % 4)) % 5; return o; }
  const a = roll % 5, b = (a + 1 + (Math.floor(roll / 5) % 4)) % 5;
  const rest = [0, 1, 2, 3, 4].filter(x => x !== a && x !== b);
  return [a, b, rest[Math.floor(roll / 20) % 3]];
};
const hex = (n: number) => Array.from(crypto.getRandomValues(new Uint8Array(n)), b => b.toString(16).padStart(2, '0')).join('');
const casinoSeed = { id: crypto.randomUUID(), server_seed: hex(32), server_seed_hash: hex(32), client_seed: 'nurbank-demo', nonce: 0 };
const revealedSeeds = new Set<string>();
const casinoBets: MockBet[] = [];
const lostLast24h = () => Math.max(0, -casinoBets.filter(b => Date.now() - Date.parse(b.created_at) < 86400000).reduce((s, b) => s + b.net.amount_minor, 0));
const seedOut = (active = true) => ({ ...casinoSeed, server_seed: active ? null : casinoSeed.server_seed, active, revealed_at: active ? null : new Date().toISOString() });

// ---------- вклады: та же формула и таблица ставок, что в services/bank/apps/lending ----------
type MockDeposit = {
  id: string; account_id: string; currency: Cur; amount_minor: number; rate_bps: number; term_days: number;
  opened_at: number; status: 'active' | 'closed'; closed_at: number | null; payout_minor: number | null;
};
const deposits: MockDeposit[] = [];
const DAY = 86400000;
const rateForTerm = (t: number) => (t <= 89 ? 800 : t <= 179 ? 1000 : 1200);
const accruedMinor = (p: number, bps: number, days: number) => Math.floor((2 * p * bps * days + 10000 * 365) / (2 * 10000 * 365));
const depositOut = (d: MockDeposit) => {
  const now = d.closed_at ?? bankNowMs();
  const elapsed = Math.max(0, Math.floor((now - d.opened_at) / DAY));
  const matures = d.opened_at + d.term_days * DAY;
  const money = (m: number) => ({ amount_minor: m, currency: d.currency });
  return {
    id: d.id, account_id: d.account_id, amount: money(d.amount_minor), rate_bps: d.rate_bps, term_days: d.term_days,
    opened_at: new Date(d.opened_at).toISOString(), matures_at: new Date(matures).toISOString(), status: d.status,
    days_elapsed: elapsed,
    accrued_interest: money(d.status === 'closed' ? d.payout_minor! - d.amount_minor : accruedMinor(d.amount_minor, d.rate_bps, Math.min(elapsed, d.term_days))),
    expected_interest: money(accruedMinor(d.amount_minor, d.rate_bps, d.term_days)),
    matured: bankNowMs() >= matures,
    closed_at: d.closed_at ? new Date(d.closed_at).toISOString() : null,
    payout: d.payout_minor === null ? null : money(d.payout_minor),
  };
};

export const handlers = [
  // ---------- auth ----------
  http.post('/api/v1/auth/register', async ({ request }) => {
    const body = (await request.json()) as {
      email?: string;
      password?: string;
      full_name?: string;
    };
    const errors: { field: string; message: string }[] = [];

    if (!body.email || !EMAIL_RE.test(body.email)) {
      errors.push({ field: 'email', message: 'Введите корректный email' });
    } else if (TAKEN_EMAILS.includes(body.email.toLowerCase())) {
      errors.push({ field: 'email', message: 'Этот email уже зарегистрирован' });
    }
    if (!body.password || body.password.length < 10) {
      errors.push({ field: 'password', message: 'Пароль должен быть не короче 10 символов' });
    }
    if (!body.full_name?.trim()) {
      errors.push({ field: 'full_name', message: 'Укажите ФИО' });
    }
    if (errors.length) {
      return problem(422, 'validation_error', 'Validation error', 'Проверьте введённые данные', errors);
    }

    const users = JSON.parse(localStorage.getItem('mock_users') ?? '{}');
    users[body.email!.toLowerCase()] = body.full_name;
    localStorage.setItem('mock_users', JSON.stringify(users));

    return HttpResponse.json(
      {
        id: crypto.randomUUID(),
        email: body.email,
        full_name: body.full_name,
        role: 'client',
        kyc_status: 'none',
      },
      { status: 201 },
    );
  }),
  //###
  http.post('/api/v1/auth/login', async ({ request }) => {
    const body = (await request.json()) as { email: string; password: string };
    if (!body.email || !body.password) {
      return problem(422, 'validation_error', 'Validation error');
    }
    if (body.password === 'wrong') {
      return problem(401, 'unauthorized', 'Unauthorized');
    }
    const role: Role = body.email.startsWith('operator') ? 'operator' : 'client';
    localStorage.setItem(SESSION_KEY, JSON.stringify({ role, email: body.email }));
    return HttpResponse.json({ access_token: tokenFor(role), expires_in: 900 });
  }),

  http.post('/api/v1/auth/refresh', () => {
    const s = readSession();
    if (!s) return problem(401, 'unauthorized', 'Unauthorized');
    return HttpResponse.json({ access_token: tokenFor(s.role), expires_in: 900 });
  }),

  http.get('/api/v1/auth/me', ({ request }) => {
    const role = roleFromAuth(request);
    if (!role) return problem(401, 'unauthorized', 'Unauthorized');
    const s = readSession();
    const email = s?.email ?? `${role}@example.com`;
    const users = JSON.parse(localStorage.getItem('mock_users') ?? '{}');
    const name = users[email.toLowerCase()] ?? (role === 'operator' ? 'Оператор' : email.split('@')[0]);
    return HttpResponse.json({
      id: '44444444-4444-4444-8444-444444444444',
      email,
      full_name: name,
      role,
      kyc_status: role === 'client' ? (localStorage.getItem('mock_kyc') ?? 'approved') : 'none',
    });
  }),

  http.post('/api/v1/auth/logout', () => {
    localStorage.removeItem(SESSION_KEY);
    return new HttpResponse(null, { status: 204 });
  }),

  // ---------- accounts ----------
  http.get('/api/v1/accounts', ({ request }) => {
    if (!roleFromAuth(request)) return problem(401, 'unauthorized', 'Unauthorized');
    return HttpResponse.json({ items: db.accounts });
  }),

  http.post('/api/v1/accounts', async ({ request }) => {
    if (!roleFromAuth(request)) return problem(401, 'unauthorized', 'Unauthorized');
    const { currency } = (await request.json()) as { currency: Cur };
    if (!['KZT', 'USD', 'EUR'].includes(currency)) return problem(422, 'validation_error', 'Validation error');
    if (db.accounts.length >= 5) return problem(422, 'limit_exceeded', 'Limit exceeded');
    const acc = newAccount(currency, 0);
    db.accounts.push(acc);
    return HttpResponse.json(acc, { status: 201 });
  }),

  http.post('/api/v1/accounts/:id/topup', async ({ request, params }) => {
    if (!roleFromAuth(request)) return problem(401, 'unauthorized', 'Unauthorized');
    if (!request.headers.get('Idempotency-Key')) return problem(422, 'idempotency_key_required', 'Key required');
    const acc = db.accounts.find(x => x.id === params['id']);
    if (!acc) return problem(404, 'account_not_found', 'Not found');
    const { amount } = (await request.json()) as { amount: { amount_minor: number } };
    if (!Number.isInteger(amount?.amount_minor) || amount.amount_minor <= 0) return problem(422, 'validation_error', 'Validation error');
    post(acc, amount.amount_minor, 'topup', 'Пополнение счёта');
    return HttpResponse.json(acc, { status: 201 });
  }),


  // ---------- kyc ----------
  http.post('/api/v1/kyc/applications', async ({ request }) => {
    if (roleFromAuth(request) !== 'client') return problem(403, 'forbidden', 'Forbidden');
    const b = (await request.json()) as { full_name: string; iin: string; birth_date: string; document_number: string };
    const errors: { field: string; message: string }[] = [];
    if (!/^\d{12}$/.test(b.iin ?? '')) errors.push({ field: 'iin', message: 'ИИН состоит из 12 цифр' });
    else if (db.kyc.some(a => a.iin === b.iin && a.status !== 'rejected')) errors.push({ field: 'iin', message: 'Этот ИИН уже используется' });
    if (errors.length) return problem(422, 'validation_error', 'Validation error', undefined, errors);
    if (['pending', 'approved'].includes(localStorage.getItem('mock_kyc') ?? 'approved')) return problem(409, 'conflict', 'Conflict');
    const email = readSession()?.email ?? 'client@example.com';
    const app = { id: crypto.randomUUID(), user_id: '44444444-4444-4444-8444-444444444444', email, ...b, status: 'pending' as 'pending' | 'approved' | 'rejected',
      reason: '', submitted_at: new Date().toISOString(), decided_at: null as string | null };
    db.kyc.unshift(app);
    localStorage.setItem('mock_kyc', 'pending');
    localStorage.setItem('mock_applicant', email);
    return HttpResponse.json(app, { status: 201 });
  }),

  http.get('/api/v1/kyc/applications/mine', ({ request }) => {
    if (roleFromAuth(request) !== 'client') return problem(403, 'forbidden', 'Forbidden');
    const email = readSession()?.email;
    return HttpResponse.json({ item: db.kyc.find(a => a.email === email) ?? null });
  }),

  http.get('/api/v1/kyc/applications', ({ request }) => {
    if (roleFromAuth(request) !== 'operator') return problem(403, 'forbidden', 'Forbidden');
    const st = new URL(request.url).searchParams.get('status');
    return HttpResponse.json({ items: db.kyc.filter(a => !st || a.status === st) });
  }),

  http.post('/api/v1/kyc/applications/:id/decision', async ({ request, params }) => {
    if (roleFromAuth(request) !== 'operator') return problem(403, 'forbidden', 'Forbidden');
    const { decision, reason } = (await request.json()) as { decision: 'approved' | 'rejected'; reason?: string };
    const app = db.kyc.find(a => a.id === params['id']);
    if (!app) return problem(404, 'not_found', 'Not found');
    if (app.status !== 'pending') return problem(409, 'conflict', 'Conflict');
    if (decision === 'rejected' && (reason ?? '').trim().length < 3) return problem(422, 'validation_error', 'Validation error');
    app.status = decision; app.reason = reason ?? ''; app.decided_at = new Date().toISOString();
    if (app.email === localStorage.getItem('mock_applicant')) localStorage.setItem('mock_kyc', decision);
    return HttpResponse.json(app);
  }),

  // ---------- cards ----------
  http.get('/api/v1/cards', ({ request }) => {
    if (!roleFromAuth(request)) return problem(401, 'unauthorized', 'Unauthorized');
    return HttpResponse.json({ items: db.cards.filter(c => c.status !== 'closed') });
  }),

  http.post('/api/v1/cards', async ({ request }) => {
    if (!roleFromAuth(request)) return problem(401, 'unauthorized', 'Unauthorized');
    const b = (await request.json()) as { account_id: string; brand?: 'visa' | 'mastercard'; holder_name?: string };
    if (!db.accounts.some(x => x.id === b.account_id)) return problem(404, 'account_not_found', 'Not found');
    const pan = (b.brand === 'mastercard' ? '510000' : '404800') + String(Math.floor(Math.random() * 1e9)).padStart(9, '0');
    const full = pan + luhnDigit(pan);
    const card = {
      id: crypto.randomUUID(), account_id: b.account_id, brand: b.brand ?? 'visa', last4: full.slice(-4),
      masked_number: '•••• •••• •••• ' + full.slice(-4), expiry: '11/30',
      holder_name: b.holder_name || 'CARD HOLDER', status: 'active' as 'active' | 'frozen' | 'closed',
      created_at: new Date().toISOString(),
    };
    db.cards.push(card);
    db.pans.set(full, b.account_id);
    return HttpResponse.json({ ...card, pan: full, cvv: String(Math.floor(100 + Math.random() * 900)) }, { status: 201 });
  }),

  http.post('/api/v1/cards/:id/:action', ({ request, params }) => {
    if (!roleFromAuth(request)) return problem(401, 'unauthorized', 'Unauthorized');
    const c = db.cards.find(x => x.id === params['id']);
    if (!c) return problem(404, 'card_not_found', 'Not found');
    const act = params['action'];
    if (act === 'freeze') c.status = 'frozen';
    else if (act === 'unfreeze') c.status = 'active';
    else if (act === 'close') c.status = 'closed';
    else return problem(404, 'not_found', 'Not found');
    return HttpResponse.json(c);
  }),

  http.get('/api/v1/accounts/:id/statement', ({ request, params }) => {
    if (!roleFromAuth(request)) return problem(401, 'unauthorized', 'Unauthorized');
    if (!db.accounts.some(a => a.id === params['id'])) return problem(404, 'account_not_found', 'Not found');
    const q = new URL(request.url).searchParams;
    const limit = Number(q.get('limit') ?? 20);
    if (!Number.isInteger(limit) || limit < 1 || limit > 100) return problem(422, 'validation_error', 'Validation error');
    const cursor = q.get('cursor');
    const before = cursor ? Number(atob(cursor)) : Infinity;
    const rows = ledger.filter(e => e.account_id === params['id'] && e.seq < before).sort((a, b) => b.seq - a.seq);
    const page = rows.slice(0, limit);
    return HttpResponse.json({
      items: page.map(({ seq: _s, account_id: _a, ...e }) => e),
      next_cursor: rows.length > limit ? btoa(String(page[page.length - 1].seq)) : null,
    });
  }),

  // ---------- вклады ----------
  http.get('/api/v1/deposits', ({ request }) => {
    if (!roleFromAuth(request)) return problem(401, 'unauthorized', 'Unauthorized');
    return HttpResponse.json({ items: [...deposits].reverse().map(depositOut) });
  }),
  http.post('/api/v1/deposits', async ({ request }) => {
    if (!roleFromAuth(request)) return problem(401, 'unauthorized', 'Unauthorized');
    if (!request.headers.get('Idempotency-Key')) return problem(422, 'idempotency_key_required', 'Key required');
    const body = (await request.json()) as { account_id: string; amount: { amount_minor: number; currency: Cur }; term_days: number };
    if (!Number.isInteger(body.term_days) || body.term_days < 30 || body.term_days > 365)
      return problem(422, 'validation_error', 'Validation error', undefined, [{ field: 'term_days', message: 'целое число от 30 до 365' }]);
    const m = body.amount?.amount_minor;
    if (!Number.isInteger(m) || m < 100_000 || m > 1_000_000_000)
      return problem(422, 'validation_error', 'Validation error', undefined, [{ field: 'amount.amount_minor', message: 'сумма вклада от 1 000 до 10 000 000 в основных единицах' }]);
    const acc = db.accounts.find(a => a.id === body.account_id);
    if (!acc) return problem(404, 'account_not_found', 'Not found');
    if (acc.currency !== body.amount.currency) return problem(422, 'currency_mismatch', 'Currency mismatch');
    if (acc.status !== 'active') return problem(422, 'account_frozen', 'Account frozen');
    if (acc.balance.amount_minor < m) return problem(422, 'insufficient_funds', 'Insufficient funds');
    if (deposits.filter(d => d.status === 'active').length >= 5) return problem(422, 'limit_exceeded', 'Не больше 5 активных вкладов');
    const d: MockDeposit = {
      id: crypto.randomUUID(), account_id: acc.id, currency: acc.currency, amount_minor: m, rate_bps: rateForTerm(body.term_days),
      term_days: body.term_days, opened_at: bankNowMs(), status: 'active', closed_at: null, payout_minor: null,
    };
    deposits.push(d);
    post(acc, -m, 'transfer_out', `Открытие вклада ${d.id}`);
    return HttpResponse.json(depositOut(d), { status: 201 });
  }),
  http.get('/api/v1/deposits/:id', ({ request, params }) => {
    if (!roleFromAuth(request)) return problem(401, 'unauthorized', 'Unauthorized');
    const d = deposits.find(x => x.id === params['id']);
    return d ? HttpResponse.json(depositOut(d)) : problem(404, 'not_found', 'Вклад не найден');
  }),
  http.post('/api/v1/deposits/:id/close', ({ request, params }) => {
    if (!roleFromAuth(request)) return problem(401, 'unauthorized', 'Unauthorized');
    if (!request.headers.get('Idempotency-Key')) return problem(422, 'idempotency_key_required', 'Key required');
    const d = deposits.find(x => x.id === params['id']);
    if (!d) return problem(404, 'not_found', 'Вклад не найден');
    if (d.status !== 'active') return problem(409, 'conflict', 'Вклад уже закрыт');
    const now = bankNowMs();
    const interest = now >= d.opened_at + d.term_days * DAY ? accruedMinor(d.amount_minor, d.rate_bps, d.term_days) : 0;
    const acc = db.accounts.find(a => a.id === d.account_id)!;
    post(acc, d.amount_minor + interest, 'transfer_in', `Закрытие вклада ${d.id}`);
    Object.assign(d, { status: 'closed', closed_at: now, payout_minor: d.amount_minor + interest });
    return HttpResponse.json(depositOut(d));
  }),

  // ---------- казино ----------
  http.get('/api/v1/casino/rules', ({ request }) => {
    if (!roleFromAuth(request)) return problem(401, 'unauthorized', 'Unauthorized');
    const m = (v: number) => ({ amount_minor: v, currency: 'KZT' });
    return HttpResponse.json({
      game: 'dice', currency: 'KZT', rtp_percent: 99, house_edge_percent: 1, games: ['dice', 'slots'],
      min_bet: m(CASINO.minBet), max_bet: m(CASINO.maxBet), max_payout: m(CASINO.maxPayout),
      daily_loss_limit: m(CASINO.dailyLoss), lost_last_24h: m(lostLast24h()),
      how_it_works: 'provably fair (мок)', demo: 'демо-деньги',
      slots: {
        rtp_percent: 97, symbols: SLOT_SYMBOLS, max_bet: m(Math.floor(CASINO.maxPayout / 50)),
        paytable: [
          { combo: 'seven seven seven', multiplier: 50, chance_percent: 0.2 }, { combo: 'diamond diamond diamond', multiplier: 20, chance_percent: 0.5 },
          { combo: 'bell bell bell', multiplier: 10, chance_percent: 1.5 }, { combo: 'lemon lemon lemon', multiplier: 5, chance_percent: 3 },
          { combo: 'cherry cherry cherry', multiplier: 3, chance_percent: 5 }, { combo: 'две cherry', multiplier: 1.5, chance_percent: 12 },
          { combo: 'любая пара', multiplier: 1.4, chance_percent: 10 },
        ],
      },
    });
  }),
  http.get('/api/v1/casino/seed', ({ request }) => {
    if (!roleFromAuth(request)) return problem(401, 'unauthorized', 'Unauthorized');
    return HttpResponse.json(seedOut());
  }),
  http.post('/api/v1/casino/seed/rotate', async ({ request }) => {
    if (!roleFromAuth(request)) return problem(401, 'unauthorized', 'Unauthorized');
    const body = (await request.json().catch(() => ({}))) as { client_seed?: string };
    const revealed = seedOut(false);
    revealedSeeds.add(casinoSeed.server_seed_hash);
    casinoBets.forEach(b => { if (b.seed_hash === casinoSeed.server_seed_hash) b.server_seed = casinoSeed.server_seed; });
    Object.assign(casinoSeed, { id: crypto.randomUUID(), server_seed: hex(32), server_seed_hash: hex(32), nonce: 0,
      client_seed: body.client_seed?.trim() || casinoSeed.client_seed });
    return HttpResponse.json({ active: seedOut(), revealed });
  }),
  http.get('/api/v1/casino/bets', ({ request }) => {
    if (!roleFromAuth(request)) return problem(401, 'unauthorized', 'Unauthorized');
    return HttpResponse.json({ items: [...casinoBets].reverse() });
  }),
  http.post('/api/v1/casino/bets', async ({ request }) => {
    if (!roleFromAuth(request)) return problem(401, 'unauthorized', 'Unauthorized');
    if (!request.headers.get('Idempotency-Key')) return problem(422, 'idempotency_key_required', 'Key required');
    const body = (await request.json()) as { account_id: string; amount: { amount_minor: number }; game: 'dice' | 'slots'; target?: number };
    const amt = body.amount?.amount_minor;
    if (!Number.isInteger(amt) || amt < CASINO.minBet || amt > CASINO.maxBet)
      return problem(422, 'validation_error', 'Validation error', undefined, [{ field: 'amount.amount_minor', message: 'ставка от 100 до 100 000 ₸' }]);
    const slots = body.game === 'slots';
    const target = slots ? 0 : body.target ?? 0;
    if (!slots && (!Number.isInteger(target) || target < 2 || target > 98))
      return problem(422, 'validation_error', 'Validation error', undefined, [{ field: 'target', message: 'целое число от 2 до 98' }]);
    if ((slots ? amt * 50 : Math.floor((amt * 99) / target)) > CASINO.maxPayout)
      return problem(422, 'limit_exceeded', 'Слишком большой возможный выигрыш', 'Уменьшите ставку или выберите больший шанс');
    const acc = db.accounts.find(a => a.id === body.account_id);
    if (!acc) return problem(404, 'account_not_found', 'Счёт не найден');
    if (acc.currency !== 'KZT') return problem(422, 'currency_mismatch', 'Казино работает со счетами в KZT');
    if (acc.status !== 'active') return problem(422, 'account_frozen', 'Account frozen');
    if (acc.balance.amount_minor < amt) return problem(422, 'insufficient_funds', 'Insufficient funds');
    if (lostLast24h() + amt > CASINO.dailyLoss)
      return problem(422, 'casino_limit_exceeded', 'Дневной лимит проигрыша исчерпан', 'Ответственная игра: не больше 200000 ₸ проигрыша за 24 часа');
    const roll = Math.floor(Math.random() * 10000);
    const payout = slots ? Math.floor((amt * slotOutcome(roll)[1]) / 100) : roll < target * 100 ? Math.floor((amt * 99) / target) : 0;
    const win = slots ? payout > amt : payout > 0;
    const net = payout - amt;
    post(acc, net, net >= 0 ? 'transfer_in' : 'transfer_out', slots ? `Казино: слот, ${win ? 'выигрыш' : 'проигрыш'}` : `Казино: кости, шанс ${target}%, ${win ? 'выигрыш' : 'проигрыш'}`);
    const m = (v: number) => ({ amount_minor: v, currency: 'KZT' as const });
    const bet: MockBet = {
      id: crypto.randomUUID(), game: slots ? 'slots' : 'dice', amount: m(amt), target, roll: roll / 100, roll_hundredths: roll, win,
      payout: m(payout), net: m(net), nonce: casinoSeed.nonce++, seed_hash: casinoSeed.server_seed_hash, client_seed: casinoSeed.client_seed,
      server_seed: null, created_at: new Date().toISOString(),
      ...(slots ? { reels: slotReels(roll).map(i => SLOT_SYMBOLS[i]), multiplier: slotOutcome(roll)[1] / 100 } : {}),
    };
    casinoBets.push(bet);
    return HttpResponse.json(bet, { status: 201 });
  }),
  http.get('/api/v1/casino/bets/:id/verify', ({ request, params }) => {
    if (!roleFromAuth(request)) return problem(401, 'unauthorized', 'Unauthorized');
    const b = casinoBets.find(x => x.id === params['id']);
    if (!b) return problem(404, 'not_found', 'Ставка не найдена');
    if (!revealedSeeds.has(b.seed_hash)) return HttpResponse.json({ verifiable: false, reason: 'Серверный сид ещё не раскрыт: замените сид и проверьте снова' });
    return HttpResponse.json({ verifiable: true, hash_matches: true, recomputed_roll: b.roll, roll: b.roll, roll_matches: true, win_matches: true });
  }),

  // ---------- закрытие счёта оператором ----------
  http.post('/api/v1/backoffice/accounts/:id/close', ({ request, params }) => {
    if (!roleFromAuth(request)) return problem(401, 'unauthorized', 'Unauthorized');
    if (roleFromAuth(request) !== 'operator') return problem(403, 'forbidden', 'Forbidden');
    const acc = db.accounts.find(a => a.id === params['id']);
    if (!acc) return problem(404, 'account_not_found', 'Счёт не найден');
    if (acc.status === 'closed') return problem(409, 'conflict', 'Счёт уже закрыт');
    if (acc.balance.amount_minor !== 0 || acc.hold.amount_minor !== 0)
      return problem(409, 'account_not_empty', 'На счёте есть деньги или резерв');
    if (deposits.some(d => d.account_id === acc.id && d.status === 'active'))
      return problem(409, 'account_not_empty', 'К счёту привязан активный вклад');
    acc.status = 'closed';
    db.cards.filter(c => c.account_id === acc.id).forEach(c => (c.status = 'closed'));
    return HttpResponse.json(acc);
  }),

  // ---------- антифрод и демо-часы (бэк-офис) ----------
  http.get('/api/v1/backoffice/fraud/cases', ({ request }) => {
    if (roleFromAuth(request) !== 'operator') return problem(403, 'forbidden', 'Forbidden');
    const status = new URL(request.url).searchParams.get('status') ?? 'pending';
    const items = fraudCases.filter(c => status === 'all' || c.status === status);
    return HttpResponse.json({ items });
  }),
  http.post('/api/v1/backoffice/fraud/cases/:id/:action', ({ request, params }) => {
    if (roleFromAuth(request) !== 'operator') return problem(403, 'forbidden', 'Forbidden');
    const c = fraudCases.find(x => x.id === params['id']);
    if (!c) return problem(404, 'not_found', 'Not found');
    if (c.status !== 'pending') return problem(409, 'conflict', 'Already resolved');
    c.status = params['action'] === 'release' ? 'released' : 'rejected';
    c.decided_at = new Date().toISOString();
    return HttpResponse.json(c);
  }),
  http.get('/api/v1/demo/clock', () => HttpResponse.json(clockOut())),
  http.post('/api/v1/demo/clock/advance', async ({ request }) => {
    if (roleFromAuth(request) !== 'operator') return problem(403, 'forbidden', 'Forbidden');
    const { days } = (await request.json()) as { days: number };
    clockOffsetDays += days;
    return HttpResponse.json(clockOut());
  }),
  http.post('/api/v1/demo/clock/reset', ({ request }) => {
    if (roleFromAuth(request) !== 'operator') return problem(403, 'forbidden', 'Forbidden');
    clockOffsetDays = 0;
    return HttpResponse.json(clockOut());
  }),

  // ---------- transfers ----------
  http.post('/api/v1/transfers', async ({ request }) => {
    if (!roleFromAuth(request)) return problem(401, 'unauthorized', 'Unauthorized');
    if (!request.headers.get('Idempotency-Key')) return problem(422, 'idempotency_key_required', 'Key required');

    const body = (await request.json()) as {
      from_account_id: string;
      to_account_id?: string;
      to_card_number?: string;
      to_email?: string;
      amount: { amount_minor: number; currency: string };
    };
    const from = db.accounts.find(x => x.id === body.from_account_id);
    // email в моках: любой другой счёт той же валюты (реальный поиск по email делает бэкенд)
    const byEmail = body.to_email
      ? db.accounts.find(x => x.id !== body.from_account_id && x.currency === body.amount.currency && x.status === 'active')?.id
      : undefined;
    const toId = body.to_account_id ?? byEmail ?? db.pans.get(body.to_card_number ?? '');
    const to = db.accounts.find(x => x.id === toId);
    if (!from || !to) return problem(404, 'account_not_found', 'Not found');
    if (from.id === to.id) return problem(422, 'validation_error', 'Validation error', 'Нельзя переводить на тот же счёт');
    if (from.currency !== to.currency || body.amount.currency !== from.currency) return problem(422, 'currency_mismatch', 'Currency mismatch');
    if (from.status !== 'active' || to.status !== 'active') return problem(422, 'account_frozen', 'Account frozen');
    if (body.amount.amount_minor > from.balance.amount_minor) return problem(422, 'insufficient_funds', 'Insufficient funds');
    post(from, -body.amount.amount_minor, 'transfer_out', `Перевод на счёт •••• ${tail4(to)}`);
    post(to, body.amount.amount_minor, 'transfer_in', `Перевод со счёта •••• ${tail4(from)}`);

    return HttpResponse.json(
      {
        id: crypto.randomUUID(),
        from_account_id: from.id,
        to_account_id: to.id,
        amount: body.amount,
        status: 'completed',
        created_at: new Date().toISOString(),
      },
      { status: 201 },
    );
  }),
];
