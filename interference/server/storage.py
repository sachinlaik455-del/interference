"""Private file storage. Paths are generated server-side; every read goes through authorization."""
import hashlib
import shutil
import uuid
from pathlib import Path

from .config import settings


def init_storage() -> None:
    settings.storage_dir.mkdir(parents=True, exist_ok=True)


def user_dir(user_id: str) -> Path:
    d = settings.storage_dir / user_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def save_file(user_id: str, data: bytes) -> tuple[str, str]:
    """Write bytes under a generated key; returns (rel_path, sha256)."""
    digest = hashlib.sha256(data).hexdigest()
    rel = f"{user_id}/{uuid.uuid4().hex}"
    path = user_dir(user_id) / rel.split("/", 1)[1]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return rel, digest


def read_file(rel_path: str) -> bytes:
    return resolve_path(rel_path).read_bytes()


def file_size(rel_path: str) -> int:
    p = resolve_path(rel_path)
    return p.stat().st_size if p.exists() else 0


def delete_file(rel_path: str) -> None:
    p = resolve_path(rel_path)
    if p.exists():
        p.unlink()


def resolve_path(rel_path: str) -> Path:
    """Reject anything that escapes the storage root (path traversal guard)."""
    root = settings.storage_dir.resolve()
    p = (root / rel_path).resolve()
    if p != root and root not in p.parents:
        raise ValueError("invalid storage path")
    return p


def user_storage_bytes(user_id: str) -> int:
    total = 0
    d = settings.storage_dir / user_id
    if d.exists():
        for f in d.iterdir():
            if f.is_file():
                total += f.stat().st_size
    return total


def delete_user_files(user_id: str) -> None:
    d = settings.storage_dir / user_id
    if d.exists():
        shutil.rmtree(d, ignore_errors=True)
