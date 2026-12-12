# B站模块调用方式

> 本文档介绍如何调用 bilibili 分支提供的功能：**命令行（CLI）调用** 与 **代码（API）调用**。
> 对应源码：[`main.py`](../main.py)、[`session.py`](../session.py)、[`bilibili/login.py`](../bilibili/login.py)、[`bilibili/user.py`](../bilibili/user.py)、[`bilibili/GetVideo.py`](../bilibili/GetVideo.py)、[`bilibili/__init__.py`](../bilibili/__init__.py)、[`cookiesZIP/`](../cookiesZIP/)。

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
| `--Action, -a` | str | 操作名。当前支持：`GetUserInfo`（查看用户信息）、`DownloadUserInfo`（导出登录 cookies）、`DownloadVideo`（下载视频 m4s 并合并为 mp4） |

### 1.3 可选参数

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--login, -l` | `""` | 登录凭证：cookies 文件路径（`cookies.txt` / `cookies.json` / `cookies.zip` / `cookies.har`），或 cookies 字典的 JSON 字符串；不传则按无登录态请求 |
| `--output, -o` | `""` | 输出路径（`GetUserInfo` 传此参数会额外把用户信息写成 JSON；`DownloadVideo` 传此参数作为合并后 mp4 的输出路径）；**如果不传**，则 `Download_log` 置为 `False` |
| `--Download-log` | `""` | 日志输出路径（与 `--output` 二选一触发日志落盘） |
| `--proxy` | `"auto"` | 代理模式：`auto` / `auto_with_proxy` / `no_proxy`（网络核心，见 [第 3 节](#3-代理模式)） |
| `--url, -u` | `""` | 目标链接（`DownloadVideo` 必填：BVID/视频链接） |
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

# 下载视频（BVID，直链走共享会话；m4s 自动合并为 mp4）
platform-cli bilibili -a DownloadVideo -u BV1Bu1jzgEaS -o video.mp4

# 指定不走代理
platform-cli bilibili -a GetUserInfo -l cookies.txt --proxy no_proxy
```

> **说明**：`url` 已从必填位置参数改为可选的 `--url/-u`，请在新命令中使用 `-u` 传链接（旧写法 `... <url>` 不再支持）。`DownloadVideo` 需要 `-u`；`GetUserInfo`/`DownloadUserInfo` 无需传。`--proxy` 参数会设置共享会话（`session.session`）的代理模式，CLI 手动调用和代码调用用的是同一个会话。若有播放限制，`DownloadVideo` 会优先解析可访问的最高清晰度 DASH m4s 流（登录可解锁 720P 及以上）。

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

`cookiesZIP.ZIP.main()`（`OutputCookies` 选 2）导出的 ZIP 内含 4 个文件：

| 文件 | 内容 |
| --- | --- |
| `platfrom-CLI.json` | 打包清单（JSON）：`{"name": "platform-CLI", "zip_format_version": "1.0.0"}`，标识 CLI ZIP 打包格式版本，读取侧据此判断兼容性 |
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

### 2.3 入口：`main.py` 的 `Bilibili_use()`

CLI 由 `main.main()`（[`main.py`](../main.py)）解析参数填充 `RunTimeConfig.RunTimeConfig` 全局配置，再按平台分发到 `Bilibili_use()`。`Bilibili_use()` 内部有一个**动作注册表 `ACTIONS["BILIBILI"]`**，按 `Action` 分发到对应 handler：

| Action | handler | 状态 |
| --- | --- | --- |
| `GetUserInfo` | 查看用户信息（`bilibili.user.get_user_info`） | ✅ 已实现 |
| `DownloadUserInfo` | 导出登录 cookies（`cookiesZIP.OutputCookies()`，交互选 txt/ZIP） | ✅ 已实现 |
| `DownloadVideo` | 下载视频 m4s 流并 ffmpeg 合并为 mp4（`bilibili.GetVideo.main`） | ✅ 已实现 |
| `Publish` / `Delete` / `View` / `Search` | 发布 / 删除 / 查看 / 搜索 | 🔲 预留（见 2.4） |

代码里等价调用：

```python
import RunTimeConfig
import main as cli_main

RunTimeConfig.RunTimeConfig.platform = "bilibili"
RunTimeConfig.RunTimeConfig.Action = "GetUserInfo"
RunTimeConfig.RunTimeConfig.login = "cookies.txt"   # 或 cookies 字典
RunTimeConfig.RunTimeConfig.output = "out/user_info.json"
cli_main.Bilibili_use()
```

### 2.4 新增接口（预留发布/删除/查看/搜索等）

新接口只需两步接入，**无需修改 `main.py`**：

1. 在 `bilibili/` 下实现 handler（如 `publish.py` 的 `main()`，登录态从 `RunTimeConfig.RunTimeConfig.cookies` 读取）；
2. 在 `main.py` 的 `ACTIONS["BILIBILI"]` 注册表中加一行：

```python
ACTIONS = {
    "BILIBILI": {
        "GetUserInfo": _Bilibili_get_user_info,
        "DownloadUserInfo": _Bilibili_download_user_info,
        "DownloadVideo": _Bilibili_download_video,
        "Publish": publish.main,   # 新增：发布（handler 用 RunTimeConfig.cookies）
        # ...
    }
}
```

