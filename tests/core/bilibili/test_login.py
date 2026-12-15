"""bilibili/login.py 单元测试（对准主树 bilibili 分支当前实现行为）。

全部网络调用均被 monkeypatch，不触碰真实网络。
注意：以下断言锁定的是当前主树代码的真实行为，个别地方（已标注）是
尚未实现的占位或疑似缺陷，修代码时需同步更新对应断言。
"""

import hashlib
import hmac
import json
import random
import struct
import zipfile

import platform_cli.core.cookies.zip as zip_core
from platform_cli.core import net
from platform_cli.logs import encoding

sessionModel = net
from platform_cli.core.bilibili import login

# ---------- 工具 ----------


def _make_cookies_zip(path, cookies, salt_hex="a" * 32, tamper=False, mac_salt=None):
    """构造自定义 cookies 打包 ZIP（与 cookies.zip.build_zip 同构）。

    - tamper=True 时：写入篡改后的 cookies.txt，但 mac 仍基于原始文本计算。
    - mac_salt 可单独指定 mac 的 key（默认同 salt_hex），用于模拟 salt 非法 hex。
    """
    text = (
        "\n".join(
            f".bilibili.com\tTRUE\t/\tTRUE\t0\t{name}\t{value}"
            for name, value in cookies.items()
        )
        + "\n"
    )
    mac_text = text
    if tamper:
        text = text.replace(cookies[next(iter(cookies))], "TAMPERED")
    mac_key = mac_salt if mac_salt is not None else salt_hex
    mac = hmac.new(
        bytes.fromhex(mac_key), mac_text.encode(encoding), hashlib.sha256
    ).hexdigest()
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("cookies.txt", text)
        zf.writestr("cookies.salt", salt_hex)
        zf.writestr("cookies.mac", mac)
    return text


def _crc_table():
    """PKWARE 传统加密用的 CRC32 反射表（0xEDB88320）。"""
    table = []
    for i in range(256):
        crc = i
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ 0xEDB88320
            else:
                crc >>= 1
        table.append(crc & 0xFFFFFFFF)
    return table


_CRC_TABLE = _crc_table()


def _crc32_update(crc, ch):
    return ((crc >> 8) ^ _CRC_TABLE[(crc ^ ch) & 0xFF]) & 0xFFFFFFFF


def _crc32_bytes(data: bytes) -> int:
    crc = 0xFFFFFFFF
    for b in data:
        crc = _crc32_update(crc, b)
    return crc ^ 0xFFFFFFFF


def _pkware_encrypt(password: bytes, data: bytes) -> bytes:
    """传统 PKWARE ZIP 加密（与 zipfile._ZipDecrypter 兼容）。"""
    k0, k1, k2 = 0x12345678, 0x23456789, 0x34567890

    def upd(c):
        nonlocal k0, k1, k2
        k0 = _crc32_update(k0, c)
        k1 = (k1 + (k0 & 0xFF)) & 0xFFFFFFFF
        k1 = (k1 * 134775813 + 1) & 0xFFFFFFFF
        k2 = _crc32_update(k2, (k1 >> 24) & 0xFF)

    for ch in password:
        upd(ch)
    out = bytearray()

    def emit(c):
        nonlocal k0, k1, k2
        k = k2 | 2
        out.append(c ^ (((k * (k ^ 1)) >> 8) & 0xFF))
        upd(c)

    crc = _crc32_bytes(data)
    header = bytes(random.randrange(256) for _ in range(11)) + bytes(
        [(crc >> 24) & 0xFF]
    )
    for c in header:
        emit(c)
    for c in data:
        emit(c)
    return bytes(out), crc


def _make_encrypted_zip(path, members, password: bytes):
    """手绘传统加密 ZIP（ZIP_STORED + flag bit0/bit11），可被 zipfile 解密。"""
    buf = bytearray()
    cd = bytearray()
    for name, data in members:
        name_b = name.encode("utf-8")
        enc, crc = _pkware_encrypt(password, data)
        local = (
            struct.pack(
                "<IHHHHHIIIHH",
                0x04034B50,
                20,
                0x0801,
                0,
                0,
                0,
                crc & 0xFFFFFFFF,
                len(enc),
                len(data),
                len(name_b),
                0,
            )
            + name_b
        )
        offset = len(buf)
        buf += local
        buf += enc
        cd += (
            struct.pack(
                "<IHHHHHHIIIHHHHHII",
                0x02014B50,
                20,
                20,
                0x0801,
                0,
                0,
                0,
                crc & 0xFFFFFFFF,
                len(enc),
                len(data),
                len(name_b),
                0,
                0,
                0,
                0,
                0,
                offset,
            )
            + name_b
        )
    eocd = struct.pack(
        "<IHHHHIIH", 0x06054B50, 0, 0, len(members), len(members), len(cd), len(buf), 0
    )
    with open(path, "wb") as f:
        f.write(buf)
        f.write(cd)
        f.write(eocd)


