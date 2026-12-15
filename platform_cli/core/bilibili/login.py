"""bilibili 登录内核：从各类凭证来源解析 cookies 并校验登录态。

所有函数都是纯函数式入口：凭证与密码由调用方显式传入，不读全局配置、
不做交互（询问路径/密码留在壳里）。
"""

import hashlib
import hmac
import http.cookiejar
import json
import os
import re
import zipfile

from platform_cli.core import net
from platform_cli.logs import encoding, log

# 统一使用内核共享代理会话（网络核心，代理模式由壳 / 调用方统一设置）
session = net.session


def use() -> None:
    """设置 bilibili 接口必需的 Referer 请求头。"""
    session.headers["Referer"] = "https://www.bilibili.com"


def auto(file: str | dict, password: str | None = None) -> dict:
    """
    自动识别凭证来源并登录。

    支持 ``.txt`` / ``.json`` / ``.zip`` / ``.har`` 文件路径、JSON 文本、
    以及直接传入的 cookies 字典。

    :param file: 凭证来源（路径 / JSON 文本 / dict）
    :param password: ZIP 密码（仅 ``.zip`` 需要）
    :return: cookies 字典；失败返回 ``{}``
    """
    use()
    if isinstance(file, str):
        if file[-4:].upper() == ".txt".upper():
            return login_from_cookies_file(file)
        elif file[-5:].upper() == ".json".upper():
            return login_from_json(file)
        elif file[-4:].upper() == ".zip".upper():
            return login_from_zip(file, password)
        elif file[-4:].upper() == ".har".upper():
            return login_from_har(file)
        elif file[0] == "{" and file[-1] == "}":
            return login_from_cookies_dist(json.loads(file))
        else:
            log(f"Can`t find login way open way:{file}", "Error")
            return {}
    elif isinstance(file, dict):
        return login_from_cookies_dist(file)

    return {}


def login_from_cookies_dist(cookies: dict) -> dict:
    """
    校验并返回 cookies 字典。

    :param cookies: cookies 字典
    :return: 登录有效时返回原字典，否则 ``{}``
    """
    info = auth(cookies)
    if not isinstance(info, dict):
        return {}
    if info["code"] in ["0", 0]:
        return cookies
    return {}


def login_from_cookies_file(file: str) -> dict:
    """
    从 cookies.txt（Mozilla/Netscape 格式）中登录。

    :param file: cookies.txt 文件路径
    :return: cookies 字典；失败返回 ``{}``
    """
    if not isinstance(file, str):
        log("bilibili->login->login_from_cookies_file arg:file type != str", "Error")
        return {}
    if not os.path.isfile(file):
        log(f"Can`t find file{file}", "Error")
        return {}

    cj = http.cookiejar.MozillaCookieJar(file)
    cj.load(ignore_discard=True, ignore_expires=True)

    cookies_dist = {c.name: c.value for c in cj}

    info = auth(cookies_dist)
    if not isinstance(info, dict):
        return {}
    if info["code"] in ["0", 0]:
        return cookies_dist
    return {}


def login_from_har(file: str) -> dict:
    """
    从浏览器导出的 HAR 文件中提取并校验 cookies。

    :param file: HAR 文件路径
    :return: cookies 字典；失败返回 ``{}``
    """

    def _extract_cookies_from_har(_data: dict) -> dict:
        """
        从 HAR JSON 中提取 cookies 字典。
        来源优先级（同名后者覆盖）：
          1) request.cookies（浏览器导出 HAR 的标准字段）
          2) request 的 Cookie 头
          3) response 的 Set-Cookie（cookies 数组）
          4) response 的 Set-Cookie 头
        """
        merged: dict[str, str] = {}
        try:
            entries = _data.get("log", {}).get("entries", [])
        except AttributeError:
            return {}
        if not isinstance(entries, list):
            return {}

        for entry in entries:
            if not isinstance(entry, dict):
                continue
            request = entry.get("request")
            response = entry.get("response")
            request = request if isinstance(request, dict) else {}
            response = response if isinstance(response, dict) else {}
            # 1) request.cookies
            for c in request.get("cookies") or []:
                if isinstance(c, dict) and c.get("name"):
                    value = c.get("value")
                    merged[c["name"]] = "" if value is None else str(value)
            # 2) request 的 Cookie 头
            for h in request.get("headers") or []:
                if isinstance(h, dict) and h.get("name", "").lower() == "cookie":
                    for part in str(h.get("value", "")).split(";"):
                        if "=" in part:
                            name, value = part.split("=", 1)
                            merged[name.strip()] = value.strip()
            # 3) response 的 Set-Cookie
            for c in response.get("cookies") or []:
                if isinstance(c, dict) and c.get("name"):
                    value = c.get("value")
                    merged[c["name"]] = "" if value is None else str(value)
            # 4) response 的 Set-Cookie 头
            for h in response.get("headers") or []:
                if isinstance(h, dict) and h.get("name", "").lower() == "set-cookie":
                    chunk = str(h.get("value", "")).split(";", 1)[0]
                    if "=" in chunk:
                        name, value = chunk.split("=", 1)
                        merged[name.strip()] = value.strip()

        return merged

    if not isinstance(file, str):
        log("bilibili->login->login_from_har arg:file type != str", "Error")
        return {}
    if not os.path.isfile(file):
        log(f"Can`t find file{file}", "Error")
        return {}

    try:
        with open(file, "r", encoding=encoding) as f:
            data = json.load(f)
    except Exception as e:
        log(f"HAR 解析失败: {e}", "Error")
        return {}

    cookies = _extract_cookies_from_har(data)

    if not cookies:
        log("HAR 中未找到任何 cookie", "Error")
        return {}

    info = auth(cookies)
    if not isinstance(info, dict):
        return {}
    if info["code"] in ["0", 0]:
        return cookies
    return {}


