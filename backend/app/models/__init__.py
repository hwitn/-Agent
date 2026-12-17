"""SQLAlchemy ORM 模型包（仅数据结构，无业务逻辑）。

本包采用「目录自动发现」模式：本目录下任意新增的 ``*.py`` 模型文件会被自动
导入并注册到 ``app.db.base.Base.metadata``，无需手动维护 import 列表。这样
Dev_A / Dev_B 并行新增模型文件时不会在本文件产生合并冲突。

约定：
- 模型文件直接放在本包根目录（如 ``models/auth.py``），不建子包；
- 每个模型类必须继承 ``app.db.base.Base``，模块导入即注册到 metadata；
- 新增文件后跑 ``alembic revision --autogenerate`` 即可生成迁移；
- ``migrations/env.py`` 依赖 ``import app.models`` 的 side-effect 注册模型，
  故本包导入时必须完成自动发现（见下方模块级调用）。
"""

from __future__ import annotations

import importlib
import pkgutil
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from types import ModuleType


def _discover_and_import() -> list[str]:
    """自动发现并导入本包下所有非 ``__init__`` 的模块（side-effect 注册模型）。

    返回被导入的模块全限定名列表，仅用于调试与显式记录；不影响注册行为。
    """
    imported: list[str] = []
    for module_info in pkgutil.iter_modules(__path__):
        name = module_info.name
        if name == "__init__":
            continue
        module: ModuleType = importlib.import_module(f"{__name__}.{name}")
        imported.append(module.__name__)
    return imported


# 导入本包即触发自动发现（Alembic 的 `import app.models` 依赖此 side-effect）
__all__ = _discover_and_import()
