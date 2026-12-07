import argparse
import urllib3
import pathlib

import RunTimeConfig
import bilibili

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

CanUsePlatform = ["bilibili", "xiaohongshu"]

class Help(argparse.Action):
	"""
	help输出
	"""
	DontPrintDest= ["help", "version", "platform"]
	
	def __help_print_1_fix(self, action)->str:
		"""
		help输出构建，这部分有点石山，凑合看
		:param action: parser._actions对象
		:return: 构建结果
		"""
		if action.dest in self.DontPrintDest:
			return ""
		a = f'<{", ".join(str(e) for e in action.option_strings)}>'
		if action.default is not None:
			return "["+a+"]"+" "
		else:
			return a+" "
	
	def __call__(self, parser, namespace, values, option_string=None):
		"""
		help输出
		:return:
		"""
		print(f"""
Welcome {parser.prog}--{parser.description}
At here, your will lean how to use me
""")
		
		print(f"platform <platform> {''.join(self.__help_print_1_fix(i) for i in parser._actions)}\n")

		print(f"{'platform':<30}  平台\n{'':<32}{'help:'}当前支持{str(CanUsePlatform)}\n{'':<32}{'type:'}str\n")
		for i in parser._actions:
			if i.dest in self.DontPrintDest:
				continue
			print(f"{i.dest:<30}  {str(i.option_strings)}\n{'':<32}{'help:'}{i.help}\n{'':<32}{'type:'}{i.type}\n{'':<32}{'default:'}{i.default}")
			if i.dest == "output":
				print(f"{'':<32}{'remark'}{'如果没有可下载资源就会下载日志'}")
			print("\n")
		
		parser.exit(0)

def main():
	"""
	入口函数，包括但获取参数，交接任务(完成部分简单任务)
	:return:
	"""
	
	parser = argparse.ArgumentParser(prog="plarform",description="Platform CLI Tools", add_help=False)
	parser.add_argument("platform")
	parser.add_argument("--Action", "-a", type=str, help="操作")
	parser.add_argument("--help", "-h", action=Help, nargs=0)
	parser.add_argument("--version", "-v", action="version", version="0.0.1")
	parser.add_argument("--login", "-l", default="", type=str, help="登录账号")
	parser.add_argument("--output","-o",default="", type=str,help="输出到的文件")
	parser.add_argument("--Download-log", default="", type=str, help="日志输出路径")
	parser.add_argument("--proxy", default=RunTimeConfig.ProxyMode.AUTO, type=str, choices=[RunTimeConfig.ProxyMode.AUTO, RunTimeConfig.ProxyMode.AUTO_WITH_PROXY, RunTimeConfig.ProxyMode.NO_PROXY], help="代理模式(auto/auto_with_proxy/no_proxy)")
	parser.add_argument("--url", "-u", default="", type=str, help="目标链接(可选，仅按操作需要)")
	args = parser.parse_args()
	
	RunTimeConfig.RunTimeConfig.platform:str = args.platform
	RunTimeConfig.RunTimeConfig.Action:str = args.Action
	RunTimeConfig.RunTimeConfig.output:str = args.output
	RunTimeConfig.RunTimeConfig.login:str = args.login
	RunTimeConfig.RunTimeConfig.url:str = args.url
	
	RunTimeConfig.RunTimeConfig.Download_log:bool = True if RunTimeConfig.RunTimeConfig.output != "" else False
	RunTimeConfig.RunTimeConfig.Downloag_log_:bool = True if args.Download_log != "" else False
	
	# 统一接入网络核心：设置代理模式，bilibili/login 的共享会话会跟随该模式
	RunTimeConfig.session.set_proxy_mode(args.proxy)
	
	# print(RunTimeConfig.RunTimeConfig.RunTimeConfig.RunTimeConfig.platform, RunTimeConfig.RunTimeConfig.Action, RunTimeConfig.RunTimeConfig.output, RunTimeConfig.RunTimeConfig.login, RunTimeConfig.RunTimeConfig.url)
	
	# bilibili 平台统一分发（动作注册表见 bilibili/__init__.py 的 ACTIONS）
	if RunTimeConfig.RunTimeConfig.platform.upper() == "bilibili".upper():
		bilibili.main()
	
	if RunTimeConfig.RunTimeConfig.Download_log or RunTimeConfig.RunTimeConfig.Downloag_log_:
		logPath = pathlib.Path(RunTimeConfig.RunTimeConfig.output if RunTimeConfig.RunTimeConfig.Download_log else args.Download_log)
		logPath.parent.mkdir(parents=True, exist_ok=True)
		with open(logPath, "w", encoding=RunTimeConfig.encoding) as f:
			f.writelines("\n".join(RunTimeConfig._log))


def test():
	"""随时被修改的测试函数（手动运行，非 CLI 入口）"""
	import json
	with open("login.json", "r", encoding="utf-8") as f:
		print(bilibili.login.Auth(json.loads(f.read())))

if __name__ == '__main__':
	main()
