"""Bill upload validation, storage, extraction (cache + prompt v2 + postprocess), and audit."""

import hashlib
from io import BytesIO
import json
from pathlib import Path
import time
from typing import Any
import uuid

from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.db.adapters import suppliers_from_db
from api.db.models import BillRow, LineItemRow
from api.db.tenant import TenantRepository
from api.errors import APIError
from api.services.investigate import run_investigation
from api.services.loader import (
    extract_field_confidences,
    extract_item_confidences,
    is_possibly_misread,
)
from api.services.storage import FileStorage
from extraction.extractor import (
    PROMPT_VERSION,
    SYSTEM_PROMPT,
    USER_PROMPT,
    compute_cache_key,
    extract_bill,
)
from extraction.llm import BaseBillExtractorLLM
from extraction.models import BillExtractionRecord
from extraction.postprocess import postprocess_record
from validators.loader import normalize_bill_record


def detect_file_type(data: bytes) -> str | None:
    """Detect allowed upload type strictly from magic bytes (PNG, JPG, PDF)."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith(b"%PDF-"):
        return "pdf"
    return None


def _image_bytes_to_png(data: bytes, ext: str) -> bytes:
    if ext == "png":
        return data
    with Image.open(BytesIO(data)) as img:
        buf = BytesIO()
        img.convert("RGB").save(buf, format="PNG")
        return buf.getvalue()


def _extract_image_file(
    file_bytes: bytes,
    ext: str,
    llm: BaseBillExtractorLLM,
    cache_dir: Path,
    bill_id: str,
    stored_name: str,
) -> BillExtractionRecord:
    file_hash = hashlib.sha256(file_bytes).hexdigest()
    cache_key = compute_cache_key(file_bytes, "image", llm.model_name, PROMPT_VERSION)
    cache_file = cache_dir / f"{cache_key}.json"

    if cache_file.exists():
        cached = json.loads(cache_file.read_text(encoding="utf-8"))
        record = BillExtractionRecord.model_validate(cached)
        record.from_cache = True
        record.bill_id = bill_id
        record.pdf_filename = stored_name
        return record

    png_bytes = _image_bytes_to_png(file_bytes, ext)
    t0 = time.perf_counter()
    llm_resp = llm.extract_from_images([png_bytes], SYSTEM_PROMPT, USER_PROMPT)
    latency_s = round(time.perf_counter() - t0, 3)

    record = BillExtractionRecord(
        bill_id=bill_id,
        pdf_filename=stored_name,
        file_hash=file_hash,
        mode="image",
        model_name=llm.model_name,
        extracted=llm_resp.parsed,
        tokens_in=llm_resp.tokens_in,
        tokens_out=llm_resp.tokens_out,
        latency_s=latency_s,
        from_cache=False,
    )
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(record.model_dump_json(indent=2), encoding="utf-8")
    return record


def _extract_buyer_gstin(extracted: dict[str, Any]) -> str | None:
    obj = extracted.get("buyer_gstin")
    if isinstance(obj, dict):
        val = obj.get("value")
        return str(val).strip() if val is not None else None
    return str(obj).strip() if obj is not None else None


def process_bill_upload(
    repo: TenantRepository,
    user_id: int,
    file_bytes: bytes,
    storage: FileStorage,
    llm: BaseBillExtractorLLM,
    cache_dir: Path,
    max_upload_bytes: int,
) -> dict[str, Any]:
    """Validate, persist under uploads/<shop_id>/, extract, store, and re-validate an uploaded bill."""
    if not file_bytes:
        raise APIError(400, "empty_file", "Uploaded file is empty.")
    if len(file_bytes) > max_upload_bytes:
        raise APIError(
            413,
            "file_too_large",
            f"Uploaded file exceeds maximum allowed size of {max_upload_bytes} bytes.",
        )

    ext = detect_file_type(file_bytes)
    if ext is None:
        raise APIError(
            415,
            "unsupported_file_type",
            "Only valid PNG, JPG, or PDF files are accepted (checked by file signature).",
        )

    stored_key = storage.save(file_bytes, ext, shop_id=repo.shop_id)
    saved_path = storage.resolve(stored_key)
    bill_id = f"UPL-{uuid.uuid4().hex[:10].upper()}"

    if ext == "pdf":
        record = extract_bill(
            pdf_path=saved_path,
            llm=llm,
            mode="image",
            cache_dir=cache_dir,
            bill_id=bill_id,
            prompt_version=PROMPT_VERSION,
        )
    else:
        record = _extract_image_file(
            file_bytes=file_bytes,
            ext=ext,
            llm=llm,
            cache_dir=cache_dir,
            bill_id=bill_id,
            stored_name=stored_key,
        )

    postprocessed = postprocess_record(record.model_dump(mode="json"))
    sup_rows = repo.session.scalars(repo.select_suppliers()).all()
    suppliers = suppliers_from_db(sup_rows)
    norm = normalize_bill_record(postprocessed, suppliers=suppliers)
    ext_dict = postprocessed.get("extracted") or {}
    confs = extract_field_confidences(ext_dict)
    misread = is_possibly_misread(norm.supplier_gstin, confs)

    bill_row = BillRow(
        bill_id=bill_id,
        shop_id=repo.shop_id,
        source_file=f"uploads/{stored_key}",
        file_hash=record.file_hash,
        invoice_number=norm.invoice_number,
        bill_date=norm.bill_date,
        due_date=norm.due_date,
        supplier_id=norm.supplier_id,
        supplier_name=norm.supplier_name,
        supplier_gstin=norm.supplier_gstin,
        supplier_state_code=norm.supplier_state_code,
        buyer_gstin=_extract_buyer_gstin(ext_dict),
        subtotal=norm.subtotal,
        cgst_total=norm.cgst_total,
        sgst_total=norm.sgst_total,
        igst_total=norm.igst_total,
        tax_total=norm.tax_total,
        grand_total=norm.grand_total,
        confidences=confs,
        possibly_misread=misread,
        extraction_mode=record.mode,
        model_name=record.model_name,
        edit_history=[],
    )
    repo.session.add(bill_row)
    repo.session.flush()

    raw_items = ext_dict.get("items") or []
    for idx, item in enumerate(norm.items):
        raw_item = raw_items[idx] if idx < len(raw_items) and isinstance(raw_items[idx], dict) else {}
        repo.session.add(
            LineItemRow(
                shop_id=repo.shop_id,
                bill_id=bill_id,
                item_index=idx,
                description=item.description,
                hsn_code=item.hsn_code,
                quantity=item.quantity,
                unit_price=item.unit_price,
                taxable_value=item.taxable_value,
                gst_rate=item.gst_rate,
                cgst=item.cgst,
                sgst=item.sgst,
                igst=item.igst,
                line_total=item.line_total,
                confidences=extract_item_confidences(raw_item),
            )
        )

    repo.audit(user_id, "bill_uploaded", {"bill_id": bill_id, "source_file": bill_row.source_file})
    repo.session.commit()
    investigation = run_investigation(repo)
    repo.session.refresh(bill_row)

    flags = ["possibly_misread"] if misread else []
    return {
        "bill": bill_row,
        "flags": flags,
        "possibly_misread": misread,
        "from_cache": record.from_cache,
        "investigation": investigation,
    }
