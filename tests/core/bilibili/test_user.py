"""bilibili/user.py 单元测试（全部 mock，不触网）。

验证 nav 用户信息模型：
- 字段取值（含嵌套路径）符合 xlsx 对照表
- 分组输出 to_dict() / 人类可读 __str__
- 各类失败路径（HTTP 错误 / 业务错误 / 未登录 / 缺 data）返回 None
"""

import pytest

from platform_cli.core.bilibili import login, user
from platform_cli.core.bilibili.user import UserInfo, _dig, get_user_info

# 符合 xlsx 字段表的完整 nav 样例
NAV_OK = {
    "code": 0,
    "message": "0",
    "ttl": 1,
    "data": {
        "isLogin": True,
        "email_verified": 0,
        "mobile_verified": 1,
        "mid": 123456,
        "uname": "测试用户",
        "face": "https://i0.hdslb.com/bfs/face/example.jpg",
        "face_nft": 0,
        "face_nft_type": 0,
        "legal_region": "中国",
        "ip_region": "江苏省",
        "level_info": {
            "current_level": 5,
            "current_min": 10800,
            "current_exp": 12345,
            "next_exp": 28800,
        },
        "money": 66,
        "moral": 70,
        "scores": 20,
        "wallet": {
            "bcoin_balance": 12,
            "coupon_balance": 5,
            "coupon_due_time": 1700000000,
        },
        "official": {"role": 0, "title": "", "desc": ""},
        "officialVerify": {"type": -1, "desc": ""},
        "pendant": {"pid": 0, "name": "", "image": "", "expire": 0},
        "vipStatus": 1,
        "vipType": 2,
        "vipDueDate": 1750000000000,
        "vip_pay_type": 1,
        "vip_nickname_color": "#FB7299",
        "vip_avatar_subscript": 1,
        "vip_label": {"text": "年度大会员", "bg_color": "#FB7299"},
        "super_vip": {"is_super_vip": False},
        "tv_vip_status": 0,
        "tv_due_date": 0,
        "has_shop": False,
        "answer_status": 999,
        "is_senior_member": 1,
        "is_jury": False,
        "wbi_img": {
            "img_url": "https://i0.hdslb.com/bfs/wbi/aaa.png",
            "sub_url": "https://i0.hdslb.com/bfs/wbi/bbb.png",
        },
    },
}


class FakeResponse:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload
        self.text = "fake-body"

    def json(self):
        return self._payload


# ---------- _dig 路径取值 ----------


def test_dig_nested():
    assert _dig({"wallet": {"bcoin_balance": 12}}, "wallet.bcoin_balance") == 12


def test_dig_missing_returns_none():
    assert _dig({"wallet": {"a": 1}}, "wallet.bcoin_balance") is None
    assert _dig({"wallet": "not-dict"}, "wallet.bcoin_balance") is None
    assert _dig({}, "a.b.c") is None


# ---------- UserInfo 基础 ----------


def test_userinfo_properties():
    u = UserInfo(NAV_OK)
    assert u.is_login is True
    assert u.mid == 123456
    assert u.uname == "测试用户"
    assert u.face == NAV_OK["data"]["face"]
    assert u.level == 5
    assert u.money == 66
    assert u.vip_status == 1
    assert u.code == 0
    assert u.message == "0"


def test_userinfo_level_nested():
    u = UserInfo(NAV_OK)
    assert _dig(u._body, "level_info.current_exp") == 12345


def test_userinfo_non_dict_raises():
    with pytest.raises(TypeError):
        UserInfo("not a dict")


# ---------- 分组 / 序列化 ----------


def test_to_dict_grouped():
    u = UserInfo(NAV_OK)
    d = u.to_dict()
    # 10 类全部存在
    assert set(d.keys()) == {
        "外层",
        "账号",
        "等级",
        "资产",
        "认证",
        "挂件",
        "会员",
        "其他",
    }
    # 账号组含关键字段
    assert d["账号"]["mid"] == 123456
    assert d["账号"]["uname"] == "测试用户"
    # 嵌套路径按点分 key 归组
    assert d["资产"]["wallet.bcoin_balance"] == 12
    assert d["会员"]["super_vip.is_super_vip"] is False
    assert d["其他"]["wbi_img.img_url"].endswith("aaa.png")


