"""CLI 壳：参数解析、帮助输出与动作分发。

本模块只负责「命令行长什么样、怎么把参数交给内核」，不含任何业务逻辑。
内核（``platform_cli.core``）不感知本模块；本模块与交互式壳
（``platform_cli.repl``）是平级的两种前端，共用 :data:`ACTIONS` 注册表。
"""

from __future__ import annotations

import argparse
import pathlib
import sys

from platform_cli.cli.actions import (
    ACTIONS,
    EXIT_ERROR,
    EXIT_OK,
    CliContext,
    actions_for,
    supported_platforms,
)
from platform_cli.cli.progress import NullProgress
from platform_cli.core import net
from platform_cli.logs import _log, encoding, log

#: 版本号（沿用旧值，避免破坏既有脚本解析）
__version__ = "0.0.1"

#: 参数解析器的 prog（历史拼写，保持不变以免影响既有脚本与文档）
PROG = "plarform"

#: 日志统一落盘目录（相对当前工作目录；``--Download-log`` 可覆盖）
LOG_DIR = pathlib.Path("log")


class Help(argparse.Action):
    """自定义帮助输出（保持与旧版逐字一致）。"""

    DontPrintDest = ("help", "version", "platform")

    def __help_print_1_fix(self, action) -> str:
        """
        help输出构建，这部分有点石山，凑合看
        :param action: parser._actions对象
        :return: 构建结果
        """
        if action.dest in self.DontPrintDest:
            return ""
        a = f"<{', '.join(str(e) for e in action.option_strings)}>"
        if action.default is not None:
            return "[" + a + "]" + " "
        else:
            return a + " "

    def __call__(self, parser, namespace, values, option_string=None):
        """help输出"""
        print(f"""
Welcome {parser.prog}--{parser.description}
At here, your will lean how to use me
""")

        print(
            f"platform <platform> {''.join(self.__help_print_1_fix(i) for i in parser._actions)}\n"
        )

        print(
            f"{'platform':<30}  平台\n{'':<32}{'help:'}当前支持{supported_platforms()!s}\n{'':<32}{'type:'}str\n"
        )
        for i in parser._actions:
            if i.dest in self.DontPrintDest:
                continue
            print(
                f"{i.dest:<30}  {i.option_strings!s}\n{'':<32}{'help:'}{i.help}\n{'':<32}{'type:'}{i.type}\n{'':<32}{'default:'}{i.default}"
            )
            if i.dest == "output":
                print(f"{'':<32}{'remark'}{'如果没有可下载资源就会下载日志'}")
            print("\n")

        parser.exit(0)


def build_parser() -> argparse.ArgumentParser:
    """构建命令行参数解析器。"""
    parser = argparse.ArgumentParser(
        prog=PROG, description="Platform CLI Tools", add_help=False
    )

    parser.add_argument("--help", "-h", action=Help, nargs=0)
    parser.add_argument("--version", "-v", action="version", version=__version__)

    parser.add_argument("platform")
    parser.add_argument("--Action", "-a", type=str, help="操作")
    parser.add_argument("--login", "-l", default="", type=str, help="登录账号")
    parser.add_argument("--output", "-o", default="", type=str, help="输出到的文件")
    parser.add_argument(
        "--format",
        "-f",
        default="",
        type=str,
        choices=["txt", "zip"],
        help="导出格式(DownloadUserInfo 用: txt/zip，默认 txt)",
    )
    parser.add_argument(
        "--zip-password",
        "-p",
        default="",
        type=str,
        help="导出 ZIP 的密码(留空则不加密，仅 --format zip 时生效)",
    )
    parser.add_argument("--Download-log", default="", type=str, help="日志输出路径")
    parser.add_argument(
        "--proxy",
        default=net.ProxyMode.AUTO,
        type=str,
        choices=[
            net.ProxyMode.AUTO,
            net.ProxyMode.AUTO_WITH_PROXY,
            net.ProxyMode.NO_PROXY,
        ],
        help="代理模式(auto/auto_with_proxy/no_proxy)",
    )
    parser.add_argument(
        "--url", "-u", default="", type=str, help="目标链接(可选，仅按操作需要)"
    )
    parser.add_argument(
        "--no-progress",
        action="store_true",
        help="不显示进度条（只输出阶段信息，适合日志/CI）",
    )
    return parser


