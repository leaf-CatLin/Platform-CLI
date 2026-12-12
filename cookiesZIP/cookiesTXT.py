"""兼容 shim：旧 ``cookiesZIP.cookiesTXT`` 模块。

纯逻辑已迁至 :mod:`platform_cli.core.cookies.txt`（``to_mozilla_text`` / ``write_txt``）。
``main()`` 保留旧的"读全局配置并落盘"行为，仅供历史调用。
"""

import RunTimeConfig
from platform_cli.core.cookies.txt import to_mozilla_text, write_txt  # noqa: F401

__all__ = ["main", "to_mozilla_text", "write_txt"]


def main():
    """旧接口：按 ``RunTimeConfig`` 全局状态导出 cookies.txt。"""
    log = RunTimeConfig.log
    log("准备构建cookies.txt")
    out = (
        RunTimeConfig.RunTimeConfig.output
        if RunTimeConfig.RunTimeConfig.output != ""
        else "cookies.txt"
    )
    RunTimeConfig.RunTimeConfig.Download_log = False
    write_txt(out, RunTimeConfig.RunTimeConfig.cookies or {})
