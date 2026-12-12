"""CLI 壳：终端输出（stdout 面向用户，stderr 面向进度/诊断）。"""

from __future__ import annotations

import json
import pathlib
import sys
from collections.abc import Iterable

from platform_cli.logs import encoding

#: 帮助文本的缩进宽度
_INDENT = " " * 32


def print_line(text: str = "") -> None:
    """向 stdout 打印一行。"""
    print(text)


def print_block(text: str = "") -> None:
    """原样打印一段文本（不额外加换行）。"""
    print(text)


def print_user_info(info) -> None:
    """打印用户信息对象（沿用旧的 ``print(info)`` 表现）。"""
    print(info)


def export_user_info_json(path: str, info) -> None:
    """
    把用户信息写成 JSON 文件。

    :param path: 输出路径
    :param info: :class:`~platform_cli.core.bilibili.user.UserInfo`
    """
    target = pathlib.Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding=encoding) as f:
        json.dump(info.to_dict(), f, ensure_ascii=False, indent=2)


def write_log_file(path: str, lines: Iterable[str]) -> None:
    """
    把日志行写入文件。

    日志绝不能写到 output（视频产物）本身，否则会覆盖产物；调用方负责选择路径。

    :param path: 日志文件路径
    :param lines: 日志行
    """
    target = pathlib.Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding=encoding) as f:
        f.writelines("\n".join(lines))


def warn(message: str) -> None:
    """向 stderr 输出一条警告（不影响 stdout 的机器可读输出）。"""
    print(message, file=sys.stderr)
