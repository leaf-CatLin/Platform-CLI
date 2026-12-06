import http.cookiejar
from typing import Union
import os
import requests
import json

from RunTimeConfig import *

_session = requests.Session()
_session.trust_env = False
_session.verify = verify
_session.headers.update(headers)
_session.headers["Referer"] = "https://www.bilibili.com"

def Auto(file:str):
	if isinstance(file, str):
		if file[-4:].upper() == ".txt".upper():
			return LoginFromCookiesFile(file)
		elif file[-5:].upper() == ".json".upper():
			return LoginFromJson(file)
		elif file[-4:].upper() == ".zip".upper():
			return LoginFromZIP(file)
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
	

def LoginFromCookiesDist(cookies:dict)->dict:
	info = Auth(cookies)
	if not isinstance(info, dict):
		return {}
	if info["code"] in ["0", 0]:
		return cookies
	return {}

def LoginFromCookiesFile(file:str)->dict:
	"""
	从cookies.txt中登录
	:param file: cookies.txt 文件目录
	:return:
	"""
	if not isinstance(file, str):
		log(f"bilibili->login->LoginFromCookiesFile arg:file type != str", "Error")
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

def LoginFromHAR(file:str)->dict:
	"""
	从HAR文件中获取
	:param file: HAR文件目录
	:return:
	"""

def LoginFromJson(file:str):
	"""
	从JSON中加载
	"""
	if not isinstance(file, str):
		log(f"bilibili->login->LoginFromJSON arg:file type != str", "Error")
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

def LoginFromZIP(file:str, password:str=None)->dict:
	"""
	从自定义ZIP中加载
	"""

def Auth(cookies:dict={})-> Union[dict, tuple[str, str]]:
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
	return response.json()
