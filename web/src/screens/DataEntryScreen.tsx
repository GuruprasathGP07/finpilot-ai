import { useCallback, useEffect, useState, type ChangeEvent, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import type {
  BillSummaryOut,
  GSTR2BEntryOut,
  ImportConfirmOut,
  ImportKind,
  ImportPreviewOut,
  LedgerEntryOut,
  PaymentOut,
  SupplierOut,
} from "../api/types";
import { EmptyState, ErrorBanner, LoadingState } from "../components/StatusStates";
import { StatusBadge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { ConfirmDialog } from "../components/ui/Dialog";
import { SelectInput, TextInput } from "../components/ui/Input";
import { InspectorPanel } from "../components/ui/Panel";
import { LedgerHead, LedgerRow, LedgerTable } from "../components/ui/Table";
import { formatDate, formatINR } from "../lib/format";

type TabId = "suppliers" | "ledger" | "import";

export function DataEntryScreen() {
  const [searchParams, setSearchParams] = useSearchParams();
  const initialTab = (searchParams.get("tab") as TabId) || "suppliers";
  const [tab, setTab] = useState<TabId>(
    initialTab === "ledger" || initialTab === "import" ? initialTab : "suppliers"
  );

  const [suppliers, setSuppliers] = useState<SupplierOut[]>([]);
  const [bills, setBills] = useState<BillSummaryOut[]>([]);
  const [ledgerEntries, setLedgerEntries] = useState<LedgerEntryOut[]>([]);
  const [payments, setPayments] = useState<PaymentOut[]>([]);
  const [gstr2bEntries, setGstr2bEntries] = useState<GSTR2BEntryOut[]>([]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Supplier form state (create or edit)
  const [editingSupplier, setEditingSupplier] = useState<SupplierOut | null>(null);
  const [supName, setSupName] = useState("");
  const [supGstin, setSupGstin] = useState("");
  const [supStateCode, setSupStateCode] = useState("27");
  const [supStateName, setSupStateName] = useState("");
  const [supCreditDays, setSupCreditDays] = useState<"7" | "15">("15");
  const [supAddress, setSupAddress] = useState("");
  const [savingSup, setSavingSup] = useState(false);

  // Ledger form state
  const [ledSupplierId, setLedSupplierId] = useState("");
  const [ledInvoice, setLedInvoice] = useState("");
  const [ledDate, setLedDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [ledDueDate, setLedDueDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [ledStatus, setLedStatus] = useState<"unpaid" | "partial" | "paid">("unpaid");
  const [ledAmount, setLedAmount] = useState("");
  const [ledPaidAmount, setLedPaidAmount] = useState("0");
  const [savingLed, setSavingLed] = useState(false);

  // Payment form state
  const [paySupplierId, setPaySupplierId] = useState("");
  const [payBillId, setPayBillId] = useState("");
  const [payDate, setPayDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [payAmount, setPayAmount] = useState("");
  const [payMode, setPayMode] = useState<"UPI" | "NEFT" | "RTGS" | "CHEQUE">("UPI");
  const [payRef, setPayRef] = useState("");
  const [savingPay, setSavingPay] = useState(false);

  // Delete confirmation dialog state
  const [deleteTarget, setDeleteTarget] = useState<
    | { kind: "ledger"; id: string; label: string }
    | { kind: "payment"; id: string; label: string }
    | null
  >(null);
  const [deleting, setDeleting] = useState(false);

  // CSV / GSTR-2B Import state
  const [importKind, setImportKind] = useState<ImportKind>("ledger");
  const [importFile, setImportFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<ImportPreviewOut | null>(null);
  const [confirmResult, setConfirmResult] = useState<ImportConfirmOut | null>(null);
  const [importBusy, setImportBusy] = useState(false);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [supRes, billRes, ledRes, payRes, gstrRes] = await Promise.all([
        api.getSuppliers(200, 0, true),
        api.getBills({ limit: 200, offset: 0 }),
        api.getLedgerEntries({ limit: 200, offset: 0 }),
        api.getPayments({ limit: 200, offset: 0 }),
        api.getGstr2bEntries(100, 0),
      ]);
      setSuppliers(supRes.items);
      setBills(billRes.items);
      setLedgerEntries(ledRes.items);
      setPayments(payRes.items);
      setGstr2bEntries(gstrRes.items);
      if (supRes.items.length > 0) {
        setLedSupplierId((prev) => prev || supRes.items[0].supplier_id);
        setPaySupplierId((prev) => prev || supRes.items[0].supplier_id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load shop records.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  function switchTab(next: TabId) {
    setTab(next);
    setSearchParams(next === "suppliers" ? {} : { tab: next });
    setNotice(null);
    setError(null);
  }

  function startEditSupplier(s: SupplierOut) {
    setEditingSupplier(s);
    setSupName(s.name);
    setSupGstin(s.gstin);
    setSupStateCode(s.state_code);
    setSupStateName(s.state_name);
    setSupCreditDays(s.credit_days === 7 ? "7" : "15");
    setSupAddress(s.address);
  }

  function resetSupplierForm() {
    setEditingSupplier(null);
    setSupName("");
    setSupGstin("");
    setSupStateCode("27");
    setSupStateName("");
    setSupCreditDays("15");
    setSupAddress("");
  }

  async function handleSaveSupplier(e: FormEvent) {
    e.preventDefault();
    setSavingSup(true);
    setError(null);
    setNotice(null);
    try {
      if (editingSupplier) {
        await api.updateSupplier(editingSupplier.supplier_id, {
          name: supName.trim(),
          gstin: supGstin.trim().toUpperCase(),
          state_code: supStateCode.trim(),
          state_name: supStateName.trim(),
          credit_days: supCreditDays === "7" ? 7 : 15,
          address: supAddress.trim(),
        });
        setNotice(`Updated supplier ${editingSupplier.supplier_id}.`);
      } else {
        const created = await api.createSupplier({
          name: supName.trim(),
          gstin: supGstin.trim().toUpperCase(),
          state_code: supStateCode.trim(),
          state_name: supStateName.trim(),
          credit_days: supCreditDays === "7" ? 7 : 15,
          address: supAddress.trim(),
        });
        setNotice(`Added supplier ${created.name} (${created.supplier_id}).`);
      }
      resetSupplierForm();
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save supplier.");
    } finally {
      setSavingSup(false);
    }
  }

  async function handleDeactivateSupplier(s: SupplierOut) {
    setError(null);
    setNotice(null);
    try {
      await api.deactivateSupplier(s.supplier_id);
      setNotice(`Deactivated supplier ${s.name}.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not deactivate supplier.");
    }
  }

  async function handleAddLedgerEntry(e: FormEvent) {
    e.preventDefault();
    setSavingLed(true);
    setError(null);
    setNotice(null);
    try {
      const created = await api.createLedgerEntry({
        supplier_id: ledSupplierId,
        invoice_number: ledInvoice.trim(),
        entry_date: ledDate,
        due_date: ledDueDate,
        amount: Number(ledAmount),
        paid_amount: Number(ledPaidAmount || 0),
        status: ledStatus,
      });
      setNotice(`Added ledger entry ${created.ledger_id}.`);
      setLedInvoice("");
      setLedAmount("");
      setLedPaidAmount("0");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add ledger entry.");
    } finally {
      setSavingLed(false);
    }
  }

  async function handleAddPayment(e: FormEvent) {
    e.preventDefault();
    setSavingPay(true);
    setError(null);
    setNotice(null);
    try {
      const created = await api.createPayment({
        supplier_id: paySupplierId,
        bill_id: payBillId || "",
        payment_date: payDate,
        amount: Number(payAmount),
        mode: payMode,
        reference: payRef.trim(),
      });
      setNotice(`Recorded payment ${created.payment_id}.`);
      setPayAmount("");
      setPayRef("");
      setPayBillId("");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not record payment.");
    } finally {
      setSavingPay(false);
    }
  }

  async function handleConfirmDelete() {
    if (!deleteTarget) return;
    setDeleting(true);
    setError(null);
    setNotice(null);
    try {
      if (deleteTarget.kind === "ledger") {
        await api.deleteLedgerEntry(deleteTarget.id);
        setNotice(`Deleted ledger entry ${deleteTarget.id}.`);
      } else {
        await api.deletePayment(deleteTarget.id);
        setNotice(`Deleted payment ${deleteTarget.id}.`);
      }
      setDeleteTarget(null);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed.");
    } finally {
      setDeleting(false);
    }
  }

  async function handleDownloadTemplate(kind: ImportKind) {
    setError(null);
    try {
      const csv = await api.downloadImportTemplate(kind);
      const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `finpilot_${kind}_template.csv`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not download template.");
    }
  }

  async function handleImportFileChange(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setImportFile(file);
    setPreview(null);
    setConfirmResult(null);
    setError(null);
    setImportBusy(true);
    try {
      const res = await api.previewCsvImport(importKind, file);
      setPreview(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "CSV preview failed.");
    } finally {
      setImportBusy(false);
    }
  }

  async function handleConfirmImport() {
    if (!importFile) return;
    setImportBusy(true);
    setError(null);
    try {
      const res = await api.confirmCsvImport(importKind, importFile);
      setConfirmResult(res);
      setPreview(null);
      setImportFile(null);
      setNotice(
        `Imported ${res.inserted} rows (${res.skipped_duplicates} duplicates skipped, ${res.error_count} errors skipped).`
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Import failed.");
    } finally {
      setImportBusy(false);
    }
  }

  const supplierNameById = new Map(suppliers.map((s) => [s.supplier_id, s.name]));

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[var(--border-hairline)] pb-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-[var(--ink-primary)]">
            Shop Records &amp; Data Entry
          </h1>
          <p className="mt-0.5 text-sm text-[var(--ink-secondary)]">
            Manage suppliers, ledger entries, payments, and CSV / GSTR-2B imports for your shop.
          </p>
        </div>

        <div role="tablist" aria-label="Records sections" className="flex gap-1">
          {(
            [
              { id: "suppliers", label: `Suppliers (${suppliers.length})` },
              { id: "ledger", label: `Ledger & Payments (${ledgerEntries.length + payments.length})` },
              { id: "import", label: "CSV & GSTR-2B Import" },
            ] as const
          ).map((t) => (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={tab === t.id}
              onClick={() => switchTab(t.id)}
              className={`rounded-[var(--radius-sm)] border px-3 py-1.5 text-sm font-medium transition-colors ${
                tab === t.id
                  ? "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent)]"
                  : "border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--ink-secondary)] hover:bg-[var(--bg-subtle)]"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={() => void loadAll()} />}
      {notice && (
        <div
          role="status"
          className="rounded-[var(--radius-md)] border border-[var(--status-ok-border)] bg-[var(--status-ok-bg)] px-4 py-2.5 text-sm text-[var(--status-ok-fg)]"
        >
          ✓ {notice}
        </div>
      )}

      {loading ? (
        <LoadingState label="Loading shop records..." />
      ) : tab === "suppliers" ? (
        <div className="grid gap-6 lg:grid-cols-12">
          <div className="lg:col-span-8">
            {suppliers.length === 0 ? (
              <EmptyState message="No suppliers yet. Add your first supplier using the form on the right." />
            ) : (
              <LedgerTable caption="Suppliers directory">
                <LedgerHead>
                  <tr>
                    <th scope="col" className="px-3 py-2.5">Supplier</th>
                    <th scope="col" className="px-3 py-2.5">GSTIN</th>
                    <th scope="col" className="px-3 py-2.5">State</th>
                    <th scope="col" className="px-3 py-2.5">Credit</th>
                    <th scope="col" className="px-3 py-2.5">Status</th>
                    <th scope="col" className="px-3 py-2.5 text-right">Actions</th>
                  </tr>
                </LedgerHead>
                <tbody>
                  {suppliers.map((s) => (
                    <LedgerRow key={s.supplier_id}>
                      <td className="px-3 py-2.5">
                        <div className="font-medium text-[var(--ink-primary)]">{s.name}</div>
                        <div className="font-mono-code text-xs text-[var(--ink-muted)]">
                          {s.supplier_id}
                        </div>
                      </td>
                      <td className="font-mono-code whitespace-nowrap px-3 py-2.5 text-xs">
                        {s.gstin}
                      </td>
                      <td className="whitespace-nowrap px-3 py-2.5 text-xs text-[var(--ink-secondary)]">
                        {s.state_code} {s.state_name ? `· ${s.state_name}` : ""}
                      </td>
                      <td className="num-tabular whitespace-nowrap px-3 py-2.5 text-xs">
                        {s.credit_days} days
                      </td>
                      <td className="px-3 py-2.5">
                        <StatusBadge
                          tone={s.is_active ? "ok" : "neutral"}
                          label={s.is_active ? "Active" : "Inactive"}
                        />
                      </td>
                      <td className="whitespace-nowrap px-3 py-2.5 text-right">
                        <div className="inline-flex gap-2">
                          <Button
                            variant="secondary"
                            size="sm"
                            onClick={() => startEditSupplier(s)}
                          >
                            Edit
                          </Button>
                          {s.is_active && (
                            <Button
                              variant="reject"
                              size="sm"
                              onClick={() => void handleDeactivateSupplier(s)}
                            >
                              Deactivate
                            </Button>
                          )}
                        </div>
                      </td>
                    </LedgerRow>
                  ))}
                </tbody>
              </LedgerTable>
            )}
          </div>

          <div className="lg:col-span-4">
            <InspectorPanel
              title={editingSupplier ? `Edit ${editingSupplier.supplier_id}` : "Add Supplier"}
              subtitle="GSTIN is verified with the official checksum validator"
              sticky
            >
              <form onSubmit={(e) => void handleSaveSupplier(e)} className="space-y-3">
                <TextInput
                  id="sup-name"
                  label="Supplier name"
                  required
                  value={supName}
                  onChange={(e) => setSupName(e.target.value)}
                  placeholder="e.g., Mahalaxmi Agro Traders"
                />
                <TextInput
                  id="sup-gstin"
                  label="GSTIN (15 characters)"
                  required
                  maxLength={15}
                  value={supGstin}
                  onChange={(e) => setSupGstin(e.target.value.toUpperCase())}
                  placeholder="27AABCS1429B1ZU"
                />
                <div className="grid grid-cols-2 gap-3">
                  <TextInput
                    id="sup-state-code"
                    label="State code"
                    required
                    maxLength={2}
                    value={supStateCode}
                    onChange={(e) => setSupStateCode(e.target.value)}
                    placeholder="27"
                  />
                  <SelectInput
                    id="sup-credit-days"
                    label="Credit days"
                    value={supCreditDays}
                    onChange={(e) => setSupCreditDays(e.target.value === "7" ? "7" : "15")}
                  >
                    <option value="7">7 days</option>
                    <option value="15">15 days</option>
                  </SelectInput>
                </div>
                <TextInput
                  id="sup-state-name"
                  label="State name (optional)"
                  value={supStateName}
                  onChange={(e) => setSupStateName(e.target.value)}
                  placeholder="Maharashtra"
                />
                <TextInput
                  id="sup-address"
                  label="Address (optional)"
                  value={supAddress}
                  onChange={(e) => setSupAddress(e.target.value)}
                  placeholder="Market Yard, Pune"
                />
                <div className="flex gap-2">
                  <Button type="submit" variant="primary" disabled={savingSup} className="flex-1">
                    {savingSup
                      ? "Saving..."
                      : editingSupplier
                        ? "Update supplier"
                        : "Add supplier"}
                  </Button>
                  {editingSupplier && (
                    <Button type="button" variant="secondary" onClick={resetSupplierForm}>
                      Cancel
                    </Button>
                  )}
                </div>
              </form>
            </InspectorPanel>
          </div>
        </div>
      ) : tab === "ledger" ? (
        <div className="space-y-6">
          <div className="grid gap-6 lg:grid-cols-2">
            <InspectorPanel title="Add Ledger Entry" subtitle="Record a supplier invoice ledger entry">
              <form onSubmit={(e) => void handleAddLedgerEntry(e)} className="space-y-3">
                <div className="grid gap-3 sm:grid-cols-2">
                  <SelectInput
                    id="led-supplier"
                    label="Supplier"
                    value={ledSupplierId}
                    onChange={(e) => setLedSupplierId(e.target.value)}
                  >
                    {suppliers.map((s) => (
                      <option key={s.supplier_id} value={s.supplier_id}>
                        {s.name} ({s.supplier_id})
                      </option>
                    ))}
                  </SelectInput>
                  <SelectInput
                    id="led-status"
                    label="Status"
                    value={ledStatus}
                    onChange={(e) =>
                      setLedStatus(e.target.value as "unpaid" | "partial" | "paid")
                    }
                  >
                    <option value="unpaid">Unpaid</option>
                    <option value="partial">Partial</option>
                    <option value="paid">Paid</option>
                  </SelectInput>
                </div>
                <div className="grid gap-3 sm:grid-cols-2">
                  <TextInput
                    id="led-invoice"
                    label="Invoice number"
                    required
                    value={ledInvoice}
                    onChange={(e) => setLedInvoice(e.target.value)}
                    placeholder="INV-101"
                  />
                  <TextInput
                    id="led-amount"
                    label="Amount (₹)"
                    type="number"
                    step="0.01"
                    min="0"
                    required
                    value={ledAmount}
                    onChange={(e) => setLedAmount(e.target.value)}
                  />
                </div>
                <div className="grid gap-3 sm:grid-cols-3">
                  <TextInput
                    id="led-date"
                    label="Entry date"
                    type="date"
                    required
                    value={ledDate}
                    onChange={(e) => setLedDate(e.target.value)}
                  />
                  <TextInput
                    id="led-due-date"
                    label="Due date"
                    type="date"
                    required
                    value={ledDueDate}
                    onChange={(e) => setLedDueDate(e.target.value)}
                  />
                  <TextInput
                    id="led-paid"
                    label="Paid amount (₹)"
                    type="number"
                    step="0.01"
                    min="0"
                    value={ledPaidAmount}
                    onChange={(e) => setLedPaidAmount(e.target.value)}
                  />
                </div>
                <Button
                  type="submit"
                  variant="primary"
                  disabled={savingLed || !ledSupplierId || !ledInvoice.trim() || !ledAmount}
                >
                  {savingLed ? "Adding..." : "Add ledger entry"}
                </Button>
              </form>
            </InspectorPanel>

            <InspectorPanel
              title="Record Payment"
              subtitle="Log a payment against a supplier or specific bill"
            >
              <form onSubmit={(e) => void handleAddPayment(e)} className="space-y-3">
                <div className="grid gap-3 sm:grid-cols-2">
                  <SelectInput
                    id="pay-supplier"
                    label="Supplier"
                    value={paySupplierId}
                    onChange={(e) => setPaySupplierId(e.target.value)}
                  >
                    {suppliers.map((s) => (
                      <option key={s.supplier_id} value={s.supplier_id}>
                        {s.name} ({s.supplier_id})
                      </option>
                    ))}
                  </SelectInput>
                  <SelectInput
                    id="pay-bill"
                    label="Against bill (optional)"
                    value={payBillId}
                    onChange={(e) => setPayBillId(e.target.value)}
                  >
                    <option value="">On account (supplier-level)</option>
                    {bills.map((b) => (
                      <option key={b.bill_id} value={b.bill_id}>
                        {b.invoice_number || b.bill_id} · {formatINR(b.grand_total)}
                      </option>
                    ))}
                  </SelectInput>
                </div>
                <div className="grid gap-3 sm:grid-cols-3">
                  <TextInput
                    id="pay-date"
                    label="Payment date"
                    type="date"
                    required
                    value={payDate}
                    onChange={(e) => setPayDate(e.target.value)}
                  />
                  <TextInput
                    id="pay-amount"
                    label="Amount (₹)"
                    type="number"
                    step="0.01"
                    min="0.01"
                    required
                    value={payAmount}
                    onChange={(e) => setPayAmount(e.target.value)}
                  />
                  <SelectInput
                    id="pay-mode"
                    label="Mode"
                    value={payMode}
                    onChange={(e) =>
                      setPayMode(e.target.value as "UPI" | "NEFT" | "RTGS" | "CHEQUE")
                    }
                  >
                    <option value="UPI">UPI</option>
                    <option value="NEFT">NEFT</option>
                    <option value="RTGS">RTGS</option>
                    <option value="CHEQUE">Cheque</option>
                  </SelectInput>
                </div>
                <TextInput
                  id="pay-ref"
                  label="UTR / Reference number"
                  value={payRef}
                  onChange={(e) => setPayRef(e.target.value)}
                  placeholder="UTR202608120001"
                />
                <Button
                  type="submit"
                  variant="primary"
                  disabled={savingPay || !paySupplierId || !payAmount}
                >
                  {savingPay ? "Recording..." : "Record payment"}
                </Button>
              </form>
            </InspectorPanel>
          </div>

          <section className="space-y-2">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-[var(--ink-secondary)]">
              Recent Ledger Entries ({ledgerEntries.length})
            </h2>
            {ledgerEntries.length === 0 ? (
              <EmptyState message="No ledger entries yet." />
            ) : (
              <LedgerTable caption="Ledger entries">
                <LedgerHead>
                  <tr>
                    <th scope="col" className="px-3 py-2">Date</th>
                    <th scope="col" className="px-3 py-2">Supplier</th>
                    <th scope="col" className="px-3 py-2">Type</th>
                    <th scope="col" className="px-3 py-2">Reference</th>
                    <th scope="col" className="px-3 py-2 text-right">Amount</th>
                    <th scope="col" className="px-3 py-2 text-right">Actions</th>
                  </tr>
                </LedgerHead>
                <tbody>
                  {ledgerEntries.slice(0, 50).map((e) => (
                    <LedgerRow key={e.ledger_id}>
                      <td className="whitespace-nowrap px-3 py-2 text-xs">{formatDate(e.entry_date)}</td>
                      <td className="px-3 py-2 text-xs font-medium">
                        {supplierNameById.get(e.supplier_id) || e.supplier_id}
                      </td>
                      <td className="px-3 py-2 text-xs uppercase text-[var(--ink-secondary)]">
                        {e.status}
                      </td>
                      <td className="font-mono-code px-3 py-2 text-xs">{e.invoice_number}</td>
                      <td className="num-tabular whitespace-nowrap px-3 py-2 text-right font-medium">
                        {formatINR(e.amount)}
                      </td>
                      <td className="px-3 py-2 text-right">
                        <Button
                          variant="reject"
                          size="sm"
                          onClick={() =>
                            setDeleteTarget({
                              kind: "ledger",
                              id: e.ledger_id,
                              label: `${e.invoice_number} (${formatINR(e.amount)})`,
                            })
                          }
                        >
                          Delete
                        </Button>
                      </td>
                    </LedgerRow>
                  ))}
                </tbody>
              </LedgerTable>
            )}
          </section>

          <section className="space-y-2">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-[var(--ink-secondary)]">
              Recent Payments ({payments.length})
            </h2>
            {payments.length === 0 ? (
              <EmptyState message="No payments recorded yet." />
            ) : (
              <LedgerTable caption="Payments register">
                <LedgerHead>
                  <tr>
                    <th scope="col" className="px-3 py-2">Date</th>
                    <th scope="col" className="px-3 py-2">Supplier</th>
                    <th scope="col" className="px-3 py-2">Bill</th>
                    <th scope="col" className="px-3 py-2">Mode / Ref</th>
                    <th scope="col" className="px-3 py-2 text-right">Amount</th>
                    <th scope="col" className="px-3 py-2 text-right">Actions</th>
                  </tr>
                </LedgerHead>
                <tbody>
                  {payments.slice(0, 50).map((p) => (
                    <LedgerRow key={p.payment_id}>
                      <td className="whitespace-nowrap px-3 py-2 text-xs">
                        {formatDate(p.payment_date)}
                      </td>
                      <td className="px-3 py-2 text-xs font-medium">
                        {supplierNameById.get(p.supplier_id) || p.supplier_id}
                      </td>
                      <td className="font-mono-code px-3 py-2 text-xs text-[var(--ink-secondary)]">
                        {p.bill_id || "On account"}
                      </td>
                      <td className="px-3 py-2 text-xs text-[var(--ink-secondary)]">
                        {p.mode} {p.reference ? `· ${p.reference}` : ""}
                      </td>
                      <td className="num-tabular whitespace-nowrap px-3 py-2 text-right font-medium">
                        {formatINR(p.amount)}
                      </td>
                      <td className="px-3 py-2 text-right">
                        <Button
                          variant="reject"
                          size="sm"
                          onClick={() =>
                            setDeleteTarget({
                              kind: "payment",
                              id: p.payment_id,
                              label: `payment ${p.payment_id} (${formatINR(p.amount)})`,
                            })
                          }
                        >
                          Delete
                        </Button>
                      </td>
                    </LedgerRow>
                  ))}
                </tbody>
              </LedgerTable>
            )}
          </section>
        </div>
      ) : (
        <div className="space-y-6">
          <InspectorPanel
            title="CSV & GSTR-2B Import"
            subtitle="Download the template, preview row-level errors and duplicates, then confirm to save"
          >
            <div className="space-y-4">
              <div className="flex flex-wrap items-end gap-4">
                <div className="w-64">
                  <SelectInput
                    id="import-kind"
                    label="Import type"
                    value={importKind}
                    onChange={(e) => {
                      setImportKind(e.target.value as ImportKind);
                      setPreview(null);
                      setImportFile(null);
                      setConfirmResult(null);
                    }}
                  >
                    <option value="ledger">Ledger entries (CSV)</option>
                    <option value="payments">Payments (CSV)</option>
                    <option value="gstr2b">GSTR-2B register (CSV template)</option>
                  </SelectInput>
                </div>

                <Button
                  variant="secondary"
                  onClick={() => void handleDownloadTemplate(importKind)}
                >
                  Download CSV template
                </Button>

                <label className="inline-flex cursor-pointer items-center gap-2 rounded-[var(--radius-md)] border border-[var(--accent)] bg-[var(--accent)] px-4 py-2 text-sm font-medium text-white hover:bg-[var(--accent-hover)]">
                  <span>{importBusy ? "Checking..." : "Choose CSV to preview"}</span>
                  <input
                    type="file"
                    accept=".csv,text/csv"
                    disabled={importBusy}
                    onChange={(e) => void handleImportFileChange(e)}
                    className="sr-only"
                  />
                </label>
              </div>

              {importKind === "gstr2b" && (
                <p className="text-xs text-[var(--ink-secondary)]">
                  Official GST Portal Form GSTR-2B JSON import will be enabled once a real anonymized
                  sample file is verified. Use the documented CSV template above in the meantime (
                  <span className="font-mono-code">
                    supplier_gstin, invoice_number, invoice_date, taxable_value, cgst, sgst, igst,
                    invoice_value
                  </span>
                  ). Currently stored GSTR-2B rows: <strong>{gstr2bEntries.length}</strong>.
                </p>
              )}

              {confirmResult && (
                <div
                  role="status"
                  className="rounded border border-[var(--status-ok-border)] bg-[var(--status-ok-bg)] p-3 text-sm text-[var(--status-ok-fg)]"
                >
                  Import complete: <strong>{confirmResult.inserted}</strong> saved,{" "}
                  <strong>{confirmResult.skipped_duplicates}</strong> duplicates skipped,{" "}
                  <strong>{confirmResult.error_count}</strong> error rows skipped.
                </div>
              )}

              {preview && (
                <div className="space-y-3 border-t border-[var(--border-hairline)] pt-4">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="flex flex-wrap items-center gap-2 text-xs">
                      <StatusBadge tone="ok" label={`${preview.valid_count} valid`} />
                      <StatusBadge tone="warn" label={`${preview.duplicate_count} duplicate`} />
                      <StatusBadge tone="error" label={`${preview.error_count} error`} />
                      <span className="text-[var(--ink-secondary)]">
                        Nothing has been saved yet.
                      </span>
                    </div>
                    <Button
                      variant="primary"
                      disabled={importBusy || preview.valid_count === 0}
                      onClick={() => void handleConfirmImport()}
                    >
                      {importBusy
                        ? "Importing..."
                        : `Confirm import (${preview.valid_count} valid rows)`}
                    </Button>
                  </div>

                  <LedgerTable caption="CSV import preview">
                    <LedgerHead>
                      <tr>
                        <th scope="col" className="px-3 py-2">Row</th>
                        <th scope="col" className="px-3 py-2">Status</th>
                        <th scope="col" className="px-3 py-2">Details / Errors</th>
                      </tr>
                    </LedgerHead>
                    <tbody>
                      {[
                        ...preview.error_rows.map((r) => ({ status: "error" as const, row: r })),
                        ...preview.duplicate_rows.map((r) => ({
                          status: "duplicate" as const,
                          row: r,
                        })),
                        ...preview.valid_rows.map((r) => ({ status: "valid" as const, row: r })),
                      ]
                        .slice(0, 100)
                        .map(({ status, row }, idx) => (
                          <LedgerRow key={`${status}-${idx}`}>
                            <td className="num-tabular px-3 py-2 text-xs">
                              {String(row.row_number ?? idx + 1)}
                            </td>
                            <td className="px-3 py-2">
                              <StatusBadge
                                tone={
                                  status === "valid"
                                    ? "ok"
                                    : status === "duplicate"
                                      ? "warn"
                                      : "error"
                                }
                                label={status}
                              />
                            </td>
                            <td className="px-3 py-2 text-xs text-[var(--ink-secondary)]">
                              {status === "error" && row.error ? (
                                <span className="text-[var(--status-error-fg)]">
                                  {String(row.error)}
                                </span>
                              ) : (
                                <span className="font-mono-code">
                                  {Object.entries(row)
                                    .filter(([k, v]) => k !== "row_number" && v !== "" && v !== null)
                                    .map(([k, v]) => `${k}=${String(v)}`)
                                    .join(" · ")}
                                </span>
                              )}
                            </td>
                          </LedgerRow>
                        ))}
                    </tbody>
                  </LedgerTable>
                </div>
              )}
            </div>
          </InspectorPanel>
        </div>
      )}

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title={`Delete ${deleteTarget?.kind === "ledger" ? "ledger entry" : "payment"}?`}
        description={
          <p>
            Are you sure you want to permanently delete <strong>{deleteTarget?.label}</strong>? This
            action is recorded in the audit log.
          </p>
        }
        confirmLabel="Confirm Delete"
        confirmVariant="reject"
        busy={deleting}
        onConfirm={() => void handleConfirmDelete()}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