def apply_args(args: argparse.Namespace) -> CliContext:
    """
    把解析结果落到 :class:`CliContext`。

    只做字段搬运，不写任何模块级全局状态——一次调用一份上下文，
    因此多个壳/多次调用可以安全并存。
    """
    no_progress = getattr(args, "no_progress", False)
    return CliContext(
        platform=args.platform,
        action=args.Action or "",
        output=args.output,
        login=args.login,
        url=args.url,
        format=getattr(args, "format", "") or "",
        password=getattr(args, "zip_password", "") or "",
        cookies={},
        show_progress=not no_progress,
    )


def dispatch(ctx: CliContext) -> int:
    """
    按平台/动作分发到具体处理器。

    :param ctx: CLI 上下文
    :return: 进程退出码（未知动作返回 ``EXIT_ERROR``）
    """
    platform = (ctx.platform or "").upper()
    handler = actions_for(platform).get((ctx.action or "").strip())
    if handler is None:
        return EXIT_ERROR
    log(f"{platform.lower()} action: {ctx.action}")
    return handler(ctx)


def login_if_needed(ctx: CliContext) -> None:
    """若指定了 ``-l/--login``，解析凭证并填充 ``ctx.cookies``。"""
    if not ctx.login:
        return
    from platform_cli.core.bilibili import login

    ctx.cookies = login.auto(ctx.login)


def bilibili_use(ctx: CliContext) -> int:
    """
    bilibili 平台统一分发入口。

    1. 公共登录：``login != ""`` 时解析凭证填充 cookies
    2. 按 Action 查注册表并调用处理器
    3. 空/未知 Action 给出友好提示（不崩溃）
    """
    if (ctx.platform or "").upper() != "BILIBILI":
        return EXIT_OK

    login_if_needed(ctx)

    action = (ctx.action or "").strip()
    available = ", ".join(actions_for("BILIBILI").keys())
    if action == "":
        log(f"未指定操作，请用 -a/--Action 指定，支持: {available}", "Error")
        return EXIT_ERROR

    handler = actions_for("BILIBILI").get(action)
    if handler is None:
        log(f"未知操作: {action}，当前支持: {available}", "Error")
        return EXIT_ERROR

    log(f"bilibili action: {action}")
    return handler(ctx)


def log_target(args: argparse.Namespace) -> pathlib.Path | None:
    """
    计算日志落盘路径（无需落盘时返回 None）。

    优先 ``--Download-log``（原样使用）；否则回落到 ``log/`` 下与 output 同名的
    ``.log``（仅当 output 非空）。日志统一收进 ``log/`` 目录，避免产物同级散落
    ``.log`` 弄脏工作目录。

    :param args: 解析后的命令行参数
    :return: 日志路径；无需落盘时为 None
    """
    if getattr(args, "Download_log", ""):
        return pathlib.Path(args.Download_log)
    if getattr(args, "output", ""):
        return log_path_for_output(args.output)
    return None


def log_path_for_output(output: str) -> pathlib.Path:
    """
    由产物路径推出统一日志路径：``log/<产物名>.log``。

    :param output: 产物路径（如 ``out/video.mp4``）
    :return: ``log/video.log``（只取文件名，统一平铺到 LOG_DIR）
    """
    return LOG_DIR / pathlib.Path(output).with_suffix(".log").name


def write_logs(path: pathlib.Path | None) -> None:
    """把内存日志写入文件（``path`` 为 None 时跳过）。"""
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding=encoding) as f:
        f.writelines("\n".join(_log))


def main(argv: list[str] | None = None, use=None) -> int:
    """
    CLI 主入口：解析参数 → 设置代理 → 分发 → 落盘日志。

    :param argv: 参数列表（默认取 ``sys.argv[1:]``）
    :param use: 平台分发函数（默认 :func:`bilibili_use`；便于测试注入）
    :return: 进程退出码
    """
    if use is None:
        use = bilibili_use

    resolved = sys.argv[1:] if argv is None else list(argv)
    if not resolved:
        # 不带任何参数时进入交互式壳；带参数时走命令行壳
        from platform_cli.repl.entry import main as repl_main

        return repl_main([])

    parser = build_parser()
    args = parser.parse_args(resolved)
    ctx = apply_args(args)

    # 统一接入网络核心：设置代理模式，内核共享会话会跟随该模式
    net.session.set_proxy_mode(args.proxy)

    code = use(ctx)
    write_logs(log_target(args))
    return code


__all__ = [
    "ACTIONS",
    "CliContext",
    "Help",
    "NullProgress",
    "__version__",
    "apply_args",
    "bilibili_use",
    "build_parser",
    "dispatch",
    "log_target",
    "write_logs",
]
