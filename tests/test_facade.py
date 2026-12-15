"""高层门面测试：一次调用完成下载/导出，进度与结果原样透传。"""

import pathlib

import platform_cli
from platform_cli.core.bilibili import video
from platform_cli.events import ProgressEvent, emit_progress
from platform_cli.logs import set_log_sink


def _stub_pipeline(monkeypatch, written=7):
    """把内核取流/下载/合并替换为离线假实现。"""
    monkeypatch.setattr(
        video,
        "get_m4s_file_url_candidates",
        lambda *a, **k: (["https://cdn/v"], ["https://cdn/a"]),
    )

    def fake_download(
        url, out, cookies=None, fallback_urls=None, on_progress=None, stream=""
    ):
        pathlib.Path(out).parent.mkdir(parents=True, exist_ok=True)
        pathlib.Path(out).write_bytes(b"x" * written)
        emit_progress(
            on_progress,
            ProgressEvent.make(
                "downloading", stream=stream, current=written, total=written
            ),
        )
        return written

    monkeypatch.setattr(video, "download_m4s_file", fake_download)
    monkeypatch.setattr(
        video, "merge_file", lambda out, files, ffmpeg=None, extra_dirs=None: out
    )


def test_facade_download_forwards_progress(tmp_path, monkeypatch):
    """门面 download_video 会把 on_progress 透传给内核。"""
    _stub_pipeline(monkeypatch)
    events = []
    platform_cli.download_video(
        "BV1HkCPzGETb", str(tmp_path / "o.mp4"), on_progress=events.append
    )

    phases = [e.phase for e in events]
    assert phases[0] == "resolving"
    assert phases[-1] == "done"
    assert {"video", "audio"} <= {e.stream for e in events}


def test_facade_download_returns_result(tmp_path, monkeypatch):
    """门面 download_video 返回 DownloadResult（不再是 None）。"""
    _stub_pipeline(monkeypatch, written=9)
    result = platform_cli.download_video("BV1HkCPzGETb", str(tmp_path / "o.mp4"))

    assert isinstance(result, platform_cli.DownloadResult)
    assert result.bytes_written == 18  # 两个流各 9 字节
    assert set(result.streams) == {"video", "audio"}
    assert result.output_path == str(tmp_path / "o.mp4")


def test_facade_download_passes_ffmpeg_dirs(tmp_path, monkeypatch):
    """门面可指定 ffmpeg 搜索目录（壳注入自带 ffmpeg）。"""
    _stub_pipeline(monkeypatch)
    captured = {}

    def fake_merge(out, files, ffmpeg=None, extra_dirs=None):
        captured["extra_dirs"] = extra_dirs
        return out

    monkeypatch.setattr(video, "merge_file", fake_merge)
    platform_cli.download_video(
        "BV1HkCPzGETb", str(tmp_path / "o.mp4"), ffmpeg_dirs=["C:/tools"]
    )
    assert captured["extra_dirs"] == ["C:/tools"]


def test_facade_exports_all_public_names():
    """门面的 __all__ 都是真实可导入的名字。"""
    for name in platform_cli.__all__:
        assert hasattr(platform_cli, name), name


def test_facade_export_cookies_txt(tmp_path):
    """门面导出 cookies.txt 返回路径。"""
    path = tmp_path / "cookies.txt"
    out = platform_cli.export_cookies_txt(str(path), {"SESSDATA": "abc"})
    assert str(out) == str(path)
    assert "SESSDATA" in path.read_text(encoding="utf-8")


def test_facade_export_cookies_zip(tmp_path):
    """门面导出 ZIP（默认不加密）。"""
    import zipfile

    path = tmp_path / "cookies.zip"
    platform_cli.export_cookies_zip(str(path), {"SESSDATA": "abc"})
    with zipfile.ZipFile(path) as zf:
        assert "cookies.txt" in zf.namelist()


def test_set_proxy_mode_updates_shared_session():
    """门面 set_proxy_mode 作用于内核共享会话。"""
    from platform_cli.core import net

    platform_cli.set_proxy_mode("no_proxy")
    assert net.session.proxy_mode == net.ProxyMode.NO_PROXY


# ---------- 日志回调 ----------


def test_log_sink_receives_entries():
    """注册日志回调后，内核日志会派发 LogEntry。"""
    received = []
    set_log_sink(received.append)
    try:
        from platform_cli.logs import log

        log("测试消息", "WARN")
    finally:
        set_log_sink(None)

    assert len(received) == 1
    assert received[0].message == "测试消息"
    assert received[0].level == "WARN"
    assert received[0].time > 0


def test_log_sink_isolated_from_errors():
    """日志回调抛异常不影响日志主流程。"""

    def boom(_entry):
        raise RuntimeError("ui crashed")

    set_log_sink(boom)
    try:
        from platform_cli.logs import log

        line = log("仍然要成功")
    finally:
        set_log_sink(None)

    assert "仍然要成功" in line


def test_log_sink_cleared_restores_default():
    """清除回调后不再派发。"""
    received = []
    set_log_sink(received.append)
    set_log_sink(None)
    from platform_cli.logs import log

    log("不派发")
    assert received == []
