"""main.py CLI 参数解析测试（全部 mock，不触网）。

重点验证 `--proxy` 参数会转发到 RunTimeConfig.session.set_proxy_mode，
即 CLI 与共享代理会话（网络核心）之间的调用联动。
"""

import sys

import pytest

import RunTimeConfig
import main as cli_main


def _run_cli(args: list[str], monkeypatch) -> list[str]:
	"""用给定 argv 调用 cli_main.main()，返回 set_proxy_mode 收到的模式列表。"""
	monkeypatch.setattr(sys, "argv", ["platform-cli", *args])
	modes: list[str] = []
	monkeypatch.setattr(
		RunTimeConfig.session, "set_proxy_mode",
		lambda mode: modes.append(mode),
	)
	cli_main.main()
	return modes


def test_cli_proxy_default_auto(monkeypatch):
	"""未传 --proxy 时默认走 auto 模式。"""
	modes = _run_cli(["bilibili", "--Action", "x", "https://www.bilibili.com"], monkeypatch)
	assert modes == [RunTimeConfig.ProxyMode.AUTO]


def test_cli_proxy_no_proxy(monkeypatch):
	modes = _run_cli(
		["bilibili", "--Action", "x", "--proxy", "no_proxy", "https://www.bilibili.com"],
		monkeypatch,
	)
	assert modes == [RunTimeConfig.ProxyMode.NO_PROXY]


def test_cli_proxy_auto_with_proxy(monkeypatch):
	modes = _run_cli(
		["bilibili", "--Action", "x", "--proxy", "auto_with_proxy", "https://www.bilibili.com"],
		monkeypatch,
	)
	assert modes == [RunTimeConfig.ProxyMode.AUTO_WITH_PROXY]


def test_cli_invalid_proxy_rejected(monkeypatch):
	"""非法代理模式应由 argparse 的 choices 校验拒绝（SystemExit）。"""
	monkeypatch.setattr(sys, "argv", [
		"platform-cli", "bilibili", "--Action", "x",
		"--proxy", "bogus", "https://www.bilibili.com",
	])
	with pytest.raises(SystemExit):
		cli_main.main()