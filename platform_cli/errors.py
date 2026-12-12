"""内核异常体系。

壳（CLI / GUI / HTTP）统一捕获 :class:`CoreError` 并转成用户可读消息与退出码，
内核内部则用具体子类表达失败阶段，避免"静默 return"。
"""

from __future__ import annotations


class CoreError(Exception):
    """内核异常基类。

    :param message: 用户可读的错误说明
    :param cause: 底层原始异常（如有），便于日志排查
    """

    def __init__(self, message: str = "", *, cause: BaseException | None = None):
        super().__init__(message)
        self.message = message
        self.cause = cause

    def __str__(self) -> str:
        return self.message or self.__class__.__name__


class InputError(CoreError):
    """调用方输入非法（如无法识别 BV 号、缺少必填参数）。"""


class AuthError(CoreError):
    """登录/鉴权失败（cookies 缺失、过期、未登录）。"""


class ApiError(CoreError):
    """平台接口返回错误（业务 code 非 0、响应结构异常）。"""


class DownloadError(CoreError):
    """媒体流下载失败。

    :param stage: 失败阶段（如 ``video`` / ``audio``）
    """

    def __init__(
        self,
        message: str = "",
        *,
        stage: str = "",
        cause: BaseException | None = None,
    ):
        super().__init__(message, cause=cause)
        self.stage = stage


class MergeError(CoreError):
    """音视频合并失败（ffmpeg 缺失或执行出错）。"""


class ExportError(CoreError):
    """cookies 导出失败（写文件/ZIP 打包出错）。"""


class DependencyError(CoreError):
    """缺少外部依赖（如 ffmpeg）。"""
