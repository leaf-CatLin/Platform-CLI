import http.cookiejar
import requests
import json

from RunTimeConfig import *

_session = requests.Session()
_session.trust_env = False
_session.verify = verify
_session.headers.update(headers)
_session.headers["Referer"] = "https://www.bilibili.com"

def LoginFromCookiesFile(file:str):
	"""
	从cookies.txt中登录
	:param file: cookies.txt 文件目录
	:return:
	"""
	cj = http.cookiejar.MozillaCookieJar(file)
	cj.load(ignore_discard=True, ignore_expires=True)
	
	cookies_dist = {c.name: c.value for c in cj}
	

def LoginFromHAR(file:str):
	"""
	从HAR文件中获取
	:param file: HAR文件目录
	:return:
	"""


def Auth(cookies:dict={}):
	"""
	通过Cookies完成对哔哩哔哩用户的拉取
	:param cookies: cookies
	:return:
	"""
	response = _session.get(
		"https://api.bilibili.com/x/web-interface/nav",
		cookies=cookies,
	)
	if response.status_code != 200:
		return "Error", f"get User info then {str(response.status_code)} \n and it return {response.text}"
	return response.text

if __name__ == '__main__':
	print(Auth({}))
