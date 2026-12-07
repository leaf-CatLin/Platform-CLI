import http.cookiejar
from http.cookiejar import Cookie
import RunTimeConfig

def main():
	RunTimeConfig.log("准备构建cookies.txt")
	cj = http.cookiejar.MozillaCookieJar(
		RunTimeConfig.RunTimeConfig.output if RunTimeConfig.RunTimeConfig.output != "" else "cookies.txt")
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
