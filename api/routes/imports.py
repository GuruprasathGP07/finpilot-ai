"""Shop-scoped CSV import endpoints (templates, preview, confirm) for ledger, payments, GSTR-2B."""

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import PlainTextResponse

from api.auth.deps import require_active_user
from api.db.models import UserRow
from api.db.tenant import TenantRepository, get_tenant_repo
from api.schemas import CsvImportConfirmOut, CsvImportPreviewOut
from api.services.imports import (
    ImportKind,
    confirm_csv_import,
    preview_csv_import,
    render_csv_template,
)
from api.settings import get_settings

router = APIRouter(prefix="/imports", tags=["imports"], dependencies=[Depends(require_active_user)])


@router.get("/templates/{kind}")
def download_template(kind: ImportKind) -> PlainTextResponse:
    """Download a documented CSV template for ledger, payments, or gstr2b."""
    csv_text = render_csv_template(kind)
    return PlainTextResponse(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{kind}_template.csv"'},
    )


@router.post("/{kind}/preview", response_model=CsvImportPreviewOut)
async def preview_import(
    kind: ImportKind,
    file: UploadFile = File(...),
    repo: TenantRepository = Depends(get_tenant_repo),
) -> CsvImportPreviewOut:
    """Validate rows and detect duplicates without persisting anything."""
    settings = get_settings()
    data = await file.read(settings.max_upload_bytes + 1)
    result = preview_csv_import(repo, kind, data)
    return CsvImportPreviewOut.model_validate(result)


@router.post("/{kind}/confirm", response_model=CsvImportConfirmOut)
async def confirm_import(
    kind: ImportKind,
    file: UploadFile = File(...),
    user: UserRow = Depends(require_active_user),
    repo: TenantRepository = Depends(get_tenant_repo),
) -> CsvImportConfirmOut:
    """Insert valid non-duplicate rows into the authenticated user's shop and skip duplicates."""
    settings = get_settings()
    data = await file.read(settings.max_upload_bytes + 1)
    result = confirm_csv_import(repo, user.id, kind, data)
    return CsvImportConfirmOut.model_validate(result)
