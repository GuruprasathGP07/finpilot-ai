import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { ErrorBanner } from "../components/StatusStates";
import { Button } from "../components/ui/Button";

export function ForcePasswordChangeScreen() {
  const { user, changePassword, logout } = useAuth();
  const navigate = useNavigate();

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);

    if (newPassword.length < 10) {
      setError("New password must be at least 10 characters long.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setError("New password and confirmation do not match.");
      return;
    }

    setSubmitting(true);
    try {
      await changePassword(currentPassword, newPassword);
      navigate("/", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update password.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-[var(--bg-canvas)] px-4 py-8 text-[var(--ink-primary)]">
      <main className="w-full max-w-md rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-6 sm:p-8">
        <div className="border-b border-[var(--border-hairline)] pb-4">
          <h1 className="text-xl font-semibold tracking-tight text-[var(--ink-primary)]">
            Set your new password
          </h1>
          <p className="mt-1 text-sm text-[var(--ink-secondary)]">
            Signed in as <span className="font-mono-code">{user?.email}</span>. You must replace
            your temporary password before opening the ledger.
          </p>
        </div>

        <div className="mt-4 rounded-[var(--radius-sm)] border border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-3.5 py-2.5 text-xs text-[var(--ink-secondary)]">
          <div className="font-semibold text-[var(--ink-primary)]">Password rules:</div>
          <ul className="mt-1 list-disc space-y-0.5 pl-4">
            <li>At least 10 characters long</li>
            <li>Must be different from your temporary password</li>
          </ul>
        </div>

        <div className="mt-4 space-y-4">
          {error && <ErrorBanner message={error} />}

          <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4" noValidate>
            <div className="space-y-1.5">
              <label
                htmlFor="current-password"
                className="block text-sm font-medium text-[var(--ink-primary)]"
              >
                Temporary (current) password
              </label>
              <input
                id="current-password"
                type="password"
                autoComplete="current-password"
                required
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                className="min-h-[44px] w-full rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 py-2 text-base"
              />
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="new-password"
                className="block text-sm font-medium text-[var(--ink-primary)]"
              >
                New password
              </label>
              <input
                id="new-password"
                type="password"
                autoComplete="new-password"
                required
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                className="min-h-[44px] w-full rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 py-2 text-base"
              />
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="confirm-password"
                className="block text-sm font-medium text-[var(--ink-primary)]"
              >
                Confirm new password
              </label>
              <input
                id="confirm-password"
                type="password"
                autoComplete="new-password"
                required
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                className="min-h-[44px] w-full rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 py-2 text-base"
              />
            </div>

            <Button
              type="submit"
              variant="primary"
              disabled={submitting || !currentPassword || !newPassword || !confirmPassword}
              className="min-h-[46px] w-full text-base"
            >
              {submitting ? "Updating..." : "Update password and continue"}
            </Button>
          </form>

          <div className="border-t border-[var(--border-hairline)] pt-3 text-right">
            <Button variant="secondary" size="sm" onClick={() => void logout()}>
              Log out
            </Button>
          </div>
        </div>
      </main>
    </div>
  );
}
