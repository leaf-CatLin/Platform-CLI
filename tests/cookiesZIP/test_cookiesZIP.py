"""cookiesZIP 包测试（全部 mock 交互，不触网）。

验证：
- OutputCookies 的分发逻辑（DownloadUserInfo + cookies 非空 -> 交互选择 1/2）
- cookiesTXT.main() 能写出 cookies.txt
- ZIP.main()/build_zip() 能写出含 cookies.txt + cookies.salt + cookies.mac 的 zip
"""

import json
import zipfile

import cookiesZIP
import RunTimeConfig
from cookiesZIP import ZIP, cookiesTXT


def _setup(cookies=None, action="DownloadUserInfo"):
    RunTimeConfig.RunTimeConfig.cookies = cookies or {}
    RunTimeConfig.RunTimeConfig.Action = action


def test_output_cookies_not_download_action():
    """Action 不是 DownloadUserInfo 时什么都不做。"""
    _setup({"SESSDATA": "x"}, action="GetUserInfo")
    cookiesZIP.OutputCookies()  # 不应抛异常


def test_output_cookies_empty_cookies(capsys):
    """cookies 为空时提示需要登录。"""
    _setup({})
    cookiesZIP.OutputCookies()
    assert "请携带-l/--login" in capsys.readouterr().out


def test_output_cookies_choose_txt(monkeypatch):
    """选择 1 -> cookiesTXT.main()；非法输入重试后再选合法项。"""
    _run = []
    monkeypatch.setattr(cookiesTXT, "main", lambda: _run.append("txt"))
    monkeypatch.setattr("builtins.input", lambda _: "1")
    _setup({"SESSDATA": "x"})
    cookiesZIP.OutputCookies()
    assert _run == ["txt"]


def test_output_cookies_choose_zip(monkeypatch):
    _run = []
    monkeypatch.setattr(cookiesZIP.ZIP, "main", lambda: _run.append("zip"))
    monkeypatch.setattr("builtins.input", lambda _: "2")
    _setup({"SESSDATA": "x"})
    cookiesZIP.OutputCookies()
    assert _run == ["zip"]


def test_output_cookies_retry_on_invalid(monkeypatch):
    """首个输入非法（如 3）时重试，直到输入合法。"""
    _run = []
    inputs = iter(["3", "1"])
    monkeypatch.setattr(cookiesTXT, "main", lambda: _run.append("txt"))
    monkeypatch.setattr("builtins.input", lambda _: next(inputs))
    _setup({"SESSDATA": "x"})
    cookiesZIP.OutputCookies()
    assert _run == ["txt"]


def test_cookies_txt_writes_file(tmp_path, monkeypatch):
    """cookiesTXT.main() 按 RunTimeConfig.output 写出 Mozilla 格式 cookies.txt。"""
    out = tmp_path / "cookies.txt"
    monkeypatch.setattr(RunTimeConfig.RunTimeConfig, "output", str(out))
    monkeypatch.setattr(
        RunTimeConfig.RunTimeConfig, "cookies", {"SESSDATA": "abc", "bili_jct": "def"}
    )
    cookiesTXT.main()
    content = out.read_text(encoding=RunTimeConfig.encoding)
    assert "SESSDATA" in content
    assert "abc" in content
    assert "bili_jct" in content
    assert ".bilibili.com" in content


# ---------- ZIP 导出 ----------


def test_to_mozilla_text_matches_save(tmp_path, monkeypatch):
    """to_mozilla_text 的输出与 cookiesTXT.main() 落盘内容一致（可互读）。"""
    out = tmp_path / "cookies.txt"
    monkeypatch.setattr(RunTimeConfig.RunTimeConfig, "output", str(out))
    monkeypatch.setattr(
        RunTimeConfig.RunTimeConfig, "cookies", {"SESSDATA": "abc", "bili_jct": "def"}
    )
    cookiesTXT.main()
    assert cookiesTXT.to_mozilla_text(
        {"SESSDATA": "abc", "bili_jct": "def"}
    ) == out.read_text(encoding=RunTimeConfig.encoding)


def test_build_zip_contains_four_files(tmp_path):
    """build_zip 生成含 platfrom-CLI.json + cookies.txt + cookies.salt + cookies.mac 的 zip。"""
    zpath = tmp_path / "cookies.zip"
    ZIP.build_zip(str(zpath), {"SESSDATA": "abc"})
    assert zpath.exists()
    with zipfile.ZipFile(zpath) as zf:
        names = set(zf.namelist())
    assert names == {"platfrom-CLI.json", "cookies.txt", "cookies.salt", "cookies.mac"}


def test_build_zip_manifest_json(tmp_path):
    """platfrom-CLI.json 是合法 JSON，含 CLI 名称与打包格式版本。"""
    zpath = tmp_path / "cookies.zip"
    ZIP.build_zip(str(zpath), {"SESSDATA": "abc"})
    with zipfile.ZipFile(zpath) as zf:
        raw = zf.read("platfrom-CLI.json").decode(RunTimeConfig.encoding)
    manifest = json.loads(raw)
    assert manifest["name"] == "platform-CLI"
    assert manifest["zip_format_version"] == ZIP.ZIP_FORMAT_VERSION


