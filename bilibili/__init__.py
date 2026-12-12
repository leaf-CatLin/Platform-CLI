"""兼容 shim：旧 ``bilibili`` 包。

实现已迁至 :mod:`platform_cli.core.bilibili`，此处转发以保持旧导入可用。
新代码请使用 ``from platform_cli.core.bilibili import login, user, video``。

.. note::
    保留 ``import bilibili.GetVideo as Getvido`` 的写法（而非直接转发内核模块），
    这样 ``bilibili.GetVideo`` 这个子模块属性与历史行为保持一致。
"""

import bilibili.GetVideo as Getvido
from platform_cli.core.bilibili import login, user

__all__ = ["Getvido", "login", "user"]
