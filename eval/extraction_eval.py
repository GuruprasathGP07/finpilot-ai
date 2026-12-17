"""Evaluate bill extraction accuracy (overall, clean vs noisy, and image vs text ablation)."""

import argparse
import json
from pathlib import Path
from typing import Any

FIELDS_TO_EVAL = [
    ("invoice_number", "str"),
    ("bill_date", "str"),
    ("supplier_name", "str"),
    ("supplier_gstin", "str"),
    ("subtotal", "float"),
    ("cgst_total", "float"),
    ("sgst_total", "float"),
    ("igst_total", "float"),
    ("grand_total", "float"),
]


def _normalize_str(val: Any) -> str:
    if val is None:
        return ""
    return " ".join(str(val).strip().upper().split())


def _field_matches(truth_val: Any, ext_val: Any, kind: str) -> bool:
    if ext_val is None:
        return False
    if kind == "str":
        return _normalize_str(truth_val) == _normalize_str(ext_val)
    try:
        return abs(float(truth_val) - float(ext_val)) <= 0.05
    except (TypeError, ValueError):
        return False


def ensure_bills_json(data_gen_output: Path) -> Path:
    """Return path to bills.json, creating it from bills_metadata.json if absent."""
    bills_json = data_gen_output / "bills.json"
    if not bills_json.exists():
        meta = data_gen_output / "bills_metadata.json"
        if not meta.exists():
            raise FileNotFoundError(f"Neither {bills_json} nor {meta} exists.")
        bills_json.write_text(meta.read_text(encoding="utf-8"), encoding="utf-8")
    return bills_json


def evaluate_predictions(
    records: list[dict[str, Any]],
    truth_by_filename: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Compute per-field accuracy overall and split by clean vs noisy scan, plus token/latency/confidence stats."""
    buckets = ("overall", "clean", "noisy")
    counts = {b: {f: [0, 0] for f, _ in FIELDS_TO_EVAL} for b in buckets}
    mismatches: list[dict[str, Any]] = []
    right_confs: list[float] = []
    wrong_confs: list[float] = []

    for rec in records:
        fname = rec["pdf_filename"]
        truth = truth_by_filename[fname]
        ext = rec["extracted"]
        split = "noisy" if truth.get("is_noisy_scan") else "clean"

        for field_name, kind in FIELDS_TO_EVAL:
            field_obj = ext.get(field_name, {})
            ext_val = field_obj.get("value")
            conf = field_obj.get("confidence")
            truth_val = truth.get(field_name)
            matched = _field_matches(truth_val, ext_val, kind)

            if conf is not None:
                (right_confs if matched else wrong_confs).append(float(conf))

            if not matched:
                mismatches.append(
                    {
                        "bill_id": rec.get("bill_id", fname),
                        "is_noisy_scan": bool(truth.get("is_noisy_scan")),
                        "field": field_name,
                        "expected": truth_val,
                        "extracted": ext_val,
                        "confidence": conf,
                    }
                )

            for b in ("overall", split):
                counts[b][field_name][1] += 1
                if matched:
                    counts[b][field_name][0] += 1

    n = len(records) or 1
    avg_tokens_in = sum(r.get("tokens_in", 0) for r in records) / n
    avg_tokens_out = sum(r.get("tokens_out", 0) for r in records) / n
    avg_latency_s = sum(r.get("latency_s", 0.0) for r in records) / n

    summary: dict[str, Any] = {
        "stats": {
            "count": len(records),
            "avg_tokens_in": round(avg_tokens_in, 1),
            "avg_tokens_out": round(avg_tokens_out, 1),
            "avg_latency_s": round(avg_latency_s, 3),
            "avg_conf_correct": round(sum(right_confs) / len(right_confs), 4) if right_confs else None,
            "avg_conf_wrong": round(sum(wrong_confs) / len(wrong_confs), 4) if wrong_confs else None,
        },
        "mismatches": mismatches,
    }
    for b in buckets:
        summary[b] = {}
        for field_name, _ in FIELDS_TO_EVAL:
            ok, total = counts[b][field_name]
            acc = (ok / total) if total else 0.0
            summary[b][field_name] = {"correct": ok, "total": total, "accuracy": round(acc, 4)}
    return summary


def print_report(title: str, summary: dict[str, Any]) -> None:
    print(f"\n=== {title} ===")
    st = summary["stats"]
    print(
        f"Avg tokens_in={st['avg_tokens_in']}, avg tokens_out={st['avg_tokens_out']}, "
        f"avg latency_s={st['avg_latency_s']}s | "
        f"avg_conf_correct={st['avg_conf_correct']}, avg_conf_wrong={st['avg_conf_wrong']}"
    )
    print(f"{'Field':<18} {'Overall':>14} {'Clean':>14} {'Noisy':>14}")
    print("-" * 64)
    for field_name, _ in FIELDS_TO_EVAL:
        ov = summary["overall"][field_name]
        cl = summary["clean"][field_name]
        ns = summary["noisy"][field_name]
        print(
            f"{field_name:<18} "
            f"{ov['accuracy']*100:5.1f}% ({ov['correct']}/{ov['total']}) "
            f"{cl['accuracy']*100:5.1f}% ({cl['correct']}/{cl['total']}) "
            f"{ns['accuracy']*100:5.1f}% ({ns['correct']}/{ns['total']})"
        )
    mismatches = summary.get("mismatches", [])
    print(f"\nWrong fields ({len(mismatches)} total):")
    for m in mismatches:
        print(
            f"  {m['bill_id']} (noisy={m['is_noisy_scan']}) {m['field']}: "
            f"expected={m['expected']!r}, extracted={m['extracted']!r}, conf={m['confidence']}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate bill extraction accuracy and ablation.")
    parser.add_argument("--data-dir", type=Path, default=Path("data_gen/output"))
    parser.add_argument("--image-preds", type=Path, default=Path("extraction/output/extracted_image.json"))
    parser.add_argument("--text-preds", type=Path, default=Path("extraction/output/extracted_text.json"))
    args = parser.parse_args()

    bills_path = ensure_bills_json(args.data_dir)
    truth_list = json.loads(bills_path.read_text(encoding="utf-8"))
    truth_by_filename = {b["pdf_filename"]: b for b in truth_list}

    if args.image_preds.exists():
        img_records = json.loads(args.image_preds.read_text(encoding="utf-8"))
        img_summary = evaluate_predictions(img_records, truth_by_filename)
        print_report(f"Image Extraction ({len(img_records)} bills)", img_summary)
    else:
        print(f"Image predictions not found at {args.image_preds}")

    if args.text_preds.exists():
        txt_records = json.loads(args.text_preds.read_text(encoding="utf-8"))
        txt_summary = evaluate_predictions(txt_records, truth_by_filename)
        print_report(f"Ablation: PDF Text-Layer Only ({len(txt_records)} bills)", txt_summary)
    else:
        print(f"Text-layer ablation predictions not found at {args.text_preds}")


if __name__ == "__main__":
    main()
