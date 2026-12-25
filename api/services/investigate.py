"""Service that runs Stage 3 deterministic validators for a single shop and upserts findings."""

from collections import Counter
from typing import Any

from api.db.models import FindingRow
from api.db.tenant import TenantRepository
from validators.checks import run_all_validators
from validators.models import ValidatorConfig


def make_record_ids_key(record_ids: list[str]) -> str:
    """Create the canonical unique key component from sorted record IDs."""
    return ",".join(sorted(record_ids))


def run_investigation(
    repo: TenantRepository,
    config: ValidatorConfig | None = None,
) -> dict[str, Any]:
    """Run all plain-Python validators for repo.shop_id and upsert findings.

    Never resets the status or decided_at of a finding that was already approved or rejected.
    """
    cfg = config or repo.validator_config()
    inputs = repo.load_validation_inputs()
    findings = run_all_validators(
        bills=inputs["bills"],
        ledger_entries=inputs["ledger_entries"],
        payments=inputs["payments"],
        gstr2b_entries=inputs["gstr2b_entries"],
        suppliers=inputs["suppliers"],
        config=cfg,
    )

    counts_by_type: Counter[str] = Counter()
    new_count = 0

    for finding in findings:
        sorted_ids = sorted(finding.record_ids)
        rec_key = make_record_ids_key(sorted_ids)
        evidence_payload = {
            "summary": finding.evidence,
            "values_compared": finding.values_compared,
        }
        counts_by_type[finding.error_type] += 1

        existing = repo.session.scalar(
            repo.select_findings().where(
                FindingRow.error_type == finding.error_type,
                FindingRow.record_ids_key == rec_key,
            )
        )
        if existing is not None:
            existing.record_ids = sorted_ids
            existing.evidence = evidence_payload
        else:
            repo.session.add(
                FindingRow(
                    shop_id=repo.shop_id,
                    error_type=finding.error_type,
                    record_ids=sorted_ids,
                    record_ids_key=rec_key,
                    evidence=evidence_payload,
                    status="open",
                    decided_at=None,
                )
            )
            new_count += 1

    repo.session.commit()
    return {
        "total_findings": len(findings),
        "new_findings": new_count,
        "counts_by_type": dict(sorted(counts_by_type.items())),
    }
