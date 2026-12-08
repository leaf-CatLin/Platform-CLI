# B站模块调用方式

> 本文档介绍如何调用 bilibili 分支提供的功能：**命令行（CLI）调用** 与 **代码（API）调用**。
> 对应源码：[`main.py`](../main.py)、[`bilibili/login.py`](../bilibili/login.py)、[`bilibili/user.py`](../bilibili/user.py)、[`bilibili/__init__.py`](../bilibili/__init__.py)。

---

## 1. 命令行调用

安装后（`pip install -e .`），通过命令 `platform-cli` 或直接运行 `main.py` 调用：

```
platform-cli <platform> <--Action,-a> [--login,-l] [--output,-o] [--Download-log] [--proxy] [--url,-u]
```

### 1.1 必填参数

| 参数 | 类型 | 说明 |
| --- | --- | --- |
| `<platform>` | str | 平台名，bilibili 传入 `bilibili` |

### 1.2 操作参数（必选）

| 参数 | 类型 | 说明 |
| --- | --- | --- |
| `--Action, -a` | str | 操作名。当前支持：`GetUserInfo`（查看用户信息）、`DownloadUserInfo`（导出登录 cookies） |

### 1.3 可选参数

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--login, -l` | `""` | 登录凭证：cookies 文件路径（`cookies.txt` / `cookies.json` / `cookies.zip` / `cookies.har`），或 cookies 字典的 JSON 字符串 |
| `--output, -o` | `""` | 输出文件路径（`GetUserInfo` 传此参数会额外把用户信息写成 JSON）；**如果不传**，则 `Download_log` 置为 `False` |
| `--Download-log` | `""` | 日志输出路径（与 `--output` 二选一触发日志落盘） |
| `--proxy` | `"auto"` | 代理模式：`auto` / `auto_with_proxy` / `no_proxy`（网络核心，见 [第 3 节](#3-代理模式)） |
| `--url, -u` | `""` | 目标链接（**可选**，仅按操作需要；`GetUserInfo` 无需传） |
| `--help, -h` | — | 打印帮助并退出 |
| `--version, -v` | — | 打印版本 `0.0.1` 并退出 |

### 1.4 示例

```bash
# 查看用户信息（无需 url）
platform-cli bilibili -a GetUserInfo -l cookies.txt

# 查看用户信息并把结果 JSON 写到文件
platform-cli bilibili -a GetUserInfo -l cookies.txt -o user_info.json

# 携带 cookies 字典（JSON 字符串）
platform-cli bilibili -a GetUserInfo -l '{"SESSDATA":"xxx"}'

# 导出登录 cookies（交互选择 txt/ZIP）
platform-cli bilibili -a DownloadUserInfo -l cookies.txt

# 指定不走代理
platform-cli bilibili -a GetUserInfo -l cookies.txt --proxy no_proxy
```

> **说明**：`url` 已从必填位置参数改为可选的 `--url/-u`，请在新命令中使用 `-u` 传链接（旧写法 `... <url>` 不再支持）。

---

## 2. 代码调用

### 2.1 登录：`bilibili.login`

统一入口是 `Auto(file)`，根据输入自动分派到具体登录方式：

| 函数 | 调用方式 | 返回 |
| --- | --- | --- |
| `Auto(file)` | `file` 为 str（按后缀自动分派）或 dict | 登录成功返回 cookies dict；失败返回 `{}` |
| `LoginFromCookiesFile(path)` | Netscape 格式 `cookies.txt` | cookies dict / `{}` |
| `LoginFromJson(path)` | JSON 文件（cookies 字典） | cookies dict / `{}` |
| `LoginFromCookiesDist(dict)` | 直接传 cookies 字典 | cookies dict / `{}` |
| `Auth(cookies)` | 用 cookies 拉取用户信息 | `dict`（B站 nav 接口 JSON）/ `("Error", 消息)` |
| `LoginFromZIP(path, password=None)` | 自定义 ZIP（`cookies.txt` + `cookies.salt` + `cookies.mac`），`password` 为该 ZIP 的密码（用户手动设置的） | cookies dict / `{}` |
| `LoginFromHAR(path)` | HAR 导出文件（`log.entries[].request.cookies` / Cookie 头 / Set-Cookie） | cookies dict / `{}` |

```python
import bilibili.login as login

cookies = login.Auto("cookies.txt")            # 从文件登录
# cookies = login.Auto("cookies.zip")          # 从自定义 ZIP 登录（无密码）
# cookies = login.Auto("cookies.zip", "xxx")   # 从自定义 ZIP 登录（ZIP 已设密码，Auto 第 2 参透传）
# cookies = login.Auto("capture.har")          # 从 HAR 导出登录
# cookies = login.Auto({"SESSDATA": "xxx"})    # 直接传字典
if cookies:
    info = login.Auth(cookies)                 # 校验并拉取用户信息
    print(info)
