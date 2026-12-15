"""
bilibili 用户信息逻辑（基于 nav 接口）

字段含义对照表：docs/B站nav接口字段含义对照表.xlsx
（类别 | 字段(JSON key) | 含义说明）

本模块把 auth(nav) 返回的原始 JSON 整理成结构化、可读的用户信息，
供 GetUserInfo 动作使用。
"""

from typing import Any

from platform_cli.core.bilibili import login
from platform_cli.logs import log

# ===== nav 字段对照（来自 xlsx，类别 -> [(JSON路径, 含义说明)]）=====

NAV_FIELDS: dict[str, list[tuple[str, str]]] = {
    "外层": [
        ("code", "业务状态码，0 表示成功，非 0 为错误码"),
        ("message", "返回信息，成功为 OK"),
        ("ttl", "响应缓存时间（秒），一般为 1"),
    ],
    "账号": [
        ("isLogin", "是否已登录（true/false）"),
        ("email_verified", "邮箱是否已绑定（1=是，0=否）"),
        ("mobile_verified", "手机号是否已绑定（1=是，0=否）"),
        ("mid", "用户 UID（用户唯一 ID）"),
        ("uname", "用户昵称"),
        ("face", "头像图片 URL"),
        ("face_nft", "头像是否为 NFT 数字头像（0=否）"),
        ("face_nft_type", "NFT 头像类型"),
        ("legal_region", "账号注册/归属地区"),
        ("ip_region", "当前登录 IP 所在地区"),
    ],
    "等级": [
        ("level_info.current_level", "当前等级（1~6）"),
        ("level_info.current_min", "当前等级的经验下限"),
        ("level_info.current_exp", "当前累计经验值"),
        ("level_info.next_exp", "升到下一级所需的经验值"),
    ],
    "资产": [
        ("money", "硬币数量（可用于投币，单位枚）"),
        ("moral", "节操值（风控信用分，上限一般 70）"),
        ("scores", "积分"),
        ("wallet.bcoin_balance", "B 币余额（充值获得，1 元=1 B 币）"),
        ("wallet.coupon_balance", "B 币券余额（每月奖励）"),
        ("wallet.coupon_due_time", "B 币券到期时间戳"),
    ],
    "认证": [
        ("official.role", "官方认证角色类型（0=无认证）"),
        ("official.title", "认证头衔文本"),
        ("official.desc", "认证说明"),
        ("officialVerify.type", "官方认证类型（-1=无）"),
        ("officialVerify.desc", "认证描述"),
    ],
    "挂件": [
        ("pendant.pid", "佩戴挂件 ID（0=无挂件）"),
        ("pendant.name", "挂件名称"),
        ("pendant.image", "挂件图片 URL"),
        ("pendant.expire", "挂件到期时间戳"),
    ],
    "会员": [
        ("vipStatus", "大会员状态（1=生效，0=未开通/过期）"),
        ("vipType", "大会员类型（1=普通大会员，2=年度，另有超级大会员）"),
        ("vipDueDate", "大会员到期时间戳（毫秒）"),
        ("vip_pay_type", "付费类型（1=付费开通）"),
        ("vip_nickname_color", "大会员昵称颜色（十六进制色值）"),
        ("vip_avatar_subscript", "头像是否带大会员角标（1=是）"),
        ("vip_label.text", "会员标签文字（如“大会员”）"),
        ("vip_label.bg_color", "会员标签底色"),
        ("super_vip.is_super_vip", "是否超级大会员（true/false）"),
        ("tv_vip_status", "电视端大会员状态（0=无）"),
        ("tv_due_date", "电视端大会员到期时间戳"),
    ],
    "其他": [
        ("has_shop", "是否开通个人店铺（true/false）"),
        ("answer_status", "答题状态（与正式会员相关）"),
        ("is_senior_member", "是否正式会员（1=是，需答题）"),
        ("is_jury", "是否风纪委员（true/false）"),
        ("wbi_img.img_url", "WBI 签名用第一张图 URL（文件名即 img_key）"),
        ("wbi_img.sub_url", "WBI 签名用第二张图 URL（文件名即 sub_key）"),
    ],
}


# 字段路径 -> 含义说明 平铺字典（供 __str__ 输出中文标签）
_NAV_DESC: dict[str, str] = {
    path: desc for fields in NAV_FIELDS.values() for path, desc in fields
}


