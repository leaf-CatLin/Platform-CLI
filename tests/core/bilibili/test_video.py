"""platform_cli.core.bilibili.video 单元测试（全部 mock session / subprocess，不触网）。

验证：
- GetM4sFileUrl：先调 view 接口拿 cid，再调 playurl（fnval=4048 / fnver=0）拿 dash 音视频 URL
- DownloadM4SFile：流式下载 m4s 到本地（自动建目录、Referer/ cookies 透传、HTTP 错误处理）
- MergeFile：ffmpeg 定位（软件目录自带 > 系统 PATH）与合并命令执行、失败兜底
- 设置 Referer 头、透传 cookies、失败安全返回 ("", "")
"""

import pathlib
import subprocess
import sys

import pytest
import requests

import platform_cli.core.bilibili.video as gv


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
        return FakeResponse(
            view_payload if "web-interface/view" in url else play_payload
        )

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
    assert (
        gv.session.headers.get("Referer")
        == "https://www.bilibili.com/video/BV1Bu1jzgEaS"
    )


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
        return FakeResponse(
            view_payload if "web-interface/view" in url else play_payload
        )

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
        return FakeResponse(
            view_payload if "web-interface/view" in url else play_payload
        )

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
        return FakeResponse(
            view_payload if "web-interface/view" in url else play_payload
        )

    monkeypatch.setattr(gv.session, "get", fake_get)
    assert gv.GetM4sFileUrl("BV1") == ("", "")


def test_get_m4s_url_no_dash(monkeypatch):
    """playurl 无 dash（如未用 fnval=4048）时返回 ("", "")，不抛异常。"""
    view_payload = {"code": 0, "data": {"pages": [{"cid": 1}]}}
    play_payload = {"code": 0, "data": {"quality": 16, "format": "flv"}}

    def fake_get(url, **kwargs):
        return FakeResponse(
            view_payload if "web-interface/view" in url else play_payload
        )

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
        return FakeResponse(
            view_payload if "web-interface/view" in url else play_payload
        )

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
    monkeypatch.setattr(
        gv.session, "get", lambda *a, **k: FakeStreamResponse([], status_code=403)
    )
    with pytest.raises(requests.HTTPError):
        gv.DownloadM4SFile("https://cdn/v.m4s", str(tmp_path / "v.m4s"))


# ---------- MergeFile ----------


def _ffmpeg_name():
    """按平台取 ffmpeg 可执行文件名（与 GetVideo 内部 __find_ffmpeg_in_dir 一致）。"""
    return "ffmpeg" + (".exe" if sys.platform == "win32" else "")


def _fake_check_output(calls, results):
    """构造 check_output 替身：依次返回 results，并记录每次参数。"""

    def fake(args, **kwargs):
        calls.append(args)
        result = results[min(len(results) - 1, len(calls) - 1)]
        if isinstance(result, Exception):
            raise result
        return result

    return fake


def test_merge_uses_ffmpeg_next_to_script(tmp_path, monkeypatch):
    """软件目录下自带 ffmpeg 时直接用它合并，不走系统 PATH。"""
    # 脚本目录放一个 ffmpeg
    (tmp_path / _ffmpeg_name()).write_bytes(b"fake")
    monkeypatch.setattr(sys, "argv", [str(tmp_path / "platform-cli.py")])

    calls = []
    monkeypatch.setattr(
        gv.subprocess, "check_output", _fake_check_output(calls, [b"merged ok"])
    )
    gv.MergeFile(str(tmp_path / "out.mp4"), ["v.m4s", "a.m4s"])

    assert len(calls) == 1
    cmd = calls[0]
    assert cmd[0] == str(tmp_path / _ffmpeg_name())
    assert cmd == [
        str(tmp_path / _ffmpeg_name()),
        "-i",
        "v.m4s",
        "-i",
        "a.m4s",
        str(tmp_path / "out.mp4"),
    ]


def test_merge_finds_ffmpeg_in_bin_subdir(tmp_path, monkeypatch):
    """软件目录的 bin/ 子目录里也能找到 ffmpeg。"""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / _ffmpeg_name()).write_bytes(b"fake")
    monkeypatch.setattr(sys, "argv", [str(tmp_path / "platform-cli.py")])

    calls = []
    monkeypatch.setattr(
        gv.subprocess, "check_output", _fake_check_output(calls, [b"ok"])
    )
    gv.MergeFile(str(tmp_path / "out.mp4"), ["v.m4s"])

    assert calls[0] == [
        str(bin_dir / _ffmpeg_name()),
        "-i",
        "v.m4s",
        str(tmp_path / "out.mp4"),
    ]


