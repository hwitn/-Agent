"""存储适配器抽象：业务层通过此接口存取文件，不直接写本地路径。

默认实现为本地文件系统（storage/）；商业级后期可替换为 OSS/S3 实现，
业务代码无需改动（见架构设计 3.5）。
"""

from __future__ import annotations

import abc
from pathlib import Path

from app.core.config import settings


class StorageAdapter(abc.ABC):
    """存储适配器接口。"""

    @abc.abstractmethod
    async def save(self, key: str, data: bytes) -> str:
        """保存文件，返回可定位的引用 key。"""

    @abc.abstractmethod
    async def load(self, key: str) -> bytes:
        """按 key 读取文件内容。"""

    @abc.abstractmethod
    async def exists(self, key: str) -> bool:
        """文件是否存在。"""


class LocalStorageAdapter(StorageAdapter):
    """本地文件系统默认实现。key 为相对 storage_root 的路径。"""

    def __init__(self, root: str | None = None) -> None:
        self._root = Path(root or settings.storage_root)
        self._root.mkdir(parents=True, exist_ok=True)

    def _full_path(self, key: str) -> Path:
        # 防止路径穿越：规范化后必须仍在 root 内
        target = (self._root / key).resolve()
        root_resolved = self._root.resolve()
        if not str(target).startswith(str(root_resolved)):
            raise ValueError("invalid storage key")
        return target

    async def save(self, key: str, data: bytes) -> str:
        path = self._full_path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return key

    async def load(self, key: str) -> bytes:
        return self._full_path(key).read_bytes()

    async def exists(self, key: str) -> bool:
        return self._full_path(key).exists()


def get_storage_adapter() -> StorageAdapter:
    """获取默认存储适配器（单例由调用方缓存）。"""
    return LocalStorageAdapter()