def test_build_zip_manifest_json_parse_ok(tmp_path):
    """加密 ZIP 中 platfrom-CLI.json 同样存在且可解析（密码读取）。"""
    zpath = tmp_path / "enc.zip"
    ZIP.build_zip(str(zpath), {"SESSDATA": "abc"}, password="secret")
    with zipfile.ZipFile(zpath) as zf:
        raw = zf.read("platfrom-CLI.json", pwd=b"secret").decode(RunTimeConfig.encoding)
        manifest = json.loads(raw)
    assert manifest["zip_format_version"] == ZIP.ZIP_FORMAT_VERSION


def test_build_zip_mac_verifies(tmp_path):
    """cookies.mac 是 salt 对 cookies.txt 内容的 HMAC-SHA256。"""
    import hashlib
    import hmac

    zpath = tmp_path / "cookies.zip"
    ZIP.build_zip(str(zpath), {"SESSDATA": "abc"})
    with zipfile.ZipFile(zpath) as zf:
        text = zf.read("cookies.txt").decode(RunTimeConfig.encoding)
        salt = zf.read("cookies.salt").decode(RunTimeConfig.encoding).strip()
        mac = zf.read("cookies.mac").decode(RunTimeConfig.encoding).strip()
    expected = hmac.new(
        bytes.fromhex(salt), text.encode(RunTimeConfig.encoding), hashlib.sha256
    ).hexdigest()
    assert mac == expected


def test_zip_main_writes_zip(tmp_path, monkeypatch):
    """ZIP.main() 按 RunTimeConfig.output 写出 zip，未传 .zip 后缀自动追加。"""
    out = tmp_path / "ck"
    monkeypatch.setattr(RunTimeConfig.RunTimeConfig, "output", str(out))
    monkeypatch.setattr(RunTimeConfig.RunTimeConfig, "cookies", {"SESSDATA": "abc"})
    monkeypatch.setattr("builtins.input", lambda _: "")  # 密码留空 -> 明文
    ZIP.main()
    assert (tmp_path / "ck.zip").exists()


def test_zip_main_asks_password_empty_plain(tmp_path, monkeypatch):
    """ZIP.main() 用 input 询问密码，空即为不设置 -> 明文 ZIP。"""
    out = tmp_path / "plain.zip"
    monkeypatch.setattr(RunTimeConfig.RunTimeConfig, "output", str(out))
    monkeypatch.setattr(RunTimeConfig.RunTimeConfig, "cookies", {"SESSDATA": "abc"})
    monkeypatch.setattr("builtins.input", lambda _: "")
    ZIP.main()
    with zipfile.ZipFile(out) as zf:
        # 明文：flag_bits 无加密位，可直接读
        assert zf.getinfo("cookies.txt").flag_bits & 0x1 == 0
        assert zf.read("cookies.txt").decode(RunTimeConfig.encoding).count("abc") > 0


def test_zip_main_asks_password_set_encrypted(tmp_path, monkeypatch):
    """ZIP.main() 设置密码 -> 生成传统 PKWARE 加密 ZIP，zipfile 用密码可读。"""
    out = tmp_path / "enc.zip"
    monkeypatch.setattr(RunTimeConfig.RunTimeConfig, "output", str(out))
    monkeypatch.setattr(RunTimeConfig.RunTimeConfig, "cookies", {"SESSDATA": "abc"})
    monkeypatch.setattr("builtins.input", lambda _: "secret")
    ZIP.main()
    with zipfile.ZipFile(out) as zf:
        info = zf.getinfo("cookies.txt")
        assert info.flag_bits & 0x1 == 1  # 加密位
        text = zf.read("cookies.txt", pwd=b"secret").decode(RunTimeConfig.encoding)
        assert "abc" in text


def test_build_zip_encrypted_password_required(tmp_path):
    """build_zip(password=...) 生成加密 ZIP：不传密码无法读取。"""
    zpath = tmp_path / "enc.zip"
    ZIP.build_zip(str(zpath), {"SESSDATA": "abc"}, password="secret")
    with zipfile.ZipFile(zpath) as zf:
        import pytest

        with pytest.raises(RuntimeError):
            zf.read("cookies.txt")  # 需要密码
        assert "abc" in zf.read("cookies.txt", pwd=b"secret").decode(
            RunTimeConfig.encoding
        )


def test_build_zip_encrypted_wrong_password_rejected(tmp_path):
    """加密 ZIP 用错误密码读取被 zipfile 拒绝。"""
    import pytest

    zpath = tmp_path / "enc.zip"
    ZIP.build_zip(str(zpath), {"SESSDATA": "abc"}, password="secret")
    with zipfile.ZipFile(zpath) as zf, pytest.raises(RuntimeError):
        zf.read("cookies.txt", pwd=b"wrong")
