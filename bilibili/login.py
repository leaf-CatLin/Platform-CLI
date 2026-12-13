"""兼容 shim：旧 ``bilibili.login`` 模块。

实现已迁至 :mod:`platform_cli.core.bilibili.login`，此处仅转发。
新代码请使用 ``from platform_cli.core.bilibili import login``。
"""

from platform_cli.core.bilibili.login import (  # noqa: F401
    Auth,
    Auto,
    LoginFromCookiesDist,
    LoginFromCookiesFile,
    LoginFromHAR,
    LoginFromJson,
    LoginFromZIP,
    Use,
    auth,
    auto,
    login_from_cookies_dist,
    login_from_cookies_file,
    login_from_har,
    login_from_json,
    login_from_zip,
    session,
    use,
)

__all__ = [
    "Auth",
    "Auto",
    "LoginFromCookiesDist",
    "LoginFromCookiesFile",
    "LoginFromHAR",
    "LoginFromJson",
    "LoginFromZIP",
    "Use",
    "auth",
    "auto",
    "login_from_cookies_dist",
    "login_from_cookies_file",
    "login_from_har",
    "login_from_json",
    "login_from_zip",
    "session",
    "use",
]
