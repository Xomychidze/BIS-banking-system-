import { Outlet, Link } from "react-router-dom";

export function Layout() {
  return (
    <>
      <div style={{ background: "var(--color-banner)", padding: "var(--space-2) var(--space-3)", textAlign: "center" }}>
        Demo system. No real money.
      </div>
      <nav style={{ display: "flex", gap: "var(--space-3)", padding: "var(--space-3)" }}>
        <Link to="/login">Login</Link>
        <Link to="/">Home</Link>
        <Link to="/transfer">Transfer</Link>
        <Link to="/backoffice">Backoffice</Link>
      </nav>
      <main style={{ padding: "var(--space-3)" }}>
        <Outlet />
      </main>
    </>
  );
}
