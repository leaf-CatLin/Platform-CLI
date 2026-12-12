"""兼容 shim：旧 ``session`` 模块。

业务实现已迁至 :mod:`platform_cli.core.net`，此处仅转发以保持旧导入可用。
新代码请直接使用 ``from platform_cli.core import net``。
"""

from platform_cli.core.net import (  # noqa: F401
    ProxyMode,
    Session,
    headers,
    proxy_pool,
    session,
    verify,
)

__all__ = [
    "ProxyMode",
    "Session",
    "headers",
    "proxy_pool",
    "session",
    "verify",
]
