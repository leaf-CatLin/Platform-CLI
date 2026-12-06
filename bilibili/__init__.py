"""
bilibili 接口工具集
"""
import bilibili.login as login
import RunTimeConfig
import http.cookiejar
from http.cookiejar import Cookie

def main():
	if RunTimeConfig.RunTimeConfig.platform.upper() == "bilibili".upper():
		if RunTimeConfig.RunTimeConfig.login != "":
			RunTimeConfig.RunTimeConfig.cookies=login.Auto(RunTimeConfig.RunTimeConfig.login)
		
		if RunTimeConfig.RunTimeConfig.Action.upper() == "DownloadUserInfo".upper():
			if RunTimeConfig.RunTimeConfig.cookies != {} and isinstance(RunTimeConfig.RunTimeConfig.cookies, dict):
				print(f"请选择您的导出方式:\n\t1.cookies.txt导出\n\t2.自定义ZIP导出(安全，但也仅有本软件可加载)")
				q = input("请选择(1/2):")
				while q not in ["1", "2"]:
					q = input("输入非法,请重新输入(1/2):")
				
				if q == "1":
					RunTimeConfig.log("准备构建cookies.txt")
					cj = http.cookiejar.MozillaCookieJar(RunTimeConfig.RunTimeConfig.output if RunTimeConfig.RunTimeConfig.output != "" else "cookies.txt")
					RunTimeConfig.RunTimeConfig.Download_log = False
					for name, value in RunTimeConfig.RunTimeConfig.cookies.items():
						c = Cookie(
							version=0,
							name=name,
							value=value,
							port=None,
							port_specified=False,
							domain=".bilibili.com",
							domain_specified=True,
							domain_initial_dot=True,
							path="/",
							path_specified=True,
							secure=True,
							expires=0,  # 0 = session cookie
							discard=True,
							comment=None,
							comment_url=None,
							rest={},
							rfc2109=False,
						)
						cj.set_cookie(c)
					
					cj.save(ignore_discard=True, ignore_expires=True)
				elif q=="2":
					...
			
			else:
				print("请携带-l/--login <file/cookies>登录")

__all__ = [login]