def test_merge_falls_back_to_system_ffmpeg(tmp_path, monkeypatch):
    """脚本目录没有 ffmpeg 时，回退到系统 PATH 的 ffmpeg。"""
    monkeypatch.setattr(
        sys, "argv", [str(tmp_path / "platform-cli.py")]
    )  # 目录里没有 ffmpeg

    calls = []
    monkeypatch.setattr(
        gv.subprocess,
        "check_output",
        _fake_check_output(
            calls,
            [
                "ffmpeg version 6.1.1-full_build-www.gyan.dev Copyright (c) 2000-2023",
                b"ok",
            ],
        ),
    )
    gv.MergeFile(str(tmp_path / "out.mp4"), ["v.m4s", "a.m4s"])

    assert len(calls) == 2
    assert calls[0] == ["ffmpeg", "-version"]
    assert calls[1][0] == "ffmpeg"
    assert calls[1] == [
        "ffmpeg",
        "-i",
        "v.m4s",
        "-i",
        "a.m4s",
        str(tmp_path / "out.mp4"),
    ]


def test_merge_no_ffmpeg_returns(tmp_path, monkeypatch, capsys):
    """系统也没有 ffmpeg（FileNotFoundError）时返回，不执行合并。"""
    monkeypatch.setattr(sys, "argv", [str(tmp_path / "platform-cli.py")])

    calls = []
    monkeypatch.setattr(
        gv.subprocess,
        "check_output",
        _fake_check_output(calls, [FileNotFoundError("ffmpeg not found")]),
    )
    gv.MergeFile(str(tmp_path / "out.mp4"), ["v.m4s"])
    assert len(calls) == 1  # 只尝试探测版本，未执行合并
    assert "无法正确识别系统ffmpeg版本" in capsys.readouterr().out


def test_merge_version_probe_error_returns(tmp_path, monkeypatch, capsys):
    """ffmpeg -version 抛出非 FileNotFoundError 的异常时返回。"""
    monkeypatch.setattr(sys, "argv", [str(tmp_path / "platform-cli.py")])

    calls = []
    monkeypatch.setattr(
        gv.subprocess,
        "check_output",
        _fake_check_output(calls, [PermissionError("access denied")]),
    )
    gv.MergeFile(str(tmp_path / "out.mp4"), ["v.m4s"])
    assert len(calls) == 1
    assert "执行ffmpeg -version时出现错误" in capsys.readouterr().out


def test_merge_merge_command_error_returns(tmp_path, monkeypatch, capsys):
    """合并命令执行失败（如 CalledProcessError）时记录错误并返回，不抛出。"""
    (tmp_path / _ffmpeg_name()).write_bytes(b"fake")
    monkeypatch.setattr(sys, "argv", [str(tmp_path / "platform-cli.py")])

    calls = []
    monkeypatch.setattr(
        gv.subprocess,
        "check_output",
        _fake_check_output(
            calls, [subprocess.CalledProcessError(1, ["ffmpeg"], output="bad")]
        ),
    )
    gv.MergeFile(str(tmp_path / "out.mp4"), ["v.m4s", "a.m4s"])
    assert len(calls) == 1
    assert "执行命令" in capsys.readouterr().out


# ---------- _url_to_bvid（url/BV 自动识别） ----------


def test_url_to_bvid_direct_bv():
    """输入已是 BV 号时原样返回。"""
    assert gv._url_to_bvid("BV1Bu1jzgEaS") == "BV1Bu1jzgEaS"


def test_url_to_bvid_from_full_url():
    """从完整视频链接（含分P等参数）中提取 BV 号。"""
    assert (
        gv._url_to_bvid("https://www.bilibili.com/video/BV1Bu1jzgEaS/?p=2")
        == "BV1Bu1jzgEaS"
    )


def test_url_to_bvid_short_link(monkeypatch):
    """b23.tv 短链：跟随重定向后从最终 URL 提取 BV 号。"""

    class FakeResp:
        url = "https://www.bilibili.com/video/BV1Bu1jzgEaS/?share_source=copy"

    calls = []

    def fake_get(url, **kwargs):
        calls.append((url, kwargs))
        return FakeResp()

    monkeypatch.setattr(gv.session, "get", fake_get)
    assert gv._url_to_bvid("https://b23.tv/abc123") == "BV1Bu1jzgEaS"
    assert calls[0][0] == "https://b23.tv/abc123"
    assert calls[0][1].get("allow_redirects") is True


def test_url_to_bvid_short_link_error(monkeypatch):
    """短链请求失败时降级为空字符串。"""

    def fake_get(url, **kwargs):
        raise RuntimeError("network down")

    monkeypatch.setattr(gv.session, "get", fake_get)
    assert gv._url_to_bvid("https://b23.tv/abc123") == ""


def test_url_to_bvid_invalid_and_non_str():
    """无法识别的输入返回空字符串。"""
    assert gv._url_to_bvid("https://www.bilibili.com/") == ""
    assert gv._url_to_bvid("not a bvid") == ""
    assert gv._url_to_bvid(None) == ""  # type: ignore[arg-type]
    assert gv._url_to_bvid(123) == ""  # type: ignore[arg-type]


