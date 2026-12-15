"""``python -m platform_cli`` 的入口。

等价于控制台脚本 ``platform-cli``：无参数进入交互式壳，带参数走命令行壳。
"""

import sys

from platform_cli.repl.entry import main

if __name__ == "__main__":
    sys.exit(main())
