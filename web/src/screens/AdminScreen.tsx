import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api } from "../api/client";
import type { AdminTempPasswordOut, AdminUserOut } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { EmptyState, ErrorBanner, LoadingState } from "../components/StatusStates";
import { StatusBadge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { ConfirmDialog } from "../components/ui/Dialog";
import { TextInput } from "../components/ui/Input";
import { InspectorPanel } from "../components/ui/Panel";
import { LedgerHead, LedgerRow, LedgerTable } from "../components/ui/Table";
import { formatDate } from "../lib/format";

export function AdminScreen() {
  const { user: currentUser } = useAuth();
  const [users, setUsers] = useState<AdminUserOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [creating, setCreating] = useState(false);

  const [tempResult, setTempResult] = useState<AdminTempPasswordOut | null>(null);
  const [copied, setCopied] = useState(false);

  const [disableTarget, setDisableTarget] = useState<AdminUserOut | null>(null);
  const [busyUserId, setBusyUserId] = useState<number | null>(null);

  const loadUsers = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.adminListUsers(200, 0);
      setUsers(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load user accounts.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadUsers();
  }, [loadUsers]);

  async function handleCreateOwner(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setCopied(false);
    setCreating(true);
    try {
      const res = await api.adminCreateUser(email.trim(), fullName.trim());
      setTempResult(res);
      setEmail("");
      setFullName("");
      await loadUsers();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create user.");
    } finally {
      setCreating(false);
    }
  }

  async function handleResetPassword(target: AdminUserOut) {
    setError(null);
    setCopied(false);
    setBusyUserId(target.id);
    try {
      const res = await api.adminResetPassword(target.id);
      setTempResult(res);
      await loadUsers();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reset password.");
    } finally {
      setBusyUserId(null);
    }
  }

  async function handleConfirmDisable() {
    if (!disableTarget) return;
    setError(null);
    setBusyUserId(disableTarget.id);
    try {
      await api.adminDisableUser(disableTarget.id);
      setDisableTarget(null);
      await loadUsers();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not disable user.");
    } finally {
      setBusyUserId(null);
    }
  }

  async function handleCopyTempPassword() {
    if (!tempResult) return;
    try {
      await navigator.clipboard.writeText(tempResult.temporary_password);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="border-b border-[var(--border-hairline)] pb-4">
        <h1 className="text-xl font-semibold tracking-tight text-[var(--ink-primary)]">
          User Accounts
        </h1>
        <p className="mt-0.5 text-sm text-[var(--ink-secondary)]">
          Create shop owner accounts, issue one-time temporary passwords, and disable inactive
          accounts.
        </p>
      </div>

      {error && <ErrorBanner message={error} onRetry={() => void loadUsers()} />}

      {tempResult && (
        <div
          role="status"
          className="space-y-2 rounded-[var(--radius-md)] border border-[var(--status-warn-border)] bg-[var(--status-warn-bg)] p-4 text-sm text-[var(--status-warn-fg)]"
        >
          <div className="font-semibold">
            ▲ Temporary password for{" "}
            <span className="font-mono-code">{tempResult.user.email}</span>
          </div>
          <p>Give this to the shop owner. They must change it at first login.</p>
          <div className="flex flex-wrap items-center gap-3 pt-1">
            <code className="font-mono-code rounded border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 py-1.5 text-base font-semibold text-[var(--ink-primary)]">
              {tempResult.temporary_password}
            </code>
            <Button variant="secondary" size="sm" onClick={() => void handleCopyTempPassword()}>
              {copied ? "Copied" : "Copy password"}
            </Button>
            <Button variant="secondary" size="sm" onClick={() => setTempResult(null)}>
              Dismiss
            </Button>
          </div>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        <div className="lg:col-span-8">
          {loading ? (
            <LoadingState label="Loading accounts..." />
          ) : users.length === 0 ? (
            <EmptyState message="No accounts found." />
          ) : (
            <LedgerTable caption="User accounts list">
              <LedgerHead>
                <tr>
                  <th scope="col" className="px-3 py-2.5">
                    User
                  </th>
                  <th scope="col" className="px-3 py-2.5">
                    Role
                  </th>
                  <th scope="col" className="px-3 py-2.5">
                    Status
                  </th>
                  <th scope="col" className="px-3 py-2.5">
                    Last Login
                  </th>
                  <th scope="col" className="px-3 py-2.5 text-right">
                    Actions
                  </th>
                </tr>
              </LedgerHead>
              <tbody>
                {users.map((u) => {
                  const isSelf = currentUser?.id === u.id;
                  const busy = busyUserId === u.id;
                  return (
                    <LedgerRow key={u.id}>
                      <td className="px-3 py-2.5">
                        <div className="font-medium text-[var(--ink-primary)]">{u.full_name}</div>
                        <div className="font-mono-code text-xs text-[var(--ink-secondary)]">
                          {u.email}
                        </div>
                      </td>
                      <td className="px-3 py-2.5 text-xs uppercase text-[var(--ink-secondary)]">
                        {u.role}
                      </td>
                      <td className="px-3 py-2.5">
                        {!u.is_active ? (
                          <StatusBadge tone="error" label="Disabled" />
                        ) : u.must_change_password ? (
                          <StatusBadge tone="warn" label="Temp password" />
                        ) : (
                          <StatusBadge tone="ok" label="Active" />
                        )}
                      </td>
                      <td className="whitespace-nowrap px-3 py-2.5 text-xs text-[var(--ink-secondary)]">
                        {formatDate(u.last_login_at)}
                      </td>
                      <td className="whitespace-nowrap px-3 py-2.5 text-right">
                        <div className="inline-flex gap-2">
                          <Button
                            variant="secondary"
                            size="sm"
                            disabled={busy || !u.is_active}
                            onClick={() => void handleResetPassword(u)}
                          >
                            Reset password
                          </Button>
                          <Button
                            variant="reject"
                            size="sm"
                            disabled={busy || !u.is_active || isSelf}
                            onClick={() => setDisableTarget(u)}
                          >
                            Disable
                          </Button>
                        </div>
                      </td>
                    </LedgerRow>
                  );
                })}
              </tbody>
            </LedgerTable>
          )}
        </div>

        <div className="lg:col-span-4">
          <InspectorPanel
            title="Create Owner Account"
            subtitle="Generates a 14-character temporary password"
            sticky
          >
            <form onSubmit={(e) => void handleCreateOwner(e)} className="space-y-3">
              <TextInput
                id="admin-create-name"
                label="Owner full name"
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="e.g., Ramesh Kumar"
              />
              <TextInput
                id="admin-create-email"
                label="Owner email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="owner@shop.in"
              />
              <Button
                type="submit"
                variant="primary"
                disabled={creating || !email.trim() || !fullName.trim()}
                className="w-full"
              >
                {creating ? "Creating..." : "Create owner account"}
              </Button>
            </form>
          </InspectorPanel>
        </div>
      </div>

      <ConfirmDialog
        open={Boolean(disableTarget)}
        title={`Disable ${disableTarget?.full_name}?`}
        description={
          <p>
            Disabling <span className="font-mono-code">{disableTarget?.email}</span> will
            immediately revoke their sessions and block future logins.
          </p>
        }
        confirmLabel="Confirm Disable"
        confirmVariant="reject"
        busy={busyUserId !== null}
        onConfirm={() => void handleConfirmDisable()}
        onCancel={() => setDisableTarget(null)}
      />
    </div>
  );
}
