"""兼容 shim：旧 ``cookiesZIP.ZIP`` 模块。

纯逻辑已迁至 :mod:`platform_cli.core.cookies.zip`（``build_zip`` / ``export_zip``）。
``main()`` 保留旧的"读全局配置 + input 询问密码"行为，仅供历史调用；
新代码请由壳询问密码后调用 :func:`platform_cli.core.cookies.export_zip`。
"""

import RunTimeConfig
from platform_cli.core.cookies.zip import (  # noqa: F401
    ZIP_FORMAT_VERSION,
    build_zip,
    export_zip,
    manifest_json,
)

__all__ = ["ZIP_FORMAT_VERSION", "build_zip", "export_zip", "main", "manifest_json"]


def main():
    """旧接口：按 ``RunTimeConfig`` 全局状态导出 cookies.zip。"""
    log = RunTimeConfig.log
    log("准备构建cookies.zip")
    out = (
        RunTimeConfig.RunTimeConfig.output
        if RunTimeConfig.RunTimeConfig.output != ""
        else "cookies.zip"
    )
    if not out.lower().endswith(".zip"):
        out += ".zip"
    RunTimeConfig.RunTimeConfig.Download_log = False
    password = input("请输入ZIP密码(留空则不设置):") or None
    if password:
        log("正在构建加密ZIP...")
    else:
        log("未设置密码，构建明文ZIP...")
    build_zip(out, RunTimeConfig.RunTimeConfig.cookies or {}, password=password)
    log(
        f"已生成 {out}（含 platfrom-CLI.json / cookies.txt / cookies.salt / cookies.mac）"
    )