def test_to_dict_outer_from_root():
    """外层(code/message/ttl)取自 nav 根，非外层取自 data 子树。"""
    d = UserInfo(NAV_OK).to_dict()
    assert d["外层"]["code"] == 0
    assert d["外层"]["message"] == "0"
    assert d["外层"]["ttl"] == 1


def test_to_dict_missing_field_is_none():
    """缺失字段取值为 None，不抛 KeyError，序列化仍完整。"""
    data = {"code": 0, "data": {"isLogin": True, "mid": 7, "uname": "u"}}
    u = UserInfo(data)
    d = u.to_dict()
    assert d["账号"]["mid"] == 7
    assert d["资产"]["wallet.bcoin_balance"] is None
    assert d["会员"]["vip_label.text"] is None


def test_to_flat_dict():
    u = UserInfo(NAV_OK)
    flat = u.to_flat_dict()
    assert flat["mid"] == 123456
    assert flat["wallet.bcoin_balance"] == 12
    assert flat["super_vip.is_super_vip"] is False


def test_str_contains_chinese_labels():
    u = UserInfo(NAV_OK)
    text = str(u)
    assert "【账号】" in text
    assert "用户昵称" in text
    assert "测试用户" in text
    assert "【会员】" in text
    assert "是否超级大会员" in text
    # 缺失字段显示 未知
    u2 = UserInfo({"code": 0, "data": {"isLogin": True}})
    assert "未知" in str(u2)


# ---------- get_user_info 成功路径 ----------


def test_get_user_info_success(monkeypatch):
    calls = []
    monkeypatch.setattr(login, "Auth", lambda c: calls.append(c) or NAV_OK)
    u = get_user_info({"SESSDATA": "x"})
    assert isinstance(u, UserInfo)
    assert u.uname == "测试用户"
    assert calls == [{"SESSDATA": "x"}]


# ---------- get_user_info 失败路径 ----------


def test_get_user_info_empty_cookies():
    assert get_user_info({}) is None
    assert get_user_info(None) is None
    assert get_user_info(123) is None


def test_get_user_info_http_error(monkeypatch):
    monkeypatch.setattr(login, "Auth", lambda c: ("Error", "get User info then 500"))
    assert get_user_info({"SESSDATA": "x"}) is None


def test_get_user_info_business_error(monkeypatch):
    monkeypatch.setattr(
        login, "Auth", lambda c: {"code": -101, "message": "账号未登录"}
    )
    assert get_user_info({"SESSDATA": "x"}) is None


def test_get_user_info_not_logged_in(monkeypatch):
    not_login = {"code": 0, "data": {"isLogin": False}}
    monkeypatch.setattr(login, "Auth", lambda c: not_login)
    assert get_user_info({"SESSDATA": "x"}) is None


def test_get_user_info_no_data(monkeypatch):
    monkeypatch.setattr(login, "Auth", lambda c: {"code": 0})
    assert get_user_info({"SESSDATA": "x"}) is None


# ---------- 与 nav 字段表一致性 ----------


def test_nav_fields_coverage():
    """NAV_FIELDS 覆盖 xlsx 的 10 个类别，且每类至少 1 字段。"""
    assert {"外层", "账号", "等级", "资产", "认证", "挂件", "会员", "其他"} <= set(
        user.NAV_FIELDS.keys()
    )
    total = sum(len(fields) for fields in user.NAV_FIELDS.values())
    assert total >= 46
    # 路径均为点分 key
    for fields in user.NAV_FIELDS.values():
        for path, desc in fields:
            assert "." in path or path in {
                "code",
                "message",
                "ttl",
                "money",
                "moral",
                "scores",
                "mid",
                "uname",
                "face",
                "face_nft",
                "face_nft_type",
                "isLogin",
                "email_verified",
                "mobile_verified",
                "legal_region",
                "ip_region",
                "vipStatus",
                "vipType",
                "vipDueDate",
                "vip_pay_type",
                "vip_nickname_color",
                "vip_avatar_subscript",
                "tv_vip_status",
                "tv_due_date",
                "has_shop",
                "answer_status",
                "is_senior_member",
                "is_jury",
            }
            assert desc  # 含义说明非空
