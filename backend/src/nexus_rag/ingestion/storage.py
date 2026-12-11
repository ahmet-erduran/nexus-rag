"""Storage for original files, addressed by generated keys rather than user filenames."""

import asyncio
import re
import uuid
from pathlib import Path
from typing import Protocol

from nexus_rag.errors import NotFoundError

_KEY = re.compile(r"^[0-9a-f]{2}/[0-9a-f]{32}$")


class FileStorage(Protocol):
    async def save(self, data: bytes) -> str: ...
    async def load(self, key: str) -> bytes: ...
    async def delete(self, key: str) -> None: ...


class LocalFileStorage:
    def __init__(self, root: Path) -> None:
        self._root = root.resolve()

    def _path(self, key: str) -> Path:
        if not _KEY.match(key):
            raise ValueError("malformed storage key")
        return self._root / key

    async def save(self, data: bytes) -> str:
        name = uuid.uuid4().hex
        key = f"{name[:2]}/{name}"
        await asyncio.to_thread(self._write, self._path(key), data)
        return key

    @staticmethod
    def _write(path: Path, data: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_bytes(data)
        temporary.replace(path)

    async def load(self, key: str) -> bytes:
        try:
            return await asyncio.to_thread(self._path(key).read_bytes)
        except FileNotFoundError as exc:
            raise NotFoundError("The stored file is missing") from exc

    async def delete(self, key: str) -> None:
        path = self._path(key)
        await asyncio.to_thread(path.unlink, missing_ok=True)
