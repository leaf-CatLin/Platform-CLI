"""bilibili/login.py 单元测试（对准主树 bilibili 分支当前实现行为）。

全部网络调用均被 monkeypatch，不触碰真实网络。
注意：以下断言锁定的是当前主树代码的真实行为，个别地方（已标注）是
尚未实现的占位或疑似缺陷，修代码时需同步更新对应断言。
"""

import json

import pytest

import RunTimeConfig
import bilibili.login as login


# ---------- 模块级 _session 配置 ----------

def test_module_session_config():
	"""login._session 应为 requests.Session，且按 login.py 顶部配置初始化。"""
	assert isinstance(login._session, pytest.importorskip("requests").Session)
	assert login._session.trust_env is False
	assert login._session.verify == RunTimeConfig.verify
	assert login._session.headers.get("Referer") == "https://www.bilibili.com"
	assert login._session.headers.get("User-Agent") == RunTimeConfig.headers["User-Agent"]


# ---------- Auth ----------

class FakeResponse:
	def __init__(self, status_code=200, payload=None):
		self.status_code = status_code
		self._payload = payload
		self.text = "fake-body"

	def json(self):
		return self._payload


def test_auth_success(monkeypatch):
	"""200 时返回 response.json() 的结果。"""
	payload = {"code": 0, "data": {"uname": "test"}}
	monkeypatch.setattr(login._session, "get", lambda *a, **k: FakeResponse(200, payload))
	assert login.Auth({"SESSDATA": "x"}) == payload


def test_auth_http_error(monkeypatch):
	"""非 200 时返回 ("Error", 消息)，消息内带状态码。"""
	monkeypatch.setattr(login._session, "get", lambda *a, **k: FakeResponse(500))
	result = login.Auth({"SESSDATA": "x"})
	assert isinstance(result, tuple)
	assert result[0] == "Error"
	assert "500" in result[1]


# ---------- LoginFromCookiesDist ----------

def test_login_from_cookies_dist_success(monkeypatch):
	"""Auth 返回 code==0（int）时原样返回 cookies。"""
	cookies = {"SESSDATA": "abc"}
	monkeypatch.setattr(login, "Auth", lambda c: {"code": 0})
	assert login.LoginFromCookiesDist(cookies) == cookies


def test_login_from_cookies_dist_code_str_zero(monkeypatch):
	"""code 为字符串 "0" 同样算登录成功。"""
	cookies = {"SESSDATA": "abc"}
	monkeypatch.setattr(login, "Auth", lambda c: {"code": "0"})
	assert login.LoginFromCookiesDist(cookies) == cookies


def test_login_from_cookies_dist_bad_code(monkeypatch):
	"""code 非 0（如 -101）时返回 {}。"""
	monkeypatch.setattr(login, "Auth", lambda c: {"code": -101})
	assert login.LoginFromCookiesDist({"SESSDATA": "x"}) == {}


def test_login_from_cookies_dist_non_dict_info(monkeypatch):
	"""Auth 返回非 dict（如错误 tuple）时返回 {}。"""
	monkeypatch.setattr(login, "Auth", lambda c: ("Error", "boom"))
	assert login.LoginFromCookiesDist({"SESSDATA": "x"}) == {}


# ---------- LoginFromCookiesFile ----------

def test_login_from_cookies_file_not_str():
	assert login.LoginFromCookiesFile(123) == {}


def test_login_from_cookies_file_not_exist(tmp_path):
	assert login.LoginFromCookiesFile(str(tmp_path / "nope.txt")) == {}


def _write_netscape_cookie_file(path, name="SESSDATA", value="abc123"):
	content = (
		"# Netscape HTTP Cookie File\n"
		f".bilibili.com\tTRUE\t/\tTRUE\t0\t{name}\t{value}\n"
	)
	path.write_text(content, encoding=RunTimeConfig.encoding)


def test_login_from_cookies_file_success(tmp_path, monkeypatch):
	"""cookies.txt 能解析出 name/value 字典，且 Auth 通过时返回该字典。"""
	p = tmp_path / "cookies.txt"
	_write_netscape_cookie_file(p)
	monkeypatch.setattr(login, "Auth", lambda c: {"code": 0})
	assert login.LoginFromCookiesFile(str(p)) == {"SESSDATA": "abc123"}


