import { api } from "@/api/client";
import { Button } from "@/components/ui/button";

const ACC_FROM = "11111111-1111-4111-8111-111111111111";
const ACC_TO = "22222222-2222-4222-8222-222222222222";

export function DevMswTest() {
  const login = async () => {
    const res = await api.POST("/auth/login", {
      body: { email: "test@example.com", password: "password123" },
    });
    console.log("login:", res.data);
  };

  const accounts = async () => {
    const res = await api.GET("/accounts");
    console.log("accounts:", res.data);
  };

  const transfer = async (amountMinor: number) => {
    const res = await api.POST("/transfers", {
      params: { header: { "Idempotency-Key": crypto.randomUUID() } },
      body: {
        from_account_id: ACC_FROM,
        to_account_id: ACC_TO,
        amount: { amount_minor: amountMinor, currency: "KZT" },
      },
    });
    console.log("transfer:", res.response.status, res.data ?? res.error);
  };

  return (
    <div className="flex flex-wrap gap-2 p-4">
      <Button onClick={login}>Тест входа</Button>
      <Button onClick={accounts}>Счета</Button>
      <Button onClick={() => transfer(500)}>Перевод 500 (201)</Button>
      <Button variant="destructive" onClick={() => transfer(2_000_000)}>
        Перевод 2 000 000 (422)
      </Button>
    </div>
  );
}