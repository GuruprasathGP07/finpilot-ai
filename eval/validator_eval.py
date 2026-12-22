"""Evaluate Stage 3 deterministic validators against ground_truth.json.

Runs in two modes:
  (a) True bill data (bills_metadata.json) -> measures the rules alone.
  (b) Extracted bill data (extraction/output/round2/extracted_image.json) -> measures the full pipeline.

Never modifies scoring or ground_truth.json.
"""

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from data_gen.config import AS_OF_DATE, SHOP_STATE_CODE
from validators.checks import run_all_validators
from validators.loader import load_inputs
from validators.models import Finding, NormalizedBill, ValidatorConfig

# Map validator error_type names to ground_truth.json error_type names
VALIDATOR_TO_GT_TYPE = {
    "tax_type_mixup": "cgst_sgst_vs_igst_mixup",
}

EVALUATED_ERROR_TYPES = [
    "exact_duplicate",
    "near_duplicate",
    "bill_vs_ledger_mismatch",
    "bill_with_no_ledger_entry",
    "ledger_entry_with_no_bill",
    "payment_not_credited",
    "overdue_unpaid_bill",
    "wrong_gst_amount",
    "cgst_sgst_vs_igst_mixup",
    "invalid_gstin",
    "bill_missing_from_gstr2b",
    "gstr2b_entry_with_no_bill",
    "amount_mismatch_against_gstr2b",
]


def _norm_str(val: Any) -> str:
    if val is None:
        return ""
    return " ".join(str(val).strip().upper().split())


def _bill_extraction_diffs(
    ext_bill: NormalizedBill,
    true_bill: NormalizedBill,
) -> list[str]:
    """Return list of field names where extracted bill differs from true bill."""
    diffs: list[str] = []
    for fld in ("invoice_number", "supplier_name", "supplier_gstin"):
        if _norm_str(getattr(ext_bill, fld)) != _norm_str(getattr(true_bill, fld)):
            diffs.append(fld)
    if ext_bill.bill_date != true_bill.bill_date:
        diffs.append("bill_date")
    for fld in ("subtotal", "cgst_total", "sgst_total", "igst_total", "tax_total", "grand_total"):
        ev = getattr(ext_bill, fld)
        tv = getattr(true_bill, fld)
        if tv is not None and (ev is None or abs(float(ev) - float(tv)) > 0.05):
            diffs.append(fld)
    if len(ext_bill.items) != len(true_bill.items):
        diffs.append("items_count")
    else:
        for idx, (ei, ti) in enumerate(zip(ext_bill.items, true_bill.items)):
            if ti.taxable_value is not None and (
                ei.taxable_value is None or abs(ei.taxable_value - ti.taxable_value) > 0.05
            ):
                diffs.append(f"item[{idx}].taxable_value")
            if ti.gst_rate is not None and (
                ei.gst_rate is None or abs(ei.gst_rate - ti.gst_rate) > 0.05
            ):
                diffs.append(f"item[{idx}].gst_rate")
    return diffs


def _gt_type(finding: Finding) -> str:
    return VALIDATOR_TO_GT_TYPE.get(finding.error_type, finding.error_type)


def _matches_gt(finding: Finding, gt_rec: dict[str, Any]) -> bool:
    if _gt_type(finding) != gt_rec["error_type"]:
        return False
    gt_id = gt_rec["id"]
    if gt_id in finding.record_ids:
        return True
    orig_id = gt_rec.get("details", {}).get("original_bill_id")
    if orig_id and orig_id in finding.record_ids and gt_id in finding.record_ids:
        return True
    return False


