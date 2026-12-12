"""main.py CLI 参数解析测试（全部 mock，不触网）。

重点验证 `--proxy` 参数会转发到 sessionModel.session.set_proxy_mode，
即 CLI 与共享代理会话（网络核心）之间的调用联动。
"""

import sys

import pytest

import main as cli_main
import RunTimeConfig
import session as sessionModel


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
        [
            "platform-cli",
            "bilibili",
            "--Action",
            "x",
            "--proxy",
            "bogus",
        ],
    )
    with pytest.raises(SystemExit):
        cli_main.main()


# ---------- url 可选（CLI 简化） ----------


def test_cli_url_optional(monkeypatch):
    """url 现在可选：GetUserInfo 这类操作不再需要传无意义的链接。"""
    calls = []
    # 用户重构后 ACTIONS 分发已移至 main.Bilibili_use()（原 bilibili.main）
    monkeypatch.setattr(cli_main, "Bilibili_use", lambda: calls.append(1))
    monkeypatch.setattr(sys, "argv", ["platform-cli", "bilibili", "-a", "GetUserInfo"])
    cli_main.main()
    assert RunTimeConfig.RunTimeConfig.url == ""
    assert calls == [1]


# ---------- 未知 Action 分发（预留接口的兜底） ----------


def test_cli_unknown_action_lists_supported(monkeypatch, capsys):
    """未知 Action 不崩溃，友好提示并列出已注册动作。"""
    monkeypatch.setattr(sys, "argv", ["platform-cli", "bilibili", "-a", "Bogus"])
    cli_main.main()  # 不应抛异常
    out = capsys.readouterr().out
    assert "未知操作" in out
    assert "GetUserInfo" in out
    assert "DownloadUserInfo" in out
