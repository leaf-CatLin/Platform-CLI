"""平台内核 download_video 的进度回调 / 结构化结果 / 结构化异常测试。

覆盖 PR2 新增能力：
- ``ProgressEvent`` 工厂与百分比计算
- ``emit_progress`` 回调异常隔离
- ``download_video`` 上报 resolving/downloading/merging/done 全流程
- ``download_video`` 抛 ``InputError`` / ``DownloadError``
- ``download_m4s`` 抛 ``DownloadError``
- ``find_ffmpeg`` / ``merge_file`` 的结构化异常
"""

import pathlib

import pytest

import platform_cli.core.bilibili.video as video
from platform_cli.errors import DownloadError, InputError, MergeError
from platform_cli.events import DownloadResult, ProgressEvent, emit_progress


class FakeStreamResponse:
    """流式响应替身：按块 yield，Content-Length 可指定。"""

    def __init__(self, chunks, status_code=200, content_length=None):
        self._chunks = list(chunks)
        self.status_code = status_code
        self.headers = {}
        if content_length is not None:
            self.headers["Content-Length"] = str(content_length)

    def iter_content(self, chunk_size=8192):
        assert chunk_size == video.CHUNK_SIZE
        return iter(self._chunks)

    def raise_for_status(self):
        if self.status_code >= 400:
            raise __import__("requests").HTTPError(f"HTTP {self.status_code}")


# ---------- ProgressEvent ----------


def test_progress_event_computes_percent():
    """ProgressEvent.make 自动计算百分比。"""
    ev = ProgressEvent.make("downloading", stream="video", current=25, total=100)
    assert ev.phase == "downloading"
    assert ev.stream == "video"
    assert ev.current == 25
    assert ev.total == 100
    assert ev.percent == 25.0


def test_progress_event_percent_without_total():
    """total 未知时百分比为 None（壳显示不确定进度）。"""
    ev = ProgressEvent.make("downloading", current=10, total=None)
    assert ev.percent is None


def test_progress_event_percent_clamped():
    """current 超过 total 时百分比封顶 100。"""
    ev = ProgressEvent.make("downloading", current=200, total=100)
    assert ev.percent == 100.0


def test_progress_event_zero_total():
    """total 为 0 时不除零。"""
    ev = ProgressEvent.make("downloading", current=0, total=0)
    assert ev.percent is None


# ---------- emit_progress 异常隔离 ----------


def test_emit_progress_none_callback():
    """回调为 None 时安全跳过。"""
    emit_progress(None, ProgressEvent.make("done"))


def test_emit_progress_swallows_callback_error():
    """回调抛异常不影响业务。"""

    def boom(_event):
        raise RuntimeError("ui crashed")

    emit_progress(boom, ProgressEvent.make("downloading", current=1, total=2))


# ---------- download_video 进度流 ----------


def _patch_candidates(monkeypatch, video_urls=None, audio_urls=None):
    monkeypatch.setattr(
        video,
        "get_m4s_file_url_candidates",
        lambda *a, **k: (
            video_urls or ["https://v1"],
            audio_urls or ["https://a1"],
        ),
    )


def test_download_video_emits_phase_sequence(tmp_path, monkeypatch):
    """进度事件按 resolving → downloading → merging → done 顺序上报。"""
    _patch_candidates(monkeypatch)
    events = []

    def fake_download(
        url, out, cookies=None, fallback_urls=None, on_progress=None, stream=""
    ):
        pathlib.Path(out).parent.mkdir(parents=True, exist_ok=True)
        pathlib.Path(out).write_bytes(b"x" * 10)
        emit_progress(
            on_progress,
            ProgressEvent.make("downloading", stream=stream, current=10, total=10),
        )
        return 10

    monkeypatch.setattr(video, "download_m4s_file", fake_download)
    monkeypatch.setattr(
        video, "merge_file", lambda out, files, ffmpeg=None, extra_dirs=None: out
    )

    result = video.download_video(
        "BV1Bu1jzgEaS",
        str(tmp_path / "out.mp4"),
        on_progress=events.append,
    )

    phases = [e.phase for e in events]
    assert phases[0] == "resolving"
    assert "downloading" in phases
    assert "merging" in phases
    assert phases[-1] == "done"
    assert isinstance(result, DownloadResult)
    assert result.output_path == str(tmp_path / "out.mp4")