def evaluate_findings(
    findings: list[Finding],
    gt_data: dict[str, Any],
    clean_bill_ids: set[str],
    mode_a_fp_keys: set[tuple[str, tuple[str, ...]]] | None = None,
    mode_a_fn_keys: set[tuple[str, str]] | None = None,
    ext_by_id: dict[str, NormalizedBill] | None = None,
    true_by_id: dict[str, NormalizedBill] | None = None,
) -> dict[str, Any]:
    gt_errors = [
        e for e in gt_data["errors"] if e["error_type"] in EVALUATED_ERROR_TYPES
    ]

    matched_gt_indices: set[int] = set()
    matched_finding_indices: set[int] = set()

    for fi, finding in enumerate(findings):
        for gi, gt_rec in enumerate(gt_errors):
            if gi in matched_gt_indices:
                continue
            if _matches_gt(finding, gt_rec):
                matched_gt_indices.add(gi)
                matched_finding_indices.add(fi)
                break

    per_type: dict[str, dict[str, Any]] = {}
    for etype in EVALUATED_ERROR_TYPES:
        tp = sum(
            1
            for gi in matched_gt_indices
            if gt_errors[gi]["error_type"] == etype
        )
        fn = sum(
            1
            for gi, g in enumerate(gt_errors)
            if gi not in matched_gt_indices and g["error_type"] == etype
        )
        fp = sum(
            1
            for fi, f in enumerate(findings)
            if fi not in matched_finding_indices and _gt_type(f) == etype
        )
        prec = tp / (tp + fp) if (tp + fp) > 0 else (1.0 if fn == 0 else 0.0)
        rec = tp / (tp + fn) if (tp + fn) > 0 else 1.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        per_type[etype] = {
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "precision": prec,
            "recall": rec,
            "f1": f1,
        }

    # False alarms on clean bills
    clean_false_alarms: list[Finding] = []
    for fi, f in enumerate(findings):
        if fi not in matched_finding_indices:
            if any(rid in clean_bill_ids for rid in f.record_ids):
                clean_false_alarms.append(f)

    # Collect misses (FN) and false positives (FP)
    misses: list[dict[str, Any]] = []
    for gi, g in enumerate(gt_errors):
        if gi not in matched_gt_indices:
            cause = None
            diffs: list[str] = []
            if ext_by_id is not None and true_by_id is not None:
                bid = g["id"]
                if bid in ext_by_id and bid in true_by_id:
                    diffs = _bill_extraction_diffs(ext_by_id[bid], true_by_id[bid])
                if diffs or (mode_a_fn_keys is not None and (g["error_type"], bid) not in mode_a_fn_keys):
                    cause = "extraction_error"
                else:
                    cause = "rule_problem"
            misses.append({"gt": g, "cause": cause, "diffs": diffs})

    false_positives: list[dict[str, Any]] = []
    for fi, f in enumerate(findings):
        if fi not in matched_finding_indices:
            cause = None
            diffs = []
            if ext_by_id is not None and true_by_id is not None:
                for rid in f.record_ids:
                    if rid in ext_by_id and rid in true_by_id:
                        diffs.extend(_bill_extraction_diffs(ext_by_id[rid], true_by_id[rid]))
                key = (_gt_type(f), tuple(sorted(f.record_ids)))
                if diffs or (mode_a_fp_keys is not None and key not in mode_a_fp_keys):
                    cause = "extraction_error"
                else:
                    cause = "rule_problem"
            false_positives.append({"finding": f, "cause": cause, "diffs": sorted(set(diffs))})

    return {
        "per_type": per_type,
        "clean_false_alarms": clean_false_alarms,
        "misses": misses,
        "false_positives": false_positives,
        "fp_keys": {
            (_gt_type(findings[fi]), tuple(sorted(findings[fi].record_ids)))
            for fi in range(len(findings))
            if fi not in matched_finding_indices
        },
        "fn_keys": {
            (gt_errors[gi]["error_type"], gt_errors[gi]["id"])
            for gi in range(len(gt_errors))
            if gi not in matched_gt_indices
        },
    }


