"""兼容 shim：旧 ``bilibili.GetVideo`` 模块。

实现已迁至 :mod:`platform_cli.core.bilibili.video`，此处仅转发。
新代码请使用 ``from platform_cli.core.bilibili import video``。
"""

from platform_cli.core.bilibili.video import (  # noqa: F401
    DownloadM4SFile,
    GetM4sFileUrl,
    GetM4sFileUrlCandidates,
    MergeFile,
    _url_to_bvid,
    main,
    session,
)

__all__ = [
    "DownloadM4SFile",
    "GetM4sFileUrl",
    "GetM4sFileUrlCandidates",
    "MergeFile",
    "main",
]