def test_download_video_reports_both_streams(tmp_path, monkeypatch):
    """两个流（video/audio）各上报进度，结束事件带累计字节数。"""
    _patch_candidates(monkeypatch)
    events = []

    def fake_download(
        url, out, cookies=None, fallback_urls=None, on_progress=None, stream=""
    ):
        pathlib.Path(out).parent.mkdir(parents=True, exist_ok=True)
        pathlib.Path(out).write_bytes(b"x" * 5)
        emit_progress(
            on_progress,
            ProgressEvent.make("downloading", stream=stream, current=5, total=5),
        )
        return 5

    monkeypatch.setattr(video, "download_m4s_file", fake_download)
    monkeypatch.setattr(
        video, "merge_file", lambda out, files, ffmpeg=None, extra_dirs=None: out
    )

    result = video.download_video(
        "BV1Bu1jzgEaS", str(tmp_path / "out.mp4"), on_progress=events.append
    )

    stream_names = {e.stream for e in events if e.phase == "downloading"}
    assert {"video", "audio"} <= stream_names
    assert result.bytes_written == 10
    assert set(result.streams) == {"video", "audio"}


def test_download_video_result_to_dict(tmp_path, monkeypatch):
    """DownloadResult 可序列化为字典（供 HTTP/GUI 层返回 JSON）。"""
    _patch_candidates(monkeypatch)
    monkeypatch.setattr(
        video,
        "download_m4s_file",
        lambda *a, **k: pathlib.Path(a[1]).write_bytes(b"x") or 1,
    )
    monkeypatch.setattr(
        video, "merge_file", lambda out, files, ffmpeg=None, extra_dirs=None: out
    )

    result = video.download_video("BV1Bu1jzgEaS", str(tmp_path / "out.mp4"))
    data = result.to_dict()
    assert data["output_path"].endswith("out.mp4")
    assert isinstance(data["streams"], dict)
    assert data["elapsed"] >= 0


# ---------- 结构化异常 ----------


def test_download_video_invalid_input_raises_input_error(tmp_path):
    """无法识别 BV 号时抛 InputError。"""
    with pytest.raises(InputError):
        video.download_video("https://www.bilibili.com/", str(tmp_path / "o.mp4"))


def test_download_video_no_candidates_raises_download_error(tmp_path, monkeypatch):
    """取不到直链时抛 DownloadError，stage 为 resolving。"""
    monkeypatch.setattr(video, "get_m4s_file_url_candidates", lambda *a, **k: ([], []))
    with pytest.raises(DownloadError) as exc:
        video.download_video("BV1Bu1jzgEaS", str(tmp_path / "o.mp4"))
    assert exc.value.stage == "resolving"


def test_download_video_stream_failure_raises_download_error(tmp_path, monkeypatch):
    """下载流失败时抛 DownloadError，携带 stage 与原始异常。"""
    import requests

    _patch_candidates(monkeypatch)

    def boom(*a, **k):
        raise requests.exceptions.ConnectTimeout("timed out")

    monkeypatch.setattr(video, "download_m4s_file", boom)
    with pytest.raises(DownloadError) as exc:
        video.download_video("BV1Bu1jzgEaS", str(tmp_path / "o.mp4"))
    assert exc.value.stage == "video"
    assert isinstance(exc.value.cause, requests.exceptions.ConnectTimeout)


