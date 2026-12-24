import { NavLink, Outlet } from "react-router-dom";

const NAV_ITEMS = [
  { to: "/balances", label: "What I owe" },
  { to: "/issues", label: "Needs checking" },
  { to: "/ask", label: "Ask about GST" },
  { to: "/bills", label: "Bills" },
];

export function Layout() {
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

          <nav aria-label="Primary navigation" className="flex flex-wrap gap-1">
            {NAV_ITEMS.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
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
        </div>
      </header>

      <main id="main-content" className="mx-auto max-w-[1440px] px-4 py-6 sm:px-6 lg:px-8">
        <Outlet />
      </main>
    </div>
  );
}
