import argparse
import json
import pathlib
from typing import Any

import urllib3

import bilibili
import cookiesZIP
import RunTimeConfig
import session as sessionModel
from RunTimeConfig import _log  # 不想看到pycharm警告

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


def _Bilibili_get_user_info() -> Any:
    """
    GetUserInfo：查看当前登录用户信息（nav 接口）
    """
    if (
        not isinstance(RunTimeConfig.RunTimeConfig.cookies, dict)
        or not RunTimeConfig.RunTimeConfig.cookies
    ):
        print("请携带-l/--login <file/cookies>登录")
        return None

    info = bilibili.user.get_user_info(RunTimeConfig.RunTimeConfig.cookies)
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


def _Bilibili_download_user_info() -> Any:
    """
    DownloadUserInfo：登录并从 cookies 导出（cookies.txt / ZIP）
    """
    if (
        not isinstance(RunTimeConfig.RunTimeConfig.cookies, dict)
        or not RunTimeConfig.RunTimeConfig.cookies
    ):
        print("请携带-l/--login <file/cookies>登录")
        return None
    cookiesZIP.OutputCookies()
    return None


def _Bilibili_download_video() -> Any:
    bilibili.GetVideo.main(
        RunTimeConfig.RunTimeConfig.url,
        RunTimeConfig.RunTimeConfig.output,
        RunTimeConfig.RunTimeConfig.cookies,
    )
    return None


ACTIONS = {
    "BILIBILI": {
        "GetUserInfo": _Bilibili_get_user_info,  # 查看用户信息（已实现）
        "DownloadUserInfo": _Bilibili_download_user_info,  # 导出登录 cookies（已实现）
        # "Publish": _publish,        # TODO 发布（未实现）
        # "Delete": _delete,          # TODO 删除（未实现）
        # "View": _view,              # TODO 查看（未实现）
        # "Search": _search,          # TODO 搜索（未实现）
        "DownloadVideo": _Bilibili_download_video,
    }
}


class Help(argparse.Action):
    """
    help输出
    """

    DontPrintDest = ("help", "version", "platform")

    def __help_print_1_fix(self, action) -> str:
        """
        help输出构建，这部分有点石山，凑合看
        :param action: parser._actions对象
        :return: 构建结果
        """
        if action.dest in self.DontPrintDest:
            return ""
        a = f"<{', '.join(str(e) for e in action.option_strings)}>"
        if action.default is not None:
            return "[" + a + "]" + " "
        else:
            return a + " "

    def __call__(self, parser, namespace, values, option_string=None):
        """
        help输出
        :return:
        """
        print(f"""
Welcome {parser.prog}--{parser.description}
At here, your will lean how to use me
""")

        print(
            f"platform <platform> {''.join(self.__help_print_1_fix(i) for i in parser._actions)}\n"
        )

        print(
            f"{'platform':<30}  平台\n{'':<32}{'help:'}当前支持{list(ACTIONS.keys())!s}\n{'':<32}{'type:'}str\n"
        )
        for i in parser._actions:
            if i.dest in self.DontPrintDest:
                continue
            print(
                f"{i.dest:<30}  {i.option_strings!s}\n{'':<32}{'help:'}{i.help}\n{'':<32}{'type:'}{i.type}\n{'':<32}{'default:'}{i.default}"
            )
            if i.dest == "output":
                print(f"{'':<32}{'remark'}{'如果没有可下载资源就会下载日志'}")
            print("\n")

        parser.exit(0)


