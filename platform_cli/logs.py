"""内核日志收集与输出。

内核不直接依赖 CLI：所有日志先写入模块级缓冲区 ``_log``，再由壳决定
是否落盘（例如 CLI 的 ``--Download-log`` / ``-o`` 同名 .log）。

壳还可以通过 :func:`set_log_sink` 注册日志回调，接管呈现方式（GUI 日志面板、
HTTP SSE 等）；回调异常被隔离，不影响业务。默认仍 print 到 stdout，
以保持既有命令行观感不变。
"""

import time

from platform_cli.events import LogCallback, LogEntry, emit_log

encoding = "utf-8"

#: 全量日志行缓冲区（壳据此落盘）。列表对象本身保持稳定，便于外部追加/读取。
_log: list[str] = []

#: 当前注册的日志回调（壳设置；None 表示未接管）
_log_sink: LogCallback | None = None


def set_log_sink(callback: LogCallback | None) -> None:
    """
    注册/清除日志回调。

    :param callback: 接收 :class:`~platform_cli.events.LogEntry` 的回调；
        传 ``None`` 表示恢复默认行为
    """
    global _log_sink
    _log_sink = callback


def log(message, level: str = "INFO") -> str:
    """记录一条日志：格式化后 print 并存入缓冲区，同时派发给已注册的壳回调。

    :param message: 日志内容
    :param level: 级别（INFO / WARN / warning / Error 等，原样透传）
    :return: 格式化后的日志行
    """
    now = time.time()
    log_message = f"[{now}] [{level}] {message}"
    print(log_message)
    _log.append(log_message)
    if _log_sink is not None:
        emit_log(_log_sink, LogEntry(level=str(level), message=str(message), time=now))
    return log_message


def entries() -> list[str]:
    """返回日志缓冲区副本（壳落盘用）。"""
    return list(_log)


def clear() -> None:
    """清空日志缓冲区（测试/长驻进程复用）。"""
    _log.clear()


__all__ = ["LogCallback", "clear", "encoding", "entries", "log", "set_log_sink"]
