"""
ZIP解压后目录:
platfrom-CLI.json # 打包清单(JSON，标识 CLI ZIP 打包格式版本，读取侧据此判断兼容性)
cookies.txt # cookies本体(Mozilla/Netscape 格式)
cookies.mac # cookies校验文件(HMAC-SHA256 摘要，防篡改)
cookies.salt # cookies校验文件的盐(随机盐，hex)

ZIP须用户自行设置密码: 生成时 main() 会用 input 询问密码（空即为不设置）。
设置了密码时生成传统 PKWARE 加密 ZIP（标准库 zipfile 无法写加密 ZIP，故自绘写入器；
读取端 zipfile 原生支持用密码读取，LoginFromZIP(file, password=...) 会自动解密后再校验 mac）。
"""

import hashlib
import hmac
import json
import os
import struct
import zipfile

import RunTimeConfig
from cookiesZIP import cookiesTXT


def _salt_hex() -> str:
    """生成随机盐(hex 字符串)。"""
    return os.urandom(16).hex()


def _mac_hex(salt_hex: str, text: str) -> str:
    """用盐对 cookies.txt 内容计算 HMAC-SHA256 摘要(hex)。"""
    return hmac.new(
        bytes.fromhex(salt_hex), text.encode(RunTimeConfig.encoding), hashlib.sha256
    ).hexdigest()


def _cookies_text(cookies: dict) -> str:
    """cookies 字典 -> Mozilla 格式文本(与 cookiesTXT 落盘一致)。"""
    return cookiesTXT.to_mozilla_text(cookies)


# ---------- 打包清单(platfrom-CLI.json) ----------

# CLI ZIP 打包格式版本。读取侧(bilibili/login.LoginFromZIP)依此判断格式兼容性：
# 当前版本对应 main.py `--version` 的 CLI 0.0.1 打包产物。
ZIP_FORMAT_VERSION = "1.0.0"


def _manifest_json() -> str:
    """生成打包清单 platfrom-CLI.json 的内容(CLI 名称 + 打包格式版本)。"""
    manifest = {
        "name": "platform-CLI",
        "zip_format_version": ZIP_FORMAT_VERSION,
    }
    return json.dumps(manifest, ensure_ascii=False, indent=2)


# ---------- 传统 PKWARE 加密（zipfile 原生可读） ----------


def _crc_table():
    """PKWARE 传统加密用的 CRC32 反射表(0xEDB88320)。"""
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


def _crc32_update(crc: int, ch: int) -> int:
    """PKWARE 加密 key 更新的单字节 CRC32(寄存器语义，不取反)。"""
    return ((crc >> 8) ^ _CRC_TABLE[(crc ^ ch) & 0xFF]) & 0xFFFFFFFF


def _crc32_bytes(data: bytes) -> int:
    crc = 0xFFFFFFFF
    for b in data:
        crc = _crc32_update(crc, b)
    return crc ^ 0xFFFFFFFF


def _pkware_encrypt(password: bytes, data: bytes) -> tuple[bytes, int]:
    """传统 PKWARE ZIP 加密(与 zipfile._ZipDecrypter 兼容)。返回 (加密后数据, 原数据CRC)。"""
    k0, k1, k2 = 0x12345678, 0x23456789, 0x34567890

    def update(ch):
        nonlocal k0, k1, k2
        k0 = _crc32_update(k0, ch)
        k1 = (k1 + (k0 & 0xFF)) & 0xFFFFFFFF
        k1 = (k1 * 134775813 + 1) & 0xFFFFFFFF
        k2 = _crc32_update(k2, (k1 >> 24) & 0xFF)

    for ch in password:
        update(ch)

    out = bytearray()

    def emit(ch):
        nonlocal k0, k1, k2
        t = (k2 | 2) & 0xFFFF
        out.append(ch ^ (((t * (t ^ 1)) >> 8) & 0xFF))
        update(ch)

    crc = _crc32_bytes(data)
    header = bytes(os.urandom(11)) + bytes([(crc >> 24) & 0xFF])
    for ch in header:
        emit(ch)
    for ch in data:
        emit(ch)
    return bytes(out), crc


def _encrypted_zip_bytes(members: list[tuple[str, bytes]], password: bytes) -> bytes:
    """自绘传统加密 ZIP（ZIP_STORED + flag bit0 加密 / bit11 UTF-8），zipfile 可读。"""
    buf = bytearray()
    central = bytearray()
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
        central += (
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
        "<IHHHHIIH",
        0x06054B50,
        0,
        0,
        len(members),
        len(members),
        len(central),
        len(buf),
        0,
    )
    return bytes(buf + central + eocd)


def build_zip(path: str, cookies: dict, password: str | None = None) -> str:
    """
    把 cookies 打包为 ZIP（platfrom-CLI.json + cookies.txt + cookies.salt + cookies.mac）。
    :param path: 输出 zip 路径
    :param cookies: cookies 字典
    :param password: 可选密码；非空时生成传统 PKWARE 加密 ZIP
    :return: 生成的 zip 路径
    """
    text = _cookies_text(cookies)
    salt = _salt_hex()
    mac = _mac_hex(salt, text)
    members = [
        ("platfrom-CLI.json", _manifest_json().encode(RunTimeConfig.encoding)),
        ("cookies.txt", text.encode(RunTimeConfig.encoding)),
        ("cookies.salt", salt.encode(RunTimeConfig.encoding)),
        ("cookies.mac", mac.encode(RunTimeConfig.encoding)),
    ]
    if password:
        with open(path, "wb") as f:
            f.write(
                _encrypted_zip_bytes(members, password.encode(RunTimeConfig.encoding))
            )
    else:
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
            for name, data in members:
                zf.writestr(name, data)
    return path


def main():
    RunTimeConfig.log("准备构建cookies.zip")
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
        RunTimeConfig.log("正在构建加密ZIP...")
    else:
        RunTimeConfig.log("未设置密码，构建明文ZIP...")
    build_zip(out, RunTimeConfig.RunTimeConfig.cookies, password=password)
    RunTimeConfig.log(
        f"已生成 {out}（含 platfrom-CLI.json / cookies.txt / cookies.salt / cookies.mac）"
    )