注册后 `platform-cli bilibili -a Publish ...` 即可直接调用；未知/空 Action 会自动提示支持列表（`platform-cli bilibili -a Bogus` 会列出可用操作）。

### 2.5 视频下载：`bilibili.GetVideo`

获取 B 站视频的 DASH m4s 直链、下载并（可选）合并为 mp4：

| 函数 | 说明 |
| --- | --- |
| `main(Bvid, OutputPath, cookies={})` | 一键流程：取 m4s 直链 → 逐个下载到 `OutputPath/~.tmp~/` → ffmpeg 合并为 `OutputPath`（`OutputPath` 传目录时会在该目录生成 `~.tmp~` 子目录） |
| `GetM4sFileUrl(Bvid, cookies={})` | 返回 `(视频m4s URL, 音频m4s URL)`；失败时对应位置为 `""`。内部先经 `x/web-interface/view` 取首个分P `cid`，再调 `x/player/playurl`（`fnval=4048` DASH 分离模式） |
| `DownloadM4SFile(url, OutputPath, cookies={})` | 流式下载单个 m4s 文件到 `OutputPath`（带 `Referer: https://www.bilibili.com` 防盗链头） |
| `MergeFile(output, filelist)` | 用 ffmpeg 把列表内多个 m4s 合并为 `output`（优先找脚本目录下/`bin/` 子目录的 ffmpeg，找不到再回退系统 PATH；`-i` 依次追加，最终 `ffmpeg -i v.m4s -i a.m4s output.mp4`） |

网络请求均走共享会话（`session.session`），Referer 精确到 `https://www.bilibili.com/video/{bvid}`。合并需要本机可用的 `ffmpeg` 可执行文件。接口细节见 [`docs/bilibili-mp4.md`](./bilibili-mp4.md)。

```python
import bilibili.GetVideo as GetVideo

video_url, audio_url = GetVideo.GetM4sFileUrl("BV1Bu1jzgEaS")   # -> 两个 m4s 直链
GetVideo.DownloadM4SFile(video_url, "v.m4s")                     # 下载视频流
GetVideo.DownloadM4SFile(audio_url, "a.m4s")                     # 下载音频流
GetVideo.MergeFile("out.mp4", ["v.m4s", "a.m4s"])                # ffmpeg 合并
```

### 2.6 网络会话：共享 `session.session`

网络核心独立成模块 [`session.py`](../session.py)：`Session` 类（继承 `requests.Session`）+ 模块级共享实例 `session`。`bilibili/login.py` 的 `session`、`bilibili/GetVideo.py` 的 `session` **都是同一个共享会话**（`session.session`），所有 B 站请求都走它。

- 设置代理模式（CLI 也会调用，代码里可手动控制）：

```python
import session as sessionModel
sessionModel.session.set_proxy_mode(sessionModel.ProxyMode.NO_PROXY)  # 例：不走代理
```

- 代理池配置：环境变量 `PLATFORM_CLI_PROXIES`（空格/逗号/分号分隔多个代理），或在 `session.py` 的 `proxy_pool` 列表中直接追加。
- 各平台"跨域"请求头（如 bilibili 的 `Referer`）挂在共享会话实例的 `headers` 上；`bilibili.login.Use()` 会把 `Referer` 重置为 `https://www.bilibili.com`。

---

## 3. 代理模式

代理模式常量定义在 [`session.py`](../session.py) 的 `ProxyMode` 类，作用于共享会话 `session.session`（`--proxy` 参数、`set_proxy_mode()` 均设置它）：

| 模式 | 常量 | 行为 |
| --- | --- | --- |
| `auto`（默认） | `ProxyMode.AUTO` | 走代理池第一个代理；请求失败（连接错误/超时）自动 `switch_proxy` 换下一个并重试，全部代理失败则抛出异常；代理池为空则直连 |
| `auto_with_proxy` | `ProxyMode.AUTO_WITH_PROXY` | 有代理就走，没代理就不走（不自动切换） |
| `no_proxy` | `ProxyMode.NO_PROXY` | 禁用代理，直连 |

代理池来源：`session.py` 的模块级 `proxy_pool` 列表 + 环境变量 `PLATFORM_CLI_PROXIES`（空格/逗号/分号分隔）+ `HTTP(S)_PROXY`（自动去重；`trust_env=False`，不经系统代理）。可用 `session.add_proxy("http://127.0.0.1:7890")` 运行时追加。模式切换、代理切换都会打印日志。

```python
import session as sessionModel

pool = sessionModel.session.proxy_pool          # 当前代理池（副本）
sessionModel.session.add_proxy("http://...")    # 追加代理
sessionModel.session.set_proxy_mode("no_proxy") # 切换模式
sessionModel.session.current_proxy              # 当前代理 / None
```

---

## 4. 相关文档

- 平台总览：[`docs/Platform.md`](./Platform.md)
- B 站 DASH m4s 接口（playurl）字段说明：[`docs/bilibili-mp4.md`](./bilibili-mp4.md)
- nav 接口字段含义对照表：[`docs/B站nav接口字段含义对照表.xlsx`](./B站nav接口字段含义对照表.xlsx)
- 主 README：[`README.md`](../README.md)
