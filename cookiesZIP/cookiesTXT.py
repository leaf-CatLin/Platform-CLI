import http.cookiejar
from http.cookiejar import Cookie

import RunTimeConfig


def to_mozilla_text(cookies: dict) -> str:
    """
    把 cookies 字典序列化为 Mozilla/Netscape 格式文本(供 ZIP 导出复用)。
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


def main():
    RunTimeConfig.log("准备构建cookies.txt")
    cj = http.cookiejar.MozillaCookieJar(
        RunTimeConfig.RunTimeConfig.output
        if RunTimeConfig.RunTimeConfig.output != ""
        else "cookies.txt"
    )
    RunTimeConfig.RunTimeConfig.Download_log = False
    for name, value in RunTimeConfig.RunTimeConfig.cookies.items():
        c = Cookie(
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
        cj.set_cookie(c)

    cj.save(ignore_discard=True, ignore_expires=True)
