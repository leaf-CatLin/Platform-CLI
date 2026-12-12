import RunTimeConfig
import pathlib

session = RunTimeConfig.session

def GetM4sFileUrl(Bvid: str, cookies: dict = {}) -> tuple[str, str]:
	"""
	获取 BVID 视频的 DASH m4s 直链。

	:param Bvid: 视频 BV 编号，例：BV1Bu1jzgEaS
	:param cookies: 可选登录 Cookie（dict），用于解锁更高清晰度
	:return: (视频m4s URL, 音频m4s URL)；失败时对应位置为空字符串
	"""
	
	def _use_bilibili_headers(_Bvid: str):
		"""设置 bilibili 接口必需的请求头（Referer 精确到 video/{bvid}，UA 用浏览器模拟）。"""
		session.headers["Referer"] = f"https://www.bilibili.com/video/{_Bvid}"
		if not session.headers.get("User-Agent"):
			session.headers["User-Agent"] = RunTimeConfig.headers["User-Agent"]
	
	def _pick_url(stream: dict) -> str:
		"""从 dash 流对象(baseUrl 优先，失败用 backupUrl 第一个)取可用 URL。"""
		if not stream:
			return ""
		for key in ("baseUrl", "base_url"):
			if stream.get(key):
				return stream[key]
		backup = stream.get("backupUrl") or stream.get("backup_url") or []
		if backup:
			return backup[0]
		return ""
	
	def _get_cid(_Bvid: str, _cookies: dict = {}) -> str:
		"""从 /x/web-interface/view 获取 BVID 的首个分P cid。"""
		_params = {"bvid": _Bvid}
		_use_bilibili_headers(_Bvid)
		_resp = session.get("https://api.bilibili.com/x/web-interface/view", params=_params, cookies=_cookies)
		_data = _resp.json()
		if _data.get("code") != 0:
			return ""
		pages = _data.get("data", {}).get("pages", [])
		if not pages:
			return ""
		return str(pages[0].get("cid", ""))
	
	cid = _get_cid(Bvid, cookies)
	if not cid:
		return "", ""

	params = {
		"bvid": Bvid,
		"cid": cid,
		"fnval": 4048,  # DASH 音视频分离模式（m4s 流）
		"fnver": 0,
	}
	_use_bilibili_headers(Bvid)
	resp = session.get(
		"https://api.bilibili.com/x/player/playurl",
		params=params,
		cookies=cookies,
	)
	data = resp.json()
	if data.get("code") != 0:
		return "", ""

	dash = data.get("data", {}).get("dash", {})
	video_url = _pick_url(dash.get("video")[0]) if dash.get("video") else ""
	audio_url = _pick_url(dash.get("audio")[0]) if dash.get("audio") else ""
	return video_url, audio_url

def DownloadM4SFile(url:str, OutputPath:str,cookies: dict={}):
	session.headers["Referer"] = f"https://www.bilibili.com"
	output_dir = pathlib.Path(OutputPath)
	output_dir.parent.mkdir(parents=True, exist_ok=True)
	
	resp = session.get(url, stream=True, cookies=cookies)
	resp.raise_for_status()
	
	with open(OutputPath, "wb") as f:
		for chunk in resp.iter_content(chunk_size=8192):
			f.write(chunk)


	

if __name__ == '__main__':
	print(GetM4sFileUrl("BV1Bu1jzgEaS"))
