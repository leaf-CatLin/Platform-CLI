"""cookies 导出内核测试（不触网、不依赖交互）。

验证：
- ``to_mozilla_text`` / ``write_txt`` 能写出 Mozilla 格式 cookies.txt
- ``build_zip`` 能写出含 cookies.txt + cookies.salt + cookies.mac 的 zip
- 加密 ZIP（传统 PKWARE）的读写与密码校验
- ``export_zip`` 的路径处理（缺 .zip 后缀自动补）

交互（问导出方式 / ZIP 密码）属于壳的职责，由 ``tests/cli`` 与
``tests/repl`` 覆盖，这里只测内核。
"""

import hashlib
import hmac
import json
import zipfile

import pytest

from platform_cli.core.cookies import (
    ZIP_FORMAT_VERSION,
    build_zip,
    manifest_json,
    to_mozilla_text,
    write_txt,
)
from platform_cli.core.cookies.zip import _mac_hex
from platform_cli.logs import encoding

COOKIES = {"SESSDATA": "abc", "bili_jct": "def"}


# ---------- 文本导出 ----------


def test_write_txt_writes_file(tmp_path):
    """write_txt 写出 Mozilla 格式 cookies.txt。"""
    out = tmp_path / "cookies.txt"
    write_txt(str(out), COOKIES)
    content = out.read_text(encoding=encoding)
    assert "SESSDATA" in content
    assert "abc" in content
    assert "bili_jct" in content
    assert ".bilibili.com" in content
    assert content.startswith("# Netscape HTTP Cookie File")


def test_to_mozilla_text_matches_write_txt(tmp_path):
    """to_mozilla_text 的输出与 write_txt 落盘内容一致（可互读）。"""
    out = tmp_path / "cookies.txt"
    write_txt(str(out), COOKIES)
    assert to_mozilla_text(COOKIES) == out.read_text(encoding=encoding)


# ---------- ZIP 结构 ----------


def test_build_zip_contains_four_files(tmp_path):
    """build_zip 生成含 platfrom-CLI.json + cookies.txt + cookies.salt + cookies.mac。"""
    zpath = tmp_path / "cookies.zip"
    build_zip(str(zpath), {"SESSDATA": "abc"})
    assert zpath.exists()
    with zipfile.ZipFile(zpath) as zf:
        names = set(zf.namelist())
    assert names == {"platfrom-CLI.json", "cookies.txt", "cookies.salt", "cookies.mac"}


def test_build_zip_manifest_json(tmp_path):
    """platfrom-CLI.json 是合法 JSON，含 CLI 名称与打包格式版本。"""
    zpath = tmp_path / "cookies.zip"
    build_zip(str(zpath), {"SESSDATA": "abc"})
    with zipfile.ZipFile(zpath) as zf:
        raw = zf.read("platfrom-CLI.json").decode(encoding)
    manifest = json.loads(raw)
    assert manifest["name"] == "platform-CLI"
    assert manifest["zip_format_version"] == ZIP_FORMAT_VERSION


def test_manifest_json_is_valid():
    """manifest_json() 返回可直接解析的 JSON 文本。"""
    manifest = json.loads(manifest_json())
    assert manifest["name"] == "platform-CLI"
    assert manifest["zip_format_version"] == ZIP_FORMAT_VERSION


def test_build_zip_manifest_json_parse_ok(tmp_path):
    """加密 ZIP 中 platfrom-CLI.json 同样存在且可解析（密码读取）。"""
    zpath = tmp_path / "enc.zip"
    build_zip(str(zpath), {"SESSDATA": "abc"}, password="secret")
    with zipfile.ZipFile(zpath) as zf:
        raw = zf.read("platfrom-CLI.json", pwd=b"secret").decode(encoding)
        manifest = json.loads(raw)
    assert manifest["zip_format_version"] == ZIP_FORMAT_VERSION


def test_build_zip_mac_verifies(tmp_path):
    """cookies.mac 是 salt 对 cookies.txt 内容的 HMAC-SHA256。"""
    zpath = tmp_path / "cookies.zip"
    build_zip(str(zpath), {"SESSDATA": "abc"})
    with zipfile.ZipFile(zpath) as zf:
        text = zf.read("cookies.txt").decode(encoding)
        salt = zf.read("cookies.salt").decode(encoding).strip()
        mac = zf.read("cookies.mac").decode(encoding).strip()
    expected = hmac.new(
        bytes.fromhex(salt), text.encode(encoding), hashlib.sha256
    ).hexdigest()
    assert mac == expected
    assert mac == _mac_hex(salt, text)


# ---------- 加密 ZIP ----------


def test_build_zip_plain_is_unencrypted(tmp_path):
    """不传 password 时生成明文 ZIP（无加密位，可直接读）。"""
    zpath = tmp_path / "plain.zip"
    build_zip(str(zpath), {"SESSDATA": "abc"})
    with zipfile.ZipFile(zpath) as zf:
        assert zf.getinfo("cookies.txt").flag_bits & 0x1 == 0
        assert "abc" in zf.read("cookies.txt").decode(encoding)


def test_build_zip_encrypted_password_required(tmp_path):
    """build_zip(password=...) 生成加密 ZIP：不传密码无法读取。"""
    zpath = tmp_path / "enc.zip"
    build_zip(str(zpath), {"SESSDATA": "abc"}, password="secret")
    with zipfile.ZipFile(zpath) as zf:
        assert zf.getinfo("cookies.txt").flag_bits & 0x1 == 1
        with pytest.raises(RuntimeError):
            zf.read("cookies.txt")  # 需要密码
        assert "abc" in zf.read("cookies.txt", pwd=b"secret").decode(encoding)


def test_build_zip_encrypted_wrong_password_rejected(tmp_path):
    """加密 ZIP 用错误密码读取被 zipfile 拒绝。"""
    zpath = tmp_path / "enc.zip"
    build_zip(str(zpath), {"SESSDATA": "abc"}, password="secret")
    with zipfile.ZipFile(zpath) as zf, pytest.raises(RuntimeError):
        zf.read("cookies.txt", pwd=b"wrong")


# ---------- 壳层的后缀补齐 ----------


def test_download_user_info_appends_zip_suffix(tmp_path):
    """DownloadUserInfo 导出 zip 时自动补 .zip 后缀（壳层行为）。"""
    from platform_cli.cli.actions import CliContext, bilibili_download_user_info

    ctx = CliContext(
        platform="BILIBILI",
        action="DownloadUserInfo",
        output=str(tmp_path / "ck"),
        format="zip",
        cookies={"SESSDATA": "abc"},
    )
    assert bilibili_download_user_info(ctx) == 0
    assert (tmp_path / "ck.zip").exists()


def test_download_user_info_keeps_zip_suffix(tmp_path):
    """已带 .zip 后缀时不重复追加。"""
    from platform_cli.cli.actions import CliContext, bilibili_download_user_info

    ctx = CliContext(
        platform="BILIBILI",
        action="DownloadUserInfo",
        output=str(tmp_path / "ck.zip"),
        format="zip",
        cookies={"SESSDATA": "abc"},
    )
    assert bilibili_download_user_info(ctx) == 0
    assert not (tmp_path / "ck.zip.zip").exists()
