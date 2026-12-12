# B站模块调用方式

> 本文档介绍如何调用 bilibili 分支提供的功能：**命令行（CLI）调用** 与 **代码（API）调用**。
> 「核心与壳分离」重构后，业务实现位于内核 [`platform_cli/core/bilibili/`](../platform_cli/core/bilibili/)，
> 旧的 [`bilibili/`](../bilibili/) 包与 [`session.py`](../session.py)、[`RunTimeConfig.py`](../RunTimeConfig.py)、
> [`cookiesZIP/`](../cookiesZIP/) 改为兼容 shim，旧导入路径仍可用。
> 分层结构与依赖规则见 [`docs/architecture.md`](./architecture.md)。

---

## 0. 先看这里：该用哪套 API

| 场景 | 推荐入口 |
| --- | --- |
| 命令行使用 | `platform-cli ...`（参数见 [第 1 节](#1-命令行调用)） |
| 脚本里完成一个动作（含进度回调与结构化返回） | 高层门面 [`platform_cli`](../platform_cli/__init__.py)（见 [2.1](#21-高层门面platform_cli)） |
| 需要自定义临时目录 / 显式指定 ffmpeg / 只调用其中一步 | 内核模块 [`platform_cli.core.bilibili.video`](../platform_cli/core/bilibili/video.py)（见 [2.4](#24-视频下载内核-apidownload_video)） |
| 仍在使用旧导入路径 | 兼容 shim `bilibili.*`、`session.*` 等，见 [2.9](#29-旧导入路径兼容-shim) |

门面与内核的 `download_video` 完全等价，按「少写 import」还是「就近控制」来选即可；
需要接管日志呈现时用 `platform_cli.logs.set_log_sink()`（见 [`docs/architecture.md`](./architecture.md#54-回调协议与安全派发)）。

偏好新代码用内核路径；旧路径会长期保留，但不会再新增能力。

---

## 1. 命令行调用

安装后（`pip install -e .`），通过命令 `platform-cli` 或直接运行 `main.py` 调用。
命令行的参数解析与终端呈现由壳 [`platform_cli/cli/`](../platform_cli/cli/) 负责，仓库根的 [`main.py`](../main.py) 是入口：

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

> **说明**：`url` 已从必填位置参数改为可选的 `--url/-u`，请在新命令中使用 `-u` 传链接（旧写法 `... <url>` 不再支持）。`DownloadVideo` 需要 `-u`；`GetUserInfo`/`DownloadUserInfo` 无需传。`--proxy` 参数会设置共享会话（`platform_cli.core.net.session`）的代理模式，CLI 手动调用和代码调用用的是同一个会话。若有播放限制，`DownloadVideo` 会优先解析可访问的最高清晰度 DASH m4s 流（登录可解锁 720P 及以上）。

### 1.5 与代码调用的关系

命令行只是内核的一层壳：`GetUserInfo` / `DownloadUserInfo` / `DownloadVideo` 三个 Action 分别调用内核的
`platform_cli.core.bilibili.user.get_user_info`、`platform_cli.core.cookies` 的导出函数、`platform_cli.core.bilibili.video` 的下载函数。
因此命令行能做的事，代码里都能做；反过来，代码调用还能拿到进度回调与结构化返回值（见 [第 2 节](#2-代码调用)）。

---

## 2. 代码调用

重构后有两级内核入口：**高层门面** `platform_cli`（一个动作一个函数）与**模块级 API** `platform_cli.core.*`（细粒度控制）。
本章先讲门面，再讲各模块。旧导入路径的兼容说明见 [2.9](#29-旧导入路径兼容-shim)。

### 2.1 高层门面：`platform_cli`

门面把内核各模块的细碎调用组合成「一个动作一个函数」，供 GUI / HTTP / 第三方脚本直接使用。
导入 `platform_cli` 即可，无需关心 `core` 下的模块划分：

```python
import platform_cli

# 1) 网络：设置代理模式（影响共享会话，见 3. 代理模式）
platform_cli.set_proxy_mode("no_proxy")  # auto / auto_with_proxy / no_proxy

# 2) 登录：自动识别 cookies.txt / json / zip / har / dict / JSON 字符串
cookies = platform_cli.login_auto("cookies.txt")  # 失败返回 {}
# cookies = platform_cli.login_auto("cookies.zip", "密码")
# cookies = platform_cli.login_auto({"SESSDATA": "xxx"})

# 3) 用户信息：失败返回 None
info = platform_cli.get_user_info(cookies)
if info:
    print(info.uname, info.mid)

# 4) 下载视频并合并为 mp4（带进度回调，返回 DownloadResult）
result = platform_cli.download_video(
    "BV1Bu1jzgEaS",
    "out/video.mp4",
    cookies=cookies,
    on_progress=lambda e: print(e.phase, e.percent),
)
print(result.output_path, result.bytes_written)

# 5) 导出 cookies
platform_cli.export_cookies_txt("out/cookies.txt", cookies)
platform_cli.export_cookies_zip("out/cookies.zip", cookies, password="可选密码")

# 6) 取本次运行的日志行（壳自行决定落盘位置）
for line in platform_cli.log_entries():
    print(line)
```

| 门面函数 | 说明 | 返回 |
| --- | --- | --- |
| `login_auto(source, password=None)` | 自动识别凭证并登录，`source` 可为路径 / dict / JSON 文本 | cookies 字典；失败 `{}` |
| `get_user_info(cookies)` | 拉取当前登录用户信息（`UserInfo`） | `UserInfo` / `None` |
| `download_video(source, output, *, cookies=None, on_progress=None, keep_temp=True, temp_dir=None, ffmpeg=None, ffmpeg_dirs=None)` | 下载并合并为 mp4，进度实时透传 | `DownloadResult` |
| `export_cookies_txt(path, cookies)` | 导出 Mozilla/Netscape 文本 | 写入路径 |
| `export_cookies_zip(path, cookies, password=None)` | 导出自定义（可选加密）ZIP | 生成路径 |
| `set_proxy_mode(mode)` | 设置共享会话代理模式 | `None` |
| `log_entries()` | 返回日志缓冲区副本 | `list[str]` |

门面同时导出类型与 cookies 工具：`ProgressEvent`、`LogEntry`、`DownloadResult`、`ProgressCallback`、`LogCallback`、`ProxyMode`、`build_zip`、`export_zip`、`manifest_json`、`to_mozilla_text`、`write_txt`。

> 门面版 `download_video()` 与 [2.4](#24-视频下载内核-apidownload_video) 的内核 API **完全等价**
> （参数同名同义、`on_progress` 原样透传、同样返回 `DownloadResult`、同样抛
> `InputError` / `DownloadError` / `MergeError`），任选其一即可。

### 2.2 登录：`bilibili.login`（内核：`platform_cli.core.bilibili.login`）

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
import bilibili.login as login  # 兼容 shim，等价于下行的内核导入
# from platform_cli.core.bilibili import login

cookies = login.Auto("cookies.txt")  # 从文件登录
# cookies = login.Auto("cookies.zip")          # 从自定义 ZIP 登录（无密码）
# cookies = login.Auto("cookies.zip", "xxx")   # 从自定义 ZIP 登录（ZIP 已设密码，Auto 第 2 参透传）
# cookies = login.Auto("capture.har")          # 从 HAR 导出登录
# cookies = login.Auto({"SESSDATA": "xxx"})    # 直接传字典
if cookies:
    info = login.Auth(cookies)  # 校验并拉取用户信息
    print(info)
```

> 门面版等价写法：`platform_cli.login_auto("cookies.txt")`（见 [2.1](#21-高层门面platform_cli)）。

#### 自定义 ZIP 格式说明

`cookiesZIP.ZIP.main()`（`OutputCookies` 选 2）导出的 ZIP 内含 4 个文件：

| 文件 | 内容 |
| --- | --- |
| `platfrom-CLI.json` | 打包清单（JSON）：`{"name": "platform-CLI", "zip_format_version": "1.0.0"}`，标识 CLI ZIP 打包格式版本，读取侧据此判断兼容性 |
| `cookies.txt` | cookies 本体（Mozilla/Netscape 格式） |
| `cookies.salt` | 校验盐（随机 16 字节 hex） |
| `cookies.mac` | 校验文件：`HMAC-SHA256(salt, cookies.txt内容)` 的 hex 摘要 |

导入时 `LoginFromZIP` 会先做 mac 校验（防篡改），再提取 cookies 并走 `Auth` 校验。ZIP 本身为用户自行设置密码：`ZIP.main()` 生成时会用 `input` 询问密码（**留空即为不设置**）。设置了密码的 ZIP 为传统 PKWARE 加密（标准库 zipfile 原生可读），读取端 `LoginFromZIP(path, password=...)` 会自动用该密码解密；未设密码则为明文 ZIP，直接读取。

### 2.3 用户信息：`bilibili.user`（内核：`platform_cli.core.bilibili.user`）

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

info = user.get_user_info({"SESSDATA": "xxx"})  # 未登录/失败返回 None
if info:
    print(info.to_dict()["账号"]["uname"])
    print(info)  # 人类可读的分组中文文本
```

### 2.4 视频下载内核 API：`download_video`

这是重构后**推荐**的视频下载入口，位于 [`platform_cli/core/bilibili/video.py`](../platform_cli/core/bilibili/video.py)。
相比旧的 `bilibili.GetVideo.main()`，它**抛出结构化异常**并返回 `DownloadResult`，且支持进度回调，供 GUI / HTTP 等非 CLI 调用方使用。

```python
from platform_cli.core.bilibili.video import download_video
from platform_cli.events import ProgressEvent


def on_progress(event: ProgressEvent) -> None:
    """一次进度上报：阶段 / 流 / 已下载字节 / 总量 / 百分比。"""
    if event.percent is not None:
        print(f"{event.phase} {event.stream} {event.percent:5.1f}%")
    else:
        print(f"{event.phase} {event.stream} {event.current}")


result = download_video(
    "BV1Bu1jzgEaS",  # BV 号 / 视频链接 / b23.tv 短链
    "out/video.mp4",  # 合并后的输出路径
    cookies=cookies,  # 可选，登录可解锁更高清晰度
    on_progress=on_progress,  # 可选进度回调
)
print(result.output_path, result.bytes_written, f"{result.elapsed:.1f}s")
```

函数签名：

```text
download_video(
    source: str,
    output: str,
    *,
    cookies: dict | None = None,
    on_progress: ProgressCallback | None = None,
    keep_temp: bool = True,
    temp_dir: str | None = None,
    ffmpeg: str | None = None,
    ffmpeg_dirs: list[str] | None = None,
) -> DownloadResult
```

| 参数 | 说明 |
| --- | --- |
| `source` | BV 号 / 视频链接 / b23.tv 短链 |
| `output` | 合并后的输出文件路径 |
| `cookies` | 可选登录 cookies（解锁更高清晰度） |
| `on_progress` | 进度回调，实时上报 `resolving` / `downloading` / `merging` / `done` |
| `keep_temp` | 是否保留临时 m4s 分片（默认保留，便于排错） |
| `temp_dir` | 自定义临时目录；默认为 `<output 所在目录>/~.tmp~` |
| `ffmpeg` | 显式指定 ffmpeg 可执行文件；默认自动探测 |
| `ffmpeg_dirs` | 额外搜索 ffmpeg 的目录（如壳所在目录自带的 ffmpeg） |

抛出异常：`InputError`（无法识别 BV 号）、`DownloadError`（取流或下载失败，带 `stage`）、`MergeError`（合并失败）。

**进度事件序列**：

| 阶段 | 触发时机 | `stream` |
| --- | --- | --- |
| `resolving` | 识别出 BV 号后 | 空 |
| `downloading` | 下载视频流 / 音频流，每个分块上报一次 | `video` / `audio` |
| `merging` | 开始 ffmpeg 合并 | `merge` |
| `done` | 合并完成，返回结果前 | 空 |

**返回值 `DownloadResult`**（来自 [`platform_cli/events.py`](../platform_cli/events.py)）：

| 字段 | 说明 |
| --- | --- |
| `output_path` | 合并后的输出文件路径 |
| `temp_dir` | 临时目录（保存 m4s 分片） |
| `streams` | 各流的分片路径，如 `{"video": ..., "audio": ...}` |
| `elapsed` | 耗时（秒） |
| `bytes_written` | 下载总字节数 |

`result.to_dict()` 可转为可直接序列化的字典，便于写 JSON 或返回给前端。

### 2.5 视频下载的细粒度函数

同一内核模块还提供更底层的函数，便于分步控制或自行编排流程：

| 函数 | 说明 |
| --- | --- |
| `resolve_bvid(source)` | 识别输入并返回 BV 号；无法识别时抛 `InputError` |
| `GetM4sFileUrlCandidates(Bvid, cookies=None)` | 返回 `(视频候选 URL 列表, 音频候选 URL 列表)`，主地址在首位、`backupUrl` 依次备选；失败时对应为空列表 |
| `GetM4sFileUrl(Bvid, cookies=None)` | 返回 `(视频m4s URL, 音频m4s URL)`，即上者的首个地址；失败时对应为 `""` |
| `DownloadM4SFile(url, OutputPath, cookies=None, fallback_urls=None, on_progress=None, stream="")` | 流式下载单个 m4s；主地址失败时依次尝试 `fallback_urls`；返回写入字节数。旧接口，失败抛底层异常 |
| `download_m4s(url, path, *, cookies=None, fallback_urls=None, on_progress=None, stream="")` | 上者的结构化封装，返回 `DownloadResult`；全部候选失败时抛 `DownloadError` |
| `find_ffmpeg(extra_dirs=None)` | 定位 ffmpeg：先查给定目录（含其 `bin/` 子目录），再查系统 `PATH`；找不到返回 `None` |
| `merge_file(output, filelist, ffmpeg=None, extra_dirs=None)` | 用 ffmpeg 合并分片，返回输出路径；ffmpeg 缺失或执行出错抛 `MergeError` |
| `MergeFile(output, filelist, ffmpeg=None)` | 旧接口，内部调用 `merge_file`，失败时**记录日志并返回**而不抛异常，保持既有 CLI 行为 |
| `main(Bvid, OutputPath, cookies=None)` | 旧的「取流 → 下载 → 合并」一键流程，失败只记日志不抛异常 |

```python
from platform_cli.core.bilibili.video import (
    GetM4sFileUrlCandidates,
    download_m4s,
    merge_file,
    resolve_bvid,
)

bvid = resolve_bvid("https://www.bilibili.com/video/BV1Bu1jzgEaS/")
video_urls, audio_urls = GetM4sFileUrlCandidates(bvid)

v = download_m4s(
    video_urls[0], "~.tmp~/0.m4s", fallback_urls=video_urls[1:], stream="video"
)
a = download_m4s(
    audio_urls[0], "~.tmp~/1.m4s", fallback_urls=audio_urls[1:], stream="audio"
)

merge_file("out.mp4", [v.output_path, a.output_path])
```

> 取流时 `Referer` 设为 `https://www.bilibili.com/video/{bvid}`（view / playurl 接口要求）；
> 下载 m4s 分片前会重置为 `https://www.bilibili.com`（防盗链）。请求头挂在共享会话上。
> 合并需要本机可用的 `ffmpeg` 可执行文件。接口字段细节见 [`docs/bilibili-mp4.md`](./bilibili-mp4.md)。

#### 旧入口 `bilibili.GetVideo` / `main()`

[`bilibili/GetVideo.py`](../bilibili/GetVideo.py) 是兼容 shim，转发到同一内核模块，旧函数名（CamelCase）保持不变：

```python
import bilibili.GetVideo as GetVideo

video_url, audio_url = GetVideo.GetM4sFileUrl("BV1Bu1jzgEaS")  # -> 两个 m4s 直链
GetVideo.DownloadM4SFile(video_url, "v.m4s")  # 下载视频流
GetVideo.DownloadM4SFile(audio_url, "a.m4s")  # 下载音频流
GetVideo.MergeFile("out.mp4", ["v.m4s", "a.m4s"])  # ffmpeg 合并
```

`main(Bvid, OutputPath, cookies=None)` 会把分片下载到 `<OutputPath 所在目录>/~.tmp~/`，
再合并为 `OutputPath`；无法识别 BV 号或取流失败时**只记录日志并返回**，不抛异常。

### 2.6 网络会话：共享会话

网络内核位于 [`platform_cli/core/net.py`](../platform_cli/core/net.py)：`Session` 类（继承 `requests.Session`）+ 模块级共享实例 `session`。
`platform_cli.core.bilibili.login` 与 `platform_cli.core.bilibili.video` 里的 `session` **都是同一个共享会话**，所有 B 站请求都走它。

旧模块 [`session.py`](../session.py) 是指向它的兼容 shim，导入仍是同一个对象，所以两种写法等价：

```python
from platform_cli.core import net  # 新路径（推荐）
# import session as net                # 旧路径，等价

net.session.set_proxy_mode(net.ProxyMode.NO_PROXY)  # 例：不走代理
```

- 代理池配置：环境变量 `PLATFORM_CLI_PROXIES`（空格/逗号/分号分隔多个代理），或在 `platform_cli/core/net.py` 的 `proxy_pool` 列表中直接追加（旧 `session.proxy_pool` 指向同一列表）。
- 各平台"跨域"请求头（如 bilibili 的 `Referer`）挂在共享会话实例的 `headers` 上；`login.Use()` 会把 `Referer` 重置为 `https://www.bilibili.com`。

**接管日志呈现**：日志默认 `print` 到 stdout 并存入缓冲区。注册回调后，每条日志还会以
`LogEntry` 派发给你的壳（打印与缓冲保留，回调异常被隔离）：

```python
from platform_cli.logs import set_log_sink

set_log_sink(lambda entry: panel.append(entry.format()))  # 接管
# set_log_sink(None)                                      # 恢复默认
```

### 2.7 命令行入口

CLI 壳位于 [`platform_cli/cli/`](../platform_cli/cli/)，负责终端参数解析、帮助输出、动作分发与结果呈现；
仓库根的 [`main.py`](../main.py) 是控制台脚本 `platform-cli` 的入口。内核不感知终端呈现方式。

壳把解析到的参数交给内核，再由内核返回结果或抛出 `platform_cli.errors` 中的异常，由壳转成终端提示。
当前已实现的动作为 `GetUserInfo` / `DownloadUserInfo` / `DownloadVideo`（参数与示例见 [第 1 节](#1-命令行调用)）。

由于壳只做「取参数 → 调内核 → 呈现结果」，同一套内核能力也可以由其他壳（GUI、HTTP）复用，见 [`docs/architecture.md`](./architecture.md)。

### 2.8 新增接口（预留发布/删除/查看/搜索等）

新增平台能力时，业务逻辑进内核，终端呈现留在壳里，两边分开：

1. 在内核 `platform_cli/core/` 下实现业务模块，失败时抛 `platform_cli.errors` 中的结构化异常；
2. 需要上报进度时接收 `on_progress` 参数，并用 `emit_progress` 派发 `ProgressEvent`（参考 `core/bilibili/video.py`）；日志用 `platform_cli.logs.log()` 记录，壳侧会自动收到；
3. 在壳中为新动作做终端侧的参数与呈现接线（壳侧改动，不影响内核）；
4. 同步更新本文档与 [`docs/Platform.md`](./Platform.md)。

分层要求与依赖方向规则见 [`docs/architecture.md`](./architecture.md)。

### 2.9 旧导入路径兼容 shim

重构保留了全部旧导入路径，下列模块只做转发，行为与新内核一致：

| 旧路径 | 转发到 |
| --- | --- |
| `session.py` | `platform_cli.core.net` |
| `RunTimeConfig.py` | `platform_cli.logs`（另有已废弃的全局配置类，仅为兼容保留） |
| `bilibili/login.py` | `platform_cli.core.bilibili.login` |
| `bilibili/user.py` | `platform_cli.core.bilibili.user` |
| `bilibili/GetVideo.py` | `platform_cli.core.bilibili.video` |
| `cookiesZIP/cookiesTXT.py` | `platform_cli.core.cookies.txt` |
| `cookiesZIP/ZIP.py` | `platform_cli.core.cookies.zip` |

旧包里的 `OutputCookies()`、`cookiesTXT.main()`、`ZIP.main()` 等**交互式**接口也保留了，但它们读取 `RunTimeConfig` 全局状态并用 `input()` 询问，
仅供历史脚本使用；新代码请调用内核的纯函数并通过参数传入路径、cookies 与密码。旧路径不会新增能力。

---

## 3. 代理模式

代理模式常量定义在内核 `platform_cli/core/net.py` 的 `ProxyMode` 类（旧 [`session.py`](../session.py) 指向同一对象），
作用于共享会话 `platform_cli.core.net.session`（`--proxy` 参数、`platform_cli.set_proxy_mode()` 均设置它）：

| 模式 | 常量 | 行为 |
| --- | --- | --- |
| `auto`（默认） | `ProxyMode.AUTO` | 走代理池第一个代理；请求失败（连接错误/超时）自动 `switch_proxy` 换下一个并重试，全部代理失败则抛出异常；代理池为空则直连 |
| `auto_with_proxy` | `ProxyMode.AUTO_WITH_PROXY` | 有代理就走，没代理就不走（不自动切换） |
| `no_proxy` | `ProxyMode.NO_PROXY` | 禁用代理，直连 |

代理池来源：内核 `platform_cli/core/net.py` 的模块级 `proxy_pool` 列表（旧 `session.proxy_pool` 指向同一列表） + 环境变量 `PLATFORM_CLI_PROXIES`（空格/逗号/分号分隔）+ `HTTP(S)_PROXY`（自动去重；`trust_env=False`，不经系统代理）。可用 `session.add_proxy("http://127.0.0.1:7890")` 运行时追加。模式切换、代理切换都会打印日志。

```python
from platform_cli.core import net  # 新路径（推荐）
# import session as net                # 旧路径，等价

pool = net.session.proxy_pool  # 当前代理池（副本）
net.session.add_proxy("http://...")  # 追加代理
net.session.set_proxy_mode("no_proxy")  # 切换模式
net.session.current_proxy  # 当前代理 / None
```

`platform_cli.set_proxy_mode(mode)` 是上述 `net.session.set_proxy_mode(mode)` 的便捷转发。

---

## 4. 相关文档

- 平台总览：[`docs/Platform.md`](./Platform.md)
- 内核与壳的分层结构、依赖规则、事件与异常模型：[`docs/architecture.md`](./architecture.md)
- B 站 DASH m4s 接口（playurl）字段说明：[`docs/bilibili-mp4.md`](./bilibili-mp4.md)
- nav 接口字段含义对照表：[`docs/B站nav接口字段含义对照表.xlsx`](./B站nav接口字段含义对照表.xlsx)
- 主 README：[`README.md`](../README.md)
