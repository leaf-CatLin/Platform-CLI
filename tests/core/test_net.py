"""session.Session 单元测试（对准主树 session.py 当前实现）。

覆盖：代理模式（no_proxy / auto_with_proxy / auto）、空代理池直连、
switch_proxy 轮换、非法模式抛 ValueError、auto 模式下请求失败自动切换重试。
测试只构造自己的 Session 实例，不依赖模块级 session。
"""

import pytest
import requests

from platform_cli.core.net import ProxyMode, Session


@pytest.fixture
def clean_proxy_env(monkeypatch):
    """清空所有与本工具相关的代理环境变量，保证代理池只来自显式参数。"""
    for key in (
        "PLATFORM_CLI_PROXIES",
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "http_proxy",
        "https_proxy",
    ):
        monkeypatch.delenv(key, raising=False)


# ---------- 构造与代理模式 ----------


def test_no_proxy_mode_clears_proxies():
    s = Session(ProxyMode.NO_PROXY, proxies=["http://p1"])
    assert s.proxy_mode == ProxyMode.NO_PROXY
    assert s.current_proxy is None
    assert s.proxies == {}


def test_auto_with_proxy_uses_first_proxy():
    s = Session(ProxyMode.AUTO_WITH_PROXY, proxies=["http://p1", "http://p2"])
    assert s.current_proxy == "http://p1"
    assert s.proxies == {"http": "http://p1", "https": "http://p1"}


def test_auto_with_proxy_empty_pool_direct(clean_proxy_env):
    s = Session(ProxyMode.AUTO_WITH_PROXY)
    assert s.proxy_pool == []
    assert s.current_proxy is None
    assert s.proxies == {}


def test_auto_mode_uses_first_proxy():
    s = Session(ProxyMode.AUTO, proxies=["http://p1"])
    assert s.current_proxy == "http://p1"


def test_auto_mode_empty_pool_direct(clean_proxy_env):
    s = Session(ProxyMode.AUTO)
    assert s.proxy_pool == []
    assert s.current_proxy is None
    assert s.proxies == {}


def test_invalid_mode_raises_value_error():
    with pytest.raises(ValueError):
        Session("bogus_mode", proxies=["http://p1"])


def test_set_proxy_mode_switch_runtime(clean_proxy_env):
    """运行中切换模式：从 auto 切到 no_proxy 应清除代理。"""
    s = Session(ProxyMode.AUTO, proxies=["http://p1"])
    assert s.current_proxy == "http://p1"
    s.set_proxy_mode(ProxyMode.NO_PROXY)
    assert s.current_proxy is None


def test_proxy_pool_property_returns_copy():
    s = Session(ProxyMode.AUTO, proxies=["http://p1"])
    pool = s.proxy_pool
    pool.append("http://evil")
    assert s.proxy_pool == ["http://p1"]


def test_add_proxy_dedup():
    s = Session(ProxyMode.AUTO, proxies=["http://p1"])
    s.add_proxy("http://p1")  # 重复，忽略
    s.add_proxy("http://p2")
    assert s.proxy_pool == ["http://p1", "http://p2"]


# ---------- switch_proxy 轮换 ----------


def test_switch_proxy_round_robin():
    s = Session(ProxyMode.AUTO, proxies=["http://p1", "http://p2", "http://p3"])
    assert s.switch_proxy("err1") == "http://p2"
    assert s.current_proxy == "http://p2"
    assert s.switch_proxy("err2") == "http://p3"
    assert s.switch_proxy("err3") == "http://p1"  # 回到第一个
    assert s.switch_proxy("err4") == "http://p2"


def test_switch_proxy_empty_pool_returns_none(clean_proxy_env):
    s = Session(ProxyMode.AUTO)
    assert s.switch_proxy("boom") is None
    assert s.proxies == {}


# ---------- 代理池收集（环境变量） ----------


def test_collect_proxy_pool_from_env(monkeypatch, clean_proxy_env):
    monkeypatch.setenv("PLATFORM_CLI_PROXIES", "http://a http://b,http://c;http://d")
    monkeypatch.setenv("HTTP_PROXY", "http://env")
    s = Session(ProxyMode.AUTO)
    assert s.proxy_pool == [
        "http://a",
        "http://b",
        "http://c",
        "http://d",
        "http://env",
    ]


