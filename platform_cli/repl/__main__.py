"""支持 ``python -m platform_cli.repl`` 直接启动交互式壳。"""

import sys

from platform_cli.repl.entry import main

if __name__ == "__main__":
    sys.exit(main())