def test_download_video_merge_failure_raises_merge_error(tmp_path, monkeypatch):
    """合并失败时抛 MergeError。"""
    _patch_candidates(monkeypatch)
    monkeypatch.setattr(
        video,
        "download_m4s_file",
        lambda *a, **k: pathlib.Path(a[1]).write_bytes(b"x") or 1,
    )

    def boom(out, files, ffmpeg=None, extra_dirs=None):
        raise MergeError("ffmpeg 挂了")

    monkeypatch.setattr(video, "merge_file", boom)
    with pytest.raises(MergeError):
        video.download_video("BV1Bu1jzgEaS", str(tmp_path / "o.mp4"))


# ---------- download_m4s ----------


def test_download_m4s_returns_result(tmp_path, monkeypatch):
    """download_m4s 返回 DownloadResult 并带字节数。"""
    monkeypatch.setattr(
        video,
        "download_m4s_file",
        lambda *a, **k: pathlib.Path(a[1]).write_bytes(b"x") or 1,
    )
    result = video.download_m4s(
        "https://cdn/v.m4s", str(tmp_path / "v.m4s"), stream="video"
    )
    assert isinstance(result, DownloadResult)
    assert result.bytes_written == 1
    assert result.streams == {"video": str(tmp_path / "v.m4s")}


def test_download_m4s_wraps_exception(tmp_path, monkeypatch):
    """download_m4s_file 抛网络异常时包装为 DownloadError。"""
    import requests

    monkeypatch.setattr(
        video,
        "download_m4s_file",
        lambda *a, **k: (_ for _ in ()).throw(requests.exceptions.ConnectionError("x")),
    )
    with pytest.raises(DownloadError):
        video.download_m4s("https://cdn/v.m4s", str(tmp_path / "v.m4s"), stream="video")


# ---------- find_ffmpeg / merge_file ----------


def test_find_ffmpeg_prefers_extra_dir(tmp_path, monkeypatch):
    """extra_dirs 中存在 ffmpeg 时优先返回它，不探测系统 PATH。"""
    name = "ffmpeg.exe" if __import__("sys").platform == "win32" else "ffmpeg"
    (tmp_path / name).write_bytes(b"fake")
    monkeypatch.setattr(
        video.subprocess,
        "check_output",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("不应探测 PATH")),
    )
    assert video.find_ffmpeg([str(tmp_path)]) == str(tmp_path / name)


def test_find_ffmpeg_none_when_missing(tmp_path, monkeypatch):
    """既无自带 ffmpeg 也没有系统 ffmpeg 时返回 None。"""
    monkeypatch.setattr(
        video.subprocess,
        "check_output",
        lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError("no ffmpeg")),
    )
    assert video.find_ffmpeg([str(tmp_path)]) is None


def test_merge_file_raises_when_no_ffmpeg(tmp_path):
    """没有 ffmpeg 时 merge_file 抛 MergeError。"""
    with pytest.raises(MergeError):
        video.merge_file(str(tmp_path / "o.mp4"), ["v.m4s"], ffmpeg=None)


def test_merge_file_invokes_ffmpeg(tmp_path, monkeypatch):
    """merge_file 按 -i 顺序拼装命令行。"""
    calls = []

    def fake(args, **kwargs):
        calls.append(args)
        return "ok"

    monkeypatch.setattr(video.subprocess, "check_output", fake)
    out = video.merge_file(str(tmp_path / "o.mp4"), ["v.m4s", "a.m4s"], ffmpeg="ffmpeg")
    assert out == str(tmp_path / "o.mp4")
    assert calls[0] == ["ffmpeg", "-i", "v.m4s", "-i", "a.m4s", str(tmp_path / "o.mp4")]


def test_merge_file_wraps_command_error(tmp_path, monkeypatch):
    """合并命令失败时抛 MergeError 并保留 cause。"""

    def fake(args, **kwargs):
        raise __import__("subprocess").CalledProcessError(1, args)

    monkeypatch.setattr(video.subprocess, "check_output", fake)
    with pytest.raises(MergeError) as exc:
        video.merge_file(str(tmp_path / "o.mp4"), ["v.m4s"], ffmpeg="ffmpeg")
    assert exc.value.cause is not None
