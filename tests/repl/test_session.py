"""交互式壳（platform_cli.repl）测试。

全部离线：``input`` 用 monkeypatch 注入，动作处理器就地替换，不触网。
"""

import importlib

import pytest

import platform_cli.repl
from platform_cli.cli import main as cli_main
from platform_cli.cli.actions import ACTIONS, EXIT_ERROR, EXIT_OK, EXIT_USAGE
from platform_cli.repl import entry, session


class FakeInput:
    """按序喂入输入行；耗尽后抛 EOFError 模拟 Ctrl-D。"""

    def __init__(self, lines):
        self._lines = list(lines)
        self.prompts = []

    def __call__(self, prompt=""):
        self.prompts.append(prompt)
        if not self._lines:
            raise EOFError
        return self._lines.pop(0)


def run_session(monkeypatch, capsys, lines, **state):
    """跑一次会话，返回 (退出码, 输出, 假 input)。"""
    fake = FakeInput(lines)
    monkeypatch.setattr("builtins.input", fake)
    sess = session.ReplSession(**state)
    code = sess.run()
    return code, capsys.readouterr().out, fake


# ---------------------------------------------------------------- 导入副作用
def test_import_is_side_effect_free(monkeypatch):
    """导入包不应启动循环或读取输入。"""
    calls = []
    monkeypatch.setattr("builtins.input", lambda *a: calls.append(a) or "")
    importlib.reload(platform_cli.repl)
    assert calls == []


def test_package_exports():
    assert set(platform_cli.repl.__all__) == {"ReplSession", "main", "run"}


# ---------------------------------------------------------------- 提示符与路径
def test_prompt_reflects_cwd():
    assert session.ReplSession().prompt == "\\>>>"
    assert session.ReplSession(cwd=("BILIBILI",)).prompt == "\\bilibili>>>"


def test_pwd_root_and_platform(monkeypatch, capsys):
    sess = session.ReplSession()
    assert sess.execute(["pwd"]) == EXIT_OK
    sess.execute(["cd", "bilibili"])
    assert sess.execute(["pwd"]) == EXIT_OK
    out = capsys.readouterr().out
    assert "\\\n" in out
    assert "\\bilibili" in out


# ---------------------------------------------------------------- cd / ls
def test_cd_navigates_and_rejects_unknown(monkeypatch, capsys):
    sess = session.ReplSession()
    assert sess.execute(["cd", "bilibili"]) == EXIT_OK
    assert sess.cwd == ("BILIBILI",)

    assert sess.execute(["cd", ".."]) == EXIT_OK
    assert sess.cwd == ()

    sess.execute(["cd", "bilibili"])
    assert sess.execute(["cd", "\\"]) == EXIT_OK
    assert sess.cwd == ()

    # 不存在的目录：给提示、返回用法错误、不抛异常
    assert sess.execute(["cd", "nope"]) == EXIT_USAGE
    assert "Can`t Find nope as a dir" in capsys.readouterr().out

    # 参数过多沿用草稿的提示
    assert sess.execute(["cd", "a", "b"]) == EXIT_USAGE
    assert "Error: 参数数量错误" in capsys.readouterr().out


def test_cd_is_case_insensitive(monkeypatch):
    sess = session.ReplSession()
    assert sess.execute(["cd", "BILIBILI"]) == EXIT_OK
    assert sess.cwd == ("BILIBILI",)


def test_ls_root_and_platform(capsys):
    sess = session.ReplSession()
    assert sess.execute(["ls"]) == EXIT_OK
    assert "bilibili/" in capsys.readouterr().out

    sess.execute(["cd", "bilibili"])
    sess.execute(["ls"])
    out = capsys.readouterr().out
    assert "DownloadVideo" in out
    assert "GetUserInfo" in out


def test_help_lists_commands_and_actions(capsys):
    sess = session.ReplSession()
    assert sess.execute(["help"]) == EXIT_OK
    out = capsys.readouterr().out
    assert "help" in out and "bilibili" in out

    sess.execute(["cd", "bilibili"])
    sess.execute(["?", "x"])
    assert "可用动作" in capsys.readouterr().out


# ---------------------------------------------------------------- 未知输入
def test_unknown_command_does_not_crash(capsys):
    sess = session.ReplSession()
    assert sess.execute(["bogus"]) == EXIT_USAGE
    assert "未知命令: bogus" in capsys.readouterr().out


def test_unknown_action_under_platform_lists_supported(capsys):
    sess = session.ReplSession(cwd=("BILIBILI",))
    assert sess.execute(["Bogus"]) == EXIT_ERROR
    assert "未知操作: Bogus，当前支持: " in capsys.readouterr().out


