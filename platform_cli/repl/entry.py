"""交互式壳的进程入口。

分成独立模块是为了让 :mod:`platform_cli.repl` 可以被安全导入：
导入包时不启动循环，只有显式调用 :func:`main` 才进入交互。
"""

from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    """
    交互式壳入口。

    - 无参数：进入交互模式
    - 有参数：转交命令行壳，保持 ``platform-cli bilibili -a ...`` 原样可用

    :param argv: 参数列表（默认取 ``sys.argv[1:]``）
    :return: 进程退出码
    """
    args = sys.argv[1:] if argv is None else list(argv)
    if args:
        from platform_cli.cli.main import main as cli_main

        return cli_main(args)

    from platform_cli.repl.session import run

    return run()


__all__ = ["main"]