# ---------- 模块级 session 配置 ----------


def test_module_session_config():
    """login.session 复用共享代理会话，且 use() 总会设置 bilibili Referer。"""
    assert login.session is sessionModel.session
    assert login.session.trust_env is False
    assert login.session.verify == sessionModel.verify
    assert login.session.headers.get("User-Agent") == sessionModel.headers["User-Agent"]
    # Referer 由 use() 懒设置（可能被其他模块覆盖，但 use() 总会重置为 bilibili 根 Referer）
    login.use()
    assert login.session.headers.get("Referer") == "https://www.bilibili.com"


# ---------- auth ----------


class FakeResponse:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload
        self.text = "fake-body"

    def json(self):
        return self._payload


def test_auth_success(monkeypatch):
    """200 时返回 response.json() 的结果。"""
    payload = {"code": 0, "data": {"uname": "test"}}
    monkeypatch.setattr(
        login.session, "get", lambda *a, **k: FakeResponse(200, payload)
    )
    assert login.auth({"SESSDATA": "x"}) == payload


def test_auth_http_error(monkeypatch):
    """非 200 时返回 ("Error", 消息)，消息内带状态码。"""
    monkeypatch.setattr(login.session, "get", lambda *a, **k: FakeResponse(500))
    result = login.auth({"SESSDATA": "x"})
    assert isinstance(result, tuple)
    assert result[0] == "Error"
    assert "500" in result[1]


# ---------- login_from_cookies_dist ----------


def test_login_from_cookies_dist_success(monkeypatch):
    """auth 返回 code==0（int）时原样返回 cookies。"""
    cookies = {"SESSDATA": "abc"}
    monkeypatch.setattr(login, "auth", lambda c: {"code": 0})
    assert login.login_from_cookies_dist(cookies) == cookies


def test_login_from_cookies_dist_code_str_zero(monkeypatch):
    """code 为字符串 "0" 同样算登录成功。"""
    cookies = {"SESSDATA": "abc"}
    monkeypatch.setattr(login, "auth", lambda c: {"code": "0"})
    assert login.login_from_cookies_dist(cookies) == cookies


def test_login_from_cookies_dist_bad_code(monkeypatch):
    """code 非 0（如 -101）时返回 {}。"""
    monkeypatch.setattr(login, "auth", lambda c: {"code": -101})
    assert login.login_from_cookies_dist({"SESSDATA": "x"}) == {}


def test_login_from_cookies_dist_non_dict_info(monkeypatch):
    """auth 返回非 dict（如错误 tuple）时返回 {}。"""
    monkeypatch.setattr(login, "auth", lambda c: ("Error", "boom"))
    assert login.login_from_cookies_dist({"SESSDATA": "x"}) == {}


# ---------- login_from_cookies_file ----------


def test_login_from_cookies_file_not_str():
    assert login.login_from_cookies_file(123) == {}


def test_login_from_cookies_file_not_exist(tmp_path):
    assert login.login_from_cookies_file(str(tmp_path / "nope.txt")) == {}


def _write_netscape_cookie_file(path, name="SESSDATA", value="abc123"):
    content = (
        "# Netscape HTTP Cookie File\n"
        f".bilibili.com\tTRUE\t/\tTRUE\t0\t{name}\t{value}\n"
    )
    path.write_text(content, encoding=encoding)


def test_login_from_cookies_file_success(tmp_path, monkeypatch):
    """cookies.txt 能解析出 name/value 字典，且 auth 通过时返回该字典。"""
    p = tmp_path / "cookies.txt"
    _write_netscape_cookie_file(p)
    monkeypatch.setattr(login, "auth", lambda c: {"code": 0})
    assert login.login_from_cookies_file(str(p)) == {"SESSDATA": "abc123"}


def test_login_from_cookies_file_bad_code(tmp_path, monkeypatch):
    p = tmp_path / "cookies.txt"
    _write_netscape_cookie_file(p)
    monkeypatch.setattr(login, "auth", lambda c: {"code": -101})
    assert login.login_from_cookies_file(str(p)) == {}


