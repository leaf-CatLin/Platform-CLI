"""CLI 壳：平台动作注册表与各动作的终端实现。

每个动作只做三件事：从 :class:`CliContext` 取参数 → 调用内核 → 把结果交给
:mod:`platform_cli.cli.output` 呈现。业务逻辑一律不写在这里。
"""

from __future__ import annotations

import pathlib
import sys
from collections.abc import Callable
from dataclasses import dataclass, field

from platform_cli import errors as core_errors

from . import output
from .progress import NullProgress, ProgressBar


@dataclass
class CliContext:
    """一次 CLI 调用的全部输入（由 :mod:`platform_cli.cli.main` 填充）。"""

    platform: str = ""
    action: str = ""
    output: str = ""
    login: str = ""
    url: str = ""
    cookies: dict = field(default_factory=dict)
    show_progress: bool = True


#: 动作处理函数签名：接收上下文，返回进程退出码
ActionHandler = Callable[[CliContext], int]

#: 退出码（供脚本判断失败原因）
EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_DEPENDENCY = 3
EXIT_AUTH = 4


def _require_login(ctx: CliContext) -> bool:
    """检查是否已登录；未登录时给出与旧版一致的提示。"""
    if not isinstance(ctx.cookies, dict) or not ctx.cookies:
        output.print_line("请携带-l/--login <file/cookies>登录")
        return False
    return True


def _progress_ui(ctx: CliContext):
    """按 ``--no-progress`` 选择进度呈现方式。"""
    return ProgressBar() if ctx.show_progress else NullProgress()


def bilibili_get_user_info(ctx: CliContext) -> int:
    """GetUserInfo：查看当前登录用户信息（nav 接口）。"""
    from platform_cli.core.bilibili import user

    if not _require_login(ctx):
        return EXIT_AUTH

    info = user.get_user_info(ctx.cookies)
    if info is None:
        return EXIT_ERROR

    from platform_cli.logs import log

    log(f"GetUserInfo: {info.uname} (UID {info.mid})")
    output.print_user_info(info)
    if ctx.output:
        output.export_user_info_json(ctx.output, info)
        log(f"已导出用户信息到 {ctx.output}")
    return EXIT_OK


def bilibili_download_user_info(ctx: CliContext) -> int:
    """DownloadUserInfo：登录后交互式导出 cookies（txt 或加密 ZIP）。"""
    from platform_cli.core.cookies import export_zip, write_txt
    from platform_cli.logs import log

    if not _require_login(ctx):
        return EXIT_AUTH

    output.print_block(
        "请选择您的导出方式:\n\t1.cookies.txt导出\n\t2.自定义ZIP导出(安全，但也仅有本软件可加载)"
    )
    choice = input("请选择(1/2):")
    while choice not in ["1", "2"]:
        choice = input("输入非法,请重新输入(1/2):")

    if not ctx.output:
        output.print_line("请用-o/--output 指定导出路径")
        return EXIT_USAGE

    if choice == "1":
        write_txt(ctx.output, ctx.cookies)
        log(f"已导出 cookies.txt 到 {ctx.output}")
        return EXIT_OK

    password = input("请输入ZIP密码(留空不加密):")
    path = export_zip(ctx.output, ctx.cookies, password=password or None)
    log(f"已导出加密 ZIP 到 {path}")
    return EXIT_OK


def bilibili_download_video(ctx: CliContext) -> int:
    """DownloadVideo：下载音视频并合并为 mp4，实时显示进度。"""
    from platform_cli.core.bilibili.video import download_video

    progress = _progress_ui(ctx)
    # 优先使用随程序分发的 ffmpeg（与历史行为一致），再回落到系统 PATH
    program_dir = str(pathlib.Path(sys.argv[0]).resolve().parent)
    try:
        result = download_video(
            ctx.url,
            ctx.output,
            cookies=ctx.cookies,
            on_progress=progress,
            ffmpeg_dirs=[program_dir],
        )
    except core_errors.InputError as exc:
        progress.finish()
        output.warn(f"输入有误: {exc}")
        return EXIT_USAGE
    except core_errors.DependencyError as exc:
        progress.finish()
        output.warn(f"缺少依赖: {exc}")
        return EXIT_DEPENDENCY
    except core_errors.DownloadError as exc:
        progress.finish()
        output.warn(f"下载失败（阶段 {exc.stage or '未知'}）: {exc}")
        return EXIT_ERROR
    except core_errors.MergeError as exc:
        progress.finish()
        output.warn(f"合并失败: {exc}")
        return EXIT_ERROR
    progress.finish()
    output.print_line(f"已输出: {result.output_path}")
    return EXIT_OK


#: 平台 → 动作注册表（新增平台时在此登记）
ACTIONS: dict[str, dict[str, ActionHandler]] = {
    "BILIBILI": {
        "GetUserInfo": bilibili_get_user_info,
        "DownloadUserInfo": bilibili_download_user_info,
        "DownloadVideo": bilibili_download_video,
    }
}


def supported_platforms() -> list[str]:
    """返回已注册的平台名列表。"""
    return list(ACTIONS.keys())


def actions_for(platform: str) -> dict[str, ActionHandler]:
    """返回指定平台的动作表（平台未知时返回空表）。"""
    return ACTIONS.get(platform.upper(), {})
