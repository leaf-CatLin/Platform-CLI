"""内核对外事件模型：进度、日志、结果。

壳只要实现 ``on_progress`` / ``on_log`` 回调就能把内核状态映射成自己的 UI
（CLI 单行进度条、GUI 进度条、HTTP SSE 等），内核不感知呈现方式。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

#: 进度阶段
Phase = Literal["resolving", "downloading", "merging", "done"]

#: 流标识
StreamName = Literal["video", "audio", "merge", ""]


@dataclass(frozen=True)
class ProgressEvent:
    """一次进度上报。

    :param phase: 阶段（resolving / downloading / merging / done）
    :param stream: 所属流（video / audio / merge；阶段级事件为空）
    :param current: 已完成量（下载阶段为字节数）
    :param total: 总量（下载阶段为 Content-Length；未知时 None）
    :param percent: 百分比（0~100；无法计算时 None）
    :param message: 附加说明
    """

    phase: Phase
    stream: StreamName = ""
    current: int = 0
    total: int | None = None
    percent: float | None = None
    message: str = ""

    @classmethod
    def make(
        cls,
        phase: Phase,
        *,
        stream: StreamName = "",
        current: int = 0,
        total: int | None = None,
        message: str = "",
    ) -> ProgressEvent:
        """构造事件并自动计算百分比（total 为 None/0 时 percent 为 None）。"""
        percent: float | None = None
        if total:
            percent = max(0.0, min(100.0, current * 100.0 / total))
        return cls(
            phase=phase,
            stream=stream,
            current=current,
            total=total,
            percent=percent,
            message=message,
        )


@dataclass(frozen=True)
class LogEntry:
    """一条结构化日志（壳可落盘或转 UI 日志面板）。

    :param level: 级别（INFO / WARN / Error ...）
    :param message: 日志内容
    :param time: 事件时间戳（秒）
    """

    level: str
    message: str
    time: float = 0.0

    def format(self) -> str:
        """格式化为与既有日志文件一致的行。"""
        return f"[{self.time}] [{self.level}] {self.message}"


#: 进度回调；壳实现它即可实时展示下载进度
ProgressCallback = Callable[[ProgressEvent], None]
#: 日志回调；壳实现它即可接管日志呈现/落盘
LogCallback = Callable[[LogEntry], None]


def emit_progress(callback: ProgressCallback | None, event: ProgressEvent) -> None:
    """安全地调用进度回调：回调异常不应中断业务（壳的渲染问题不该杀死下载）。"""
    if callback is None:
        return
    try:
        callback(event)
    except Exception:  # noqa: BLE001, S110 - 壳侧异常必须隔离，故意吞掉
        pass


def emit_log(callback: LogCallback | None, entry: LogEntry) -> None:
    """安全地调用日志回调：回调异常不应中断业务。"""
    if callback is None:
        return
    try:
        callback(entry)
    except Exception:  # noqa: BLE001, S110 - 壳侧异常必须隔离，故意吞掉
        pass


@dataclass
class DownloadResult:
    """下载结果（结构化返回值，便于非 CLI 调用方直接取用）。

    :param output_path: 合并后的输出文件路径
    :param temp_dir: 临时目录（保存 m4s 分片）
    :param streams: 各流的分片路径（如 {"video": ..., "audio": ...}）
    :param elapsed: 耗时（秒）
    :param bytes_written: 下载总字节数（Content-Length 可知部分之和）
    """

    output_path: str = ""
    temp_dir: str = ""
    streams: dict[str, str] = field(default_factory=dict)
    elapsed: float = 0.0
    bytes_written: int = 0

    def to_dict(self) -> dict[str, Any]:
        """转为可序列化字典。"""
        return {
            "output_path": self.output_path,
            "temp_dir": self.temp_dir,
            "streams": dict(self.streams),
            "elapsed": self.elapsed,
            "bytes_written": self.bytes_written,
        }
