# B站模块调用方式

> 本文档介绍如何调用 bilibili 平台提供的功能：**命令行（CLI）调用** 与 **代码（API）调用**。
> 「核心与壳分离」重构后，业务实现位于内核 [`platform_cli/core/bilibili/`](../platform_cli/core/bilibili/) 与
> [`platform_cli/core/cookies/`](../platform_cli/core/cookies/)。
> 旧包 `bilibili/`、`cookiesZIP/` 与根目录的 `main.py`、`session.py`、`RunTimeConfig.py` **均已删除**，
> 内核 API 全部为 snake_case，**没有兼容别名**。
> 分层结构与依赖规则见 [`docs/architecture.md`](./architecture.md)。

---

## 0. 先看这里：该用哪套 API

| 场景 | 推荐入口 |
| --- | --- |
| 命令行使用 | `platform-cli ...`（参数见 [第 1 节](#1-命令行调用)） |
| 交互式操作、边看提示边填参数 | `platform-cli`（不带参数，见 [第 1.6 节](#16-交互式壳repl)） |
| 脚本里完成一个动作（含进度回调与结构化返回） | 高层门面 [`platform_cli`](../platform_cli/__init__.py)（见 [2.1](#21-高层门面platform_cli)） |
| 需要自定义临时目录 / 显式指定 ffmpeg / 只调用其中一步 | 内核模块 [`platform_cli.core.bilibili.video`](../platform_cli/core/bilibili/video.py)（见 [2.4](#24-视频下载内核-apidownload_video)） |

门面与内核的 `download_video` 完全等价，按「少写 import」还是「就近控制」来选即可；
需要接管日志呈现时用 `platform_cli.logs.set_log_sink()`（见 [`docs/architecture.md`](./architecture.md#64-回调协议与安全派发)）。

---

## 1. 命令行调用

安装后（`pip install -e .`）即可使用控制台脚本 `platform-cli`，等价写法是 `python -m platform_cli`。
命令行的参数解析与终端呈现由壳 [`platform_cli/cli/`](../platform_cli/cli/) 负责：

```bash
platform-cli <platform> <--Action,-a> [--login,-l] [--output,-o] \
              [--format,-f {txt,zip}] [--zip-password,-p] \
              [--Download-log] [--proxy] [--url,-u] [--no-progress]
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
| `--output, -o` | `""` | 输出路径（`GetUserInfo` 传此参数会额外把用户信息写成 JSON；`DownloadUserInfo` 为导出路径；`DownloadVideo` 为合并后 mp4 的输出路径） |
| `--format, -f` | `""`（按 `txt` 处理） | `DownloadUserInfo` 的导出方式：`txt` = cookies.txt，`zip` = 自定义 ZIP（仅本软件可加载）。argparse 默认空串，处理器内回落到 `txt` |
| `--zip-password, -p` | `""` | `--format zip` 时的 ZIP 密码；留空表示不加密。仅在导出 ZIP 时生效 |
| `--Download-log` | `""` | 日志输出路径（原样使用）；未指定但 `-o` 非空时，日志统一落到 `log/<产物名>.log`，如 `-o out/video.mp4` → `log/video.log` |
| `--proxy` | `"auto"` | 代理模式：`auto` / `auto_with_proxy` / `no_proxy`（网络核心，见 [第 3 节](#3-代理模式)） |
| `--url, -u` | `""` | 目标链接（`DownloadVideo` 必填：BVID/视频链接） |
| `--no-progress` | 关闭 | 不显示进度条，只输出阶段信息（适合日志 / CI） |
| `--help, -h` | — | 打印帮助并退出 |
| `--version, -v` | — | 打印版本 `0.0.1` 并退出 |

> 版本号仍为 `0.0.1`，`argparse` 的 `prog` 仍为 `plarform`（历史拼写，为不打断既有脚本的输出解析而保留）。

### 1.4 退出码

壳把内核异常映射为进程退出码，脚本可据此分支处理：

| 退出码 | 含义 | 典型原因 |
| --- | --- | --- |
| `0` | 成功 | — |
| `1` | 执行失败 | `DownloadError` / `MergeError`、未知动作 |
| `2` | 参数用法错误 | `InputError`、缺少必填参数 |
| `3` | 缺少依赖 | `DependencyError`（如未安装 ffmpeg） |
| `4` | 未登录 / 鉴权失败 | 动作需要 cookies 但未提供 `-l` |

### 1.5 示例

```bash
# 查看用户信息（无需 url）
platform-cli bilibili -a GetUserInfo -l cookies.txt

# 查看用户信息并把结果 JSON 写到文件
platform-cli bilibili -a GetUserInfo -l cookies.txt -o user_info.json

# 携带 cookies 字典（JSON 字符串）
platform-cli bilibili -a GetUserInfo -l '{"SESSDATA":"xxx"}'

# 导出 cookies.txt（默认 --format txt）
platform-cli bilibili -a DownloadUserInfo -l cookies.txt -o out/cookies.txt

# 导出加密 ZIP
platform-cli bilibili -a DownloadUserInfo -l cookies.txt -o out/cookies.zip -f zip -p 你的密码

# 下载视频（BVID，直链走共享会话；m4s 自动合并为 mp4）
platform-cli bilibili -a DownloadVideo -u BV1Bu1jzgEaS -o out/video.mp4

# 指定不走代理
platform-cli bilibili -a GetUserInfo -l cookies.txt --proxy no_proxy

# 等价写法：用模块入口启动
python -m platform_cli bilibili -a DownloadVideo -u BV1Bu1jzgEaS -o out/video.mp4
```

> **说明**：`url` 是可选选项 `--url/-u`，不是位置参数，请用 `-u` 传链接。`DownloadVideo` 需要 `-u`；
> `GetUserInfo` / `DownloadUserInfo` 无需传。`--proxy` 会设置共享会话（`platform_cli.core.net.session`）的代理模式，
> 命令行调用与代码调用用的是同一个会话。若有播放限制，`DownloadVideo` 会优先解析可访问的最高清晰度 DASH m4s 流
> （登录可解锁 720P 及以上）。

### 1.6 交互式壳（REPL）

不带任何参数运行即进入交互式壳，可用 `platform-cli`、`python -m platform_cli` 或 `python -m platform_cli.repl` 启动：

```text
\>>> ls
bilibili/
\>>> cd bilibili
\bilibili>>> ls
GetUserInfo
DownloadUserInfo
DownloadVideo
\bilibili>>> DownloadVideo
视频链接(BV号或URL):BV1Bu1jzgEaS
输出文件(如 out/video.mp4):out/video.mp4
已输出: out/video.mp4
```

交互式壳与命令行壳**共用同一份动作注册表与参数规格**：

- 动作需要哪些输入、该怎么问，由 `ACTION_PARAMS` 声明（见 [`docs/architecture.md`](./architecture.md#4-声明式参数规格-action_params)）；
- `kind="choice"` 的参数（如 `DownloadUserInfo` 的导出方式）会列出编号与中文说明让用户选择，非法输入重新询问；
- `kind="secret"` 的参数（如 ZIP 密码）用 `getpass` 读取，输入不回显、日志中也不出现明文。

追问只发生在**必要**的时候：必填项一定问；带 `when` 条件的可选项仅在条件成立时问
（`DownloadUserInfo` 选了 `txt` 就完全不问密码）；其余可选项一律不打扰。
登录身份由交互式壳自己的 `login` 命令统一管理，因此 `login` **不会**在每个动作里被重复追问。

内置命令：`help` / `?`、`ls` / `dir`、`pwd`、`cd <目录>`、`login [凭证]`、`proxy [模式]`、`progress on|off`、`clear`、`exit` / `quit` / `q`。
也可以省略 `cd` 直接写 `bilibili/DownloadVideo`；动作名大小写不敏感。

### 1.7 与代码调用的关系

命令行只是内核的一层壳：`GetUserInfo` / `DownloadUserInfo` / `DownloadVideo` 三个 Action 分别调用内核的
`platform_cli.core.bilibili.user.get_user_info`、`platform_cli.core.cookies` 的导出函数、`platform_cli.core.bilibili.video` 的下载函数。
因此命令行能做的事，代码里都能做；反过来，代码调用还能拿到进度回调与结构化返回值（见 [第 2 节](#2-代码调用)）。

---

## 2. 代码调用

内核提供两级入口：**高层门面** `platform_cli`（一个动作一个函数）与**模块级 API** `platform_cli.core.*`（细粒度控制）。
本章先讲门面，再讲各模块。

### 2.1 高层门面：`platform_cli`

门面把内核各模块的细碎调用组合成「一个动作一个函数」，供 GUI / HTTP / 第三方脚本直接使用。
导入 `platform_cli` 即可，无需关心 `core` 下的模块划分：

```python
import platform_cli

# 1) 网络：设置代理模式（影响共享会话，见 3. 代理模式）
platform_cli.set_proxy_mode("no_proxy")  # auto / auto_with_proxy / no_proxy

# 2) 登录：自动识别 cookies.txt / json / zip / har / dict / JSON 字符串
cookies = platform_cli.login("cookies.txt")  # 失败返回 {}
# cookies = platform_cli.login("cookies.zip", "密码")
# cookies = platform_cli.login({"SESSDATA": "xxx"})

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
| `login(source, password=None)` | 自动识别凭证并登录，`source` 可为路径 / dict / JSON 文本 | cookies 字典；失败 `{}` |
| `auth(cookies=None)` | 校验登录态并拉取 nav 接口数据 | `dict`；失败 `("Error", 说明)` |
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

### 2.2 登录：`platform_cli.core.bilibili.login`

统一入口是 `auto(file, password=None)`，根据输入自动分派到具体登录方式：

| 函数 | 说明 | 返回 |
| --- | --- | --- |
| `auto(file, password=None)` | `file` 为 str（按后缀自动分派）或 dict | cookies dict；失败 `{}` |
| `use()` | 把共享会话的 `Referer` 重置为 `https://www.bilibili.com`（切回主站时需要） | `None` |
| `auth(cookies=None)` | 用 cookies 拉取用户信息（nav 接口） | `dict` / `("Error", 消息)` |
| `login_from_cookies_file(file)` | Netscape 格式 `cookies.txt` | cookies dict / `{}` |
| `login_from_json(file)` | JSON 文件（cookies 字典） | cookies dict / `{}` |
| `login_from_cookies_dist(cookies)` | 直接传 cookies 字典（校验有效性） | cookies dict / `{}` |
| `login_from_zip(file, password=None)` | 自定义 ZIP（`cookies.txt` + `cookies.salt` + `cookies.mac`），`password` 为该 ZIP 的密码 | cookies dict / `{}` |
| `login_from_har(file)` | HAR 导出文件（`log.entries[].request.cookies` / Cookie 头 / Set-Cookie） | cookies dict / `{}` |

```python
from platform_cli.core.bilibili import login

cookies = login.auto("cookies.txt")  # 从文件登录
# cookies = login.auto("cookies.zip")          # 从自定义 ZIP 登录（无密码）
# cookies = login.auto("cookies.zip", "xxx")   # 从自定义 ZIP 登录（ZIP 已设密码）
# cookies = login.auto("capture.har")          # 从 HAR 导出登录
# cookies = login.auto({"SESSDATA": "xxx"})    # 直接传字典
if cookies:
    info = login.auth(cookies)  # 校验并拉取用户信息
    print(info)
```

> 门面版等价写法：`platform_cli.login("cookies.txt")`（见 [2.1](#21-高层门面platform_cli)）。

#### 自定义 ZIP 格式说明

`platform_cli.core.cookies.export_zip()`（命令行对应 `-a DownloadUserInfo -f zip`）导出的 ZIP 内含 4 个文件：

| 文件 | 内容 |
| --- | --- |
| `platfrom-CLI.json` | 打包清单（JSON）：`{"name": "platform-CLI", "zip_format_version": "1.0.0"}`，标识 CLI ZIP 打包格式版本，读取侧据此判断兼容性 |
| `cookies.txt` | cookies 本体（Mozilla/Netscape 格式） |
| `cookies.salt` | 校验盐（随机 16 字节 hex） |
| `cookies.mac` | 校验文件：`HMAC-SHA256(salt, cookies.txt内容)` 的 hex 摘要 |

导入时 `login_from_zip` 会先做 mac 校验（防篡改），再提取 cookies 并走 `auth` 校验。
ZIP 密码由调用方自行设置：命令行用 `--zip-password/-p`（留空即不加密），代码调用用 `export_zip(..., password=...)`。
设置了密码的 ZIP 为传统 PKWARE 加密（标准库 zipfile 原生可读），读取端 `login_from_zip(file, password=...)` 会自动用该密码解密；未设密码则为明文 ZIP，直接读取。

### 2.3 用户信息：`platform_cli.core.bilibili.user`

对 nav 接口（`auth()` 返回的 JSON）做结构化整理，字段含义与 [`docs/B站nav接口字段含义对照表.xlsx`](./B站nav接口字段含义对照表.xlsx) 一致（10 类 46+ 字段）。

| 函数/属性 | 说明 |
| --- | --- |
| `get_user_info(cookies)` | 用 cookies 拉取并校验用户信息：返回 `UserInfo`；HTTP 错误 / `code!=0` / 未登录 / 缺 data 均返回 `None` |
| `UserInfo.to_dict()` | 按类别分组的可序列化字典（`{"账号": {"mid": ..., ...}, ...}`） |
| `UserInfo.to_flat_dict()` | 扁平字典（字段路径 -> 值） |
| `UserInfo.uname / mid / face / level / money / vip_status / ...` | 便捷属性 |
| `NAV_FIELDS` | 类别 -> [(字段路径, 含义说明)] 的字段对照常量（来自 xlsx） |

```python
from platform_cli.core.bilibili import user

info = user.get_user_info({"SESSDATA": "xxx"})  # 未登录/失败返回 None
if info:
    print(info.to_dict()["账号"]["uname"])
    print(info)  # 人类可读的分组中文文本
```

### 2.4 视频下载内核 API：`download_video`

这是视频下载的**推荐**入口，位于 [`platform_cli/core/bilibili/video.py`](../platform_cli/core/bilibili/video.py)。
它**抛出结构化异常**并返回 `DownloadResult`，且支持进度回调，供 GUI / HTTP 等非 CLI 调用方使用。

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
| `get_m4s_file_url_candidates(bvid, cookies=None)` | 返回 `(视频候选 URL 列表, 音频候选 URL 列表)`，主地址在首位、`backupUrl` 依次备选；失败时对应为空列表 |
| `get_m4s_file_url(bvid, cookies=None)` | 返回 `(视频m4s URL, 音频m4s URL)`，即上者的首个地址；失败时对应为 `""` |
| `download_m4s_file(url, output, cookies=None, fallback_urls=None, on_progress=None, stream="")` | 流式下载单个 m4s；主地址失败时依次尝试 `fallback_urls`；返回写入字节数，全部失败抛底层异常 |
| `download_m4s(url, path, *, cookies=None, fallback_urls=None, on_progress=None, stream="")` | 上者的结构化封装，返回 `DownloadResult`；全部候选失败时抛 `DownloadError` |
| `find_ffmpeg(extra_dirs=None)` | 定位 ffmpeg：先查给定目录（含其 `bin/` 子目录），再查系统 `PATH`；找不到返回 `None` |
| `merge_file(output, filelist, ffmpeg=None, extra_dirs=None)` | 用 ffmpeg 合并分片，返回输出路径；ffmpeg 缺失或执行出错抛 `MergeError` |
| `download_video(...)` | 一键「取流 → 下载 → 合并」，返回 `DownloadResult`，见 [2.4](#24-视频下载内核-apidownload_video) |

```python
from platform_cli.core.bilibili.video import (
    download_m4s,
    get_m4s_file_url_candidates,
    merge_file,
    resolve_bvid,
)

bvid = resolve_bvid("https://www.bilibili.com/video/BV1Bu1jzgEaS/")
video_urls, audio_urls = get_m4s_file_url_candidates(bvid)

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

> **已删除的旧接口**：`video.main()` 与 `video.MergeFile()` 随兼容层一并移除。
> 前者是只能记日志、无法区分失败原因的旧一键流程，请改用 `download_video()`；
> 后者是吞掉异常、没有返回值的包装，请改用 `merge_file()`（失败抛 `MergeError`）。

### 2.6 网络会话：共享会话

网络内核位于 [`platform_cli/core/net.py`](../platform_cli/core/net.py)：`Session` 类（继承 `requests.Session`）+ 模块级共享实例 `session`。
`platform_cli.core.bilibili.login` 与 `platform_cli.core.bilibili.video` 里的 `session` **都是同一个共享会话**，所有 B 站请求都走它。

```python
from platform_cli.core import net

net.session.set_proxy_mode(net.ProxyMode.NO_PROXY)  # 例：不走代理
```

- 代理池配置：环境变量 `PLATFORM_CLI_PROXIES`（空格/逗号/分号分隔多个代理），或在 `platform_cli/core/net.py` 的 `proxy_pool` 列表中直接追加。
- 各平台"跨域"请求头（如 bilibili 的 `Referer`）挂在共享会话实例的 `headers` 上；`login.use()` 会把 `Referer` 重置为 `https://www.bilibili.com`。

**接管日志呈现**：日志默认 `print` 到 stdout 并存入缓冲区。注册回调后，每条日志还会以
`LogEntry` 派发给你的壳（打印与缓冲保留，回调异常被隔离）：

```python
from platform_cli.logs import set_log_sink

set_log_sink(lambda entry: panel.append(entry.format()))  # 接管
# set_log_sink(None)                                      # 恢复默认
```

### 2.7 命令行壳与交互式壳

两个壳都位于内核之上，彼此平级、互不依赖：

| 壳 | 位置 | 形态 |
| --- | --- | --- |
| 命令行壳 | [`platform_cli/cli/`](../platform_cli/cli/) | `argparse` 解析 argv，非交互，一次性执行后退出 |
| 交互式壳 | [`platform_cli/repl/`](../platform_cli/repl/) | 读-求值循环，目录式导航 + 动作直呼 + 按规格追问参数 |

壳把解析到的参数交给内核，再由内核返回结果或抛出 `platform_cli.errors` 中的异常，由壳转成终端提示。
当前已实现的动作为 `GetUserInfo` / `DownloadUserInfo` / `DownloadVideo`（参数与示例见 [第 1 节](#1-命令行调用)）。

由于壳只做「取参数 → 调内核 → 呈现结果」，同一套内核能力也可以由其他壳（GUI、HTTP）复用，见 [`docs/architecture.md`](./architecture.md)。

### 2.8 新增接口（预留发布/删除/查看/搜索等）

新增平台能力时，业务逻辑进内核，终端呈现留在壳里，两边分开：

1. 在内核 `platform_cli/core/` 下实现业务模块，失败时抛 `platform_cli.errors` 中的结构化异常；
2. 需要上报进度时接收 `on_progress` 参数，并用 `emit_progress` 派发 `ProgressEvent`（参考 `core/bilibili/video.py`）；日志用 `platform_cli.logs.log()` 记录，壳侧会自动收到；
3. 在 `platform_cli/cli/actions.py` 登记动作：写处理函数 → 加入 `ACTIONS` → 在 `ACTION_PARAMS` 声明参数规格
   （`kind` / `choices` / `default`），两个壳会自动同步，无需分别改；
4. 同步更新本文档与 [`docs/Platform.md`](./Platform.md)。

分层要求、`ActionParam` 字段说明与扩展步骤见 [`docs/architecture.md`](./architecture.md)。

---

## 3. 代理模式

代理模式常量定义在内核 `platform_cli/core/net.py` 的 `ProxyMode` 类，
作用于共享会话 `platform_cli.core.net.session`（`--proxy` 参数、`platform_cli.set_proxy_mode()` 均设置它）：

| 模式 | 常量 | 行为 |
| --- | --- | --- |
| `auto`（默认） | `ProxyMode.AUTO` | 走代理池第一个代理；请求失败（连接错误/超时）自动 `switch_proxy` 换下一个并重试，全部代理失败则抛出异常；代理池为空则直连 |
| `auto_with_proxy` | `ProxyMode.AUTO_WITH_PROXY` | 有代理就走，没代理就不走（不自动切换） |
| `no_proxy` | `ProxyMode.NO_PROXY` | 禁用代理，直连 |

代理池来源：内核 `platform_cli/core/net.py` 的模块级 `proxy_pool` 列表 + 环境变量 `PLATFORM_CLI_PROXIES`（空格/逗号/分号分隔）+ `HTTP(S)_PROXY`（自动去重；`trust_env=False`，不经系统代理）。可用 `session.add_proxy("http://127.0.0.1:7890")` 运行时追加。模式切换、代理切换都会打印日志。

```python
from platform_cli.core import net

pool = net.session.proxy_pool  # 当前代理池（副本）
net.session.add_proxy("http://...")  # 追加代理
net.session.set_proxy_mode("no_proxy")  # 切换模式
net.session.current_proxy  # 当前代理 / None
```

`platform_cli.set_proxy_mode(mode)` 是上述 `net.session.set_proxy_mode(mode)` 的便捷转发。

---

## 4. 相关文档

- 平台总览：[`docs/Platform.md`](./Platform.md)
- 内核与壳的分层结构、依赖规则、`ACTION_PARAMS`、事件与异常模型：[`docs/architecture.md`](./architecture.md)
- B 站 DASH m4s 接口（playurl）字段说明：[`docs/bilibili-mp4.md`](./bilibili-mp4.md)
- nav 接口字段含义对照表：[`docs/B站nav接口字段含义对照表.xlsx`](./B站nav接口字段含义对照表.xlsx)
- 主 README：[`README.md`](../README.md)
