"""CLI 壳进度条与终端输出测试（纯渲染，无网络）。"""

import io

from platform_cli.cli.output import write_log_file
from platform_cli.cli.progress import NullProgress, ProgressBar, _format_bytes
from platform_cli.events import ProgressEvent


def _render(events, **kwargs):
    """把事件序列渲染进 StringIO 并返回文本。"""
    buf = io.StringIO()
    bar = ProgressBar(stream=buf, **kwargs)
    for event in events:
        bar(event)
    bar.finish()
    return buf.getvalue()


# ---------- 字节/时间格式化 ----------


def test_format_bytes_scales():
    assert _format_bytes(0) == "0 B"
    assert _format_bytes(512) == "512 B"
    assert _format_bytes(2048) == "2.0 KB"
    assert _format_bytes(5 * 1024 * 1024) == "5.0 MB"
    assert _format_bytes(3 * 1024**3) == "3.0 GB"


def test_format_bytes_handles_none():
    assert _format_bytes(None) == "0 B"


# ---------- 进度条渲染 ----------


def test_progress_bar_draws_filled_and_empty():
    """50% 时实心与空心各占一半。"""
    out = _render(
        [ProgressEvent.make("downloading", stream="video", current=5, total=10)],
        width=10,
    )
    assert "█" * 5 in out
    assert "░" * 5 in out
    assert "50.0%" in out


def test_progress_bar_without_total_omits_bar():
    """总量未知时不画进度条（只显示已下载量）。"""
    out = _render([ProgressEvent.make("downloading", current=1024, total=None)])
    assert "█" not in out
    assert "1.0 KB" in out


def test_progress_bar_labels_streams():
    """视频/音频流分别带中文标签。"""
    video = _render(
        [ProgressEvent.make("downloading", stream="video", current=1, total=2)]
    )
    audio = _render(
        [ProgressEvent.make("downloading", stream="audio", current=1, total=2)]
    )
    assert "视频" in video
    assert "音频" in audio


def test_progress_bar_merging_not_duplicated():
    """合并阶段不重复显示「合并 [合并]」。"""
    out = _render([ProgressEvent.make("merging", stream="merge")])
    assert "合并 [合并]" not in out
    assert "合并" in out


def test_progress_bar_done_ends_line():
    """done 事件后换行，避免提示符粘连。"""
    out = _render([ProgressEvent.make("done", current=1, total=1, message="已输出 x")])
    assert out.endswith("\n")


def test_progress_bar_overwrites_same_line():
    """连续进度用 \\r 覆盖，不逐行刷屏。"""
    out = _render(
        [
            ProgressEvent.make("downloading", current=1, total=10),
            ProgressEvent.make("downloading", current=5, total=10),
        ]
    )
    assert out.count("\n") <= 1


def test_progress_bar_survives_broken_stream():
    """终端写入失败不应抛异常（渲染问题不中断下载）。"""

    class Broken:
        def write(self, _):
            raise OSError("broken pipe")

        def flush(self):
            raise OSError("broken pipe")

    bar = ProgressBar(stream=Broken())
    bar(ProgressEvent.make("downloading", current=1, total=2))
    bar.finish()


# ---------- --no-progress ----------


def test_disabled_mode_emits_only_phase_lines():
    """关闭进度条时只在阶段切换处输出整行。"""
    out = _render(
        [
            ProgressEvent.make("resolving", message="已识别"),
            ProgressEvent.make("downloading", current=1, total=100),
            ProgressEvent.make("downloading", current=100, total=100),
            ProgressEvent.make("merging"),
            ProgressEvent.make("done", message="完成"),
        ],
        enabled=False,
    )
    lines = [line for line in out.splitlines() if line.strip()]
    assert len(lines) == 3  # resolving / merging / done
    assert "█" not in out


def test_null_progress_is_noop(capsys):
    """NullProgress 完全静默。"""
    np = NullProgress()
    np(ProgressEvent.make("downloading", current=1, total=2))
    np.finish()
    assert capsys.readouterr().err == ""


# ---------- 输出层 ----------


def test_write_log_file_joins_lines(tmp_path):
    """日志按行写入，父目录自动创建。"""
    target = tmp_path / "nested" / "run.log"
    write_log_file(str(target), ["[1] [INFO] a", "[2] [INFO] b"])
    assert target.read_text(encoding="utf-8") == "[1] [INFO] a\n[2] [INFO] b"