def _print_report(title: str, res: dict[str, Any], show_causes: bool = False) -> None:
    print(f"\n=== {title} ===")
    print(f"{'Error Type':32s} {'TP':>4s} {'FP':>4s} {'FN':>4s} {'Prec':>7s} {'Rec':>7s} {'F1':>7s}")
    print("-" * 70)
    tot_tp = tot_fp = tot_fn = 0
    for etype in EVALUATED_ERROR_TYPES:
        m = res["per_type"][etype]
        tot_tp += m["tp"]
        tot_fp += m["fp"]
        tot_fn += m["fn"]
        print(
            f"{etype:32s} {m['tp']:4d} {m['fp']:4d} {m['fn']:4d} "
            f"{m['precision']*100:6.1f}% {m['recall']*100:6.1f}% {m['f1']*100:6.1f}%"
        )
    tot_p = tot_tp / (tot_tp + tot_fp) if (tot_tp + tot_fp) > 0 else 1.0
    tot_r = tot_tp / (tot_tp + tot_fn) if (tot_tp + tot_fn) > 0 else 1.0
    tot_f1 = (2 * tot_p * tot_r / (tot_p + tot_r)) if (tot_p + tot_r) > 0 else 0.0
    print("-" * 70)
    print(
        f"{'TOTAL':32s} {tot_tp:4d} {tot_fp:4d} {tot_fn:4d} "
        f"{tot_p*100:6.1f}% {tot_r*100:6.1f}% {tot_f1*100:6.1f}%"
    )
    print(f"False alarms on clean bills: {len(res['clean_false_alarms'])}")

    if show_causes:
        all_issues = res["misses"] + res["false_positives"]
        ext_err_cnt = sum(1 for x in all_issues if x["cause"] == "extraction_error")
        rule_prob_cnt = sum(1 for x in all_issues if x["cause"] == "rule_problem")
        print(
            f"Mode (b) error attribution: extraction_error={ext_err_cnt}, "
            f"rule_problem={rule_prob_cnt}"
        )

    print(f"\nMisses ({len(res['misses'])}):")
    for m in res["misses"]:
        g = m["gt"]
        extra = f" [cause={m['cause']}, diffs={m['diffs']}]" if show_causes else ""
        print(f"  FN {g['error_type']} id={g['id']} details={g['details']}{extra}")

    print(f"\nFalse Positives ({len(res['false_positives'])}):")
    for fp in res["false_positives"]:
        f = fp["finding"]
        extra = f" [cause={fp['cause']}, diffs={fp['diffs']}]" if show_causes else ""
        print(f"  FP {f.error_type} ids={f.record_ids} evidence={f.evidence}{extra}")


def run_eval(data_dir: Path, extracted_bills_path: Path | None = None, label: str = "SEED=42") -> None:
    gt_data = json.loads((data_dir / "ground_truth.json").read_text(encoding="utf-8"))
    meta = gt_data["metadata"]
    clean_ids = set(meta.get("clean_bill_ids", []))
    cfg = ValidatorConfig(
        shop_state_code=str(meta.get("shop_state_code", SHOP_STATE_CODE)),
        as_of_date=AS_OF_DATE.__class__.fromisoformat(meta["as_of_date"])
        if "as_of_date" in meta
        else AS_OF_DATE,
    )

    # Mode (a): true bill data (bills_metadata.json)
    true_inputs = load_inputs(data_dir / "bills_metadata.json", data_dir)
    true_findings = run_all_validators(
        true_inputs["bills"],
        true_inputs["ledger_entries"],
        true_inputs["payments"],
        true_inputs["gstr2b_entries"],
        true_inputs["suppliers"],
        cfg,
    )
    res_a = evaluate_findings(true_findings, gt_data, clean_ids)
    _print_report(f"{label} Mode (a): Rules Alone (bills_metadata.json)", res_a, show_causes=False)

    # Mode (b): extracted bill data
    if extracted_bills_path is not None and extracted_bills_path.exists():
        ext_inputs = load_inputs(extracted_bills_path, data_dir)
        ext_findings = run_all_validators(
            ext_inputs["bills"],
            ext_inputs["ledger_entries"],
            ext_inputs["payments"],
            ext_inputs["gstr2b_entries"],
            ext_inputs["suppliers"],
            cfg,
        )
        true_by_id = {b.bill_id: b for b in true_inputs["bills"]}
        ext_by_id = {b.bill_id: b for b in ext_inputs["bills"]}
        res_b = evaluate_findings(
            ext_findings,
            gt_data,
            clean_ids,
            mode_a_fp_keys=res_a["fp_keys"],
            mode_a_fn_keys=res_a["fn_keys"],
            ext_by_id=ext_by_id,
            true_by_id=true_by_id,
        )
        _print_report(
            f"{label} Mode (b): Full Pipeline ({extracted_bills_path})",
            res_b,
            show_causes=True,
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate Stage 3 validators against ground_truth.json.")
    parser.add_argument("--data-dir", type=Path, default=Path("data_gen/output"))
    parser.add_argument(
        "--extracted-bills",
        type=Path,
        default=Path("extraction/output/round2/extracted_image.json"),
    )
    parser.add_argument("--label", type=str, default="SEED=42")
    parser.add_argument("--rules-only", action="store_true", help="Run only Mode (a) on bills_metadata.json")
    args = parser.parse_args()

    ext_path = None if args.rules_only else args.extracted_bills
    run_eval(args.data_dir, ext_path, label=args.label)


if __name__ == "__main__":
    main()