# ---------------------------------------------------------------- 动作执行
@pytest.fixture
def fake_actions(monkeypatch):
    """替换 BILIBILI 的动作处理器，记录收到的上下文。"""
    seen = []

    def make(name):
        def handler(ctx):
            seen.append((name, ctx))
            return EXIT_OK

        return handler

    for action in list(ACTIONS["BILIBILI"]):
        monkeypatch.setitem(ACTIONS["BILIBILI"], action, make(action))
    return seen


def test_action_prompts_missing_params(monkeypatch, capsys, fake_actions):
    """进入平台后直接敲动作名，缺少的参数逐项询问。"""
    sess = session.ReplSession(cwd=("BILIBILI",))
    fake = FakeInput(["BV1xx", "out/video.mp4"])
    monkeypatch.setattr("builtins.input", fake)

    assert sess.execute(["DownloadVideo"]) == EXIT_OK
    assert fake.prompts == ["视频链接(BV号或URL):", "输出文件(如 out/video.mp4):"]

    name, ctx = fake_actions[-1]
    assert name == "DownloadVideo"
    assert ctx.url == "BV1xx"
    assert ctx.output == "out/video.mp4"
    assert ctx.action == "DownloadVideo"
    assert ctx.platform == "BILIBILI"


def test_action_inline_options_skip_prompts(monkeypatch, fake_actions):
    """内联 -u/-o 时不再询问。"""
    sess = session.ReplSession(cwd=("BILIBILI",))
    fake = FakeInput([])
    monkeypatch.setattr("builtins.input", fake)

    assert sess.execute(["DownloadVideo", "-u", "BV1xx", "-o", "out.mp4"]) == EXIT_OK
    assert fake.prompts == []
    _, ctx = fake_actions[-1]
    assert (ctx.url, ctx.output) == ("BV1xx", "out.mp4")


def test_action_requires_required_param(monkeypatch, capsys, fake_actions):
    """必填参数留空 -> 取消，不调用处理器。"""
    sess = session.ReplSession(cwd=("BILIBILI",))
    monkeypatch.setattr("builtins.input", FakeInput([""]))

    assert sess.execute(["DownloadVideo"]) == EXIT_USAGE
    assert "已取消: 缺少 url" in capsys.readouterr().out
    assert fake_actions == []


def test_optional_param_can_be_skipped(monkeypatch, fake_actions):
    """GetUserInfo 的 output 可选，留空即不导出。"""
    sess = session.ReplSession(cwd=("BILIBILI",))
    monkeypatch.setattr("builtins.input", FakeInput([""]))

    assert sess.execute(["GetUserInfo"]) == EXIT_OK
    _, ctx = fake_actions[-1]
    assert ctx.output == ""


def test_action_name_is_case_insensitive(monkeypatch, fake_actions):
    sess = session.ReplSession(cwd=("BILIBILI",))
    monkeypatch.setattr("builtins.input", FakeInput(["BV1", "o.mp4"]))
    assert sess.execute(["downloadvideo"]) == EXIT_OK
    assert fake_actions[-1][0] == "DownloadVideo"


def test_action_with_platform_prefix_from_root(monkeypatch, fake_actions):
    """根目录下可用 bilibili/DownloadVideo 直接调。"""
    sess = session.ReplSession()
    monkeypatch.setattr("builtins.input", FakeInput(["BV1", "o.mp4"]))
    assert sess.execute(["bilibili/DownloadVideo"]) == EXIT_OK
    assert fake_actions[-1][1].platform == "BILIBILI"


def test_unknown_inline_option(monkeypatch, capsys, fake_actions):
    sess = session.ReplSession(cwd=("BILIBILI",))
    monkeypatch.setattr("builtins.input", FakeInput([]))
    assert sess.execute(["DownloadVideo", "--bogus", "x"]) == EXIT_USAGE
    assert "未知参数: --bogus" in capsys.readouterr().out


def test_session_cookies_are_passed_to_action(monkeypatch, fake_actions):
    sess = session.ReplSession(cwd=("BILIBILI",), cookies={"SESSDATA": "x"})
    monkeypatch.setattr("builtins.input", FakeInput([""]))
    assert sess.execute(["GetUserInfo"]) == EXIT_OK
    assert fake_actions[-1][1].cookies == {"SESSDATA": "x"}


