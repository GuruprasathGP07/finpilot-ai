import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { Button } from "./ui/Button";

const BASE_NAV_ITEMS = [
  { to: "/", label: "Overview", end: true },
  { to: "/balances", label: "What I owe", end: false },
  { to: "/issues", label: "Needs checking", end: false },
  { to: "/ask", label: "Ask about GST", end: false },
  { to: "/bills", label: "Bills", end: false },
  { to: "/records", label: "Records", end: false },
];

export function Layout() {
  const { user, logout } = useAuth();

  const navItems =
    user?.role === "admin"
      ? [...BASE_NAV_ITEMS, { to: "/admin", label: "Admin", end: false }]
      : BASE_NAV_ITEMS;

  return (
    <div className="min-h-screen bg-[var(--bg-canvas)] text-[var(--ink-primary)]">
      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>

      <header className="border-b border-[var(--border-strong)] bg-[var(--bg-surface)]">
        <div className="mx-auto flex max-w-[1440px] flex-col gap-3 px-4 py-3 sm:flex-row sm:items-center sm:justify-between sm:px-6 lg:px-8">
          <div className="flex items-baseline gap-2.5">
            <span className="text-base font-semibold tracking-tight text-[var(--ink-primary)]">
              FinPilot AI
            </span>
            <span className="text-xs text-[var(--ink-muted)]">GST &amp; Credit Ledger</span>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <nav aria-label="Primary navigation" className="flex flex-wrap gap-1">
              {navItems.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.end}
                  className={({ isActive }) =>
                    `rounded-[var(--radius-sm)] border-b-2 px-3 py-1.5 text-sm font-medium transition-colors ${
                      isActive
                        ? "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent)]"
                        : "border-transparent text-[var(--ink-secondary)] hover:bg-[var(--bg-subtle)] hover:text-[var(--ink-primary)]"
                    }`
                  }
                >
                  {item.label}
                </NavLink>
              ))}
            </nav>

            {user && (
              <div className="flex items-center gap-2 border-l border-[var(--border-hairline)] pl-3">
                <span className="text-xs text-[var(--ink-secondary)]">{user.first_name}</span>
                <Button variant="secondary" size="sm" onClick={() => void logout()}>
                  Log out
                </Button>
              </div>
            )}
          </div>
        </div>
      </header>

      <main id="main-content" className="mx-auto max-w-[1440px] px-4 py-6 sm:px-6 lg:px-8">
        <Outlet />
      </main>
    </div>
  );
}
