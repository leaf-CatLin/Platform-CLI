import RunTimeConfig
from cookiesZIP import ZIP, cookiesTXT


def OutputCookies():
    if RunTimeConfig.RunTimeConfig.Action.upper() == "DownloadUserInfo".upper():
        if RunTimeConfig.RunTimeConfig.cookies != {} and isinstance(
            RunTimeConfig.RunTimeConfig.cookies, dict
        ):
            print(
                "请选择您的导出方式:\n\t1.cookies.txt导出\n\t2.自定义ZIP导出(安全，但也仅有本软件可加载)"
            )
            q = input("请选择(1/2):")
            while q not in ["1", "2"]:
                q = input("输入非法,请重新输入(1/2):")

            if q == "1":
                cookiesTXT.main()
            elif q == "2":
                ZIP.main()

        else:
            print("请携带-l/--login <file/cookies>登录")
