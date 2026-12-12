"""网络内核：带代理池管理的 requests.Session。

原 ``session.py`` 的业务逻辑原样迁入内核，仅把日志输出去掉对外部全局状态
（``RunTimeConfig.log``）的依赖，改为本包 :func:`platform_cli.logs.log`。
"""

from __future__ import annotations

import os
import re

import certifi
import requests

from platform_cli.logs import log

#: 证书路径
verify: str = certifi.where()

#: 默认请求头（浏览器 UA，部分平台接口必需）
headers: dict[str, str] = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/130.0.0.0 Safari/537.36"
}


# 代理池：默认走代理。可在下方直接追加代理，或用环境变量 PLATFORM_CLI_PROXIES 配置（空格/逗号/分号分隔多个代理）
proxy_pool: list[str] = []


class ProxyMode:
    """
    代理模式常量
    """

    AUTO = "auto"  # 自动：默认，走代理，代理走不通自动切换下一个
    AUTO_WITH_PROXY = "auto_with_proxy"  # 自动走代理：有代理就走，没有代理就不走代理
    NO_PROXY = "no_proxy"  # 不走代理：禁用代理


def _collect_proxy_pool() -> list[str]:
    """
    收集代理池：模块级 proxy_pool + 环境变量 PLATFORM_CLI_PROXIES + HTTP(S)_PROXY
    :return: 去重后的代理列表
    """
    pool = [p for p in proxy_pool if p]
    for item in re.split(
        r"[\s,;]+", os.environ.get("PLATFORM_CLI_PROXIES", "").strip()
    ):
        if item and item not in pool:
            pool.append(item)
    for key in ("HTTP_PROXY", "HTTPS_PROXY"):
        value = os.environ.get(key) or os.environ.get(key.lower())
        if value and value not in pool:
            pool.append(value)
    return pool


class Session(requests.Session):
    """
    带代理管理与平台请求头附加的 requests.Session

    所有组件统一使用本类的共享实例 ``platform_cli.core.net.session``。
    各平台的“跨域”请求头（如 bilibili 的 Referer）挂在类实例的 headers 上。
    """

    def __init__(self, mode: str = ProxyMode.AUTO, proxies: list[str] | None = None):
        super().__init__()
        self.verify = verify
        self.headers.update(headers)
        self.trust_env = False  # 代理由本类统一管理，不自动读取系统代理
        self._proxy_pool = (
            list(proxies) if proxies is not None else _collect_proxy_pool()
        )
        self._proxy_index = -1
        self._proxy_mode = ""
        self.set_proxy_mode(mode)

    @property
    def proxy_mode(self) -> str:
        """当前代理模式"""
        return self._proxy_mode

    @property
    def proxy_pool(self) -> list[str]:
        """代理池副本"""
        return list(self._proxy_pool)

    @property
    def current_proxy(self) -> str | None:
        """当前使用的代理，未使用代理时为 None"""
        return self.proxies.get("https") if self.proxies else None

    def add_proxy(self, proxy: str):
        """
        往代理池中添加代理（自动去重）
        :param proxy: 代理地址，如 http://127.0.0.1:7890
        """
        if proxy and proxy not in self._proxy_pool:
            self._proxy_pool.append(proxy)
            log(f"添加代理 {proxy}")

    def set_proxy_mode(self, mode: str):
        """
        设置代理模式并打印日志

        - auto: 走代理，代理走不通自动切换下一个
        - auto_with_proxy: 有代理就走，没有代理就不走代理
        - no_proxy: 禁用代理
        :param mode: 代理模式
        """
        if mode not in (ProxyMode.AUTO, ProxyMode.AUTO_WITH_PROXY, ProxyMode.NO_PROXY):
            raise ValueError(f"未知代理模式: {mode}")
        self._proxy_mode = mode
        if mode == ProxyMode.NO_PROXY:
            self.proxies.clear()
            log("代理模式: 不走代理")
        elif mode == ProxyMode.AUTO_WITH_PROXY:
            proxy = self._first_proxy()
            if proxy:
                self._use_proxy(proxy, log_switch=True)
            else:
                self.proxies.clear()
                log("代理模式: 自动走代理，无可用代理，不走代理")
        else:  # auto
            proxy = self._first_proxy()
            if proxy:
                self._use_proxy(proxy, log_switch=True)
            else:
                self.proxies.clear()
                log("代理模式: 自动，无可用代理，不走代理")

    def _first_proxy(self) -> str | None:
        """取代理池第一个代理，代理池为空返回 None"""
        if not self._proxy_pool:
            return None
        self._proxy_index = 0
        return self._proxy_pool[0]

    def _use_proxy(self, proxy: str, *, log_switch: bool = False):
        """
        应用代理到 http/https，可选打印日志
        :param proxy: 代理地址
        :param log_switch: 是否打印日志
        """
        self.proxies = {"http": proxy, "https": proxy}
        if log_switch:
            log(f"使用代理 {proxy}")

    def switch_proxy(self, reason: str = "") -> str | None:
        """
        切换代理：把当前代理换成代理池中的下一个，并打印日志

        每一次切换都会打印日志（缓冲区与 stdout）
        :param reason: 切换原因（如请求失败原因）
        :return: 切换后的代理；代理池为空时返回 None 并改为不走代理
        """
        old = self.current_proxy
        if not self._proxy_pool:
            self.proxies.clear()
            log(f"代理 {old} 不可用({reason})，代理池为空，改为不走代理")
            return None
        self._proxy_index = (self._proxy_index + 1) % len(self._proxy_pool)
        proxy = self._proxy_pool[self._proxy_index]
        self._use_proxy(proxy)
        log(f"切换代理: {old} -> {proxy}（原因: {reason}）")
        return proxy

    def request(self, method: str, url: str, **kwargs):
        """
        自动模式(auto)下：请求失败（连接错误/超时）时自动切换代理并重试

        显式传入 proxies 参数时不做自动切换
        """
        if self._proxy_mode != ProxyMode.AUTO or "proxies" in kwargs:
            return super().request(method, url, **kwargs)
        max_attempts = max(1, len(self._proxy_pool))
        for attempt in range(max_attempts + 1):
            try:
                return super().request(method, url, **kwargs)
            except (
                requests.exceptions.ConnectionError,
                requests.exceptions.Timeout,
            ) as exc:
                if attempt >= max_attempts:
                    raise
                if self.switch_proxy(reason=str(exc)) is None:
                    raise
        raise RuntimeError("unreachable")


# 全局共享的 session，所有组件统一使用，默认自动模式（走代理，走不通就切换）
session = Session(ProxyMode.AUTO)
