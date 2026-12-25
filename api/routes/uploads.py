"""Shop-scoped bill upload route with injectable storage and extractor dependencies."""

from fastapi import APIRouter, Depends, File, UploadFile

from api.auth.deps import require_active_user
from api.db.models import UserRow
from api.db.tenant import TenantRepository, get_tenant_repo
from api.schemas import BillDetailOut, InvestigateOut, UploadBillOut
from api.services.storage import FileStorage, LocalFileStorage
from api.services.uploads import process_bill_upload
from api.settings import get_settings
from extraction.llm import BaseBillExtractorLLM, GeminiBillExtractorLLM

router = APIRouter(tags=["uploads"], dependencies=[Depends(require_active_user)])


def get_file_storage() -> FileStorage:
    """Dependency returning the configured FileStorage implementation."""
    settings = get_settings()
    return LocalFileStorage(settings.uploads_dir)


def get_bill_extractor_llm() -> BaseBillExtractorLLM:
    """Dependency returning the configured bill extraction LLM implementation."""
    return GeminiBillExtractorLLM()


@router.post("/bills/upload", response_model=UploadBillOut, status_code=201)
async def upload_bill(
    file: UploadFile = File(...),
    user: UserRow = Depends(require_active_user),
    repo: TenantRepository = Depends(get_tenant_repo),
    storage: FileStorage = Depends(get_file_storage),
    llm: BaseBillExtractorLLM = Depends(get_bill_extractor_llm),
) -> UploadBillOut:
    """Upload a PNG, JPG, or PDF supplier bill under uploads/<shop_id>/, extract, and re-run checks."""
    settings = get_settings()
    file_bytes = await file.read(settings.max_upload_bytes + 1)
    result = process_bill_upload(
        repo=repo,
        user_id=user.id,
        file_bytes=file_bytes,
        storage=storage,
        llm=llm,
        cache_dir=settings.extraction_cache_dir,
        max_upload_bytes=settings.max_upload_bytes,
    )
    return UploadBillOut(
        bill=BillDetailOut.model_validate(result["bill"]),
        flags=result["flags"],
        possibly_misread=result["possibly_misread"],
        from_cache=result["from_cache"],
        investigation=InvestigateOut.model_validate(result["investigation"]),
    )