```

#### 自定义 ZIP 格式说明

`cookiesZIP.ZIP.main()`（`OutputCookies` 选 2）导出的 ZIP 内含 3 个文件：

| 文件 | 内容 |
| --- | --- |
| `cookies.txt` | cookies 本体（Mozilla/Netscape 格式） |
| `cookies.salt` | 校验盐（随机 16 字节 hex） |
| `cookies.mac` | 校验文件：`HMAC-SHA256(salt, cookies.txt内容)` 的 hex 摘要 |

导入时 `LoginFromZIP` 会先做 mac 校验（防篡改），再提取 cookies 并走 `Auth` 校验。ZIP 本身为用户自行设置密码：`ZIP.main()` 生成时会用 `input` 询问密码（**留空即为不设置**）。设置了密码的 ZIP 为传统 PKWARE 加密（标准库 zipfile 原生可读），读取端 `LoginFromZIP(path, password=...)` 会自动用该密码解密；未设密码则为明文 ZIP，直接读取。

### 2.2 用户信息：`bilibili.user`

对 nav 接口（`Auth()` 返回的 JSON）做结构化整理，字段含义与 [`docs/B站nav接口字段含义对照表.xlsx`](./B站nav接口字段含义对照表.xlsx) 一致（10 类 46+ 字段）。

| 函数/属性 | 说明 |
| --- | --- |
| `get_user_info(cookies)` | 用 cookies 拉取并校验用户信息：返回 `UserInfo`；HTTP 错误 / `code!=0` / 未登录 / 缺 data 均返回 `None` |
| `UserInfo.to_dict()` | 按类别分组的可序列化字典（`{"账号": {"mid": ..., ...}, ...}`） |
| `UserInfo.to_flat_dict()` | 扁平字典（字段路径 -> 值） |
| `UserInfo.uname / mid / face / level / money / vip_status / ...` | 便捷属性 |
| `NAV_FIELDS` | 类别 -> [(字段路径, 含义说明)] 的字段对照常量（来自 xlsx） |

```python
import bilibili.user as user

info = user.get_user_info({"SESSDATA": "xxx"})   # 未登录/失败返回 None
if info:
    print(info.to_dict()["账号"]["uname"])
    print(info)                                    # 人类可读的分组中文文本
```

### 2.3 入口：`bilibili.main()`

通过全局配置 `RunTimeConfig.RunTimeConfig` 与 CLI 联动——先由 `main.py` 填充配置，再调用 `bilibili.main()` 执行。`main()` 内有一个**动作注册表 `ACTIONS`**，按 `Action` 分发到对应 handler：

| Action | handler | 状态 |
| --- | --- | --- |
| `GetUserInfo` | 查看用户信息（`bilibili.user`） | ✅ 已实现 |
| `DownloadUserInfo` | 导出登录 cookies（`cookiesZIP`，交互选 txt/ZIP） | ✅ 已实现 |
| `Publish` / `Delete` / `View` / `Search` | 发布 / 删除 / 查看 / 搜索 | 🔲 预留（见 2.4） |

```python
import RunTimeConfig
import bilibili

RunTimeConfig.RunTimeConfig.platform = "bilibili"
RunTimeConfig.RunTimeConfig.Action = "GetUserInfo"
RunTimeConfig.RunTimeConfig.login = "cookies.txt"   # 或 cookies 字典
RunTimeConfig.RunTimeConfig.output = "out/user_info.json"
bilibili.main()
```

### 2.4 新增接口（预留发布/删除/查看/搜索等）

新接口只需两步接入，**无需修改 `main.py`**：

1. 在 `bilibili/` 下实现 handler（如 `publish.py` 的 `main()`，登录态从 `RunTimeConfig.RunTimeConfig.cookies` 读取）；
2. 在 `bilibili/__init__.py` 的 `ACTIONS` 注册表中加一行：

```python
ACTIONS = {
    "GetUserInfo": _get_user_info,
    "DownloadUserInfo": _download_user_info,
    "Publish": publish.main,   # 新增：发布（handler 用 RunTimeConfig.cookies）
    # ...
}
```

注册后 `platform-cli bilibili -a Publish ...` 即可直接调用；未知 Action 会自动提示支持列表。

### 2.5 网络会话：共享 `RunTimeConfig.session`

`bilibili/login.py` 的 `_session` **即** `RunTimeConfig.session`（网络核心的共享代理会话），所有 B 站请求都走它。

- 设置代理模式（CLI 也会调用，代码里可手动控制）：

```python
import RunTimeConfig
RunTimeConfig.session.set_proxy_mode(RunTimeConfig.ProxyMode.NO_PROXY)  # 例：不走代理
```

- 代理池配置：环境变量 `PLATFORM_CLI_PROXIES`（空格/逗号/分号分隔多个代理），
  或在 `RunTimeConfig.py` 的 `proxy_pool` 列表中直接追加。
- `bilibili.login._session.headers["Referer"]` 在模块导入时被设置为 `https://www.bilibili.com`。

---

## 3. 代理模式

| 模式 | 常量 | 行为 |
| --- | --- | --- |
| `auto`（默认） | `ProxyMode.AUTO` | 走代理；代理走不通自动切换代理池下一个，全部失败则改直连 |
| `auto_with_proxy` | `ProxyMode.AUTO_WITH_PROXY` | 有代理就走，没代理就不走 |
| `no_proxy` | `ProxyMode.NO_PROXY` | 禁用代理，直连 |

---

## 4. 相关文档

- 平台总览：[`docs/Platform.md`](./Platform.md)
- 主 README：[`README.md`](../README.md)