def test_action_gets_session_progress_flag(monkeypatch, fake_actions):
    sess = session.ReplSession(cwd=("BILIBILI",), show_progress=False)
    monkeypatch.setattr("builtins.input", FakeInput([""]))
    sess.execute(["GetUserInfo"])
    assert fake_actions[-1][1].show_progress is False


# ---------------------------------------------------------------- 内置命令
def test_login_command_stores_cookies(monkeypatch, capsys):
    sess = session.ReplSession()
    monkeypatch.setattr(
        "platform_cli.core.bilibili.login.auto", lambda src, pwd=None: {"a": "1"}
    )
    assert sess.execute(["login", "cookies.txt"]) == EXIT_OK
    assert sess.cookies == {"a": "1"}
    assert "登录成功" in capsys.readouterr().out


def test_login_prompts_when_no_arg(monkeypatch):
    sess = session.ReplSession()
    monkeypatch.setattr("builtins.input", FakeInput(["cookies.txt"]))
    monkeypatch.setattr(
        "platform_cli.core.bilibili.login.auto", lambda src, pwd=None: {"a": "1"}
    )
    assert sess.execute(["login"]) == EXIT_OK
    assert sess.cookies == {"a": "1"}


def test_login_zip_prompts_password(monkeypatch):
    captured = {}
    sess = session.ReplSession()
    monkeypatch.setattr("builtins.input", FakeInput(["secret"]))
    monkeypatch.setattr(
        "platform_cli.core.bilibili.login.auto",
        lambda src, pwd=None: captured.update(password=pwd) or {"a": "1"},
    )
    assert sess.execute(["login", "cookies.zip"]) == EXIT_OK
    assert captured["password"] == "secret"


def test_login_failure_returns_error(monkeypatch, capsys):
    sess = session.ReplSession()
    monkeypatch.setattr(
        "platform_cli.core.bilibili.login.auto", lambda src, pwd=None: {}
    )
    assert sess.execute(["login", "bad.txt"]) == EXIT_ERROR
    assert "登录失败" in capsys.readouterr().err


def test_login_load_error_does_not_crash(monkeypatch, capsys):
    """凭证格式非法（cookiejar.LoadError）不应让会话崩溃。"""
    import http.cookiejar

    def boom(src, pwd=None):
        raise http.cookiejar.LoadError("not a netscape cookies file")

    monkeypatch.setattr("platform_cli.core.bilibili.login.auto", boom)
    sess = session.ReplSession()
    assert sess.execute(["login", "bad.txt"]) == EXIT_ERROR
    assert "登录失败" in capsys.readouterr().err


def test_unexpected_action_error_does_not_crash(monkeypatch, capsys):
    """处理器抛出非 CoreError 异常时，会话继续。"""
    import platform_cli.cli.actions as actions_mod

    def boom(ctx):
        raise RuntimeError("神秘错误")

    monkeypatch.setitem(actions_mod.ACTIONS["BILIBILI"], "GetUserInfo", boom)
    monkeypatch.setattr("builtins.input", FakeInput([""]))
    sess = session.ReplSession(cwd=("BILIBILI",))
    assert sess.execute(["GetUserInfo"]) == EXIT_ERROR
    assert "神秘错误" in capsys.readouterr().err


def test_loop_survives_exception_from_command(monkeypatch, capsys):
    """execute 抛异常时主循环继续读下一行。"""
    sess = session.ReplSession()
    calls = []

    def flaky(tokens):
        calls.append(tokens)
        if len(calls) == 1:
            raise RuntimeError("炸了")
        return EXIT_OK

    monkeypatch.setattr(sess, "execute", flaky)
    monkeypatch.setattr("builtins.input", FakeInput(["boom", "ok"]))
    # 第一条抛异常 -> 记录错误码；会话未终结，继续处理第二条
    assert sess.run() == EXIT_ERROR
    assert len(calls) == 2


def test_proxy_command_sets_mode(monkeypatch, capsys):
    modes = []
    monkeypatch.setattr("platform_cli.core.net.session.set_proxy_mode", modes.append)
    sess = session.ReplSession()

    assert sess.execute(["proxy"]) == EXIT_OK
    assert "当前代理模式" in capsys.readouterr().out

    assert sess.execute(["proxy", "no_proxy"]) == EXIT_OK
    assert sess.proxy == "no_proxy"
    assert modes == ["no_proxy"]

    assert sess.execute(["proxy", "bogus"]) == EXIT_USAGE
    assert "未知代理模式" in capsys.readouterr().out


