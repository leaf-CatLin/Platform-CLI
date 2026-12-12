"""内核日志收集与输出。

内核不直接依赖 CLI：所有日志先写入模块级缓冲区 ``_log``，再由壳决定
是否落盘（例如 CLI 的 ``--Download-log`` / ``-o`` 同名 .log）。
同时也会即时 print 到 stdout，保持既有命令行观感不变。
"""

import time

encoding = "utf-8"

#: 全量日志行缓冲区（壳据此落盘）。列表对象本身保持稳定，便于外部追加/读取。
_log: list[str] = []


def log(message, level: str = "INFO") -> str:
    """记录一条日志：格式化后 print 并存入缓冲区。

    :param message: 日志内容
    :param level: 级别（INFO / WARN / warning / Error 等，原样透传）
    :return: 格式化后的日志行
    """
    log_message = f"[{time.time()}] [{level}] {message}"
    print(log_message)
    _log.append(log_message)
    return log_message


def entries() -> list[str]:
    """返回日志缓冲区副本（壳落盘用）。"""
    return list(_log)


def clear() -> None:
    """清空日志缓冲区（测试/长驻进程复用）。"""
    _log.clear()
