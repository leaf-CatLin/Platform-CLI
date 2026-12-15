"""CLI 壳参数解析与分发测试（全部 mock，不触网）。

覆盖：
- ``--proxy`` 转发到内核共享会话
- 非法代理模式由 argparse 拒绝
- url 可选
- 未知/空 Action 友好提示且返回非零退出码
- ``--no-progress`` 关闭进度条
- ``--format`` / ``--zip-password`` 解析与默认值
- 退出码映射（未登录 / 用法错误）
- 无参数时进入交互式壳
"""

import pathlib
import sys

import pytest

from platform_cli.cli import actions as cli_actions
from platform_cli.cli import main as cli_main
from platform_cli.cli.actions import (
    ACTION_PARAMS,
    KIND_CHOICE,
    KIND_SECRET,
    CliContext,
    params_for,
)
from platform_cli.cli.main import apply_args, build_parser
from platform_cli.core import net


def _run_cli(args: list[str], monkeypatch) -> list[str]:
    """用给定 argv 调用 cli_main.main()，返回 set_proxy_mode 收到的模式列表。"""
    monkeypatch.setattr(sys, "argv", ["platform-cli", *args])
    modes: list[str] = []
    monkeypatch.setattr(
        net.session,
        "set_proxy_mode",
        lambda mode: modes.append(mode),
    )
    cli_main.main()
    return modes


# ---------- 代理模式转发 ----------


def test_cli_proxy_default_auto(monkeypatch):
    """未传 --proxy 时默认走 auto 模式（url 可选，可不带）。"""
    modes = _run_cli(["bilibili", "--Action", "x"], monkeypatch)
    assert modes == [net.ProxyMode.AUTO]


def test_cli_proxy_no_proxy(monkeypatch):
    modes = _run_cli(
        ["bilibili", "--Action", "x", "--proxy", "no_proxy"],
        monkeypatch,
    )
    assert modes == [net.ProxyMode.NO_PROXY]


def test_cli_proxy_auto_with_proxy(monkeypatch):
    modes = _run_cli(
        ["bilibili", "--Action", "x", "--proxy", "auto_with_proxy"],
        monkeypatch,
    )
    assert modes == [net.ProxyMode.AUTO_WITH_PROXY]


def test_cli_invalid_proxy_rejected(monkeypatch):
    """非法代理模式应由 argparse 的 choices 校验拒绝（SystemExit 码 2）。"""
    monkeypatch.setattr(
        sys,
        "argv",
        ["platform-cli", "bilibili", "--Action", "x", "--proxy", "bogus"],
    )
    with pytest.raises(SystemExit) as excinfo:
        cli_main.main()
    assert excinfo.value.code == 2


# ---------- url 可选 ----------


def test_cli_url_optional(monkeypatch):
    """url 可选：GetUserInfo 这类操作不再需要传无意义的链接。"""
    seen = []

    def fake_use(ctx):
        seen.append(ctx)
        return 0

    monkeypatch.setattr(sys, "argv", ["platform-cli", "bilibili", "-a", "GetUserInfo"])
    assert cli_main.main(use=fake_use) == 0
    assert seen[0].url == ""


# ---------- 未知 Action ----------


def test_cli_unknown_action_lists_supported(monkeypatch, capsys):
    """未知 Action 不崩溃，友好提示并列出已注册动作。"""
    monkeypatch.setattr(sys, "argv", ["platform-cli", "bilibili", "-a", "Bogus"])
    cli_main.main()
    out = capsys.readouterr().out
    assert "未知操作" in out
    assert "GetUserInfo" in out
    assert "DownloadUserInfo" in out


def test_cli_unknown_action_returns_error_code(monkeypatch):
    """未知 Action 返回非零退出码（供脚本判断）。"""
    monkeypatch.setattr(sys, "argv", ["platform-cli", "bilibili", "-a", "Bogus"])
    assert cli_main.main() == 1