# ---------- login_from_json ----------


def test_login_from_json_not_str():
    assert login.login_from_json(["a"]) == {}


def test_login_from_json_not_exist(tmp_path):
    assert login.login_from_json(str(tmp_path / "nope.json")) == {}


def test_login_from_json_success(tmp_path, monkeypatch):
    """JSON 文件内容被 json.loads 后传入 auth，通过时原样返回。"""
    payload = {"SESSDATA": "abc"}
    p = tmp_path / "cookies.json"
    p.write_text(json.dumps(payload), encoding=encoding)
    monkeypatch.setattr(login, "auth", lambda c: {"code": 0})
    assert login.login_from_json(str(p)) == payload


def test_login_from_json_bad_code(tmp_path, monkeypatch):
    p = tmp_path / "cookies.json"
    p.write_text(json.dumps({"SESSDATA": "abc"}), encoding=encoding)
    monkeypatch.setattr(login, "auth", lambda c: {"code": -101})
    assert login.login_from_json(str(p)) == {}


# ---------- auto 分派 ----------


def test_auto_dispatch_txt(monkeypatch):
    monkeypatch.setattr(login, "login_from_cookies_file", lambda f: {"SESSDATA": "t"})
    assert login.auto("cookies.txt") == {"SESSDATA": "t"}


def test_auto_dispatch_json(monkeypatch):
    monkeypatch.setattr(login, "login_from_json", lambda f: {"SESSDATA": "j"})
    assert login.auto("cookies.json") == {"SESSDATA": "j"}


def test_auto_dispatch_zip(monkeypatch):
    """auto 把 .zip 文件分派给 login_from_zip，并透传 password。"""
    monkeypatch.setattr(
        login, "login_from_zip", lambda f, password=None: {"SESSDATA": "z"}
    )
    assert login.auto("cookies.zip") == {"SESSDATA": "z"}


def test_auto_dispatch_har(monkeypatch):
    """auto 把 .har 文件分派给 login_from_har。"""
    monkeypatch.setattr(login, "login_from_har", lambda f: {"SESSDATA": "h"})
    assert login.auto("capture.har") == {"SESSDATA": "h"}


def test_auto_dispatch_dict_string(monkeypatch):
    """以 { 开头 } 结尾的字符串按 cookies 字典处理。"""
    calls = []
    monkeypatch.setattr(
        login,
        "login_from_cookies_dist",
        lambda c: calls.append(c) or {"SESSDATA": "d"},
    )
    assert login.auto('{"SESSDATA": "d"}') == {"SESSDATA": "d"}
    assert calls == [{"SESSDATA": "d"}]


def test_auto_unknown_string_returns_empty(monkeypatch):
    monkeypatch.setattr(login, "login_from_cookies_file", lambda f: {"x": "y"})
    assert login.auto("unknown_value") == {}


def test_auto_dict_input_returns_result(monkeypatch):
    """dict 输入直接走 login_from_cookies_dist 并返回其结果（已修复：补上 return）。"""
    calls = []
    monkeypatch.setattr(
        login, "login_from_cookies_dist", lambda c: calls.append(c) or {"SESSDATA": "d"}
    )
    assert login.auto({"SESSDATA": "d"}) == {"SESSDATA": "d"}
    assert calls == [{"SESSDATA": "d"}]


def test_auto_dict_input_auth_fail(monkeypatch):
    """dict 输入经 auth 校验失败时返回 {}。"""
    monkeypatch.setattr(login, "login_from_cookies_dist", lambda c: {})
    assert login.auto({"SESSDATA": "bad"}) == {}


# ---------- login_from_zip ----------


def test_login_from_zip_not_str():
    assert login.login_from_zip(123) == {}


def test_login_from_zip_not_exist(tmp_path):
    assert login.login_from_zip(str(tmp_path / "nope.zip")) == {}


def test_login_from_zip_success(tmp_path, monkeypatch):
    """ZIP 内含 cookies.txt/salt/mac，mac 校验通过且 auth 成功时返回 cookies 字典。"""
    zpath = tmp_path / "cookies.zip"
    _make_cookies_zip(zpath, {"SESSDATA": "abc", "bili_jct": "def"})
    monkeypatch.setattr(login, "auth", lambda c: {"code": 0})
    assert login.login_from_zip(str(zpath)) == {"SESSDATA": "abc", "bili_jct": "def"}