def test_main_rejects_unrecognized_input(tmp_path, monkeypatch):
    """main 无法识别输入时不请求接口、直接返回。"""
    called = []
    monkeypatch.setattr(
        gv, "GetM4sFileUrl", lambda *a, **k: called.append(a) or ("", "")
    )
    gv.main("https://www.bilibili.com/", str(tmp_path / "out.mp4"))
    assert called == []


# ---------- m4s 候选直链与下载回退 ----------


def test_get_m4s_url_candidates_prefers_base_and_backup(monkeypatch):
    """GetM4sFileUrl 返回主地址，GetM4sFileUrlCandidates 返回完整候选链。"""
    view_payload = {"code": 0, "data": {"pages": [{"cid": 1}]}}
    play_payload = {
        "code": 0,
        "data": {
            "dash": {
                "video": [
                    {
                        "baseUrl": "https://v1.m4s",
                        "backupUrl": ["https://v2.m4s", "https://v3.m4s"],
                    }
                ],
                "audio": [
                    {"baseUrl": "https://a1.m4s", "backupUrl": ["https://a2.m4s"]}
                ],
            }
        },
    }

    def fake_get(url, **kwargs):
        return FakeResponse(
            view_payload if "web-interface/view" in url else play_payload
        )

    monkeypatch.setattr(gv.session, "get", fake_get)
    assert gv.GetM4sFileUrl("BV1") == ("https://v1.m4s", "https://a1.m4s")
    assert gv.GetM4sFileUrlCandidates("BV1") == (
        ["https://v1.m4s", "https://v2.m4s", "https://v3.m4s"],
        ["https://a1.m4s", "https://a2.m4s"],
    )


def test_get_m4s_url_candidates_empty_on_failure(monkeypatch):
    """接口失败时候选列表为空。"""

    def fake_get(url, **kwargs):
        return FakeResponse({"code": -404})

    monkeypatch.setattr(gv.session, "get", fake_get)
    assert gv.GetM4sFileUrlCandidates("BV1") == ([], [])


def test_download_m4s_falls_back_on_connect_timeout(tmp_path, monkeypatch):
    """主地址连接超时后回退到备用地址并成功写入文件。"""
    calls = []

    def fake_get(url, **kwargs):
        calls.append(url)
        if url == "https://primary/v.m4s":
            raise requests.exceptions.ConnectTimeout("timed out")
        return FakeStreamResponse([b"payload"])

    monkeypatch.setattr(gv.session, "get", fake_get)
    out = tmp_path / "v.m4s"
    gv.DownloadM4SFile(
        "https://primary/v.m4s", str(out), fallback_urls=["https://backup/v.m4s"]
    )
    assert out.read_bytes() == b"payload"
    assert calls == ["https://primary/v.m4s", "https://backup/v.m4s"]


def test_download_m4s_all_candidates_fail_raises(tmp_path, monkeypatch):
    """所有候选地址都失败时抛出最后一次异常。"""

    def fake_get(url, **kwargs):
        raise requests.exceptions.ConnectTimeout("timed out")

    monkeypatch.setattr(gv.session, "get", fake_get)
    with pytest.raises(requests.exceptions.ConnectTimeout):
        gv.DownloadM4SFile(
            "https://primary/v.m4s",
            str(tmp_path / "v.m4s"),
            fallback_urls=["https://backup/v.m4s"],
        )


def test_main_downloads_candidates_and_merges(tmp_path, monkeypatch):
    """main 使用候选链下载，并按实际文件列表合并（不再多算一个临时文件）。"""
    monkeypatch.setattr(
        gv,
        "GetM4sFileUrlCandidates",
        lambda *a, **k: (["https://v1", "https://v2"], ["https://a1", "https://a2"]),
    )
    downloads = []

    def fake_download(url, out, cookies=None, fallback_urls=None):
        downloads.append((url, list(fallback_urls or [])))
        pathlib.Path(out).parent.mkdir(parents=True, exist_ok=True)
        pathlib.Path(out).write_bytes(b"x")

    monkeypatch.setattr(gv, "DownloadM4SFile", fake_download)
    merged = []
    monkeypatch.setattr(
        gv, "MergeFile", lambda out, files: merged.append((out, list(files)))
    )

    gv.main("BV1Bu1jzgEaS", str(tmp_path / "out.mp4"))

    assert downloads == [
        ("https://v1", ["https://v2"]),
        ("https://a1", ["https://a2"]),
    ]
    assert len(merged) == 1
    assert len(merged[0][1]) == 2  # 只合并实际下载的视频/音频两个文件


def test_main_returns_when_no_candidates(tmp_path, monkeypatch):
    """拿不到候选直链时 main 直接返回，不尝试下载。"""
    monkeypatch.setattr(gv, "GetM4sFileUrlCandidates", lambda *a, **k: ([], []))
    called = []
    monkeypatch.setattr(gv, "DownloadM4SFile", lambda *a, **k: called.append(a))
    gv.main("BV1Bu1jzgEaS", str(tmp_path / "out.mp4"))
    assert called == []
