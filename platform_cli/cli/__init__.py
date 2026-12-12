"""CLI 壳：把内核能力包装成命令行界面。

本包是**唯一的**终端交互层（argparse、``input()``、``print``、进度条都在这里）。
内核位于 :mod:`platform_cli.core`，不依赖本包；新增 GUI/HTTP 等壳时无需改动内核。
"""

from platform_cli.cli.main import (
    __version__,
    apply_args,
    bilibili_use,
    build_parser,
    dispatch,
    log_target,
    write_logs,
)

__all__ = [
    "__version__",
    "apply_args",
    "bilibili_use",
    "build_parser",
    "dispatch",
    "log_target",
    "write_logs",
]
