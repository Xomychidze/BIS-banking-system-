import { NavLink, Outlet } from "react-router-dom";
import { cn } from "@/lib/utils";

const links = [
  { to: "/backoffice", label: "Очередь KYC", end: true },
  { to: "/backoffice/clients", label: "Клиенты", end: false },
  { to: "/backoffice/audit", label: "Аудит", end: false },
  { to: "/backoffice/clock", label: "Демо-часы", end: false },
];

export function BackofficeLayout() {
  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-6 p-4 md:flex-row md:p-6">
      <aside className="md:w-56 md:shrink-0">
        <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
          Бэк-офис
        </h2>
        <nav className="flex gap-1 overflow-x-auto md:flex-col">
          {links.map((l) => (
            <NavLink
              key={l.to}
              to={l.to}
              end={l.end}
              className={({ isActive }) =>
                cn(
                  "whitespace-nowrap rounded-md px-3 py-2 text-sm font-medium transition-colors",
                  isActive
                    ? "bg-primary text-primary-foreground"
                    : "text-muted-foreground hover:bg-card hover:text-foreground",
                )
              }
            >
              {l.label}
            </NavLink>
          ))}
        </nav>
      </aside>
      <main className="min-w-0 flex-1">
        <Outlet />
      </main>
    </div>
  );
}