def login_from_json(file: str) -> dict:
    """
    从 cookies 的 JSON 文件中登录。

    :param file: JSON 文件路径
    :return: cookies 字典；失败返回 ``{}``
    """
    if not isinstance(file, str):
        log("bilibili->login->login_from_json arg:file type != str", "Error")
        return {}
    if not os.path.isfile(file):
        log(f"Can`t find file{file}", "Error")
        return {}

    with open(file, "r", encoding=encoding) as f:
        cookies_data = f.read()
    cookies = json.loads(cookies_data)

    info = auth(cookies)
    if not isinstance(info, dict):
        return {}
    if info["code"] in ["0", 0]:
        return cookies
    return {}


def login_from_zip(file: str, password: str | None = None) -> dict:
    """
    从自定义 ZIP 中加载（本软件导出的加密格式）。

    ZIP 解压后应包含:
      cookies.txt # cookies 本体(Mozilla/Netscape 格式)
      cookies.mac # cookies 校验文件(HMAC-SHA256)
      cookies.salt # cookies 校验文件的盐

    :param file: ZIP 文件路径
    :param password: ZIP 密码（若 ZIP 已加密）
    :return: cookies 字典；失败返回 ``{}``
    """

    def _read_zip_cookies(_file: str, _password: str | None = None):
        """
        读取自定义 ZIP 内的 cookies.txt / cookies.salt / cookies.mac。
        :return: (text, salt, mac)；任一步失败返回 (None, None, None)
        """
        try:
            with zipfile.ZipFile(_file) as zf:

                def _read(name: str) -> bytes | None:
                    try:
                        return zf.read(
                            name, pwd=_password.encode("utf-8") if _password else None
                        )
                    except RuntimeError as e:
                        msg = str(e)
                        if "password required" in msg:
                            log("ZIP 已加密，请传入 password 参数", "Error")
                        elif "Bad password" in msg:
                            log("ZIP 密码错误", "Error")
                        else:
                            log(f"读取 ZIP 失败: {e}", "Error")
                        return None

                text_b = _read("cookies.txt")
                if text_b is None:
                    return None, None, None
                salt_b = _read("cookies.salt")
                mac_b = _read("cookies.mac")
            return (
                text_b.decode(encoding),
                salt_b.decode(encoding).strip(),
                mac_b.decode(encoding).strip(),
            )
        except zipfile.BadZipFile as e:
            log(f"ZIP 文件损坏或不是有效 ZIP: {e}", "Error")
            return None, None, None
        except Exception as e:
            log(f"读取 ZIP 失败: {e}", "Error")
            return None, None, None

    def _verify_mac(_salt: str, _text: str, _mac: str) -> bool:
        """用 salt 对 text 计算 HMAC-SHA256，与 mac 比对。"""
        if not _salt or not _mac:
            return False
        try:
            expected = hmac.new(
                bytes.fromhex(_salt), _text.encode(encoding), hashlib.sha256
            ).hexdigest()
            return expected == _mac
        except ValueError:
            return False

    def _parse_mozilla_text(_text: str) -> dict:
        """
        解析 Mozilla/Netscape 格式文本(HAR/BOOKMARK 等通用)为 cookies 字典。
        返回 {name: value}；跳过 # 注释与空行。
        """
        parsed: dict[str, str] = {}
        for raw in _text.splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) < 7:
                parts = re.split(r"\s+", line)
            if len(parts) < 7:
                continue
            name, value = parts[5], parts[6]
            parsed[name] = value
        return parsed

    if not isinstance(file, str):
        log("bilibili->login->login_from_zip arg:file type != str", "Error")
        return {}
    if not os.path.isfile(file):
        log(f"Can`t find file{file}", "Error")
        return {}

    text, salt, mac = _read_zip_cookies(file, password)
    if text is None:
        return {}

    if not _verify_mac(salt, text, mac):
        log("cookies.mac 校验失败，文件可能被篡改或损坏", "Error")
        return {}

    cookies = _parse_mozilla_text(text)
    if not cookies:
        log("cookies.txt 为空或解析失败", "Error")
        return {}

    info = auth(cookies)
    if not isinstance(info, dict):
        return {}
    if info["code"] in ["0", 0]:
        return cookies
    return {}


def auth(cookies: dict | None = None) -> dict | tuple[str, str]:
    """
    通过 cookies 调用 nav 接口，拉取登录用户信息。

    :param cookies: cookies 字典
    :return: nav 接口 JSON；网络失败返回 ``("Error", 说明)``
    """
    if cookies is None:
        cookies = {}
    use()
    response = session.get(
        "https://api.bilibili.com/x/web-interface/nav",
        cookies=cookies,
    )
    if response.status_code != 200:
        return (
            "Error",
            f"get User info then {response.status_code!s} \n and it return {response.text}",
        )
    return response.json()


__all__ = [
    "auth",
    "auto",
    "login_from_cookies_dist",
    "login_from_cookies_file",
    "login_from_har",
    "login_from_json",
    "login_from_zip",
    "use",
]
