import argparse
import urllib3
import sys

import RunTimeConfig

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

CanUsePlatform = ["bilibili", "xiaohongshu"]

class Help(argparse.Action):
	"""
	help输出
	"""
	DontPrintDest= ["help", "version", "platform", "Action", "url"]
	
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
		
		print(f"platform <platform> <Action> {''.join(self.__help_print_1_fix(i) for i in parser._actions)} <url>\n")

		print(f"{'platform':<30}  平台\n{'':<32}{'help:'}当前支持{str(CanUsePlatform)}\n{'':<32}{'type:'}str\n")
		print(f"{'Action':<30}  操作\n{'':<32}{'type:'}str\n")
		for i in parser._actions:
			if i.dest in self.DontPrintDest:
				continue
			print(f"{i.dest:<30}  {str(i.option_strings)}\n{'':<32}{'help:'}{i.help}\n{'':<32}{'type:'}{i.type}\n{'':<32}{'default:'}{i.default}")
			if i.dest == "output":
				print(f"{'':<32}{'remark'}{'如果没有可下载资源就会下载日志'}")
			print("\n")
		print(f"{'url':<30}  链接\n{'':<32}{'help:'}URL\n{'':<32}{'type:'}str\n")
		
		parser.exit(0)

def main():
	"""
	入口函数，包括但获取参数，交接任务(完成部分简单任务)
	:return:
	"""
	
	parser = argparse.ArgumentParser(prog="plarform",description="Platform CLI Tools", add_help=False)
	parser.add_argument("platform")
	parser.add_argument("Action")
	parser.add_argument("--help", "-h", action=Help, nargs=0)
	parser.add_argument("--version", "-v", action="version", version="0.0.1")
	parser.add_argument("--login", default="", type=str, help="登录账号")
	parser.add_argument("--output","-o",default="",help="输出到的文件")
	parser.add_argument("--proxy", default=RunTimeConfig.ProxyMode.AUTO, type=str, choices=[RunTimeConfig.ProxyMode.AUTO, RunTimeConfig.ProxyMode.AUTO_WITH_PROXY, RunTimeConfig.ProxyMode.NO_PROXY], help="代理模式：auto 自动(默认，代理走不通自动切换)、auto_with_proxy 有代理就走代理(没有代理则不走)、no_proxy 不走代理")
	parser.add_argument("url")
	args = parser.parse_args()
	
	# 按命令行参数设置代理模式（每次切换都会在日志中打印）
	RunTimeConfig.session.set_proxy_mode(args.proxy)
	
	plarform:str = sys.argv[1]
	Action = sys.argv[2]
	output = args.output
	login = args.login
	url = sys.argv[-1]
	
	print(plarform, Action, output, login, url)


def test():
	"""随时被修改的测试函数"""
	print(RunTimeConfig.session.proxy_mode, RunTimeConfig.session.current_proxy)

if __name__ == '__main__':
	main()