def test_collect_proxy_pool_dedup(monkeypatch, clean_proxy_env):
    monkeypatch.setenv("PLATFORM_CLI_PROXIES", "http://a http://a")
    s = Session(ProxyMode.AUTO)
    assert s.proxy_pool == ["http://a"]


# ---------- request 自动切换重试（auto 模式） ----------


def make_fake_request(monkeypatch, behavior):
    """
    把 requests.Session.request（Session 的父类方法）替换为可控实现。
    behavior: callable(method, url, **kwargs) -> response
    """
    import requests as _requests

    calls = []

    def fake(self, method, url, **kwargs):
        calls.append((method, url, kwargs))
        return behavior(method, url, **kwargs)

    monkeypatch.setattr(_requests.Session, "request", fake)
    return calls


def test_request_auto_retries_and_switches(monkeypatch):
    """auto 模式下首次连接错误会自动切换代理并重试成功。"""
    s = Session(ProxyMode.AUTO, proxies=["http://p1"])
    state = {"n": 0}

    def behavior(method, url, **kwargs):
        state["n"] += 1
        if state["n"] == 1:
            raise requests.exceptions.ConnectionError("conn refused")
        return object()  # 第二次成功

    make_fake_request(monkeypatch, behavior)
    switched = []
    monkeypatch.setattr(
        s, "switch_proxy", lambda reason="": switched.append(reason) or "http://p1"
    )

    result = s.request("GET", "https://api.bilibili.com/x/web-interface/nav")
    assert state["n"] == 2
    assert len(switched) == 1
    assert result is not None


def test_request_auto_retry_exhausted_raises(monkeypatch):
    """所有代理都失败后抛出原始 ConnectionError。"""
    s = Session(ProxyMode.AUTO, proxies=["http://p1"])

    def behavior(method, url, **kwargs):
        raise requests.exceptions.ConnectionError("always fail")

    make_fake_request(monkeypatch, behavior)
    switched = []
    monkeypatch.setattr(
        s, "switch_proxy", lambda reason="": switched.append(reason) or "http://p1"
    )

    with pytest.raises(requests.exceptions.ConnectionError):
        s.request("GET", "https://example.com")
    assert len(switched) == 1  # max_attempts = len(pool) = 1


def test_request_auto_empty_pool_reraises(clean_proxy_env, monkeypatch):
    """空代理池 + auto：出错时 switch_proxy 返回 None，直接抛异常。"""
    s = Session(ProxyMode.AUTO)

    def behavior(method, url, **kwargs):
        raise requests.exceptions.ConnectionError("boom")

    make_fake_request(monkeypatch, behavior)
    with pytest.raises(requests.exceptions.ConnectionError):
        s.request("GET", "https://example.com")


def test_request_no_retry_when_not_auto(monkeypatch):
    """no_proxy 模式（非 auto）不拦截异常、不调用 switch_proxy。"""
    s = Session(ProxyMode.NO_PROXY, proxies=["http://p1"])

    def behavior(method, url, **kwargs):
        raise requests.exceptions.ConnectionError("boom")

    calls = make_fake_request(monkeypatch, behavior)
    switched = []
    monkeypatch.setattr(
        s, "switch_proxy", lambda reason="": switched.append(reason) or None
    )
    with pytest.raises(requests.exceptions.ConnectionError):
        s.request("GET", "https://example.com")
    assert len(calls) == 1
    assert switched == []


def test_request_explicit_proxies_skips_retry(monkeypatch):
    """auto 模式下显式传 proxies 参数时不自动切换重试。"""
    s = Session(ProxyMode.AUTO, proxies=["http://p1"])

    def behavior(method, url, **kwargs):
        raise requests.exceptions.Timeout("timed out")

    calls = make_fake_request(monkeypatch, behavior)
    switched = []
    monkeypatch.setattr(
        s, "switch_proxy", lambda reason="": switched.append(reason) or "http://p1"
    )
    with pytest.raises(requests.exceptions.Timeout):
        s.request("GET", "https://example.com", proxies={"http": "http://direct"})
    assert len(calls) == 1
    assert switched == []