def test_login_from_cookies_file_bad_code(tmp_path, monkeypatch):
	p = tmp_path / "cookies.txt"
	_write_netscape_cookie_file(p)
	monkeypatch.setattr(login, "Auth", lambda c: {"code": -101})
	assert login.LoginFromCookiesFile(str(p)) == {}


# ---------- LoginFromJson ----------

def test_login_from_json_not_str():
	assert login.LoginFromJson(["a"]) == {}


def test_login_from_json_not_exist(tmp_path):
	assert login.LoginFromJson(str(tmp_path / "nope.json")) == {}


def test_login_from_json_success(tmp_path, monkeypatch):
	"""JSON 文件内容被 json.loads 后传入 Auth，通过时原样返回。"""
	payload = {"SESSDATA": "abc"}
	p = tmp_path / "cookies.json"
	p.write_text(json.dumps(payload), encoding=RunTimeConfig.encoding)
	monkeypatch.setattr(login, "Auth", lambda c: {"code": 0})
	assert login.LoginFromJson(str(p)) == payload


def test_login_from_json_bad_code(tmp_path, monkeypatch):
	p = tmp_path / "cookies.json"
	p.write_text(json.dumps({"SESSDATA": "abc"}), encoding=RunTimeConfig.encoding)
	monkeypatch.setattr(login, "Auth", lambda c: {"code": -101})
	assert login.LoginFromJson(str(p)) == {}


# ---------- Auto 分派 ----------

def test_auto_dispatch_txt(monkeypatch):
	monkeypatch.setattr(login, "LoginFromCookiesFile", lambda f: {"SESSDATA": "t"})
	assert login.Auto("cookies.txt") == {"SESSDATA": "t"}


def test_auto_dispatch_json(monkeypatch):
	monkeypatch.setattr(login, "LoginFromJson", lambda f: {"SESSDATA": "j"})
	assert login.Auto("cookies.json") == {"SESSDATA": "j"}


def test_auto_dispatch_zip_returns_none(monkeypatch):
	"""LoginFromZIP 尚未实现（函数体为空，返回 None），Auto 原样透传。"""
	monkeypatch.setattr(login, "LoginFromZIP", lambda f, password=None: None)
	assert login.Auto("cookies.zip") is None


def test_auto_dispatch_har_returns_none(monkeypatch):
	"""LoginFromHAR 尚未实现（函数体为空，返回 None），Auto 原样透传。"""
	monkeypatch.setattr(login, "LoginFromHAR", lambda f: None)
	assert login.Auto("capture.har") is None


def test_auto_dispatch_dict_string(monkeypatch):
	"""以 { 开头 } 结尾的字符串按 cookies 字典处理。"""
	calls = []
	monkeypatch.setattr(
		login, "LoginFromCookiesDist",
		lambda c: calls.append(c) or {"SESSDATA": "d"},
	)
	assert login.Auto('{"SESSDATA": "d"}') == {"SESSDATA": "d"}
	assert calls == [{"SESSDATA": "d"}]


def test_auto_unknown_string_returns_empty(monkeypatch):
	monkeypatch.setattr(login, "LoginFromCookiesFile", lambda f: {"x": "y"})
	assert login.Auto("unknown_value") == {}


def test_auto_dict_input_returns_result(monkeypatch):
	"""dict 输入直接走 LoginFromCookiesDist 并返回其结果（已修复：补上 return）。"""
	calls = []
	monkeypatch.setattr(login, "LoginFromCookiesDist", lambda c: calls.append(c) or {"SESSDATA": "d"})
	assert login.Auto({"SESSDATA": "d"}) == {"SESSDATA": "d"}
	assert calls == [{"SESSDATA": "d"}]


def test_auto_dict_input_auth_fail(monkeypatch):
	"""dict 输入经 Auth 校验失败时返回 {}。"""
	monkeypatch.setattr(login, "LoginFromCookiesDist", lambda c: {})
	assert login.Auto({"SESSDATA": "bad"}) == {}