def test_login_from_zip_bad_code(tmp_path, monkeypatch):
    zpath = tmp_path / "cookies.zip"
    _make_cookies_zip(zpath, {"SESSDATA": "abc"})
    monkeypatch.setattr(login, "auth", lambda c: {"code": -101})
    assert login.login_from_zip(str(zpath)) == {}


def test_login_from_zip_tampered(tmp_path, monkeypatch):
    """cookies.txt 被篡改（与 mac 不符）时拒绝加载，返回 {}。"""
    zpath = tmp_path / "cookies.zip"
    _make_cookies_zip(zpath, {"SESSDATA": "abc"}, tamper=True)
    monkeypatch.setattr(login, "auth", lambda c: {"code": 0})
    assert login.login_from_zip(str(zpath)) == {}


def test_login_from_zip_bad_salt(tmp_path, monkeypatch):
    """salt 非 hex 时 mac 校验失败，返回 {}（不抛异常）。"""
    zpath = tmp_path / "cookies.zip"
    _make_cookies_zip(zpath, {"SESSDATA": "abc"}, salt_hex="not-hex", mac_salt="a" * 32)
    monkeypatch.setattr(login, "auth", lambda c: {"code": 0})
    assert login.login_from_zip(str(zpath)) == {}


def test_login_from_zip_missing_member(tmp_path, monkeypatch):
    """ZIP 缺少 cookies.mac 时返回 {}。"""
    zpath = tmp_path / "cookies.zip"
    text = ".bilibili.com\tTRUE\t/\tTRUE\t0\tSESSDATA\tabc\n"
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("cookies.txt", text)
        zf.writestr("cookies.salt", "a" * 32)
    monkeypatch.setattr(login, "auth", lambda c: {"code": 0})
    assert login.login_from_zip(str(zpath)) == {}


def test_login_from_zip_password(tmp_path, monkeypatch):
    """传入正确密码时可读取被传统 PKWARE 加密的 ZIP。"""
    zpath = tmp_path / "cookies.zip"
    text = ".bilibili.com\tTRUE\t/\tTRUE\t0\tSESSDATA\tabc\n"
    mac = hmac.new(
        bytes.fromhex("a" * 32), text.encode(encoding), hashlib.sha256
    ).hexdigest()
    _make_encrypted_zip(
        zpath,
        [
            ("cookies.txt", text.encode(encoding)),
            ("cookies.salt", ("a" * 32).encode(encoding)),
            ("cookies.mac", mac.encode(encoding)),
        ],
        password=b"secret",
    )
    monkeypatch.setattr(login, "auth", lambda c: {"code": 0})
    assert login.login_from_zip(str(zpath), password="secret") == {"SESSDATA": "abc"}


def test_login_from_zip_wrong_password(tmp_path, monkeypatch):
    """密码错误时 zipfile 抛 RuntimeError，函数捕获并返回 {}。"""
    zpath = tmp_path / "cookies.zip"
    text = ".bilibili.com\tTRUE\t/\tTRUE\t0\tSESSDATA\tabc\n"
    _make_encrypted_zip(
        zpath,
        [
            ("cookies.txt", text.encode(encoding)),
            ("cookies.salt", ("a" * 32).encode(encoding)),
            (
                "cookies.mac",
                ("0" * 64).encode(encoding),
            ),  # 密码不对根本读不出来，内容无所谓
        ],
        password=b"secret",
    )
    monkeypatch.setattr(login, "auth", lambda c: {"code": 0})
    assert login.login_from_zip(str(zpath), password="wrong") == {}


def test_login_from_zip_roundtrip_from_build_zip(tmp_path, monkeypatch):
    """端到端：build_zip(password=...) 导出的加密 ZIP 可被 login_from_zip 读回。"""
    zpath = tmp_path / "cookies.zip"
    cookies = {"SESSDATA": "rt", "bili_jct": "rt2"}
    # 用内核的加密写入器（区别于本文件自绘的 _make_encrypted_zip）
    zip_core.build_zip(str(zpath), cookies, password="secret")
    monkeypatch.setattr(login, "auth", lambda c: {"code": 0})
    assert login.login_from_zip(str(zpath), password="secret") == cookies