def _dig(data: dict, path: str) -> Any:
    """
    按点分路径安全取值
    :param data: 待取值字典
    :param path: 如 "wallet.bcoin_balance" / "super_vip.is_super_vip"
    :return: 取值结果；路径不存在或中间节点不是 dict 时返回 None
    """
    cur: Any = data
    for key in path.split("."):
        if not isinstance(cur, dict):
            return None
        if key not in cur:
            return None
        cur = cur[key]
    return cur


class UserInfo:
    """
    nav 接口（x/web-interface/nav）的用户信息模型。
    :param data: Auth() 返回的完整 nav JSON（含 code/message/ttl 与 data 子树）
    """

    def __init__(self, data: dict):
        if not isinstance(data, dict):
            raise TypeError(f"UserInfo 需要 dict，收到 {type(data).__name__}")
        self._raw = data
        self._body: dict = (
            data.get("data") if isinstance(data.get("data"), dict) else {}
        )
        # 供 to_dict() 展示的字段要读 data 子树；外层 code/message/ttl 直接在根上
        self._grouped: dict[str, dict[str, Any]] | None = None

    # ---- 便捷属性 ----
    @property
    def is_login(self):
        return self._body.get("isLogin")

    @property
    def mid(self):
        return self._body.get("mid")

    @property
    def uname(self):
        return self._body.get("uname")

    @property
    def face(self):
        return self._body.get("face")

    @property
    def level(self):
        return _dig(self._body, "level_info.current_level")

    @property
    def money(self):
        return self._body.get("money")

    @property
    def vip_status(self):
        return self._body.get("vipStatus")

    @property
    def code(self):
        return self._raw.get("code")

    @property
    def message(self):
        return self._raw.get("message")

    def _group(self) -> dict[str, dict[str, Any]]:
        """
        把 body 按 类别 -> {字段路径: 值} 分组（缺失字段为 None 保留，便于对齐输出）
        """
        if self._grouped is None:
            grouped: dict[str, dict[str, Any]] = {}
            body = (
                self._raw.get("data") if isinstance(self._raw.get("data"), dict) else {}
            )
            for category, fields in NAV_FIELDS.items():
                # 外层字段(code/message/ttl)在 nav 根上，其余类别在 data 子树
                source = self._raw if category == "外层" else body
                item = {path: _dig(source, path) for path, _ in fields}
                grouped[category] = item
            self._grouped = grouped
        return self._grouped

    def to_dict(self) -> dict[str, Any]:
        """
        按类别分组的可序列化字典
        :return: {"账号": {"mid": ..., "uname": ..., ...}, ...}
        """
        return {category: dict(item) for category, item in self._group().items()}

    def to_flat_dict(self) -> dict[str, Any]:
        """
        扁平字典：字段路径 -> 值（缺失字段为 None）
        """
        flat: dict[str, Any] = {}
        for item in self._group().values():
            flat.update(item)
        return flat

    def __str__(self) -> str:
        """
        人类可读输出：按类别打印 “含义说明: 值”
        """
        lines: list[str] = []
        for category, item in self._group().items():
            lines.append(f"【{category}】")
            for field, value in item.items():
                desc = _NAV_DESC.get(field, field)
                text = "未知" if value is None else str(value)
                lines.append(f"  {desc}: {text}")
        return "\n".join(lines)


def get_user_info(cookies: dict) -> UserInfo | None:
    """
    用 cookies 拉取并整理 nav 用户信息

    :param cookies: bilibili cookies 字典
    :return: 登录成功返回 UserInfo；失败（网络/业务错误/未登录）返回 None
    """
    if not isinstance(cookies, dict) or not cookies:
        log("get_user_info: cookies 为空", "WARN")
        return None

    info = login.auth(cookies)
    if not isinstance(info, dict):
        # Auth 返回 ("Error", msg) 或 None
        msg = info[1] if isinstance(info, tuple) else str(info)
        log(f"获取用户信息失败: {msg}", "Error")
        return None

    if info.get("code") not in (0, "0"):
        log(
            f"nav 返回错误: code={info.get('code')} message={info.get('message')}",
            "Error",
        )
        return None

    body = info.get("data")
    if not isinstance(body, dict):
        log("nav 返回无 data 字段", "Error")
        return None

    user = UserInfo(info)
    if user.is_login is not True:
        log("当前 cookies 未登录（isLogin=false），请检查 -l/--login 凭证", "WARN")
        return None
    return user
