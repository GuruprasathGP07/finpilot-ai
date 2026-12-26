import {
  CheckCircle2,
  Eye,
  EyeOff,
  FileCheck2,
  MessageCircleQuestion,
  ShieldCheck,
  Wallet,
} from "lucide-react";
import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { ErrorBanner } from "../components/StatusStates";
import { Button } from "../components/ui/Button";

const SHOP_BENEFITS = [
  {
    icon: Wallet,
    title: "See what you owe at a glance",
    detail: "Track supplier dues, due dates this week, and overdue bills in one place.",
  },
  {
    icon: FileCheck2,
    title: "Catch bill mistakes before you pay",
    detail: "Automatic checks for duplicate invoices, wrong GST totals, and GSTR-2B gaps.",
  },
  {
    icon: MessageCircleQuestion,
    title: "Plain-English GST answers with citations",
    detail: "Ask GST rules anytime and approve every finding before anything is recorded.",
  },
];

export function LoginScreen() {
  const { login, sessionExpired, clearSessionExpired } = useAuth();
  const navigate = useNavigate();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    clearSessionExpired();
    setSubmitting(true);
    try {
      const signedIn = await login(email.trim(), password);
      if (signedIn.must_change_password) {
        navigate("/change-password", { replace: true });
      } else {
        navigate("/", { replace: true });
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Incorrect email or password");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="min-h-screen bg-[var(--bg-canvas)] text-[var(--ink-primary)] lg:grid lg:grid-cols-12">
      {/* Left Brand Panel (Desktop split, compact header on mobile) */}
      <section
        aria-label="About FinPilot AI"
        className="flex flex-col justify-between bg-[var(--accent)] px-6 py-8 text-white lg:col-span-6 lg:px-12 lg:py-12 xl:px-16"
      >
        <div className="mx-auto w-full max-w-lg space-y-6 lg:mx-0">
          <div className="flex items-center gap-3">
            <span className="inline-flex h-11 w-11 items-center justify-center rounded-[12px] bg-white/15 text-white ring-1 ring-white/25">
              <Wallet className="h-6 w-6" aria-hidden="true" />
            </span>
            <div>
              <span className="block text-xl font-bold tracking-tight">FinPilot AI</span>
              <span className="block text-xs text-white/80">Supplier Dues &amp; GST Check</span>
            </div>
          </div>

          <div className="space-y-2">
            <h1 className="text-[28px] font-bold leading-tight tracking-tight lg:text-[34px]">
              Check your supplier bills before you pay
            </h1>
            <p className="text-sm text-white/85 lg:text-base">
              Built for shopkeepers buying on credit. Know what you owe, to whom, and by when.
            </p>
          </div>

          {/* Inline SVG illustration (desktop & tablet) */}
          <div className="hidden pt-2 sm:block" aria-hidden="true">
            <svg
              viewBox="0 0 420 190"
              fill="none"
              xmlns="http://www.w3.org/2000/svg"
              className="w-full max-w-md rounded-[16px]"
            >
              <rect width="420" height="190" rx="16" fill="#26337F" />
              <rect x="20" y="22" width="210" height="146" rx="12" fill="#FFFFFF" />
              <rect x="36" y="38" width="90" height="10" rx="5" fill="#E8EBFA" />
              <text
                x="36"
                y="84"
                fill="#111827"
                fontFamily="Plus Jakarta Sans, sans-serif"
                fontSize="24"
                fontWeight="700"
              >
                ₹ 1,42,850
              </text>
              <rect x="36" y="102" width="178" height="1" fill="#E2E6F0" />
              <rect x="36" y="116" width="76" height="26" rx="13" fill="#FEF3C7" />
              <text
                x="48"
                y="133"
                fill="#B45309"
                fontFamily="Plus Jakarta Sans, sans-serif"
                fontSize="11"
                fontWeight="600"
              >
                Due soon
              </text>
              <rect x="120" y="116" width="84" height="26" rx="13" fill="#DCFCE7" />
              <text
                x="134"
                y="133"
                fill="#15803D"
                fontFamily="Plus Jakarta Sans, sans-serif"
                fontSize="11"
                fontWeight="600"
              >
                Verified
              </text>

              <rect x="246" y="22" width="154" height="66" rx="12" fill="#FFFFFF" fillOpacity="0.14" />
              <circle cx="272" cy="55" r="14" fill="#DCFCE7" />
              <path
                d="M266 55L270 59L278 51"
                stroke="#15803D"
                strokeWidth="2.5"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
              <rect x="296" y="44" width="86" height="8" rx="4" fill="#FFFFFF" fillOpacity="0.9" />
              <rect x="296" y="58" width="60" height="7" rx="3.5" fill="#FFFFFF" fillOpacity="0.55" />

              <rect x="246" y="102" width="154" height="66" rx="12" fill="#FFFFFF" fillOpacity="0.14" />
              <circle cx="272" cy="135" r="14" fill="#FEE2E2" />
              <path
                d="M272 128V136M272 141H272.01"
                stroke="#B91C1C"
                strokeWidth="2.5"
                strokeLinecap="round"
              />
              <rect x="296" y="124" width="82" height="8" rx="4" fill="#FFFFFF" fillOpacity="0.9" />
              <rect x="296" y="138" width="68" height="7" rx="3.5" fill="#FFFFFF" fillOpacity="0.55" />
            </svg>
          </div>

          <ul className="hidden space-y-4 pt-2 lg:block">
            {SHOP_BENEFITS.map((item) => {
              const Icon = item.icon;
              return (
                <li key={item.title} className="flex items-start gap-3.5">
                  <span className="mt-0.5 inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px] bg-white/15 text-white">
                    <Icon className="h-5 w-5" aria-hidden="true" />
                  </span>
                  <div>
                    <div className="text-sm font-semibold text-white">{item.title}</div>
                    <div className="text-xs text-white/80">{item.detail}</div>
                  </div>
                </li>
              );
            })}
          </ul>
        </div>

        <div className="mt-8 hidden items-center gap-2 text-xs text-white/75 lg:flex">
          <ShieldCheck className="h-4 w-4" aria-hidden="true" />
          <span>Every shop account is isolated. Your bills are never shared across shops.</span>
        </div>
      </section>

      {/* Right Sign-in Form */}
      <main className="flex items-center justify-center px-4 py-8 sm:px-8 lg:col-span-6 lg:py-12">
        <div className="surface-card w-full max-w-md p-6 sm:p-8">
          <div className="space-y-1">
            <h2 className="text-[22px] font-bold tracking-tight text-[var(--ink-primary)]">
              Sign in to your shop
            </h2>
            <p className="text-sm text-[var(--ink-secondary)]">
              Enter your email and password to view your dues and bills.
            </p>
          </div>

          <div className="mt-6 space-y-4">
            {sessionExpired && (
              <div
                role="status"
                className="flex items-center gap-2 rounded-[var(--radius-md)] border border-[var(--status-warn-border)] bg-[var(--status-warn-bg)] px-3.5 py-2.5 text-sm font-medium text-[var(--status-warn-fg)]"
              >
                <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>Your session expired. Please sign in again.</span>
              </div>
            )}

            {error && <ErrorBanner message={error} />}

            <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4" noValidate>
              <div className="space-y-1.5">
                <label
                  htmlFor="login-email"
                  className="block text-sm font-semibold text-[var(--ink-primary)]"
                >
                  Email
                </label>
                <input
                  id="login-email"
                  name="email"
                  type="email"
                  autoComplete="email"
                  required
                  placeholder="owner@yourshop.in"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="min-h-[48px] w-full rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3.5 py-2.5 text-base text-[var(--ink-primary)] placeholder:text-[var(--ink-muted)] transition-colors focus:border-[var(--accent)]"
                />
              </div>

              <div className="space-y-1.5">
                <label
                  htmlFor="login-password"
                  className="block text-sm font-semibold text-[var(--ink-primary)]"
                >
                  Password
                </label>
                <div className="relative flex items-center">
                  <input
                    id="login-password"
                    name="password"
                    type={showPassword ? "text" : "password"}
                    autoComplete="current-password"
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="min-h-[48px] w-full rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--bg-surface)] py-2.5 pr-24 pl-3.5 text-base text-[var(--ink-primary)] transition-colors focus:border-[var(--accent)]"
                  />
                  <button
                    type="button"
                    aria-pressed={showPassword}
                    aria-label={showPassword ? "Hide password" : "Show password"}
                    onClick={() => setShowPassword((prev) => !prev)}
                    className="pressable absolute right-1.5 inline-flex min-h-[38px] items-center gap-1 rounded-[10px] px-2.5 text-xs font-semibold text-[var(--ink-secondary)] hover:bg-[var(--bg-subtle)] hover:text-[var(--ink-primary)]"
                  >
                    {showPassword ? (
                      <>
                        <EyeOff className="h-4 w-4" aria-hidden="true" />
                        <span>Hide</span>
                      </>
                    ) : (
                      <>
                        <Eye className="h-4 w-4" aria-hidden="true" />
                        <span>Show</span>
                      </>
                    )}
                  </button>
                </div>
              </div>

              <Button
                type="submit"
                variant="primary"
                size="lg"
                disabled={submitting || !email.trim() || !password}
                className="w-full"
              >
                {submitting ? "Signing in..." : "Sign in"}
              </Button>
            </form>

            <p className="border-t border-[var(--border-hairline)] pt-4 text-xs text-[var(--ink-secondary)]">
              Forgot password? Ask your FinPilot contact to reset it.
            </p>
          </div>
        </div>
      </main>
    </div>
  );
}
