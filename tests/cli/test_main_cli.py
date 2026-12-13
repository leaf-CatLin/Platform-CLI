"""CLI 壳参数解析与分发测试（全部 mock，不触网）。

覆盖：
- ``--proxy`` 转发到内核共享会话
- 非法代理模式由 argparse 拒绝
- url 可选
- 未知/空 Action 友好提示且返回非零退出码
- ``--no-progress`` 关闭进度条
- 退出码映射（未登录 / 用法错误）
"""

import sys

import pytest

import main as cli_main
import RunTimeConfig
import session as sessionModel
from platform_cli.cli import actions as cli_actions
from platform_cli.cli.actions import CliContext
from platform_cli.cli.main import apply_args, build_parser


def _run_cli(args: list[str], monkeypatch) -> list[str]:
    """用给定 argv 调用 cli_main.main()，返回 set_proxy_mode 收到的模式列表。"""
    monkeypatch.setattr(sys, "argv", ["platform-cli", *args])
    modes: list[str] = []
    monkeypatch.setattr(
        sessionModel.session,
        "set_proxy_mode",
        lambda mode: modes.append(mode),
    )
    cli_main.main()
    return modes


# ---------- 代理模式转发 ----------


def test_cli_proxy_default_auto(monkeypatch):
    """未传 --proxy 时默认走 auto 模式（url 可选，可不带）。"""
    modes = _run_cli(["bilibili", "--Action", "x"], monkeypatch)
    assert modes == [sessionModel.ProxyMode.AUTO]


def test_cli_proxy_no_proxy(monkeypatch):
    modes = _run_cli(
        ["bilibili", "--Action", "x", "--proxy", "no_proxy"],
        monkeypatch,
    )
    assert modes == [sessionModel.ProxyMode.NO_PROXY]


def test_cli_proxy_auto_with_proxy(monkeypatch):
    modes = _run_cli(
        ["bilibili", "--Action", "x", "--proxy", "auto_with_proxy"],
        monkeypatch,
    )
    assert modes == [sessionModel.ProxyMode.AUTO_WITH_PROXY]


def test_cli_invalid_proxy_rejected(monkeypatch):
    """非法代理模式应由 argparse 的 choices 校验拒绝（SystemExit）。"""
    monkeypatch.setattr(
        sys,
        "argv",
        ["platform-cli", "bilibili", "--Action", "x", "--proxy", "bogus"],
    )
    with pytest.raises(SystemExit):
        cli_main.main()


# ---------- url 可选 ----------


def test_cli_url_optional(monkeypatch):
    """url 现在可选：GetUserInfo 这类操作不再需要传无意义的链接。"""
    calls = []
    monkeypatch.setattr(cli_main, "Bilibili_use", lambda: calls.append(1))
    monkeypatch.setattr(sys, "argv", ["platform-cli", "bilibili", "-a", "GetUserInfo"])
    cli_main.main()
    assert RunTimeConfig.RunTimeConfig.url == ""
    assert calls == [1]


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


# ---------- RunTimeConfig 同步 ----------


def test_apply_args_syncs_legacy_config():
    """解析结果同步到旧 RunTimeConfig 全局状态（历史脚本依赖）。"""
    ctx = apply_args(
        build_parser().parse_args(
            ["bilibili", "-a", "DownloadVideo", "-o", "out.mp4", "-u", "BV1x"]
        )
    )
    assert RunTimeConfig.RunTimeConfig.platform == "bilibili"
    assert RunTimeConfig.RunTimeConfig.Action == "DownloadVideo"
    assert RunTimeConfig.RunTimeConfig.output == "out.mp4"
    assert RunTimeConfig.RunTimeConfig.url == "BV1x"
    assert ctx.output == "out.mp4"
