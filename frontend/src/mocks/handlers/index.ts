import { http, HttpResponse } from "msw";

const ACC_KZT = "11111111-1111-4111-8111-111111111111";
const ACC_USD = "22222222-2222-4222-8222-222222222222";
const ACC_EUR = "33333333-3333-4333-8333-333333333333";

const problem = (
  status: number,
  code: string,
  title: string,
  detail?: string,
) =>
  HttpResponse.json(
    {
      type: "about:blank",
      title,
      status,
      detail,
      code,
      correlation_id: crypto.randomUUID(),
    },
    {
      status,
      headers: { "Content-Type": "application/problem+json" },
    },
  );

export const handlers = [
  http.post("/api/v1/auth/login", () =>
    HttpResponse.json({ access_token: "fake-access-token", expires_in: 900 }),
  ),

  http.get("/api/v1/accounts", () =>
    HttpResponse.json({
      items: [
        {
          id: ACC_KZT,
          currency: "KZT",
          balance: { amount_minor: 150_000_000, currency: "KZT" },
          status: "active",
          created_at: "2026-01-15T09:00:00Z",
        },
        {
          id: ACC_USD,
          currency: "USD",
          balance: { amount_minor: 250_000, currency: "USD" },
          status: "active",
          created_at: "2026-02-01T09:00:00Z",
        },
        {
          id: ACC_EUR,
          currency: "EUR",
          balance: { amount_minor: 0, currency: "EUR" },
          status: "frozen",
          created_at: "2026-03-10T09:00:00Z",
        },
      ],
    }),
  ),

  http.post("/api/v1/transfers", async ({ request }) => {
    const body = (await request.json()) as {
      from_account_id: string;
      to_account_id: string;
      amount: { amount_minor: number; currency: string };
    };

    if (body.amount.amount_minor > 1_000_000) {
      return problem(
        422,
        "insufficient_funds",
        "Insufficient funds",
        "Недостаточно средств на счёте",
      );
    }

    return HttpResponse.json(
      {
        id: crypto.randomUUID(),
        from_account_id: body.from_account_id,
        to_account_id: body.to_account_id,
        amount: body.amount,
        status: "completed",
        created_at: new Date().toISOString(),
      },
      { status: 201 },
    );
  }),
];