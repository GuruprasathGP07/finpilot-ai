import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { ErrorBanner } from "../components/StatusStates";
import { Button } from "../components/ui/Button";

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
    <div className="flex min-h-screen items-center justify-center bg-[var(--bg-canvas)] px-4 py-8 text-[var(--ink-primary)]">
      <main className="w-full max-w-md rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-6 sm:p-8">
        <div className="border-b border-[var(--border-hairline)] pb-4">
          <h1 className="text-xl font-semibold tracking-tight text-[var(--ink-primary)]">
            FinPilot AI
          </h1>
          <p className="mt-1 text-sm text-[var(--ink-secondary)]">
            Check your supplier bills before you pay
          </p>
        </div>

        <div className="mt-5 space-y-4">
          {sessionExpired && (
            <div
              role="status"
              className="rounded-[var(--radius-md)] border border-[var(--status-warn-border)] bg-[var(--status-warn-bg)] px-3.5 py-2.5 text-sm text-[var(--status-warn-fg)]"
            >
              <strong aria-hidden="true" className="mr-1.5">
                ▲
              </strong>
              Your session expired. Please sign in again.
            </div>
          )}

          {error && <ErrorBanner message={error} />}

          <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4" noValidate>
            <div className="space-y-1.5">
              <label
                htmlFor="login-email"
                className="block text-sm font-medium text-[var(--ink-primary)]"
              >
                Email
              </label>
              <input
                id="login-email"
                name="email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="min-h-[44px] w-full rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 py-2.5 text-base text-[var(--ink-primary)]"
              />
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="login-password"
                className="block text-sm font-medium text-[var(--ink-primary)]"
              >
                Password
              </label>
              <div className="flex gap-2">
                <input
                  id="login-password"
                  name="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="min-h-[44px] flex-1 rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 py-2.5 text-base text-[var(--ink-primary)]"
                />
                <Button
                  type="button"
                  variant="secondary"
                  aria-pressed={showPassword}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  onClick={() => setShowPassword((prev) => !prev)}
                  className="min-h-[44px] min-w-[72px]"
                >
                  {showPassword ? "Hide" : "Show"}
                </Button>
              </div>
            </div>

            <Button
              type="submit"
              variant="primary"
              disabled={submitting || !email.trim() || !password}
              className="min-h-[46px] w-full text-base"
            >
              {submitting ? "Signing in..." : "Sign in"}
            </Button>
          </form>

          <p className="border-t border-[var(--border-hairline)] pt-4 text-xs text-[var(--ink-secondary)]">
            Forgot password? Ask your FinPilot contact to reset it.
          </p>
        </div>
      </main>
    </div>
  );
}
