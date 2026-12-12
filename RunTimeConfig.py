import time
from typing import ClassVar

encoding = "utf-8"

_log = []


def log(message, level: str = "INFO"):
    log_message = f"[{time.time()}] [{level}] {message}"
    print(log_message)
    _log.append(log_message)


class RunTimeConfig:
    platform: str = ""
    Action: str = ""
    output: str = ""
    login: str = ""
    url: str = ""
    cookies: ClassVar[dict] = {}
    Download_log: bool = True
    Downloag_log_: bool = False