def test_progress_command_toggles(capsys):
    sess = session.ReplSession()
    assert sess.execute(["progress"]) == EXIT_OK
    assert "on" in capsys.readouterr().out

    assert sess.execute(["progress", "off"]) == EXIT_OK
    assert sess.show_progress is False

    assert sess.execute(["progress", "on"]) == EXIT_OK
    assert sess.show_progress is True

    assert sess.execute(["progress", "x"]) == EXIT_USAGE


# ---------------------------------------------------------------- 循环控制
def test_eof_exits_zero(monkeypatch, capsys):
    code, out, _ = run_session(monkeypatch, capsys, [])
    assert code == EXIT_OK
    assert out == "\n"


def test_exit_returns_last_code(monkeypatch, capsys):
    code, _, _ = run_session(monkeypatch, capsys, ["bogus", "exit"])
    assert code == EXIT_USAGE


def test_quit_aliases(monkeypatch, capsys):
    for word in ("quit", "q"):
        code, _, _ = run_session(monkeypatch, capsys, [word])
        assert code == EXIT_OK


def test_keyboard_interrupt_cancels_line_then_continues(monkeypatch, capsys):
    """Ctrl-C 只取消当前行，会话继续。"""

    class InterruptingInput:
        def __init__(self):
            self.calls = 0

        def __call__(self, prompt=""):
            self.calls += 1
            if self.calls == 1:
                raise KeyboardInterrupt
            return "exit"

    fake = InterruptingInput()
    monkeypatch.setattr("builtins.input", fake)
    sess = session.ReplSession()
    assert sess.run() == EXIT_OK
    assert fake.calls == 2


def test_blank_lines_are_skipped(monkeypatch, capsys):
    code, out, _ = run_session(monkeypatch, capsys, ["", "   ", "exit"])
    assert code == EXIT_OK
    assert "未知命令" not in out


def test_cwd_prompt_sequence(monkeypatch, capsys):
    """提示符随 cd 变化。"""
    _, _, fake = run_session(monkeypatch, capsys, ["cd bilibili", "cd ..", "exit"])
    assert fake.prompts == ["\\>>>", "\\bilibili>>>", "\\>>>"]


# ---------------------------------------------------------------- 分词
def test_split_keeps_windows_backslashes():
    assert session._split(r"DownloadVideo -o C:\out\a.mp4") == [
        "DownloadVideo",
        "-o",
        r"C:\out\a.mp4",
    ]


def test_split_handles_quoted_paths():
    assert session._split('DownloadVideo -o "C:\\out dir\\a.mp4"') == [
        "DownloadVideo",
        "-o",
        r"C:\out dir\a.mp4",
    ]


def test_split_unbalanced_quote_falls_back():
    assert session._split('DownloadVideo "oops') == ["DownloadVideo", '"oops']


def test_split_collapses_repeated_spaces():
    assert session._split("cd    bilibili") == ["cd", "bilibili"]


# ---------------------------------------------------------------- 入口
def test_entry_run_has_no_args(monkeypatch):
    """python -m platform_cli.repl：无参数进交互。"""
    monkeypatch.setattr("sys.argv", ["platform-cli"])
    called = []
    monkeypatch.setattr(session, "run", lambda: called.append(True) or EXIT_OK)

    assert entry.main(None) == EXIT_OK
    assert called == [True]


def test_entry_delegates_when_args(monkeypatch):
    """python -m platform_cli.repl <args>：等价于命令行壳。"""
    seen = {}
    monkeypatch.setitem(
        __import__("sys").modules,
        "platform_cli.cli.main",
        type("M", (), {"main": staticmethod(lambda a: seen.update(argv=a) or 3)}),
    )
    assert entry.main(["bilibili", "-a", "GetUserInfo"]) == 3
    assert seen["argv"] == ["bilibili", "-a", "GetUserInfo"]


def test_cli_main_enters_repl_without_args(monkeypatch):
    """platform-cli 不带参数时进入 REPL，而不是 argparse 报错。"""
    called = []
    import platform_cli.repl.entry as repl_entry

    monkeypatch.setattr(repl_entry, "main", lambda argv=None: called.append(argv) or 0)
    assert cli_main.main([]) == EXIT_OK
    assert called == [[]]


def test_cli_main_still_parses_with_args(monkeypatch, capsys):
    """带参数时仍走 argparse（未知动作给出提示）。"""
    monkeypatch.setattr("sys.argv", ["platform-cli", "bilibili", "-a", "Bogus"])
    assert cli_main.main(["bilibili", "-a", "Bogus"]) == EXIT_ERROR
    assert "未知操作: Bogus" in capsys.readouterr().out


