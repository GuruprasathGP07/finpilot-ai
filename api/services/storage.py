"""File storage abstraction saving uploaded bills under uploads/<shop_id>/."""

from abc import ABC, abstractmethod
from pathlib import Path
import uuid


class FileStorage(ABC):
    """Minimal interface for saving and resolving per-shop uploaded bill files."""

    @abstractmethod
    def save(self, data: bytes, extension: str, shop_id: int) -> str:
        """Persist bytes under uploads/<shop_id>/<random>.<ext> and return relative key '<shop_id>/<name>'."""

    @abstractmethod
    def resolve(self, stored_key: str) -> Path:
        """Return a safe local filesystem Path for the stored key."""


class LocalFileStorage(FileStorage):
    """Local filesystem implementation storing uploads under uploads/<shop_id>/<uuid>.<ext>."""

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir

    def save(self, data: bytes, extension: str, shop_id: int) -> str:
        clean_ext = extension.lstrip(".").lower()
        stored_name = f"{uuid.uuid4().hex}.{clean_ext}"
        shop_dir = self.base_dir / str(shop_id)
        shop_dir.mkdir(parents=True, exist_ok=True)
        target = shop_dir / stored_name
        target.write_bytes(data)
        return f"{shop_id}/{stored_name}"

    def resolve(self, stored_key: str) -> Path:
        cleaned = stored_key.lstrip("/")
        if cleaned.startswith("uploads/"):
            cleaned = cleaned[len("uploads/") :]
        base_resolved = self.base_dir.resolve()
        candidate = (base_resolved / cleaned).resolve()
        if base_resolved not in candidate.parents and candidate != base_resolved:
            raise ValueError("Unsafe storage path.")
        return candidate
