"""兼容 shim：旧 ``bilibili.GetVideo`` 模块。

实现已迁至 :mod:`platform_cli.core.bilibili.video`，此处仅转发。
新代码请使用 ``from platform_cli.core.bilibili import video``，并优先调用
``video.download_video(...)``（带进度回调与结构化返回）。
"""

from platform_cli.core.bilibili.video import (  # noqa: F401
    CHUNK_SIZE,
    DownloadM4SFile,
    GetM4sFileUrl,
    GetM4sFileUrlCandidates,
    MergeFile,
    _content_length,
    _url_to_bvid,
    download_m4s,
    download_video,
    find_ffmpeg,
    main,
    merge_file,
    resolve_bvid,
    session,
)

__all__ = [
    "CHUNK_SIZE",
    "DownloadM4SFile",
    "GetM4sFileUrl",
    "GetM4sFileUrlCandidates",
    "MergeFile",
    "download_m4s",
    "download_video",
    "find_ffmpeg",
    "main",
    "merge_file",
    "resolve_bvid",
]