def test_cli_empty_action_hint(monkeypatch, capsys):
    """未指定 Action 时提示并返回非零码。"""
    monkeypatch.setattr(sys, "argv", ["platform-cli", "bilibili"])
    assert cli_main.main() == 1
    assert "未指定操作" in capsys.readouterr().out


# ---------- --no-progress ----------


def test_no_progress_flag_parsed():
    """--no-progress 解析为 show_progress=False。"""
    parser = build_parser()
    args = parser.parse_args(["bilibili", "-a", "x", "--no-progress"])
    ctx = apply_args(args)
    assert ctx.show_progress is False


def test_progress_enabled_by_default():
    """默认开进度条。"""
    ctx = apply_args(build_parser().parse_args(["bilibili", "-a", "x"]))
    assert ctx.show_progress is True


def test_help_lists_no_progress_flag(capsys):
    """帮助输出包含 --no-progress（用户可见的开关必须可发现）。"""
    with pytest.raises(SystemExit):
        build_parser().parse_args(["--help"])
    out = capsys.readouterr().out
    assert "no-progress" in out
    assert "当前支持" in out


# ---------- --format / --zip-password ----------


def test_format_and_password_parsed():
    """--format / --zip-password 落到 CliContext 对应字段。"""
    ctx = apply_args(
        build_parser().parse_args(
            [
                "bilibili",
                "-a",
                "DownloadUserInfo",
                "-o",
                "ck.zip",
                "-f",
                "zip",
                "-p",
                "s3cret",
            ]
        )
    )
    assert ctx.format == "zip"
    assert ctx.password == "s3cret"


def test_format_defaults_empty():
    """未传 --format 时为空，由处理器回落到 txt。"""
    ctx = apply_args(build_parser().parse_args(["bilibili", "-a", "GetUserInfo"]))
    assert ctx.format == ""
    assert ctx.password == ""


def test_invalid_format_rejected(monkeypatch):
    """--format 只接受 txt/zip，其余由 argparse 拒绝。"""
    monkeypatch.setattr(
        sys,
        "argv",
        ["platform-cli", "bilibili", "-a", "DownloadUserInfo", "-f", "yaml"],
    )
    with pytest.raises(SystemExit) as excinfo:
        cli_main.main()
    assert excinfo.value.code == 2


def test_help_lists_format_and_password(capsys):
    """帮助输出包含新增的 --format / --zip-password。"""
    with pytest.raises(SystemExit):
        build_parser().parse_args(["--help"])
    out = capsys.readouterr().out
    assert "format" in out
    assert "zip-password" in out


# ---------- 参数规格完整性 ----------


def test_action_params_cover_all_actions():
    """每个已注册动作都有参数规格（防止新增动作时漏声明）。"""
    for platform, actions in cli_actions.ACTIONS.items():
        specs = ACTION_PARAMS.get(platform, {})
        assert set(specs) == set(actions), f"{platform} 规格与注册表不一致"


def test_download_user_info_declares_format_and_password():
    """DownloadUserInfo 的导出方式与密码都已声明式化（不再藏 input()）。"""
    specs = {spec.name: spec for spec in params_for("BILIBILI", "DownloadUserInfo")}
    assert specs["format"].kind == KIND_CHOICE
    assert [value for value, _ in specs["format"].choices] == ["txt", "zip"]
    assert specs["format"].default == "txt"
    assert specs["format"].options == ("-f", "--format")
    assert specs["password"].kind == KIND_SECRET
    assert specs["password"].options == ("-p", "--zip-password")
    assert specs["password"].when == ("format", "zip")
    assert specs["password"].required is False


def test_format_option_text():
    """choice 的 option_text 用于非法输入提示。"""
    specs = {spec.name: spec for spec in params_for("BILIBILI", "DownloadUserInfo")}
    assert specs["format"].option_text == "txt/zip"


def test_params_for_unknown_returns_empty():
    assert params_for("NOPE", "Whatever") == ()
    assert params_for("BILIBILI", "Nope") == ()


# ---------- 日志落盘路径 ----------