def test_login_from_zip_wrong_password_from_build_zip(tmp_path, monkeypatch):
    """端到端：ZIP.build_zip 加密导出的 ZIP 用错误密码读取返回 {}。"""
    zpath = tmp_path / "cookies.zip"
    zip_core.build_zip(str(zpath), {"SESSDATA": "rt"}, password="secret")
    monkeypatch.setattr(login, "auth", lambda c: {"code": 0})
    assert login.login_from_zip(str(zpath), password="wrong") == {}
    assert login.login_from_zip(str(zpath)) == {}


def test_login_from_zip_bad_zipfile(tmp_path, monkeypatch):
    """非 zip 文件返回 {}。"""
    p = tmp_path / "not_zip.zip"
    p.write_text("not a zip", encoding=encoding)
    monkeypatch.setattr(login, "auth", lambda c: {"code": 0})
    assert login.login_from_zip(str(p)) == {}


# ---------- login_from_har ----------


def test_login_from_har_not_str():
    assert login.login_from_har(123) == {}


def test_login_from_har_not_exist(tmp_path):
    assert login.login_from_har(str(tmp_path / "nope.har")) == {}


def _make_har(
    path, entries_cookies=None, request_cookie_header=None, set_cookie_header=None
):
    """构造最小 HAR JSON（log.entries[].request.cookies）。"""
    request = {
        "method": "GET",
        "url": "https://api.bilibili.com/x/web-interface/nav",
        "headers": [],
        "cookies": [],
    }
    response = {"status": 200, "headers": [], "cookies": []}
    if entries_cookies:
        request["cookies"] = [
            {"name": n, "value": v} for n, v in entries_cookies.items()
        ]
    if request_cookie_header:
        request["headers"].append({"name": "Cookie", "value": request_cookie_header})
    if set_cookie_header:
        response["headers"].append({"name": "Set-Cookie", "value": set_cookie_header})
    har = {"log": {"entries": [{"request": request, "response": response}]}}
    path.write_text(json.dumps(har), encoding=encoding)


def test_login_from_har_success(tmp_path, monkeypatch):
    """HAR 的 request.cookies 被提取、传给 auth 且成功时返回 cookies 字典。"""
    p = tmp_path / "capture.har"
    _make_har(p, entries_cookies={"SESSDATA": "har1", "bili_jct": "har2"})
    monkeypatch.setattr(login, "auth", lambda c: {"code": 0})
    assert login.login_from_har(str(p)) == {"SESSDATA": "har1", "bili_jct": "har2"}


def test_login_from_har_bad_code(tmp_path, monkeypatch):
    p = tmp_path / "capture.har"
    _make_har(p, entries_cookies={"SESSDATA": "har1"})
    monkeypatch.setattr(login, "auth", lambda c: {"code": -101})
    assert login.login_from_har(str(p)) == {}


def test_login_from_har_no_cookies(tmp_path, monkeypatch):
    """HAR 没有任何 cookie 时返回 {}。"""
    p = tmp_path / "capture.har"
    _make_har(p)
    monkeypatch.setattr(login, "auth", lambda c: {"code": 0})
    assert login.login_from_har(str(p)) == {}


def test_login_from_har_invalid_json(tmp_path, monkeypatch):
    """HAR 不是合法 JSON 时返回 {}。"""
    p = tmp_path / "capture.har"
    p.write_text("{not json", encoding=encoding)
    monkeypatch.setattr(login, "auth", lambda c: {"code": 0})
    assert login.login_from_har(str(p)) == {}


def test_har_extract_from_cookie_header(tmp_path, monkeypatch):
    """cookie 头也能被提取（浏览器导出的 HAR 常用字段）。"""
    p = tmp_path / "capture.har"
    _make_har(p, request_cookie_header="SESSDATA=aaa; bili_jct=bbb")
    monkeypatch.setattr(login, "auth", lambda c: {"code": 0})
    assert login.login_from_har(str(p)) == {"SESSDATA": "aaa", "bili_jct": "bbb"}


def test_har_extract_prefers_request_cookies(tmp_path, monkeypatch):
    """request.cookies 与 request Cookie 头同名时，request.cookies 的取值优先还是被覆盖取决于实现。
    此处锁定当前实现：后处理者覆盖（Cookie 头在 request.cookies 之后）。"""
    p = tmp_path / "capture.har"
    _make_har(
        p,
        entries_cookies={"SESSDATA": "from-array"},
        request_cookie_header="SESSDATA=from-header",
    )
    monkeypatch.setattr(login, "auth", lambda c: {"code": 0})
    assert login.login_from_har(str(p)) == {"SESSDATA": "from-header"}
