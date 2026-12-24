"""Golden regression tests for frozen Stages 1-3 (no network, no Gemini)."""

from datetime import date
import json
from pathlib import Path
from typing import Any

from data_gen.config import AS_OF_DATE, SHOP_STATE_CODE
from eval.extraction_eval import FIELDS_TO_EVAL, evaluate_predictions
from eval.validator_eval import EVALUATED_ERROR_TYPES, evaluate_findings
from validators.checks import run_all_validators
from validators.loader import load_inputs
from validators.models import ValidatorConfig

REPO_ROOT = Path(__file__).resolve().parent.parent
EXPECTED_PATH = REPO_ROOT / "docs" / "golden" / "expected.json"


def _load_expected() -> dict[str, Any]:
    return json.loads(EXPECTED_PATH.read_text(encoding="utf-8"))


def _score_saved_extraction(data_dir: Path, preds_path: Path) -> dict[str, Any]:
    truth_list = json.loads((data_dir / "bills_metadata.json").read_text(encoding="utf-8"))
    truth_by_filename = {b["pdf_filename"]: b for b in truth_list}
    records = json.loads(preds_path.read_text(encoding="utf-8"))
    return evaluate_predictions(records, truth_by_filename)


def test_golden_validators_seed42_rules_only() -> None:
    expected = _load_expected()["validators_seed42_rules_only"]
    data_dir = REPO_ROOT / "data_gen" / "output"
    gt_data = json.loads((data_dir / "ground_truth.json").read_text(encoding="utf-8"))
    meta = gt_data["metadata"]
    clean_ids = set(meta.get("clean_bill_ids", []))
    cfg = ValidatorConfig(
        shop_state_code=str(meta.get("shop_state_code", SHOP_STATE_CODE)),
        as_of_date=date.fromisoformat(meta["as_of_date"]) if "as_of_date" in meta else AS_OF_DATE,
    )

    inputs = load_inputs(data_dir / "bills_metadata.json", data_dir)
    findings = run_all_validators(
        inputs["bills"],
        inputs["ledger_entries"],
        inputs["payments"],
        inputs["gstr2b_entries"],
        inputs["suppliers"],
        cfg,
    )
    res = evaluate_findings(findings, gt_data, clean_ids)

    tot_tp = sum(res["per_type"][etype]["tp"] for etype in EVALUATED_ERROR_TYPES)
    tot_fp = sum(res["per_type"][etype]["fp"] for etype in EVALUATED_ERROR_TYPES)
    tot_fn = sum(res["per_type"][etype]["fn"] for etype in EVALUATED_ERROR_TYPES)

    assert tot_tp == expected["total"]["tp"]
    assert tot_fp == expected["total"]["fp"]
    assert tot_fn == expected["total"]["fn"]
    assert len(res["clean_false_alarms"]) == expected["clean_false_alarms"]

    for etype in EVALUATED_ERROR_TYPES:
        actual_m = res["per_type"][etype]
        exp_m = expected["per_type"][etype]
        assert (actual_m["tp"], actual_m["fp"], actual_m["fn"]) == (
            exp_m["tp"],
            exp_m["fp"],
            exp_m["fn"],
        ), f"Mismatch for {etype}: got {actual_m}, expected {exp_m}"


def test_golden_extraction_seed42_round2() -> None:
    expected = _load_expected()["extraction_seed42_round2"]
    summary = _score_saved_extraction(
        REPO_ROOT / "data_gen" / "output",
        REPO_ROOT / "extraction" / "output" / "round2" / "extracted_image.json",
    )

    assert summary["stats"]["count"] == expected["count"]
    assert len(summary["mismatches"]) == expected["wrong_fields"]

    for field_name, _ in FIELDS_TO_EVAL:
        actual_f = summary["overall"][field_name]
        exp_f = expected["overall"][field_name]
        assert (actual_f["correct"], actual_f["total"]) == (
            exp_f["correct"],
            exp_f["total"],
        ), f"Mismatch for {field_name}: got {actual_f}, expected {exp_f}"


def test_golden_extraction_seed7_heldout() -> None:
    expected = _load_expected()["extraction_seed7_heldout"]
    summary = _score_saved_extraction(
        REPO_ROOT / "data_gen" / "output_heldout",
        REPO_ROOT / "extraction" / "output_heldout" / "extracted_image.json",
    )

    assert summary["stats"]["count"] == expected["count"]
    assert len(summary["mismatches"]) == expected["wrong_fields"]

    for field_name, _ in FIELDS_TO_EVAL:
        actual_f = summary["overall"][field_name]
        exp_f = expected["overall"][field_name]
        assert (actual_f["correct"], actual_f["total"]) == (
            exp_f["correct"],
            exp_f["total"],
        ), f"Mismatch for {field_name}: got {actual_f}, expected {exp_f}"
