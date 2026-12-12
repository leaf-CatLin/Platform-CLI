"""CLI 壳：终端进度显示（手绘，无第三方依赖）。

内核只上报 :class:`~platform_cli.events.ProgressEvent`，如何呈现由壳决定。
本模块把事件渲染成单行刷新进度条，写入 ``stderr``（不污染 stdout 的
管道输出，便于 ``platform-cli ... > out.txt`` 与 LLM/脚本消费）。
"""

from __future__ import annotations

import shutil
import sys
import time

from platform_cli.events import ProgressEvent

_PHASE_LABEL = {
    "resolving": "解析",
    "downloading": "下载",
    "merging": "合并",
    "done": "完成",
}

_STREAM_LABEL = {
    "video": "视频",
    "audio": "音频",
    "merge": "合并",
}


def _format_bytes(num: int | None) -> str:
    """把字节数格式化为人类可读（B/KB/MB/GB）。"""
    if not num or num <= 0:
        return "0 B"
    units = ("B", "KB", "MB", "GB", "TB")
    size = float(num)
    for unit in units:
        if size < 1024 or unit == units[-1]:
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024
    return f"{size:.1f} TB"


def _format_duration(seconds: float) -> str:
    """把秒数格式化为 mm:ss / hh:mm:ss。"""
    seconds = max(0, int(seconds))
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


class ProgressBar:
    """终端进度条渲染器。

    把 :class:`ProgressEvent` 渲染为形如::

        下载 [视频] ████████████░░░░░░░░  62.5%  1.2 MB/2.0 MB  00:08

    用法::

        bar = ProgressBar()
        download_video(..., on_progress=bar)
        bar.finish()
    """

    def __init__(self, stream=None, width: int | None = None, enabled: bool = True):
        """
        :param stream: 输出流，默认 ``sys.stderr``
        :param width: 进度条宽度（字符数），默认按终端宽度自适应
        :param enabled: 关闭时所有渲染退化为「每阶段一行」，用于 ``--no-progress``
        """
        self.stream = stream if stream is not None else sys.stderr
        self.width = width
        self.enabled = enabled
        self._last_len = 0
        self._last_render = 0.0
        self._started = time.monotonic()

    # ---- 进度条渲染 ----

    def _bar_width(self) -> int:
        """可用进度条宽度：给定值，或终端宽度的 40%（限制 10~40）。"""
        if self.width:
            return max(4, self.width)
        try:
            columns = shutil.get_terminal_size((80, 20)).columns
        except Exception:
            columns = 80
        return max(10, min(40, columns // 3))

    def _render(self, event: ProgressEvent) -> str:
        """把单个事件渲染为一行文本。"""
        phase = _PHASE_LABEL.get(event.phase, event.phase)
        stream_label = _STREAM_LABEL.get(event.stream, event.stream)
        parts = [phase]
        # 阶段级事件（resolving/done）的 stream 为空；merging 阶段不再重复"合并"
        if stream_label and stream_label != phase:
            parts.append(f"[{stream_label}]")

        if event.percent is not None:
            bar_width = self._bar_width()
            filled = int(bar_width * event.percent / 100)
            bar = "█" * filled + "░" * (bar_width - filled)
            parts.append(bar)
            parts.append(f"{event.percent:5.1f}%")
        if event.total:
            parts.append(f"{_format_bytes(event.current)}/{_format_bytes(event.total)}")
        elif event.current:
            parts.append(_format_bytes(event.current))

        parts.append(_format_duration(time.monotonic() - self._started))
        if event.message:
            parts.append(event.message)
        return " ".join(parts)

    def __call__(self, event: ProgressEvent) -> None:
        """作为 ``ProgressCallback`` 直接注册给内核。"""
        if not self.enabled:
            self._render_line(event)
            return

        line = self._render(event)
        self._write(line, newline=event.phase in ("done", "merging"))

    def _render_line(self, event: ProgressEvent) -> None:
        """非进度条模式：只在阶段切换时输出一行。"""
        if event.phase in ("resolving", "merging", "done") or (
            event.phase == "downloading" and event.message
        ):
            self._write(self._render(event), newline=True)

    def _write(self, line: str, newline: bool = False) -> None:
        """写入并逐行覆盖（避免刷屏）。"""
        try:
            if newline:
                self.stream.write("\r" + line.ljust(self._last_len) + "\n")
                self._last_len = 0
            else:
                pad = max(0, self._last_len - len(line))
                self.stream.write("\r" + line + " " * pad)
                self._last_len = len(line)
            self.stream.flush()
        except Exception:  # noqa: BLE001, S110 - 终端渲染失败不应中断下载
            pass

    def finish(self) -> None:
        """收尾：确保最后一行换行，避免 shell 提示符粘连。"""
        try:
            if self._last_len:
                self.stream.write("\n")
                self.stream.flush()
                self._last_len = 0
        except Exception:  # noqa: BLE001, S110 - 同上，收尾失败不影响结果
            pass


class NullProgress:
    """空进度实现（``--no-progress`` 或非交互场景）。"""

    def __call__(self, event: ProgressEvent) -> None:  # noqa: D102, ARG002
        return None

    def finish(self) -> None:  # noqa: D102
        return None
