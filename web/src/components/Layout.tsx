import { NavLink, Outlet } from "react-router-dom";

const NAV_ITEMS = [
  { to: "/bills", label: "Bills" },
  { to: "/balances", label: "Balances" },
  { to: "/issues", label: "Issues" },
  { to: "/ask", label: "Ask" },
];

export function Layout() {
  return (
    <div className="min-h-screen bg-gray-50 text-gray-900">
      <header className="border-b border-gray-200 bg-white">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3">
          <div>
            <span className="text-lg font-semibold text-gray-900">FinPilot AI</span>
            <span className="ml-2 text-xs text-gray-500">GST Compliance Copilot</span>
          </div>
          <nav aria-label="Main navigation" className="flex gap-2">
            {NAV_ITEMS.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) =>
                  `rounded px-3 py-1.5 text-sm font-medium ${
                    isActive
                      ? "bg-gray-900 text-white"
                      : "text-gray-700 hover:bg-gray-100"
                  }`
                }
              >
                {item.label}
              </NavLink>
            ))}
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-4 py-6">
        <Outlet />
      </main>
    </div>
  );
}
