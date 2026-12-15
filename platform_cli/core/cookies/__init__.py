"""cookies 导出内核（文本 / 自定义加密 ZIP）。

无全局状态、无交互：路径、cookies、密码全部由调用方显式传入。
「问用户要导出方式、要 ZIP 密码」属于壳的职责，由各壳的
:class:`~platform_cli.cli.actions.ActionParam` 规格声明式描述。
"""

from platform_cli.core.cookies.txt import to_mozilla_text, write_txt
from platform_cli.core.cookies.zip import (
    ZIP_FORMAT_VERSION,
    build_zip,
    export_zip,
    manifest_json,
)

__all__ = [
    "ZIP_FORMAT_VERSION",
    "build_zip",
    "export_zip",
    "manifest_json",
    "to_mozilla_text",
    "write_txt",
]
