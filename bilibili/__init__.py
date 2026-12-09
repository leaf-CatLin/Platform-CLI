"""
bilibili 接口工具集

统一分发入口：根据 RunTimeConfig.Action 查找 ACTIONS 注册表并调用对应 handler。
新增接口（发布/删除/查看/搜索等）时，只需在 ACTIONS 中注册一个 handler 即可，
无需修改 main.py。
"""
from typing import Any, Callable
import json

import RunTimeConfig
import bilibili.login as login
import bilibili.user as user
import cookiesZIP
import bilibili.GetVideo as Getvido


def _get_user_info() -> Any:
	"""
	GetUserInfo：查看当前登录用户信息（nav 接口）
	"""
	if not isinstance(RunTimeConfig.RunTimeConfig.cookies, dict) or not RunTimeConfig.RunTimeConfig.cookies:
		print("请携带-l/--login <file/cookies>登录")
		return None

	info = user.get_user_info(RunTimeConfig.RunTimeConfig.cookies)
	if info is None:
		return None

	# 默认控制台打印分组文本；-o 给路径时同时写 JSON
	RunTimeConfig.log(f"GetUserInfo: {info.uname} (UID {info.mid})")
	print(info)
	if RunTimeConfig.RunTimeConfig.output:
		out = RunTimeConfig.RunTimeConfig.output
		with open(out, "w", encoding=RunTimeConfig.encoding) as f:
			json.dump(info.to_dict(), f, ensure_ascii=False, indent=2)
		RunTimeConfig.log(f"已导出用户信息到 {out}")
	return info


def _download_user_info() -> Any:
	"""
	DownloadUserInfo：登录并从 cookies 导出（cookies.txt / ZIP）
	"""
	if not isinstance(RunTimeConfig.RunTimeConfig.cookies, dict) or not RunTimeConfig.RunTimeConfig.cookies:
		print("请携带-l/--login <file/cookies>登录")
		return None
	cookiesZIP.OutputCookies()
	return None


# ===== 动作注册表 =====
# 预留接口位置：发布(publish)/删除(delete)/查看(view)/搜索(search) 等动作
# 只需实现 handler 并在此注册即可接入 CLI，无需改动 main.py
ACTIONS: dict[str, Callable[[], Any]] = {
	"GetUserInfo": _get_user_info,          # 查看用户信息（已实现）
	"DownloadUserInfo": _download_user_info,  # 导出登录 cookies（已实现）
	# "Publish": _publish,        # TODO 发布（未实现）
	# "Delete": _delete,          # TODO 删除（未实现）
	# "View": _view,              # TODO 查看（未实现）
	# "Search": _search,          # TODO 搜索（未实现）
}


def main() -> None:
	"""
	bilibili 统一分发入口：
	1. 公共登录：login != "" 时用 Auto() 填充 RunTimeConfig.cookies
	2. 按 Action 查 ACTIONS 注册表并调用 handler
	3. 未知/空 Action 给出友好提示
	"""
	if RunTimeConfig.RunTimeConfig.platform.upper() != "bilibili".upper():
		return

	if RunTimeConfig.RunTimeConfig.login != "":
		RunTimeConfig.RunTimeConfig.cookies = login.Auto(RunTimeConfig.RunTimeConfig.login)

	action = (RunTimeConfig.RunTimeConfig.Action or "").strip()
	if action == "":
		RunTimeConfig.log("未指定操作，请用 -a/--Action 指定，支持: " + ", ".join(ACTIONS.keys()), "Error")
		return

	handler = ACTIONS.get(action)
	if handler is None:
		RunTimeConfig.log(
			f"未知操作: {action}，当前支持: {', '.join(ACTIONS.keys())}", "Error")
		return

	RunTimeConfig.log(f"bilibili action: {action}")
	handler()


__all__ = [login, user, Getvido]
