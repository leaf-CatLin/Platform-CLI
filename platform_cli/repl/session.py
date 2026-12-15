"""交互式壳：会话状态机与命令分发。

本模块只负责「读一行 → 解析 → 调壳层能力 → 呈现结果」，业务逻辑一律交给
内核；动作执行复用命令行壳的 :func:`platform_cli.cli.main.apply_args` 与
:func:`platform_cli.cli.main.bilibili_use`，因此两种壳的退出码与提示文案一致。
"""

from __future__ import annotations

import argparse
import getpass
import shlex
from dataclasses import dataclass, field

from platform_cli import errors as core_errors
from platform_cli.cli.actions import (
    EXIT_ERROR,
    EXIT_OK,
    EXIT_USAGE,
    KIND_CHOICE,
    KIND_SECRET,
    ActionParam,
    actions_for,
    params_for,
    supported_platforms,
)
from platform_cli.cli.main import (
    apply_args,
    bilibili_use,
    log_path_for_output,
    write_logs,
)
from platform_cli.cli.output import print_line, warn
from platform_cli.core import net

#: 提示符根部的分隔符（沿用草稿的反斜杠风格，Windows 用户更眼熟）
_SEP = "\\"

#: 根目录在虚拟树中的键
_ROOT = ""

#: 直接结束会话的输入
_QUIT_COMMANDS = ("exit", "quit", "q")

#: 内置命令到处理方法的映射由 :meth:`ReplSession._builtins` 生成


def _split(line: str) -> list[str]:
    """
    按 shell 规则切分一行输入，并保留 Windows 反斜杠。

    使用 ``posix=False`` 是因为 POSIX 模式会把 ``C:\\out\\a.mp4`` 里的反斜杠
    当转义符吃掉；非 POSIX 模式保留原文，再由 :func:`_unquote` 去掉成对引号。

    :param line: 原始输入行
    :return: token 列表；引号不闭合时退化为按空白切分
    """
    try:
        tokens = shlex.split(line, posix=False)
    except ValueError:
        return line.split()
    return [_unquote(token) for token in tokens]


def _unquote(token: str) -> str:
    """去掉成对的单/双引号（``posix=False`` 模式下引号会被保留）。"""
    if len(token) >= 2 and token[0] == token[-1] and token[0] in "\"'":
        return token[1:-1]
    return token


