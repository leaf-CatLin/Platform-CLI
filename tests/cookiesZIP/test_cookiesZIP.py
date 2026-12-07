"""cookiesZIP 包测试（全部 mock 交互，不触网）。

验证：
- OutputCookies 的分发逻辑（DownloadUserInfo + cookies 非空 -> 交互选择 1/2）
- cookiesTXT.main() 能写出 cookies.txt
"""

import RunTimeConfig
import cookiesZIP
import cookiesZIP.cookiesTXT as cookiesTXT


def _setup(cookies=None, action="DownloadUserInfo"):
	RunTimeConfig.RunTimeConfig.cookies = cookies or {}
	RunTimeConfig.RunTimeConfig.Action = action


def test_output_cookies_not_download_action():
	"""Action 不是 DownloadUserInfo 时什么都不做。"""
	_setup({"SESSDATA": "x"}, action="GetUserInfo")
	cookiesZIP.OutputCookies()  # 不应抛异常


def test_output_cookies_empty_cookies(capsys):
	"""cookies 为空时提示需要登录。"""
	_setup({})
	cookiesZIP.OutputCookies()
	assert "请携带-l/--login" in capsys.readouterr().out


def test_output_cookies_choose_txt(monkeypatch):
	"""选择 1 -> cookiesTXT.main()；非法输入重试后再选合法项。"""
	_run = []
	monkeypatch.setattr(cookiesTXT, "main", lambda: _run.append("txt"))
	monkeypatch.setattr("builtins.input", lambda _: "1")
	_setup({"SESSDATA": "x"})
	cookiesZIP.OutputCookies()
	assert _run == ["txt"]


def test_output_cookies_choose_zip(monkeypatch):
	_run = []
	monkeypatch.setattr(cookiesZIP.ZIP, "main", lambda: _run.append("zip"))
	monkeypatch.setattr("builtins.input", lambda _: "2")
	_setup({"SESSDATA": "x"})
	cookiesZIP.OutputCookies()
	assert _run == ["zip"]


def test_output_cookies_retry_on_invalid(monkeypatch):
	"""首个输入非法（如 3）时重试，直到输入合法。"""
	_run = []
	inputs = iter(["3", "1"])
	monkeypatch.setattr(cookiesTXT, "main", lambda: _run.append("txt"))
	monkeypatch.setattr("builtins.input", lambda _: next(inputs))
	_setup({"SESSDATA": "x"})
	cookiesZIP.OutputCookies()
	assert _run == ["txt"]


def test_cookies_txt_writes_file(tmp_path, monkeypatch):
	"""cookiesTXT.main() 按 RunTimeConfig.output 写出 Mozilla 格式 cookies.txt。"""
	out = tmp_path / "cookies.txt"
	monkeypatch.setattr(RunTimeConfig.RunTimeConfig, "output", str(out))
	monkeypatch.setattr(RunTimeConfig.RunTimeConfig, "cookies", {"SESSDATA": "abc", "bili_jct": "def"})
	cookiesTXT.main()
	content = out.read_text(encoding=RunTimeConfig.encoding)
	assert "SESSDATA" in content
	assert "abc" in content
	assert "bili_jct" in content
	assert ".bilibili.com" in content