def test_log_target_defaults_into_log_dir():
    """output 非空时日志统一落到 LOG_DIR/<产物名>.log，不散落在产物同级。"""
    ctx = build_parser().parse_args(
        ["bilibili", "-a", "DownloadVideo", "-o", "out/video.mp4", "-u", "BV1"]
    )
    assert cli_main.log_target(ctx) == cli_main.LOG_DIR / "video.log"


def test_log_target_uses_download_log_verbatim():
    """--Download-log 显式指定时原样使用（不塞进 log/）。"""
    ctx = build_parser().parse_args(
        [
            "bilibili",
            "-a",
            "DownloadVideo",
            "-o",
            "out.mp4",
            "--Download-log",
            "a/b.log",
        ]
    )
    assert cli_main.log_target(ctx) == pathlib.Path("a/b.log")


def test_log_target_none_without_output():
    """无 output 且无 --Download-log 时不落盘。"""
    ctx = build_parser().parse_args(["bilibili", "-a", "GetUserInfo"])
    assert cli_main.log_target(ctx) is None


def test_log_path_for_output_flattens_names():
    """不同目录下的同名产物映射到同一个日志文件名（平铺，不建子目录）。"""
    assert cli_main.log_path_for_output("a/out.mp4").name == "out.log"
    assert cli_main.log_path_for_output("b/c/out.mp4").name == "out.log"
    assert cli_main.log_path_for_output("a/out.mp4").parent == cli_main.LOG_DIR


def test_write_logs_creates_log_dir(tmp_path, monkeypatch):
    """write_logs 自动创建 log/ 目录并写入缓冲内容。"""
    monkeypatch.chdir(tmp_path)
    cli_main.write_logs(pathlib.Path("log") / "x.log")
    assert (tmp_path / "log" / "x.log").is_file()


# ---------- 退出码 ----------


def test_unauthenticated_returns_auth_code(monkeypatch):
    """未登录时 GetUserInfo 返回 EXIT_AUTH。"""
    ctx = CliContext(platform="bilibili", action="GetUserInfo", cookies={})
    assert cli_actions.bilibili_get_user_info(ctx) == cli_actions.EXIT_AUTH


def test_download_with_invalid_source_returns_usage_code(monkeypatch):
    """无法识别 BV 号时返回用法错误码（内核抛 InputError，不触网）。"""
    ctx = CliContext(
        platform="bilibili",
        action="DownloadVideo",
        url="这不是一个BV号",
        output="out.mp4",
    )
    assert cli_actions.bilibili_download_video(ctx) == cli_actions.EXIT_USAGE


def test_actions_registry_shape():
    """注册表包含三个 bilibili 动作。"""
    assert set(cli_actions.actions_for("bilibili")) == {
        "GetUserInfo",
        "DownloadUserInfo",
        "DownloadVideo",
    }
    assert cli_actions.actions_for("unknown") == {}


def test_supported_platforms():
    assert cli_actions.supported_platforms() == ["BILIBILI"]


# ---------- 上下文搬运 ----------


def test_apply_args_maps_fields():
    """解析结果完整搬到 CliContext（不再写任何全局状态）。"""
    ctx = apply_args(
        build_parser().parse_args(
            ["bilibili", "-a", "DownloadVideo", "-o", "out.mp4", "-u", "BV1x"]
        )
    )
    assert ctx.platform == "bilibili"
    assert ctx.action == "DownloadVideo"
    assert ctx.output == "out.mp4"
    assert ctx.url == "BV1x"


# ---------- 无参数进入交互式壳 ----------


def test_no_args_enters_repl(monkeypatch):
    """不带参数时交给交互式壳（返回它的退出码）。"""
    from platform_cli.repl import entry

    called = []

    def fake_repl(argv):
        called.append(argv)
        return 0

    monkeypatch.setattr(entry, "main", fake_repl)
    monkeypatch.setattr(sys, "argv", ["platform-cli"])
    assert cli_main.main() == 0
    assert called == [[]]
