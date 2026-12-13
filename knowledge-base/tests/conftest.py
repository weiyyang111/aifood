"""pytest 路径引导：让 tests 可直接从 knowledge-base 根目录运行（Windows 中文路径兼容）。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

KB_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = KB_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

# 兼容受限 Windows 沙箱：部分环境下以 mode=0o700 创建临时目录后无法删除，
# 导致 pytest 的 tmp_path 工厂在清理轮转目录时失败。这里在测试进程内统一放宽 mode。
_ORIG_MKDIR = os.mkdir


def _sandbox_safe_mkdir(path, mode=0o777, *, dir_fd=None):  # pragma: no cover - 环境兼容垫片
    if dir_fd is not None:
        return _ORIG_MKDIR(path, 0o777, dir_fd=dir_fd)
    return _ORIG_MKDIR(path, 0o777)


os.mkdir = _sandbox_safe_mkdir
