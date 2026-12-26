import {
  ClipboardList,
  FileText,
  Home,
  LogOut,
  MessageSquare,
  ShieldAlert,
  ShieldCheck,
  Wallet,
} from "lucide-react";
import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { Button } from "./ui/Button";

const PRIMARY_NAV = [
  { to: "/", label: "Home", mobileLabel: "Home", icon: Home, end: true },
  { to: "/balances", label: "Dues", mobileLabel: "Dues", icon: Wallet, end: false },
  { to: "/issues", label: "Needs checking", mobileLabel: "Check", icon: ShieldAlert, end: false },
  { to: "/bills", label: "Bills", mobileLabel: "Bills", icon: FileText, end: false },
  { to: "/ask", label: "Ask about GST", mobileLabel: "Ask", icon: MessageSquare, end: false },
];

const SECONDARY_NAV = [
  { to: "/records", label: "Records & Import", icon: ClipboardList, end: false },
];

export function Layout() {
  const { user, logout } = useAuth();

  const desktopNav = [
    ...PRIMARY_NAV,
    ...SECONDARY_NAV,
    ...(user?.role === "admin"
      ? [{ to: "/admin", label: "Admin", icon: ShieldCheck, end: false }]
      : []),
  ];

  return (
    <div className="min-h-screen bg-[var(--bg-canvas)] text-[var(--ink-primary)] lg:flex">
      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>

      {/* Desktop Icon Sidebar */}
      <aside
        aria-label="Primary sidebar"
        className="hidden lg:sticky lg:top-0 lg:flex lg:h-screen lg:w-64 lg:shrink-0 lg:flex-col lg:justify-between lg:border-r lg:border-[var(--border-hairline)] lg:bg-[var(--bg-surface)] lg:px-4 lg:py-5"
      >
        <div className="space-y-6">
          <div className="flex items-center gap-3 px-2">
            <span className="inline-flex h-10 w-10 items-center justify-center rounded-[12px] bg-[var(--accent)] text-white shadow-xs">
              <Wallet className="h-5 w-5" aria-hidden="true" />
            </span>
            <div className="min-w-0">
              <div className="truncate text-base font-bold tracking-tight text-[var(--ink-primary)]">
                FinPilot AI
              </div>
              <div className="truncate text-xs text-[var(--ink-secondary)]">
                {user?.shop_name || "Shop Dues & GST"}
              </div>
            </div>
          </div>

          <nav aria-label="Primary navigation" className="space-y-1">
            {desktopNav.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.end}
                  className={({ isActive }) =>
                    `pressable flex min-h-[44px] items-center gap-3 rounded-[var(--radius-md)] px-3 py-2.5 text-sm font-semibold transition-colors ${
                      isActive
                        ? "bg-[var(--accent-soft)] text-[var(--accent)]"
                        : "text-[var(--ink-secondary)] hover:bg-[var(--bg-subtle)] hover:text-[var(--ink-primary)]"
                    }`
                  }
                >
                  <Icon className="h-5 w-5 shrink-0" aria-hidden="true" />
                  <span>{item.label}</span>
                </NavLink>
              );
            })}
          </nav>
        </div>

        {user && (
          <div className="space-y-3 border-t border-[var(--border-hairline)] pt-4">
            <div className="px-2">
              <div className="truncate text-sm font-semibold text-[var(--ink-primary)]">
                {user.full_name}
              </div>
              <div className="truncate text-xs text-[var(--ink-secondary)]">{user.email}</div>
            </div>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => void logout()}
              className="w-full justify-center"
            >
              <LogOut className="h-4 w-4" aria-hidden="true" />
              Log out
            </Button>
          </div>
        )}
      </aside>

      {/* Main Column */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Mobile Top Bar */}
        <header className="sticky top-0 z-30 flex items-center justify-between gap-2 border-b border-[var(--border-hairline)] bg-[var(--bg-surface)]/95 px-4 py-3 backdrop-blur-xs lg:hidden">
          <div className="flex min-w-0 flex-1 items-center gap-2.5">
            <span className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px] bg-[var(--accent)] text-white">
              <Wallet className="h-4 w-4" aria-hidden="true" />
            </span>
            <div className="min-w-0 flex-1">
              <div className="truncate text-sm font-bold leading-tight text-[var(--ink-primary)]">
                FinPilot AI
              </div>
              <div className="truncate text-xs text-[var(--ink-secondary)]">
                {user?.shop_name || "Shop Dues & GST"}
              </div>
            </div>
          </div>

          {user && (
            <div className="flex shrink-0 items-center gap-2">
              <NavLink
                to="/records"
                className="rounded-[10px] border border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-2.5 py-1.5 text-xs font-semibold text-[var(--ink-primary)]"
              >
                Records
              </NavLink>
              <button
                type="button"
                aria-label="Log out"
                onClick={() => void logout()}
                className="pressable inline-flex h-9 w-9 items-center justify-center rounded-[10px] border border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--ink-secondary)]"
              >
                <LogOut className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
          )}
        </header>

        <main
          id="main-content"
          className="mx-auto w-full max-w-[1280px] flex-1 px-4 pt-5 pb-24 sm:px-6 lg:px-8 lg:py-8"
        >
          <Outlet />
        </main>
      </div>

      {/* Mobile Fixed Bottom Tab Bar: Home, Dues, Check, Bills, Ask */}
      <nav
        aria-label="Mobile navigation"
        className="fixed inset-x-0 bottom-0 z-40 border-t border-[var(--border-hairline)] bg-[var(--bg-surface)]/95 backdrop-blur-xs lg:hidden"
      >
        <div className="mx-auto grid max-w-lg grid-cols-5">
          {PRIMARY_NAV.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  `pressable flex min-h-[60px] flex-col items-center justify-center gap-1 px-1 py-2 text-[11px] font-semibold transition-colors ${
                    isActive ? "text-[var(--accent)]" : "text-[var(--ink-secondary)]"
                  }`
                }
              >
                {({ isActive }) => (
                  <>
                    <span
                      className={`inline-flex h-7 w-11 items-center justify-center rounded-full transition-colors ${
                        isActive ? "bg-[var(--accent-soft)]" : "bg-transparent"
                      }`}
                    >
                      <Icon className="h-5 w-5" aria-hidden="true" />
                    </span>
                    <span>{item.mobileLabel}</span>
                  </>
                )}
              </NavLink>
            );
          })}
        </div>
      </nav>
    </div>
  );
}
