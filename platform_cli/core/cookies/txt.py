"""cookies 文本导出内核（Mozilla/Netscape 格式）。

原 ``cookiesZIP/cookiesTXT.py`` 的纯函数部分迁入；交互与全局配置留在壳里，
输出路径与 cookies 由调用方显式传入。
"""

import http.cookiejar
from http.cookiejar import Cookie


def to_mozilla_text(cookies: dict) -> str:
    """
    把 cookies 字典序列化为 Mozilla/Netscape 格式文本（供 ZIP 导出复用）。
    格式与 MozillaCookieJar.save 的落盘内容一致(cookiesTXT.main 直接写文件)。
    """
    lines = [
        "# Netscape HTTP Cookie File",
        "# http://curl.haxx.se/rfc/cookie_spec.html",
        "# This is a generated file!  Do not edit.",
        "",
    ]
    for name, value in (cookies or {}).items():
        lines.append(f".bilibili.com\tTRUE\t/\tTRUE\t0\t{name}\t{value}")
    return "\n".join(lines) + "\n"


def write_txt(path: str, cookies: dict) -> str:
    """
    把 cookies 写为 Mozilla/Netscape 格式文件。

    :param path: 输出文件路径
    :param cookies: cookies 字典
    :return: 实际写入路径
    """
    cj = http.cookiejar.MozillaCookieJar(path)
    for name, value in (cookies or {}).items():
        cj.set_cookie(
            Cookie(
                version=0,
                name=name,
                value=value,
                port=None,
                port_specified=False,
                domain=".bilibili.com",
                domain_specified=True,
                domain_initial_dot=True,
                path="/",
                path_specified=True,
                secure=True,
                expires=0,  # 0 = session cookie
                discard=True,
                comment=None,
                comment_url=None,
                rest={},
                rfc2109=False,
            )
        )
    cj.save(ignore_discard=True, ignore_expires=True)
    return path
