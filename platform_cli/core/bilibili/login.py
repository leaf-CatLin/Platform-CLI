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


def Use():
    session.headers["Referer"] = "https://www.bilibili.com"


def Auto(file: str, password: str | None = None):
    Use()
    if isinstance(file, str):
        if file[-4:].upper() == ".txt".upper():
            return LoginFromCookiesFile(file)
        elif file[-5:].upper() == ".json".upper():
            return LoginFromJson(file)
        elif file[-4:].upper() == ".zip".upper():
            return LoginFromZIP(file, password)
        elif file[-4:].upper() == ".har".upper():
            return LoginFromHAR(file)
        elif file[0] == "{" and file[-1] == "}":
            return LoginFromCookiesDist(json.loads(file))
        else:
            log(f"Can`t find login way open way:{file}", "Error")
            return {}
    elif isinstance(file, dict):
        return LoginFromCookiesDist(file)

    return {}


def LoginFromCookiesDist(cookies: dict) -> dict:
    info = Auth(cookies)
    if not isinstance(info, dict):
        return {}
    if info["code"] in ["0", 0]:
        return cookies
    return {}


def LoginFromCookiesFile(file: str) -> dict:
    """
    从cookies.txt中登录
    :param file: cookies.txt 文件目录
    :return:
    """
    if not isinstance(file, str):
        log("bilibili->login->LoginFromCookiesFile arg:file type != str", "Error")
        return {}
    if not os.path.isfile(file):
        log(f"Can`t find file{file}", "Error")
        return {}

    cj = http.cookiejar.MozillaCookieJar(file)
    cj.load(ignore_discard=True, ignore_expires=True)

    cookies_dist = {c.name: c.value for c in cj}

    info = Auth(cookies_dist)
    if not isinstance(info, dict):
        return {}
    if info["code"] in ["0", 0]:
        return cookies_dist
    return {}


def LoginFromHAR(file: str) -> dict:
    """
    从HAR文件中获取
    :param file: HAR文件目录
    :return:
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
        log("bilibili->login->LoginFromHAR arg:file type != str", "Error")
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

    info = Auth(cookies)
    if not isinstance(info, dict):
        return {}
    if info["code"] in ["0", 0]:
        return cookies
    return {}


def LoginFromJson(file: str):
    """
    从JSON中加载
    """
    if not isinstance(file, str):
        log("bilibili->login->LoginFromJSON arg:file type != str", "Error")
        return {}
    if not os.path.isfile(file):
        log(f"Can`t find file{file}", "Error")
        return {}

    with open(file, "r", encoding=encoding) as f:
        Cookies_data = f.read()
    cookies = json.loads(Cookies_data)

    info = Auth(cookies)
    if not isinstance(info, dict):
        return {}
    if info["code"] in ["0", 0]:
        return cookies
    return {}


def LoginFromZIP(file: str, password: str | None = None) -> dict:
    """
    从自定义ZIP中加载
    ZIP 解压后应包含:
      cookies.txt # cookies本体(Mozilla/Netscape 格式)
      cookies.mac # cookies校验文件(HMAC-SHA256)
      cookies.salt # cookies校验文件的盐
    :param file: ZIP文件目录
    :param password: ZIP 密码（若 ZIP 已加密；ZIP.main() 生成时会询问，留空即不设置）
    :return: cookies dict / {}（失败）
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
        log("bilibili->login->LoginFromZIP arg:file type != str", "Error")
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

    info = Auth(cookies)
    if not isinstance(info, dict):
        return {}
    if info["code"] in ["0", 0]:
        return cookies
    return {}


def Auth(cookies: dict | None = None) -> dict | tuple[str, str]:
    """
    通过Cookies完成对哔哩哔哩用户的拉取
    :param cookies: cookies
    :return:
    """
    if cookies is None:
        cookies = {}
    Use()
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


# ---- 内核推荐 API（snake_case），旧 CamelCase 名称保留兼容 ----
use = Use
auto = Auto
auth = Auth
login_from_cookies_dist = LoginFromCookiesDist
login_from_cookies_file = LoginFromCookiesFile
login_from_har = LoginFromHAR
login_from_json = LoginFromJson
login_from_zip = LoginFromZIP
