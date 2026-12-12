"""兼容 shim：旧 ``cookiesZIP`` 包。

导出逻辑已迁至 :mod:`platform_cli.core.cookies`（纯函数、无交互）。
此处保留旧接口 ``OutputCookies()``（交互选择导出方式），供历史调用。
"""

import RunTimeConfig
from cookiesZIP import ZIP, cookiesTXT
from platform_cli.core.cookies import (  # noqa: F401
    ZIP_FORMAT_VERSION,
    build_zip,
    export_zip,
    manifest_json,
    to_mozilla_text,
    write_txt,
)


def OutputCookies():  # noqa: N802 - 兼容旧接口命名
    """旧接口：按 ``RunTimeConfig`` 全局状态，交互选择导出方式并导出 cookies。"""
    if RunTimeConfig.RunTimeConfig.Action.upper() != "DownloadUserInfo".upper():
        return
    cookies = RunTimeConfig.RunTimeConfig.cookies
    if not cookies or not isinstance(cookies, dict):
        print("请携带-l/--login <file/cookies>登录")
        return

    print(
        "请选择您的导出方式:\n\t1.cookies.txt导出\n\t2.自定义ZIP导出(安全，但也仅有本软件可加载)"
    )
    q = input("请选择(1/2):")
    while q not in ["1", "2"]:
        q = input("输入非法,请重新输入(1/2):")

    if q == "1":
        cookiesTXT.main()
    elif q == "2":
        ZIP.main()


__all__ = [
    "ZIP_FORMAT_VERSION",
    "OutputCookies",
    "build_zip",
    "export_zip",
    "manifest_json",
    "to_mozilla_text",
    "write_txt",
]
