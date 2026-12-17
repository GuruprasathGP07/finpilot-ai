"""Deterministic plain-Python post-processing for extracted bill fields (Round 2)."""

import copy
import logging
import re
from typing import Any

from data_gen.gstin import GSTIN_PATTERN, is_valid_gstin

logger = logging.getLogger("finpilot.extraction.postprocess")

DIGIT_POSITIONS = {0, 1, 7, 8, 9, 10}
LETTER_POSITIONS = {2, 3, 4, 5, 6, 11, 13}

TO_DIGIT = {"O": "0", "Q": "0", "I": "1", "L": "1", "S": "5", "B": "8"}
TO_LETTER = {"0": "O", "1": "I", "5": "S", "8": "B"}
AMBIGUOUS_SWAPS = {"O": "0", "0": "O", "I": "1", "1": "I", "S": "5", "5": "S", "B": "8", "8": "B"}


def repair_gstin(raw_gstin: str | None) -> tuple[str | None, bool]:
    """Repair OCR look-alike characters by position only when checksum becomes valid.

    Returns (repaired_gstin_or_raw, was_repaired).
    """
    if not raw_gstin:
        return raw_gstin, False

    cleaned = re.sub(r"\s+", "", raw_gstin.strip().upper())
    if len(cleaned) != 15:
        return raw_gstin, False

    if is_valid_gstin(cleaned):
        return cleaned, False

    chars = list(cleaned)
    for idx, ch in enumerate(chars):
        if idx in DIGIT_POSITIONS and ch in TO_DIGIT:
            chars[idx] = TO_DIGIT[ch]
        elif idx in LETTER_POSITIONS and ch in TO_LETTER:
            chars[idx] = TO_LETTER[ch]
        elif idx == 13 and ch != "Z":
            chars[idx] = "Z"

    candidate = "".join(chars)
    if GSTIN_PATTERN.match(candidate) and is_valid_gstin(candidate):
        return candidate, True

    # Try single look-alike swap at alphanumeric positions (12 or 14) only if checksum becomes valid
    for pos in (12, 14):
        ch = candidate[pos]
        if ch in AMBIGUOUS_SWAPS:
            alt = candidate[:pos] + AMBIGUOUS_SWAPS[ch] + candidate[pos + 1 :]
            if GSTIN_PATTERN.match(alt) and is_valid_gstin(alt):
                return alt, True

    return raw_gstin, False


def postprocess_record(record: dict[str, Any]) -> dict[str, Any]:
    """Apply Round 2 plain-Python repairs to a BillExtractionRecord dict without mutating input."""
    out = copy.deepcopy(record)
    ext = out["extracted"]
    derived_fields: list[str] = []

    # c) Strip leading "#" from invoice numbers
    inv_obj = ext.get("invoice_number", {})
    raw_inv = inv_obj.get("value")
    if isinstance(raw_inv, str) and raw_inv.lstrip().startswith("#"):
        stripped = raw_inv.lstrip().lstrip("#").strip()
        out["invoice_number_raw"] = raw_inv
        inv_obj["value"] = stripped
        logger.info("bill=%s stripped_invoice_hash raw=%r new=%r", out.get("bill_id"), raw_inv, stripped)

    # a) GSTIN look-alike repair (keep raw and repaired as separate fields)
    gstin_obj = ext.get("supplier_gstin", {})
    raw_gstin = gstin_obj.get("value")
    out["supplier_gstin_raw"] = raw_gstin
    repaired_gstin, was_repaired = repair_gstin(raw_gstin)
    out["supplier_gstin_repaired"] = repaired_gstin
    out["gstin_repaired"] = was_repaired
    if was_repaired:
        gstin_obj["value"] = repaired_gstin
        logger.info("bill=%s gstin_repaired raw=%r repaired=%r", out.get("bill_id"), raw_gstin, repaired_gstin)

    # b) Tax reconciliation: if a tax field is None and subtotal + other taxes == grand_total, set to 0.0
    sub = ext.get("subtotal", {}).get("value")
    gt = ext.get("grand_total", {}).get("value")
    if sub is not None and gt is not None:
        tax_keys = ("cgst_total", "sgst_total", "igst_total")
        null_keys = [k for k in tax_keys if ext.get(k, {}).get("value") is None]
        if null_keys:
            other_tax_sum = sum(
                float(ext[k]["value"]) for k in tax_keys if ext.get(k, {}).get("value") is not None
            )
            if abs((float(sub) + other_tax_sum) - float(gt)) <= 0.05:
                for k in null_keys:
                    ext[k]["value"] = 0.0
                    ext[k]["derived"] = True
                    derived_fields.append(k)
                logger.info("bill=%s tax_reconciled derived=%s", out.get("bill_id"), derived_fields)

    out["derived_fields"] = derived_fields
    return out


def postprocess_batch(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Apply Round 2 post-processing to a list of extraction records."""
    return [postprocess_record(r) for r in records]
