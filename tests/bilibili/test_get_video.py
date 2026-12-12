"""bilibili/GetVideo.py 单元测试（全部 mock session，不触网）。

验证：
- GetM4sFileUrl：先调 view 接口拿 cid，再调 playurl（fnval=4048 / fnver=0）拿 dash 音视频 URL
- DownloadM4SFile：流式下载 m4s 到本地（自动建目录、Referer/ cookies 透传、HTTP 错误处理）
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


def test_get_m4s_url_stream_no_url(monkeypatch):
	"""dash 流对象存在但无 baseUrl/backupUrl 时返回 ("", "")。"""
	view_payload = {"code": 0, "data": {"pages": [{"cid": 1}]}}
	play_payload = {
		"code": 0,
		"data": {
			"dash": {
				"video": [{"id": 32}],
				"audio": [{"id": 30280}],
			}
		},
	}

	def fake_get(url, **kwargs):
		return FakeResponse(view_payload if "web-interface/view" in url else play_payload)

	monkeypatch.setattr(gv.session, "get", fake_get)
	assert gv.GetM4sFileUrl("BV1") == ("", "")


# ---------- DownloadM4SFile ----------

class FakeStreamResponse:
	"""流式响应：iter_content 分块 yield，raise_for_status 由状态码控制。"""

	def __init__(self, chunks, status_code=200):
		self._chunks = chunks
		self.status_code = status_code

	def iter_content(self, chunk_size=8192):
		assert chunk_size == 8192
		return iter(self._chunks)

	def raise_for_status(self):
		if self.status_code >= 400:
			import requests
			raise requests.HTTPError(f"HTTP {self.status_code}")


def test_download_m4s_success(tmp_path, monkeypatch):
	"""流式下载：分块写入 OutputPath，Referer 设为 bilibili 根域。"""
	recorded = {}

	def fake_get(url, **kwargs):
		recorded["url"] = url
		recorded.update(kwargs)
		return FakeStreamResponse([b"part1-", b"part2-", b"part3"])

	monkeypatch.setattr(gv.session, "get", fake_get)
	out = tmp_path / "video.m4s"
	gv.DownloadM4SFile("https://cdn/v.m4s", str(out))

	assert out.read_bytes() == b"part1-part2-part3"
	assert recorded["url"] == "https://cdn/v.m4s"
	assert recorded["stream"] is True
	assert gv.session.headers.get("Referer") == "https://www.bilibili.com"


def test_download_m4s_creates_parent_dir(tmp_path, monkeypatch):
	"""OutputPath 的父目录不存在时自动创建。"""
	monkeypatch.setattr(gv.session, "get", lambda *a, **k: FakeStreamResponse([b"x"]))
	out = tmp_path / "nested" / "dir" / "a.m4s"
	gv.DownloadM4SFile("https://cdn/a.m4s", str(out))
	assert out.exists()
	assert out.read_bytes() == b"x"


def test_download_m4s_cookies_passed(tmp_path, monkeypatch):
	"""cookies 透传给下载请求。"""
	recorded = {}
	cks = {"SESSDATA": "abc"}

	def fake_get(url, **kwargs):
		recorded.update(kwargs)
		return FakeStreamResponse([b"x"])

	monkeypatch.setattr(gv.session, "get", fake_get)
	gv.DownloadM4SFile("https://cdn/v.m4s", str(tmp_path / "v.m4s"), cookies=cks)
	assert recorded["cookies"] == cks


def test_download_m4s_http_error(tmp_path, monkeypatch):
	"""HTTP 非 200 时 raise_for_status 抛异常。"""
	monkeypatch.setattr(gv.session, "get", lambda *a, **k: FakeStreamResponse([], status_code=403))
	import pytest
	with pytest.raises(Exception):
		gv.DownloadM4SFile("https://cdn/v.m4s", str(tmp_path / "v.m4s"))