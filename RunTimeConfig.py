"""兼容 shim：旧 ``RunTimeConfig`` 模块。

内核已不再依赖全局配置：业务函数改为显式接收参数，日志见
:mod:`platform_cli.logs`。此处保留 ``RunTimeConfig`` 类与 ``log`` / ``_log``
以兼容旧代码与历史脚本。
"""

from typing import ClassVar

from platform_cli.logs import _log, encoding, log  # noqa: F401


class RunTimeConfig:
    """旧版全局运行时配置（已废弃，仅兼容保留）。

    新代码请把配置作为参数显式传给内核函数，或使用 CLI 的 argparse 命名空间。
    """

    platform: str = ""
    Action: str = ""
    output: str = ""
    login: str = ""
    url: str = ""
    cookies: ClassVar[dict] = {}
    Download_log: bool = True
    Downloag_log_: bool = False


__all__ = ["RunTimeConfig", "encoding", "log"]
