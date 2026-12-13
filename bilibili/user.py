"""兼容 shim：旧 ``bilibili.user`` 模块。

实现已迁至 :mod:`platform_cli.core.bilibili.user`，此处仅转发。
新代码请使用 ``from platform_cli.core.bilibili import user``。
"""

from platform_cli.core.bilibili.user import (  # noqa: F401
    NAV_FIELDS,
    UserInfo,
    _dig,
    get_user_info,
)

__all__ = ["NAV_FIELDS", "UserInfo", "get_user_info"]
