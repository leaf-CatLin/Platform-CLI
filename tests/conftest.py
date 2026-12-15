"""pytest 配置：把仓库根目录加入 sys.path，并隔离日志落盘目录。

测试会跑「有 output 的动作」，壳会把日志落到 ``log/<产物名>.log``。若不隔离，
每次跑测试都会往仓库的 ``log/`` 里堆文件（虽被 gitignore，但污染工作区）。
这里把 ``LOG_DIR`` 指到 pytest 的临时目录，测试不再触碰仓库。
"""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture(autouse=True)
def _isolate_log_dir(tmp_path, monkeypatch):
    """把日志目录重定向到 tmp_path/log，避免测试写脏仓库。"""
    from platform_cli.cli import main as cli_main

    monkeypatch.setattr(cli_main, "LOG_DIR", tmp_path / "log")
