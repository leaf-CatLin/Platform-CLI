"""程序入口（薄封装）。

真正的 CLI 实现位于 :mod:`platform_cli.cli`；本文件只保留历史入口名与
``platform-cli`` 控制台脚本所需的 ``main`` 函数，使
``python main.py ...``、``import main`` 与旧脚本继续可用。
"""

from __future__ import annotations

import sys

from platform_cli.cli.actions import (  # noqa: F401 - 兼容旧导入
    ACTIONS,
    CliContext,
    actions_for,
    supported_platforms,
)
from platform_cli.cli.main import (  # noqa: F401 - 兼容旧导入
    Help,
    __version__,
    apply_args,
    bilibili_use,
    build_parser,
    dispatch,
    log_target,
    write_logs,
)


def Bilibili_use(ctx: CliContext | None = None) -> int:
    """
    兼容旧入口：bilibili 平台分发。

    :param ctx: CLI 上下文；省略时按旧 ``RunTimeConfig`` 全局状态构造
    :return: 退出码
    """
    if ctx is None:
        import RunTimeConfig

        cfg = RunTimeConfig.RunTimeConfig
        ctx = CliContext(
            platform=cfg.platform,
            action=cfg.Action or "",
            output=cfg.output,
            login=cfg.login,
            url=cfg.url,
            cookies=cfg.cookies,
        )
    return bilibili_use(ctx)


def main(argv: list[str] | None = None) -> int:
    """
    进程入口：解析参数并执行，返回退出码。

    :param argv: 参数列表（默认取 ``sys.argv[1:]``）
    :return: 进程退出码（0 成功；1 业务失败；2 用法错误；3 缺依赖；4 未登录）
    """
    from platform_cli.cli.main import main as _main

    return _main(argv, use=Bilibili_use)


if __name__ == "__main__":
    sys.exit(main())
