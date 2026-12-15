"""高层门面：给非 CLI 调用方（GUI / HTTP / 第三方脚本）的一站式入口。

门面把内核各模块的细碎调用组合成「一个动作一个函数」。需要更细粒度控制时，
可直接使用 :mod:`platform_cli.core` 下的模块。

当前已稳定提供：

- 登录：:func:`login_auto`
- 用户信息：:func:`get_user_info`
- 视频下载：:func:`download_video`（带进度回调）
- cookies 导出：:func:`export_cookies_txt` / :func:`export_cookies_zip`
- 代理模式：:func:`set_proxy_mode`
"""

from __future__ import annotations

from platform_cli.core import net
from platform_cli.core.bilibili import login, user, video
from platform_cli.core.cookies import (
    build_zip,
    export_zip,
    manifest_json,
    to_mozilla_text,
    write_txt,
)
from platform_cli.events import (
    DownloadResult,
    LogCallback,
    LogEntry,
    ProgressCallback,
    ProgressEvent,
)
from platform_cli.logs import entries as log_entries

__all__ = [
    "DownloadResult",
    "LogCallback",
    "LogEntry",
    "ProgressCallback",
    "ProgressEvent",
    "ProxyMode",
    "build_zip",
    "download_video",
    "export_cookies_txt",
    "export_cookies_zip",
    "export_zip",
    "get_user_info",
    "log_entries",
    "login_auto",
    "manifest_json",
    "set_proxy_mode",
    "to_mozilla_text",
    "write_txt",
]

# 便捷转发（避免调用方 import 多个模块）
ProxyMode = net.ProxyMode


def set_proxy_mode(mode: str) -> None:
    """设置全局共享会话的代理模式（auto / auto_with_proxy / no_proxy）。"""
    net.session.set_proxy_mode(mode)


def login_auto(source: str | dict, password: str | None = None) -> dict:
    """
    自动识别凭证并登录（cookies.txt / json / zip / har / dict / JSON 字符串）。

    :param source: 凭证来源（路径 / dict / JSON 文本）
    :param password: ZIP 密码（可选）
    :return: cookies 字典；失败返回 ``{}``
    """
    return login.auto(source, password)


def get_user_info(cookies: dict):
    """
    拉取当前登录用户信息。

    :param cookies: cookies 字典
    :return: :class:`~platform_cli.core.bilibili.user.UserInfo`；失败返回 None
    """
    return user.get_user_info(cookies)


def download_video(
    source: str,
    output: str,
    *,
    cookies: dict | None = None,
    on_progress: ProgressCallback | None = None,
    keep_temp: bool = True,
    temp_dir: str | None = None,
    ffmpeg: str | None = None,
    ffmpeg_dirs: list[str] | None = None,
) -> DownloadResult:
    """
    下载 bilibili 视频并合并为 mp4，实时透传进度。

    失败时抛出结构化异常（见 :mod:`platform_cli.errors`），便于 GUI / HTTP 等
    调用方按类型分别处理。

    :param source: BV 号 / 视频链接 / b23.tv 短链
    :param output: 输出 mp4 路径
    :param cookies: 可选登录 cookies（解锁更高清晰度）
    :param on_progress: 进度回调，实时收到 resolving/downloading/merging/done
    :param keep_temp: 是否保留临时 m4s 分片（默认保留，便于排错）
    :param temp_dir: 自定义临时目录；默认为输出目录下的 ``~.tmp~``
    :param ffmpeg: 显式指定 ffmpeg 可执行文件
    :param ffmpeg_dirs: 额外搜索 ffmpeg 的目录（如自带 ffmpeg 的程序目录）
    :return: :class:`DownloadResult`
    :raises InputError: 无法识别 BV 号
    :raises DownloadError: 取流或下载失败
    :raises MergeError: 合并失败
    """
    return video.download_video(
        source,
        output,
        cookies=cookies,
        on_progress=on_progress,
        keep_temp=keep_temp,
        temp_dir=temp_dir,
        ffmpeg=ffmpeg,
        ffmpeg_dirs=ffmpeg_dirs,
    )


def export_cookies_txt(path: str, cookies: dict) -> str:
    """导出 cookies 为 Mozilla/Netscape 文本。"""
    return write_txt(path, cookies)


def export_cookies_zip(path: str, cookies: dict, password: str | None = None) -> str:
    """导出 cookies 为自定义（可选加密）ZIP。"""
    return export_zip(path, cookies, password=password)