def Bilibili_use():
    """
    bilibili 统一分发入口：
    1. 公共登录：login != "" 时用 Auto() 填充 RunTimeConfig.cookies
    2. 按 Action 查 ACTIONS 注册表并调用 handler
    3. 未知/空 Action 给出友好提示
    """
    if RunTimeConfig.RunTimeConfig.platform.upper() != "bilibili".upper():
        return

    if RunTimeConfig.RunTimeConfig.login != "":
        RunTimeConfig.RunTimeConfig.cookies = bilibili.login.Auto(
            RunTimeConfig.RunTimeConfig.login
        )

    action = (RunTimeConfig.RunTimeConfig.Action or "").strip()
    if action == "":
        RunTimeConfig.log(
            "未指定操作，请用 -a/--Action 指定，支持: "
            + ", ".join(ACTIONS["BILIBILI"].keys()),
            "Error",
        )
        return

    handler = ACTIONS["BILIBILI"].get(action)
    if handler is None:
        RunTimeConfig.log(
            f"未知操作: {action}，当前支持: {', '.join(ACTIONS['BILIBILI'].keys())}",
            "Error",
        )
        return

    RunTimeConfig.log(f"bilibili action: {action}")
    handler()


def main():
    """
    入口函数，包括但获取参数，交接任务(完成部分简单任务)
    :return:
    """

    parser = argparse.ArgumentParser(
        prog="plarform", description="Platform CLI Tools", add_help=False
    )

    parser.add_argument("--help", "-h", action=Help, nargs=0)
    parser.add_argument("--version", "-v", action="version", version="0.0.1")

    parser.add_argument("platform")
    parser.add_argument("--Action", "-a", type=str, help="操作")
    parser.add_argument("--login", "-l", default="", type=str, help="登录账号")
    parser.add_argument("--output", "-o", default="", type=str, help="输出到的文件")
    parser.add_argument("--Download-log", default="", type=str, help="日志输出路径")
    parser.add_argument(
        "--proxy",
        default=sessionModel.ProxyMode.AUTO,
        type=str,
        choices=[
            sessionModel.ProxyMode.AUTO,
            sessionModel.ProxyMode.AUTO_WITH_PROXY,
            sessionModel.ProxyMode.NO_PROXY,
        ],
        help="代理模式(auto/auto_with_proxy/no_proxy)",
    )
    parser.add_argument(
        "--url", "-u", default="", type=str, help="目标链接(可选，仅按操作需要)"
    )
    args = parser.parse_args()

    RunTimeConfig.RunTimeConfig.platform = args.platform
    RunTimeConfig.RunTimeConfig.Action = args.Action
    RunTimeConfig.RunTimeConfig.output = args.output
    RunTimeConfig.RunTimeConfig.login = args.login
    RunTimeConfig.RunTimeConfig.url = args.url

    RunTimeConfig.RunTimeConfig.Download_log = RunTimeConfig.RunTimeConfig.output != ""
    RunTimeConfig.RunTimeConfig.Downloag_log_ = args.Download_log != ""

    # 统一接入网络核心：设置代理模式，bilibili/login 的共享会话会跟随该模式
    sessionModel.session.set_proxy_mode(args.proxy)

    # print(RunTimeConfig.RunTimeConfig.RunTimeConfig.RunTimeConfig.platform, RunTimeConfig.RunTimeConfig.Action, RunTimeConfig.RunTimeConfig.output, RunTimeConfig.RunTimeConfig.login, RunTimeConfig.RunTimeConfig.url)

    # bilibili 平台统一分发（动作注册表见 bilibili/__init__.py 的 ACTIONS）
    if RunTimeConfig.RunTimeConfig.platform.upper() == "bilibili".upper():
        Bilibili_use()

    if (
        RunTimeConfig.RunTimeConfig.Download_log
        or RunTimeConfig.RunTimeConfig.Downloag_log_
    ):
        # 日志不能写到 output（视频文件）本身，否则会覆盖产物；
        # 未显式指定 --Download-log 时，写到 output 同名的 .log 文件
        if args.Download_log:
            logPath = pathlib.Path(args.Download_log)
        else:
            logPath = pathlib.Path(RunTimeConfig.RunTimeConfig.output).with_suffix(
                ".log"
            )
        logPath.parent.mkdir(parents=True, exist_ok=True)
        with open(logPath, "w", encoding=RunTimeConfig.encoding) as f:
            f.writelines("\n".join(_log))


if __name__ == "__main__":
    main()