# ---------------------------------------------------------------- choice / secret
class FakeGetpass:
    """按序喂入密码；耗尽后抛 EOFError。"""

    def __init__(self, lines):
        self._lines = list(lines)
        self.prompts = []

    def __call__(self, prompt=""):
        self.prompts.append(prompt)
        if not self._lines:
            raise EOFError
        return self._lines.pop(0)


@pytest.fixture
def secret_answers(monkeypatch):
    """同时接管 input 与 getpass，返回 (fake_input, fake_getpass)。"""

    def _make(lines, secrets=()):
        fi = FakeInput(lines)
        fg = FakeGetpass(secrets)
        monkeypatch.setattr("builtins.input", fi)
        monkeypatch.setattr(session.getpass, "getpass", fg)
        return fi, fg

    return _make


def test_download_user_info_asks_format_and_password(
    monkeypatch, fake_actions, secret_answers
):
    """导出 cookies：先问路径，再把 txt/zip 作为选项渲染，选 zip 后追问密码。"""
    fi, fg = secret_answers(["ck.zip", "2"], ["s3cret"])
    sess = session.ReplSession(cwd=("BILIBILI",))

    assert sess.execute(["DownloadUserInfo"]) == EXIT_OK
    assert fi.prompts[0] == "导出路径(cookies.txt/.zip):"
    _, ctx = fake_actions[-1]
    assert ctx.format == "zip"
    assert ctx.password == "s3cret"
    assert fg.prompts == ["ZIP密码(留空不加密):"]


def test_download_user_info_txt_skips_password(
    monkeypatch, fake_actions, secret_answers
):
    """选 txt 时不追问密码（when 条件不成立）。"""
    _fi, fg = secret_answers(["ck.txt", "1"])
    sess = session.ReplSession(cwd=("BILIBILI",))

    assert sess.execute(["DownloadUserInfo"]) == EXIT_OK
    _, ctx = fake_actions[-1]
    assert ctx.format == "txt"
    assert ctx.password == ""
    assert fg.prompts == []


def test_download_user_info_choice_retries_on_invalid(
    monkeypatch, fake_actions, secret_answers
):
    """导出方式输入非法时重试，提示带上可选值；序号与取值都接受。"""
    fi, _ = secret_answers(["ck.txt", "9", "1"])
    sess = session.ReplSession(cwd=("BILIBILI",))

    assert sess.execute(["DownloadUserInfo"]) == EXIT_OK
    assert fi.prompts[-1] == "输入非法,请重新输入(txt/zip):"
    assert fake_actions[-1][1].format == "txt"


def test_download_user_info_choice_accepts_name(
    monkeypatch, fake_actions, secret_answers
):
    """直接输入取值（zip）而不是序号也能识别。"""
    secret_answers(["ck.zip", "zip"], ["pw"])
    sess = session.ReplSession(cwd=("BILIBILI",))

    assert sess.execute(["DownloadUserInfo"]) == EXIT_OK
    _, ctx = fake_actions[-1]
    assert (ctx.format, ctx.password) == ("zip", "pw")


def test_download_user_info_empty_choice_takes_default(
    monkeypatch, fake_actions, secret_answers
):
    """导出方式直接回车 -> 取默认 txt。"""
    secret_answers(["ck.txt", ""])
    sess = session.ReplSession(cwd=("BILIBILI",))

    assert sess.execute(["DownloadUserInfo"]) == EXIT_OK
    assert fake_actions[-1][1].format == "txt"


def test_download_user_info_inline_format_skips_prompts(
    monkeypatch, fake_actions, secret_answers
):
    """内联 -f zip -p 时不再交互。"""
    fi, fg = secret_answers([])
    sess = session.ReplSession(cwd=("BILIBILI",))

    code = sess.execute(["DownloadUserInfo", "-o", "ck.zip", "-f", "zip", "-p", "pw"])
    assert code == EXIT_OK
    assert fi.prompts == []
    assert fg.prompts == []
    _, ctx = fake_actions[-1]
    assert (ctx.output, ctx.format, ctx.password) == ("ck.zip", "zip", "pw")


def test_get_user_info_prompts_nothing(monkeypatch, fake_actions, secret_answers):
    """GetUserInfo 参数全可选且无 when，完全不追问。"""
    fi, fg = secret_answers([])
    sess = session.ReplSession(cwd=("BILIBILI",))

    assert sess.execute(["GetUserInfo"]) == EXIT_OK
    assert fi.prompts == []
    assert fg.prompts == []
    assert fake_actions[-1][1].output == ""
