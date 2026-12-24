"""File storage abstraction so local disk can be swapped for cloud object storage."""

from abc import ABC, abstractmethod
from pathlib import Path
import uuid


class FileStorage(ABC):
    """Minimal interface for saving and resolving uploaded bill files."""

    @abstractmethod
    def save(self, data: bytes, extension: str) -> str:
        """Persist bytes under a generated name and return the stored key/filename."""

    @abstractmethod
    def resolve(self, stored_name: str) -> Path:
        """Return a local filesystem Path for the stored file."""


class LocalFileStorage(FileStorage):
    """Local filesystem implementation storing uploads under random UUID filenames."""

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir

    def save(self, data: bytes, extension: str) -> str:
        clean_ext = extension.lstrip(".").lower()
        stored_name = f"{uuid.uuid4().hex}.{clean_ext}"
        self.base_dir.mkdir(parents=True, exist_ok=True)
        target = self.base_dir / stored_name
        target.write_bytes(data)
        return stored_name

    def resolve(self, stored_name: str) -> Path:
        return self.base_dir / stored_name
