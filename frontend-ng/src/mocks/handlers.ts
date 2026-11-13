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

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const TAKEN_EMAILS = ['taken@example.com'];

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
      kyc_status: role === 'client' ? 'approved' : 'none',
    });
  }),

  http.post('/api/v1/auth/logout', () => {
    localStorage.removeItem(SESSION_KEY);
    return new HttpResponse(null, { status: 204 });
  }),

  // ---------- accounts ----------
  http.get('/api/v1/accounts', ({ request }) => {
    if (!roleFromAuth(request)) return problem(401, 'unauthorized', 'Unauthorized');
    return HttpResponse.json({
      items: [
        {
          id: ACC_KZT,
          currency: 'KZT',
          balance: { amount_minor: 150_000_000, currency: 'KZT' },
          status: 'active',
          created_at: '2026-01-15T09:00:00Z',
        },
        {
          id: ACC_USD,
          currency: 'USD',
          balance: { amount_minor: 250_000, currency: 'USD' },
          status: 'active',
          created_at: '2026-02-01T09:00:00Z',
        },
        {
          id: ACC_EUR,
          currency: 'EUR',
          balance: { amount_minor: 0, currency: 'EUR' },
          status: 'frozen',
          created_at: '2026-03-10T09:00:00Z',
        },
      ],
    });
  }),

  http.get('/api/v1/accounts/:id/statement', ({ request }) => {
    if (!roleFromAuth(request)) return problem(401, 'unauthorized', 'Unauthorized');
    return HttpResponse.json({
      items: [
        { id: crypto.randomUUID(), created_at: '2026-04-14T16:20:00Z', kind: 'transfer_out',
          amount: { amount_minor: 5_000_000, currency: 'KZT' },
          balance_after: { amount_minor: 150_000_000, currency: 'KZT' },
          description: 'Перевод на карту •••• 1234' },
        { id: crypto.randomUUID(), created_at: '2026-04-13T12:30:00Z', kind: 'fee',
          amount: { amount_minor: 200_000, currency: 'KZT' },
          balance_after: { amount_minor: 155_000_000, currency: 'KZT' },
          description: 'Оплата мобильной связи' },
        { id: crypto.randomUUID(), created_at: '2026-04-12T18:10:00Z', kind: 'transfer_in',
          amount: { amount_minor: 10_000_000, currency: 'KZT' },
          balance_after: { amount_minor: 155_200_000, currency: 'KZT' },
          description: 'Пополнение счёта' },
      ],
    });
  }),

  // ---------- transfers ----------
  http.post('/api/v1/transfers', async ({ request }) => {
    if (!roleFromAuth(request)) return problem(401, 'unauthorized', 'Unauthorized');

    const body = (await request.json()) as {
      from_account_id: string;
      to_account_id: string;
      amount: { amount_minor: number; currency: string };
    };

    if (body.amount.amount_minor > 1_000_000) {
      return problem(422, 'insufficient_funds', 'Insufficient funds', 'Недостаточно средств на счёте');
    }

    return HttpResponse.json(
      {
        id: crypto.randomUUID(),
        from_account_id: body.from_account_id,
        to_account_id: body.to_account_id,
        amount: body.amount,
        status: 'completed',
        created_at: new Date().toISOString(),
      },
      { status: 201 },
    );
  }),
];