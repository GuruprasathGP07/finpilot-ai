"""Deterministic number verification check for LLM-generated reports."""

import re
from typing import Any

LIST_MARKER_RE = re.compile(r"(?m)^\s*[1-5][.)]\s+")
CITATION_MARKER_RE = re.compile(r"\[[1-5]\]")
NUMBER_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_])(?:\d{1,3}(?:,\d{2,3})+|\d+)(?:\.\d+)?(?![A-Za-z0-9_])")
RAW_NUMBER_RE = re.compile(r"(?:\d{1,3}(?:,\d{2,3})+|\d+)(?:\.\d+)?")


def _parse_num(token: str) -> float | None:
    try:
        return float(token.replace(",", ""))
    except ValueError:
        return None


def extract_numbers_from_evidence(evidence: Any) -> set[float]:
    """Recursively collect all numeric values appearing in the evidence JSON."""
    nums: set[float] = set()

    def _walk(obj: Any) -> None:
        if isinstance(obj, bool) or obj is None:
            return
        if isinstance(obj, (int, float)):
            nums.add(float(obj))
            nums.add(round(float(obj), 2))
            return
        if isinstance(obj, str):
            for match in RAW_NUMBER_RE.finditer(obj):
                parsed = _parse_num(match.group(0))
                if parsed is not None:
                    nums.add(parsed)
                    nums.add(round(parsed, 2))
            return
        if isinstance(obj, dict):
            for v in obj.values():
                _walk(v)
            return
        if isinstance(obj, (list, tuple, set)):
            for item in obj:
                _walk(item)

    _walk(evidence)
    return nums


def extract_numbers_from_report(report: str) -> list[str]:
    """Extract numeric tokens from a report, ignoring 1-5 list markers and [1]-[5] citations."""
    cleaned = LIST_MARKER_RE.sub("", report)
    cleaned = CITATION_MARKER_RE.sub("", cleaned)
    return [m.group(0) for m in NUMBER_TOKEN_RE.finditer(cleaned)]


def find_unverified_numbers(report: str, evidence: Any, tolerance: float = 0.01) -> list[str]:
    """Return every number in report that does not match any number in evidence."""
    evidence_nums = extract_numbers_from_evidence(evidence)
    report_tokens = extract_numbers_from_report(report)

    unverified: list[str] = []
    for tok in report_tokens:
        val = _parse_num(tok)
        if val is None:
            continue
        if not any(abs(val - ev) <= tolerance for ev in evidence_nums):
            unverified.append(tok)
    return unverified
