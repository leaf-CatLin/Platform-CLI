"""交互式壳：目录式导航 + 动作直呼 + 参数询问的第二种终端界面。

与 :mod:`platform_cli.cli` 平级，同样只是壳：它不包含业务逻辑，而是复用命令行壳
的动作注册表（``ACTIONS``）与上下文构造（``apply_args``），因此两种壳的行为、
提示文案与退出码保持一致。

启动方式：

- ``platform-cli``（不带任何参数）
- ``python -m platform_cli.repl``

本模块只做导出，**导入时不启动任何交互**；进入循环请调用 :func:`main`。
"""

from __future__ import annotations

from platform_cli.repl.entry import main
from platform_cli.repl.session import ReplSession, run

__all__ = ["ReplSession", "main", "run"]
