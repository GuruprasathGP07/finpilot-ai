"""Evaluate bill extraction accuracy on local private bills in real_data/.

PRIVACY GUARANTEE:
- Reads real_data/ images/PDFs and real_data/truth.csv ONLY when invoked manually by the user.
- Prints ONLY aggregate per-field accuracy counts and percentages.
- NEVER prints, logs, or writes extracted field values, ground-truth values, or filenames.
"""

import argparse
import csv
from pathlib import Path
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from eval.extraction_eval import FIELDS_TO_EVAL, _field_matches
from extraction.extractor import PROMPT_VERSION, SYSTEM_PROMPT, USER_PROMPT, extract_bill
from extraction.llm import GeminiBillExtractorLLM
from extraction.postprocess import postprocess_record
from PIL import Image
from io import BytesIO


def _extract_single_file(path: Path, llm: GeminiBillExtractorLLM) -> dict[str, Any]:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        rec = extract_bill(path, llm=llm, mode="image", prompt_version=PROMPT_VERSION)
        return postprocess_record(rec.model_dump(mode="json"))

    with Image.open(path) as img:
        buf = BytesIO()
        img.convert("RGB").save(buf, format="PNG")
        png_bytes = buf.getvalue()
    resp = llm.extract_from_images([png_bytes], SYSTEM_PROMPT, USER_PROMPT)
    raw = {
        "bill_id": "REAL",
        "pdf_filename": "redacted",
        "extracted": resp.parsed.model_dump(mode="json"),
    }
    return postprocess_record(raw)


def evaluate_real_bills(real_data_dir: Path, truth_csv: Path) -> dict[str, tuple[int, int]]:
    """Run extraction on each row in truth.csv and return aggregate (correct, total) per field."""
    llm = GeminiBillExtractorLLM()
    counts: dict[str, list[int]] = {field_name: [0, 0] for field_name, _ in FIELDS_TO_EVAL}

    with truth_csv.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))

    for row in rows:
        filename = (row.get("filename") or "").strip()
        if not filename:
            continue
        file_path = real_data_dir / filename
        if not file_path.exists():
            continue

        record = _extract_single_file(file_path, llm)
        ext = record.get("extracted") or {}

        for field_name, kind in FIELDS_TO_EVAL:
            truth_raw = (row.get(field_name) or "").strip()
            if not truth_raw:
                continue
            ext_val = (ext.get(field_name) or {}).get("value")
            counts[field_name][1] += 1
            if _field_matches(truth_raw, ext_val, kind):
                counts[field_name][0] += 1

    return {k: (v[0], v[1]) for k, v in counts.items()}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate aggregate per-field extraction accuracy on local real_data/."
    )
    parser.add_argument("--real-data-dir", type=Path, default=REPO_ROOT / "real_data")
    parser.add_argument("--truth-csv", type=Path, default=REPO_ROOT / "real_data" / "truth.csv")
    args = parser.parse_args()

    if not args.truth_csv.exists():
        print("truth.csv not found in real_data/. Nothing evaluated.")
        return

    results = evaluate_real_bills(args.real_data_dir, args.truth_csv)
    print(f"{'Field':<18} {'Accuracy':>16}")
    print("-" * 36)
    for field_name, _ in FIELDS_TO_EVAL:
        ok, total = results[field_name]
        pct = (ok / total * 100.0) if total else 0.0
        print(f"{field_name:<18} {pct:5.1f}% ({ok}/{total})")


if __name__ == "__main__":
    main()
