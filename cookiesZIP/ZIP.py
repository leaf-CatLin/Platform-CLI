"""
ZIP解压后目录:
cookies.txt # cookies本体(Mozilla/Netscape 格式)
cookies.mac # cookies校验文件(HMAC-SHA256 摘要，防篡改)
cookies.salt # cookies校验文件的盐(随机盐，hex)

ZIP须用户自行设置密码
说明: 本工具用标准库 zipfile 生成 ZIP(明文)。分发给他人前请用压缩软件
为 cookies.zip 追加密码(如 7-Zip 的"添加到压缩包"勾选加密)，导入端
LoginFromZIP(file, password=...) 会自动用该密码解密后再校验 mac。
"""

import hashlib
import hmac
import os
import zipfile

import RunTimeConfig
import cookiesZIP.cookiesTXT as cookiesTXT


def _salt_hex() -> str:
	"""生成随机盐(hex 字符串)。"""
	return os.urandom(16).hex()


def _mac_hex(salt_hex: str, text: str) -> str:
	"""用盐对 cookies.txt 内容计算 HMAC-SHA256 摘要(hex)。"""
	return hmac.new(bytes.fromhex(salt_hex), text.encode(RunTimeConfig.encoding), hashlib.sha256).hexdigest()


def _cookies_text(cookies: dict) -> str:
	"""cookies 字典 -> Mozilla 格式文本(与 cookiesTXT 落盘一致)。"""
	return cookiesTXT.to_mozilla_text(cookies)


def build_zip(path: str, cookies: dict) -> str:
	"""
	把 cookies 打包为 ZIP（cookies.txt + cookies.salt + cookies.mac）。
	:param path: 输出 zip 路径
	:param cookies: cookies 字典
	:return: 生成的 zip 路径
	"""
	text = _cookies_text(cookies)
	salt = _salt_hex()
	mac = _mac_hex(salt, text)
	with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
		zf.writestr("cookies.txt", text)
		zf.writestr("cookies.salt", salt)
		zf.writestr("cookies.mac", mac)
	return path


def main():
	RunTimeConfig.log("准备构建cookies.zip")
	out = RunTimeConfig.RunTimeConfig.output if RunTimeConfig.RunTimeConfig.output != "" else "cookies.zip"
	if not out.lower().endswith(".zip"):
		out += ".zip"
	RunTimeConfig.RunTimeConfig.Download_log = False
	build_zip(out, RunTimeConfig.RunTimeConfig.cookies)
	RunTimeConfig.log(f"已生成 {out}（含 cookies.txt / cookies.salt / cookies.mac）")
	RunTimeConfig.log("提示: 本 ZIP 为明文，分发给他人前请用压缩软件自行设置密码")
