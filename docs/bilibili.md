# B站模块调用方式

> 本文档介绍如何调用 bilibili 分支提供的功能：**命令行（CLI）调用** 与 **代码（API）调用**。
> 对应源码：[`main.py`](../main.py)、[`bilibili/login.py`](../bilibili/login.py)、[`bilibili/__init__.py`](../bilibili/__init__.py)。

---

## 1. 命令行调用

安装后（`pip install -e .`），通过命令 `platform-cli` 或直接运行 `main.py` 调用：

```
platform-cli <platform> <--Action,-a> [--login,-l] [--output,-o] [--Download-log] [--proxy] <url>
```

### 1.1 必填参数

| 参数 | 类型 | 说明 |
| --- | --- | --- |
| `<platform>` | str | 平台名，bilibili 传入 `bilibili` |
| `--Action, -a` | str | 操作名，如 `DownloadUserInfo` |
| `<url>` | str | 目标链接 |

### 1.2 可选参数

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--login, -l` | `""` | 登录凭证：cookies 文件路径（`cookies.txt` / `cookies.json` / `cookies.zip` / `cookies.har`），或 cookies 字典的 JSON 字符串 |
| `--output, -o` | `""` | 输出文件路径；**如果不传**，则 `Download_log` 置为 `False` |
| `--Download-log` | `""` | 日志输出路径（与 `--output` 二选一触发日志落盘） |
| `--proxy` | `"auto"` | 代理模式：`auto` / `auto_with_proxy` / `no_proxy`（网络核心，见 [第 3 节](#3-代理模式)） |
| `--help, -h` | — | 打印帮助并退出 |
| `--version, -v` | — | 打印版本 `0.0.1` 并退出 |

### 1.3 示例

```bash
# 基础调用（默认 auto 代理）
platform-cli bilibili -a DownloadUserInfo https://space.bilibili.com/123456

# 携带 cookies.txt 登录并导出
platform-cli bilibili -a DownloadUserInfo -l cookies.txt -o user_info.txt https://space.bilibili.com/123456

# 携带 cookies 字典（JSON 字符串）
platform-cli bilibili -a DownloadUserInfo -l '{"SESSDATA":"xxx"}' https://www.bilibili.com

# 指定不走代理
platform-cli bilibili -a DownloadUserInfo --proxy no_proxy https://space.bilibili.com/123456
```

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
| `LoginFromZIP(path)` / `LoginFromHAR(path)` | 未实现占位 | `None` |

```python
import bilibili.login as login

cookies = login.Auto("cookies.txt")       # 从文件登录
# cookies = login.Auto({"SESSDATA": "xxx"})  # 直接传字典
if cookies:
    info = login.Auth(cookies)            # 校验并拉取用户信息
    print(info)
```

### 2.2 入口：`bilibili.main()`

通过全局配置 `RunTimeConfig.RunTimeConfig` 与 CLI 联动——先由 `main.py` 填充配置，再调用 `bilibili.main()` 执行。当前支持 `DownloadUserInfo` 操作：在登录成功且 `cookies` 非空时，交互式询问导出方式（`1` 导出 cookies.txt，`2` 自定义 ZIP 导出[未实现]）。

```python
import RunTimeConfig
import bilibili

RunTimeConfig.RunTimeConfig.platform = "bilibili"
RunTimeConfig.RunTimeConfig.Action = "DownloadUserInfo"
RunTimeConfig.RunTimeConfig.login = "cookies.txt"   # 或 cookies 字典
RunTimeConfig.RunTimeConfig.output = "out/cookies.txt"
bilibili.main()
```

### 2.3 网络会话：共享 `RunTimeConfig.session`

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