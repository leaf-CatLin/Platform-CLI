"""CLI 壳：把内核能力包装成命令行界面。

本包是**命令行**壳（argparse、``print``、进度条都在这里）；交互式壳见
:mod:`platform_cli.repl`，两者平级、共用 :mod:`platform_cli.cli.actions` 的动作注册表。
内核位于 :mod:`platform_cli.core`，不依赖任何壳；新增 GUI/HTTP 等壳时无需改动内核。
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