@dataclass
class ReplSession:
    """一次交互式会话的全部可变状态。"""

    #: 虚拟当前目录（根为 ``()``，进入平台后为 ``("BILIBILI",)``）
    cwd: tuple[str, ...] = ()
    #: 已登录的 cookies（``login`` 命令填充，供各动作复用）
    cookies: dict = field(default_factory=dict)
    #: 代理模式，透传给命令行壳的 ``apply_args``
    proxy: str = net.ProxyMode.AUTO
    #: 是否显示进度条
    show_progress: bool = True
    #: 最近一条命令的退出码，作为进程退出码
    last_code: int = EXIT_OK

    # ---------------------------------------------------------------- 提示符
    @property
    def prompt(self) -> str:
        """当前提示符：根目录为 ``\\>``，进入平台后为 ``\\bilibili>>>``。"""
        return f"{_SEP}{self.path}>>>"

    @property
    def path(self) -> str:
        """虚拟路径的可读形式（根为 ``\\``，平台内为 ``\\bilibili``）。"""
        if not self.cwd:
            return ""
        return _SEP.join(self.cwd).lower()

    @property
    def platform(self) -> str:
        """当前所在平台（根目录时为空串）。"""
        return self.cwd[0] if self.cwd else ""

    # ---------------------------------------------------------------- 主循环
    def run(self) -> int:
        """
        读取-求值循环，直到用户退出或遇到 EOF。

        :return: 最后一条命令的退出码（便于管道 / CI 判断结果）
        """
        while True:
            try:
                line = input(self.prompt)
            except EOFError:
                print_line()
                break
            except KeyboardInterrupt:
                # Ctrl-C 在提示符处只取消当前行，不结束会话
                print_line()
                continue

            tokens = _split(line)
            if not tokens:
                continue
            if tokens[0].lower() in _QUIT_COMMANDS:
                break
            try:
                self.execute(tokens)
            except KeyboardInterrupt:
                print_line()
            except Exception as exc:  # noqa: BLE001 - 兜底：单条命令失败不结束会话
                warn(f"执行失败: {type(exc).__name__}: {exc}")
                self.last_code = EXIT_ERROR
        return self.last_code

    def execute(self, tokens: list[str]) -> int:
        """
        执行一条已切分的命令。

        任何输入都不应让会话崩溃：未知命令给出提示并返回 ``EXIT_USAGE``。

        :param tokens: 已切分的 token 列表（非空）
        :return: 退出码
        """
        name = tokens[0]
        handler = self._builtins().get(name.lower())
        if handler is not None:
            code = handler(tokens[1:])
        else:
            code = self._dispatch_action(name, tokens[1:])
        self.last_code = code
        return code

    # ---------------------------------------------------------------- 内置命令
    def _builtins(self) -> dict:
        """返回内置命令表（每次新建，避免类属性持有绑定方法）。"""
        return {
            "help": self._cmd_help,
            "?": self._cmd_help,
            "ls": self._cmd_ls,
            "dir": self._cmd_ls,
            "pwd": self._cmd_pwd,
            "cd": self._cmd_cd,
            "login": self._cmd_login,
            "proxy": self._cmd_proxy,
            "progress": self._cmd_progress,
            "clear": self._cmd_clear,
        }

    def _cmd_help(self, args: list[str]) -> int:
        """``help``：列出内置命令与当前平台可用动作。"""
        print_line("内置命令:")
        commands = [
            ("help / ?", "显示本帮助"),
            ("ls / dir", "列出当前目录下的平台或动作"),
            ("pwd", "显示当前虚拟路径"),
            ("cd <目录> / cd .. / cd \\", "切换目录"),
            ("login [凭证]", "登录（cookies.txt / json / zip / har）"),
            ("proxy [模式]", "设置代理(auto/auto_with_proxy/no_proxy)"),
            ("progress on|off", "开关进度条"),
            ("clear", "清屏"),
            ("exit / quit / q", "退出"),
        ]
        for name, desc in commands:
            print_line(f"  {name:<32}{desc}")

        if self.platform:
            available = ", ".join(actions_for(self.platform).keys())
            print_line()
            print_line(f"当前平台 {self.platform.lower()} 可用动作: {available}")
            print_line("  直接输入动作名执行，缺少的参数会逐项询问。")
        else:
            print_line()
            print_line(
                f"可用平台: {', '.join(p.lower() for p in supported_platforms())}"
            )
            print_line("  先 cd 进入平台，再输入动作名执行。")
        return EXIT_OK

    def _cmd_ls(self, args: list[str]) -> int:
        """``ls``：根目录列平台，平台内列动作。"""
        if not self.cwd:
            for platform in supported_platforms():
                print_line(f"{platform.lower()}/")
            return EXIT_OK

        for action in actions_for(self.platform):
            print_line(action)
        return EXIT_OK

    def _cmd_pwd(self, args: list[str]) -> int:
        """``pwd``：打印虚拟路径。"""
        print_line(_SEP + self.path if self.path else _SEP)
        return EXIT_OK

    def _cmd_cd(self, args: list[str]) -> int:
        """``cd``：在虚拟目录树中移动；目标不存在时给出提示。"""
        if len(args) > 1:
            print_line("Error: 参数数量错误")
            return EXIT_USAGE
        if not args or args[0] in ("\\", "/", "~", _ROOT):
            self.cwd = ()
            return EXIT_OK

        target = args[0]
        if target in ("..", "../"):
            self.cwd = self.cwd[:-1] if len(self.cwd) > 1 else ()
            return EXIT_OK

        if not self.cwd:
            # 根目录下只能进入已注册的平台
            for platform in supported_platforms():
                if platform.lower() == target.lower():
                    self.cwd = (platform,)
                    return EXIT_OK
            print_line(f"Can`t Find {target} as a dir")
            return EXIT_USAGE

        print_line(f"Can`t Find {target} as a dir")
        return EXIT_USAGE

    def _cmd_login(self, args: list[str]) -> int:
        """``login``：解析凭证并保存到会话（后续动作自动复用）。"""
        source = args[0] if args else input("凭证路径(cookies.txt/json/zip/har):")
        if not source:
            print_line("已取消: 未提供凭证")
            return EXIT_USAGE

        password = None
        if source.lower().endswith(".zip"):
            password = input("ZIP密码(留空表示未加密):") or None

        from platform_cli.core.bilibili import login

        try:
            cookies = login.auto(source, password)
        except KeyboardInterrupt:
            warn("已取消")
            return EXIT_ERROR
        except Exception as exc:  # noqa: BLE001 - 凭证格式错误不应中断会话
            warn(f"登录失败: {exc}")
            return EXIT_ERROR
        if not cookies:
            warn(f"登录失败: 无法从 {source} 解析出 cookies")
            return EXIT_ERROR

        self.cookies = cookies
        print_line(f"登录成功，已加载 {len(cookies)} 项 cookies")
        return EXIT_OK

    def _cmd_proxy(self, args: list[str]) -> int:
        """``proxy``：设置代理模式。"""
        modes = [
            net.ProxyMode.AUTO,
            net.ProxyMode.AUTO_WITH_PROXY,
            net.ProxyMode.NO_PROXY,
        ]
        if not args:
            print_line(f"当前代理模式: {self.proxy}，可选: {', '.join(modes)}")
            return EXIT_OK

        mode = args[0].lower()
        if mode not in modes:
            print_line(f"未知代理模式: {mode}，可选: {', '.join(modes)}")
            return EXIT_USAGE

        self.proxy = mode
        net.session.set_proxy_mode(mode)
        print_line(f"代理模式已设置为 {mode}")
        return EXIT_OK

    def _cmd_progress(self, args: list[str]) -> int:
        """``progress``：开关进度条。"""
        if not args:
            print_line(f"进度条当前: {'on' if self.show_progress else 'off'}")
            return EXIT_OK

        value = args[0].lower()
        if value in ("on", "1", "true"):
            self.show_progress = True
        elif value in ("off", "0", "false"):
            self.show_progress = False
        else:
            print_line(f"未知参数: {value}，用法: progress on|off")
            return EXIT_USAGE

        print_line(f"进度条已{'开启' if self.show_progress else '关闭'}")
        return EXIT_OK

    def _cmd_clear(self, args: list[str]) -> int:
        """``clear``：清屏（用 ANSI 序列，失败也不影响会话）。"""
        try:
            print("\033[2J\033[H", end="")
        except Exception:  # noqa: BLE001, S110 - 清屏失败不应中断会话
            pass
        return EXIT_OK

    # ---------------------------------------------------------------- 动作执行
    def _dispatch_action(self, name: str, extra: list[str]) -> int:
        """
        把一条非内置命令当作动作执行。

        支持两种写法：进入平台后直接 ``DownloadVideo ...``，或在根目录用
        ``bilibili/DownloadVideo ...`` 指定平台。
        """
        platform = self.platform
        action = name

        if not platform:
            if "/" not in name:
                print_line(f"未知命令: {name}（输入 help 查看可用命令）")
                return EXIT_USAGE
            platform, _, action = name.partition("/")
            platform = platform.upper()

        handler = actions_for(platform).get(action)
        if handler is None:
            # 动作名大小写不敏感：downloadvideo == DownloadVideo
            for candidate in actions_for(platform):
                if candidate.lower() == action.lower():
                    action = candidate
                    break
            else:
                available = ", ".join(actions_for(platform).keys())
                print_line(f"未知操作: {action}，当前支持: {available}")
                return EXIT_ERROR

        values = self._collect_params(platform, action, extra)
        if values is None:
            return EXIT_USAGE
        return self._run_action(platform, action, values)

    def _collect_params(
        self, platform: str, action: str, extra: list[str]
    ) -> dict | None:
        """
        收集动作参数：先取内联 ``-x/--xxx`` 写法，再追问缺失的参与项。

        追问规则（由 :class:`~platform_cli.cli.actions.ActionParam` 声明）：
        - 必填项一定追问，跳过即视为取消；
        - 可选项只有带 ``when`` 条件时才追问（如 ZIP 密码仅在选了 zip 后问）；
        - 其余可选项不打扰用户，缺省即不提供（如 ``login`` 由会话的
          ``login`` 命令统一管理，不该每个动作都问一遍）。

        询问方式按 ``kind``：``choice`` 渲染选项并在非法输入时重试、
        ``secret`` 不回显、``text`` 普通输入。

        :return: 字段名 → 取值的字典；用户放弃必填项时返回 None 表示取消
        """
        specs = params_for(platform, action)
        values: dict[str, str] = {}
        rest = list(extra)

        # 内联参数：-u/--url value
        index = 0
        while index < len(rest):
            token = rest[index]
            matched = None
            for spec in specs:
                if token in spec.options:
                    matched = spec
                    break
            if matched is None:
                print_line(f"未知参数: {token}")
                return None
            if index + 1 >= len(rest):
                print_line(f"参数 {token} 缺少取值")
                return None
            values[matched.name] = rest[index + 1]
            index += 2

        # 缺失项按规则追问
        for spec in specs:
            if spec.name in values:
                continue
            if not self._should_ask(spec, values):
                continue
            answer = self._ask(spec)
            if answer is None:
                continue
            if not answer:
                if spec.default:
                    answer = spec.default
                elif spec.required:
                    print_line(f"已取消: 缺少 {spec.name}")
                    return None
                else:
                    continue
            values[spec.name] = answer
        return values

    @staticmethod
    def _should_ask(spec: ActionParam, values: dict[str, str]) -> bool:
        """判断某个参数是否该追问用户（见 :meth:`_collect_params` 的规则）。"""
        if spec.when is not None:
            field, expected = spec.when
            return values.get(field, "") == expected
        return spec.required

    def _ask(self, spec: ActionParam) -> str | None:
        """
        询问单个参数。

        :param spec: 参数规格
        :return: 用户输入；用户中断询问时返回 None（跳过该项）
        """
        if spec.kind == KIND_CHOICE:
            for index, (value, label) in enumerate(spec.choices, start=1):
                print_line(f"\t{index}.{label} [{value}]")
            attempt = 0
            while True:
                if attempt == 0:
                    answer = input(f"{spec.prompt}:")
                else:
                    answer = input(f"输入非法,请重新输入({spec.option_text}):")
                answer = answer.strip()
                if not answer:
                    return answer
                # 既接受序号（提示里就是这么列的），也接受取值本身
                for index, (value, _) in enumerate(spec.choices, start=1):
                    if answer in (value, str(index)):
                        return value
                attempt += 1
        if spec.kind == KIND_SECRET:
            try:
                return getpass.getpass(f"{spec.prompt}:")
            except (EOFError, OSError):
                return ""
        return input(f"{spec.prompt}:")

    def _run_action(self, platform: str, action: str, values: dict) -> int:
        """构造上下文并调用命令行壳的动作处理器，返回退出码。"""
        namespace = argparse.Namespace(
            platform=platform,
            Action=action,
            output=values.get("output", ""),
            login=values.get("login", ""),
            url=values.get("url", ""),
            format=values.get("format", ""),
            zip_password=values.get("password", ""),
            Download_log="",
            proxy=self.proxy,
            no_progress=not self.show_progress,
        )
        ctx = apply_args(namespace)
        if self.cookies:
            ctx.cookies = self.cookies

        try:
            code = bilibili_use(ctx)
        except KeyboardInterrupt:
            warn("已取消")
            return EXIT_ERROR
        except core_errors.CoreError as exc:
            warn(f"执行失败: {exc}")
            return EXIT_ERROR
        except Exception as exc:  # noqa: BLE001 - 单条命令失败不应终结整个会话
            warn(f"执行失败: {type(exc).__name__}: {exc}")
            return EXIT_ERROR

        # 登录类动作可能刷新凭证，回写到会话供后续命令复用
        if getattr(ctx, "cookies", None):
            self.cookies = ctx.cookies

        # 与命令行一致：动作产生了 output 就把日志落到统一的 log/ 目录
        if ctx.output:
            write_logs(log_path_for_output(ctx.output))
        return code


def run() -> int:
    """创建会话并运行主循环（供入口模块调用）。"""
    return ReplSession().run()
