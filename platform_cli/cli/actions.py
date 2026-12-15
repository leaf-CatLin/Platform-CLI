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
    """一次调用的全部输入（由各壳填充：CLI 来自 argparse，REPL 来自交互收集）。"""

    platform: str = ""
    action: str = ""
    output: str = ""
    login: str = ""
    url: str = ""
    #: cookies 导出格式（``txt`` / ``zip``），仅 DownloadUserInfo 使用
    format: str = ""
    #: ZIP 密码（留空不加密），仅 ``format == "zip"`` 时生效
    password: str = ""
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
    """DownloadUserInfo：导出当前登录的 cookies（txt 或加密 ZIP）。

    导出方式由 ``ctx.format`` 决定（``txt`` / ``zip``），ZIP 密码取自
    ``ctx.password``。本函数不做任何交互——询问逻辑在壳的参数收集器里。
    """
    from platform_cli.core.cookies import export_zip, write_txt
    from platform_cli.logs import log

    if not _require_login(ctx):
        return EXIT_AUTH

    if not ctx.output:
        output.print_line("请用-o/--output 指定导出路径")
        return EXIT_USAGE

    fmt = (ctx.format or "txt").lower()
    if fmt == "txt":
        write_txt(ctx.output, ctx.cookies)
        log(f"已导出 cookies.txt 到 {ctx.output}")
        return EXIT_OK

    # 导出 ZIP 时补齐 .zip 后缀（沿用旧 CLI 的路径习惯，避免产物无扩展名）
    zip_path = ctx.output
    if not zip_path.lower().endswith(".zip"):
        zip_path += ".zip"
    path = export_zip(zip_path, ctx.cookies, password=ctx.password or None)
    log(f"已导出加密 ZIP 到 {path}")
    output.print_line(f"已导出: {path}")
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


#: 参数交互类型：普通文本 / 单选 / 密钥（输入时不回显）
KIND_TEXT = "text"
KIND_CHOICE = "choice"
KIND_SECRET = "secret"


@dataclass(frozen=True)
class ActionParam:
    """一个动作的参数规格（声明式描述，供各壳按需渲染）。

    只描述「这个动作需要哪些输入、该怎么问、可选值有哪些」，不含任何终端
    交互代码，因此命令行壳与 REPL 壳可以共用同一份规格。
    """

    #: 对应的 :class:`CliContext` 字段名
    name: str
    #: 交互式询问时的提示语（不含冒号）
    prompt: str
    #: 命令行别名，壳用于解析 ``-u/--url`` 这类内联写法
    options: tuple[str, ...] = ()
    #: 是否必填（必填项缺失时交互式壳会追问）
    required: bool = True
    #: 交互类型：``text`` / ``choice`` / ``secret``
    kind: str = KIND_TEXT
    #: 可选值及说明 ``(value, 说明)``，仅 ``kind="choice"`` 使用
    choices: tuple[tuple[str, str], ...] = ()
    #: 缺省值（交互式壳直接回车时采用；空字符串表示无默认值）
    default: str = ""
    #: 生效条件 ``(字段名, 期望值)``：仅当该字段已等于期望值时才询问本项
    when: tuple[str, str] | None = None

    @property
    def option_text(self) -> str:
        """全部可选值的 value 列表（用于非法输入提示）。"""
        return "/".join(value for value, _ in self.choices)


#: 平台 → 动作 → 参数规格（与 :data:`ACTIONS` 保持一一对应）
ACTION_PARAMS: dict[str, dict[str, tuple[ActionParam, ...]]] = {
    "BILIBILI": {
        "GetUserInfo": (
            ActionParam(
                "login",
                "凭证(cookies.txt/.json/.zip/.har，可留空)",
                ("-l", "--login"),
                False,
            ),
            ActionParam(
                "output",
                "用户信息导出路径(留空则不导出)",
                ("-o", "--output"),
                False,
            ),
        ),
        "DownloadUserInfo": (
            ActionParam(
                "login",
                "凭证(cookies.txt/.json/.zip/.har，可留空)",
                ("-l", "--login"),
                False,
            ),
            ActionParam("output", "导出路径(cookies.txt/.zip)", ("-o", "--output")),
            ActionParam(
                "format",
                "导出方式(1.cookies.txt导出 2.自定义ZIP导出(安全，但也仅有本软件可加载))",
                ("-f", "--format"),
                True,
                KIND_CHOICE,
                (("txt", "cookies.txt导出"), ("zip", "自定义ZIP导出(仅本软件可加载)")),
                "txt",
            ),
            ActionParam(
                "password",
                "ZIP密码(留空不加密)",
                ("-p", "--zip-password"),
                False,
                KIND_SECRET,
                (),
                "",
                ("format", "zip"),
            ),
        ),
        "DownloadVideo": (
            ActionParam("url", "视频链接(BV号或URL)", ("-u", "--url")),
            ActionParam("output", "输出文件(如 out/video.mp4)", ("-o", "--output")),
        ),
    }
}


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


def params_for(platform: str, action: str) -> tuple[ActionParam, ...]:
    """
    返回指定动作的参数规格（未知平台或动作返回空元组）。

    :param platform: 平台名（大小写不敏感）
    :param action: 动作名（大小写不敏感）
    """
    table = ACTION_PARAMS.get(platform.upper(), {})
    for name, params in table.items():
        if name.lower() == action.lower():
            return params
    return ()
