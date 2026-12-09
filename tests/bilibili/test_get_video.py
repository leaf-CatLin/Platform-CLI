"""bilibili/GetVideo.py 单元测试（全部 mock session，不触网）。

验证 GetM4sFileUrl：
- 先调 view 接口拿 cid，再调 playurl（fnval=4048 / fnver=0）拿 dash 音视频 URL
- 设置 Referer 头、透传 cookies、失败安全返回 ("", "")
"""

import RunTimeConfig
import bilibili.GetVideo as gv


class FakeResponse:
	def __init__(self, payload):
		self._payload = payload

	def json(self):
		return self._payload


def test_get_m4s_url_success(monkeypatch):
	"""正常流程：view 返回 cid，playurl 返回 dash 音视频 URL。"""
	recorded = {}
	view_payload = {"code": 0, "data": {"pages": [{"cid": 10086}]}}
	play_payload = {
		"code": 0,
		"data": {
			"dash": {
				"video": [{"id": 32, "baseUrl": "https://v.m4s"}],
				"audio": [{"id": 30280, "baseUrl": "https://a.m4s"}],
			}
		},
	}

	def fake_get(url, **kwargs):
		recorded[url] = kwargs
		return FakeResponse(view_payload if "web-interface/view" in url else play_payload)

	monkeypatch.setattr(gv.session, "get", fake_get)
	assert gv.GetM4sFileUrl("BV1Bu1jzgEaS") == ("https://v.m4s", "https://a.m4s")

	# view 请求：bvid 参数
	view_kw = recorded["https://api.bilibili.com/x/web-interface/view"]
	assert view_kw["params"] == {"bvid": "BV1Bu1jzgEaS"}

	# playurl 请求：bvid/cid/fnval=4048/fnver=0
	play_kw = recorded["https://api.bilibili.com/x/player/playurl"]
	assert play_kw["params"] == {
		"bvid": "BV1Bu1jzgEaS",
		"cid": "10086",
		"fnval": 4048,
		"fnver": 0,
	}

	# Referer 头精确到 video/{bvid}
	assert gv.session.headers.get("Referer") == "https://www.bilibili.com/video/BV1Bu1jzgEaS"


def test_get_m4s_url_uses_backup_url(monkeypatch):
	"""视频流无 baseUrl 时回退 backupUrl 第一个。"""
	view_payload = {"code": 0, "data": {"pages": [{"cid": 1}]}}
	play_payload = {
		"code": 0,
		"data": {
			"dash": {
				"video": [{"backupUrl": ["https://v-backup.m4s"]}],
				"audio": [{"baseUrl": "https://a.m4s"}],
			}
		},
	}

	def fake_get(url, **kwargs):
		return FakeResponse(view_payload if "web-interface/view" in url else play_payload)

	monkeypatch.setattr(gv.session, "get", fake_get)
	assert gv.GetM4sFileUrl("BV1") == ("https://v-backup.m4s", "https://a.m4s")


def test_get_m4s_url_cookies_passed(monkeypatch):
	"""cookies 透传给 view 与 playurl 两个请求。"""
	recorded = {}
	view_payload = {"code": 0, "data": {"pages": [{"cid": 7}]}}
	play_payload = {"code": 0, "data": {"dash": {"video": [], "audio": []}}}
	cks = {"SESSDATA": "abc"}

	def fake_get(url, **kwargs):
		recorded[url] = kwargs
		return FakeResponse(view_payload if "web-interface/view" in url else play_payload)

	monkeypatch.setattr(gv.session, "get", fake_get)
	gv.GetM4sFileUrl("BV1", cks)
	assert recorded["https://api.bilibili.com/x/web-interface/view"]["cookies"] == cks
	assert recorded["https://api.bilibili.com/x/player/playurl"]["cookies"] == cks


def test_get_m4s_url_view_fails(monkeypatch):
	"""view 接口 code != 0 时返回 ("", "")。"""
	view_payload = {"code": -404, "message": "啥都木有"}

	def fake_get(url, **kwargs):
		return FakeResponse(view_payload)

	monkeypatch.setattr(gv.session, "get", fake_get)
	assert gv.GetM4sFileUrl("BV1") == ("", "")


def test_get_m4s_url_no_pages(monkeypatch):
	"""view 返回无 pages（多P/空）时返回 ("", "")。"""
	view_payload = {"code": 0, "data": {}}

	def fake_get(url, **kwargs):
		return FakeResponse(view_payload)

	monkeypatch.setattr(gv.session, "get", fake_get)
	assert gv.GetM4sFileUrl("BV1") == ("", "")


def test_get_m4s_url_playurl_fails(monkeypatch):
	"""playurl 接口 code != 0 时返回 ("", "")。"""
	view_payload = {"code": 0, "data": {"pages": [{"cid": 1}]}}
	play_payload = {"code": -400, "message": "请求错误"}

	def fake_get(url, **kwargs):
		return FakeResponse(view_payload if "web-interface/view" in url else play_payload)

	monkeypatch.setattr(gv.session, "get", fake_get)
	assert gv.GetM4sFileUrl("BV1") == ("", "")


def test_get_m4s_url_no_dash(monkeypatch):
	"""playurl 无 dash（如未用 fnval=4048）时返回 ("", "")，不抛异常。"""
	view_payload = {"code": 0, "data": {"pages": [{"cid": 1}]}}
	play_payload = {"code": 0, "data": {"quality": 16, "format": "flv"}}

	def fake_get(url, **kwargs):
		return FakeResponse(view_payload if "web-interface/view" in url else play_payload)

	monkeypatch.setattr(gv.session, "get", fake_get)
	assert gv.GetM4sFileUrl("BV1") == ("", "")


def test_pick_url_prefers_base(monkeypatch):
	"""_pick_url 优先 baseUrl，其次 backupUrl。"""
	monkeypatch.setattr(gv, "session", gv.session)  # no-op，仅保证导入
	assert gv._pick_url({"baseUrl": "b1", "backupUrl": ["bk1"]}) == "b1"
	assert gv._pick_url({"backupUrl": ["bk1", "bk2"]}) == "bk1"
	assert gv._pick_url({}) == ""
	assert gv._pick_url(None) == ""