"""CLI 壳：参数解析、帮助输出与动作分发。

本模块只负责「命令行长什么样、怎么把参数交给内核」，不含任何业务逻辑。
入口在仓库根的 ``main.py``（薄封装，便于 ``platform-cli`` 控制台脚本与
``python main.py`` 两种方式调用）。
"""

from __future__ import annotations

import argparse
import inspect
import pathlib
import sys

import RunTimeConfig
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

#: 参数解析器的 prog（历史拼写错误，为兼容保留）
PROG = "plarform"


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
    把解析结果落到 :class:`CliContext`，并同步旧 ``RunTimeConfig`` 全局状态。

    同步 ``RunTimeConfig`` 是为了让仍在使用旧全局配置的历史脚本与测试继续工作；
    新代码请只使用返回的 ``CliContext``。
    """
    RunTimeConfig.RunTimeConfig.platform = args.platform
    RunTimeConfig.RunTimeConfig.Action = args.Action
    RunTimeConfig.RunTimeConfig.output = args.output
    RunTimeConfig.RunTimeConfig.login = args.login
    RunTimeConfig.RunTimeConfig.url = args.url

    # 日志不能写到 output（视频文件）本身，否则会覆盖产物
    RunTimeConfig.RunTimeConfig.Download_log = RunTimeConfig.RunTimeConfig.output != ""
    RunTimeConfig.RunTimeConfig.Downloag_log_ = args.Download_log != ""

    no_progress = getattr(args, "no_progress", False)
    return CliContext(
        platform=args.platform,
        action=args.Action or "",
        output=args.output,
        login=args.login,
        url=args.url,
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

    ctx.cookies = login.Auto(ctx.login)
    RunTimeConfig.RunTimeConfig.cookies = ctx.cookies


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

    优先 ``--Download-log``；否则回落到 output 同名 ``.log``（仅当 output 非空）。
    """
    if getattr(args, "Download_log", ""):
        return pathlib.Path(args.Download_log)
    if RunTimeConfig.RunTimeConfig.Download_log and args.output:
        return pathlib.Path(args.output).with_suffix(".log")
    return None


def write_logs(path: pathlib.Path | None) -> None:
    """把内存日志写入文件（``path`` 为 None 时跳过）。"""
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding=encoding) as f:
        f.writelines("\n".join(_log))


def _invoke_use(use, ctx: CliContext) -> int:
    """
    调用平台分发函数，兼容零参形式。

    历史代码与测试通过 monkeypatch 用零参可调用对象替换 ``Bilibili_use``，
    此时按零参调用；正式实现接收 :class:`CliContext`。
    """
    try:
        inspect.signature(use).bind(ctx)
    except (TypeError, ValueError):
        return use()
    return use(ctx)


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
        # 不带任何参数时进入交互式壳；带参数时行为与以前完全一致
        from platform_cli.repl.entry import main as repl_main

        return repl_main([])

    parser = build_parser()
    args = parser.parse_args(resolved)
    ctx = apply_args(args)

    # 统一接入网络核心：设置代理模式，内核共享会话会跟随该模式
    net.session.set_proxy_mode(args.proxy)

    code = _invoke_use(use, ctx)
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
