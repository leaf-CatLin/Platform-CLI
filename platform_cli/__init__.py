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
    return login.Auto(source, password)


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
) -> None:
    """
    下载 bilibili 视频并合并为 mp4。

    .. note::
        进度回调（``on_progress``）与结构化 :class:`DownloadResult` 返回值将在
        下一阶段（PR2）接入；当前签名已预留该参数，传入会被忽略。

    :param source: BV 号 / 视频链接 / b23.tv 短链
    :param output: 输出 mp4 路径
    :param cookies: 可选登录 cookies
    :param on_progress: 预留的进度回调（PR2 生效）
    """
    video.main(source, output, cookies)


def export_cookies_txt(path: str, cookies: dict) -> str:
    """导出 cookies 为 Mozilla/Netscape 文本。"""
    return write_txt(path, cookies)


def export_cookies_zip(path: str, cookies: dict, password: str | None = None) -> str:
    """导出 cookies 为自定义（可选加密）ZIP。"""
    return export_zip(path, cookies, password=password)
