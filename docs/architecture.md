# 架构说明：内核与壳的分层

> 本文档说明 Platform-CLI 在「核心与壳分离」重构后的分层结构、依赖规则、事件与异常模型，以及如何基于内核扩展新的壳。
> 对应源码：[`platform_cli/`](../platform_cli/)、[`platform_cli/cli/`](../platform_cli/cli/)。

---

## 1. 为什么分层

早期版本把业务逻辑、参数解析、终端打印混在同一个入口里，导致：

- 想接入 GUI、HTTP 服务或第三方脚本时，只能复用命令行进程，无法直接调用业务逻辑；
- 进度、日志、错误提示的呈现方式被写死在业务代码中；
- 单元测试必须绕过 `argparse` 与 `input()`。

重构把**做什么**（内核）与**怎么展示**（壳）分开：内核只处理平台接口与数据，壳只处理输入解析与呈现。

## 2. 分层结构

```text
壳（终端交互层）            platform_cli/cli/  命令行壳
  main.py                   参数解析、帮助输出、动作分发
  actions.py                平台动作注册表、参数规格与各动作的终端实现
  output.py                 stdout / stderr 输出
  progress.py               终端进度条渲染
                            platform_cli/repl/ 交互式壳
  entry.py                  进程入口（无参数进交互，有参数转交命令行壳）
  session.py                命令循环、虚拟目录导航、参数询问
  （仓库根 main.py 为控制台脚本入口）
        │
        │  依赖方向：只允许壳 → 内核，禁止反向
        ▼
内核（业务层）              platform_cli/
  __init__.py               高层门面（一个动作一个函数）
  events.py                 事件模型与回调协议
  errors.py                 结构化异常层级
  logs.py                   日志缓冲区
  core/net.py               代理会话
  core/bilibili/            login.py / user.py / video.py
  core/cookies/             txt.py / zip.py
        │
        ▼
兼容层（shim）              session.py / RunTimeConfig.py /
                            bilibili/ / cookiesZIP/
  只转发到内核，保持旧导入路径可用
```

各模块职责：

| 模块 | 职责 |
| --- | --- |
| `platform_cli/__init__.py` | 高层门面。把内核各模块的细碎调用组合成「一个动作一个函数」，供 GUI / HTTP / 脚本直接调用 |
| `platform_cli/events.py` | 事件与回调协议。定义内核向外界上报状态的唯一通道 |
| `platform_cli/errors.py` | 异常层级。内核用具体子类表达失败阶段 |
| `platform_cli/logs.py` | 日志缓冲区。内核只写入缓冲，落盘与否由壳决定 |
| `platform_cli/core/net.py` | 网络内核。带代理池管理、失败自动切换代理的共享 `Session` |
| `platform_cli/core/bilibili/login.py` | 登录。自动识别 cookies.txt / json / zip / har / dict |
| `platform_cli/core/bilibili/user.py` | 用户信息。把 nav 接口返回整理成 `UserInfo` |
| `platform_cli/core/bilibili/video.py` | 视频。DASH m4s 取流、下载、ffmpeg 合并 |
| `platform_cli/core/cookies/txt.py` | cookies 文本导出（Mozilla/Netscape） |
| `platform_cli/core/cookies/zip.py` | cookies ZIP 导出（含可选传统 PKWARE 加密） |

### 两个壳

壳可以有多个，彼此平级、互不依赖，都只向下依赖内核：

| 壳 | 位置 | 形态 |
| --- | --- | --- |
| 命令行壳 | `platform_cli/cli/` | `argparse` 解析 argv，一次性执行后退出 |
| 交互式壳 | `platform_cli/repl/` | 读-求值循环，目录式导航 + 动作直呼 + 参数询问 |

两者共用 `actions.py`（动作注册表 `ACTIONS`、参数规格 `ACTION_PARAMS`）、
`output.py` 与 `progress.py`，并且**交互式壳不重复实现业务分发**：

- 参数规格 `ACTION_PARAMS` / `params_for()` 声明「某动作需要哪些输入、该怎么问」，
  交互式壳据此追问，命令行壳也可用同一份数据做必填校验；
- 动作执行复用 `apply_args()` + `bilibili_use()`，因此提示文案、退出码、
  日志落盘规则与命令行壳天然一致。

`platform_cli/repl/__init__.py` 只做导出，**导入时不得启动循环**；
进入交互请调用 `platform_cli.repl.main()` 或 `python -m platform_cli.repl`。

## 3. 依赖规则

分层能否维持，取决于下面这几条约束是否被遵守：

1. **单向依赖**：壳可以依赖内核，内核不得依赖壳。`platform_cli/core/` 与内核模块中不得出现 `import platform_cli.cli`。
2. **内核不依赖终端设施**：内核里不出现 `argparse`、`input()`、`sys.argv`、`print()` 呈现逻辑。
3. **内核不依赖全局可变配置**：路径、cookies、密码等全部由调用方显式传参。`RunTimeConfig` 仅为兼容旧脚本保留，内核不引用它。
4. **失败用异常表达**：内核对外 API 抛出 `platform_cli.errors` 中的结构化异常，由壳决定提示文案与退出码。保留旧「记录日志并返回」行为的兼容函数已显式区分命名（如 `MergeFile` 与 `merge_file`）。
5. **兼容 shim 只转发**：`session.py`、`RunTimeConfig.py`、`bilibili/`、`cookiesZIP/` 只做转发与旧接口保留，新逻辑一律写进内核。

> 注：`platform_cli/logs.py` 的 `log()` 默认仍会 `print` 一行到 stdout 以保持既有命令行观感。
> 壳若要接管日志呈现，调用一次 `platform_cli.logs.set_log_sink(callback)` 注册
> `LogCallback` 即可：此后每条日志都会构造 `LogEntry(level, message, time)` 派发给回调
> （打印与缓冲区写入保留，回调异常被 `emit_log` 隔离）。传 `None` 恢复默认行为。

## 4. 两种调用入口

### 4.1 高层门面：`platform_cli`

适合「只想完成一个动作」的调用方。函数直接返回结果：

```python
import platform_cli

platform_cli.set_proxy_mode("no_proxy")

cookies = platform_cli.login_auto("cookies.txt")  # 失败返回 {}
info = platform_cli.get_user_info(cookies)  # 失败返回 None
result = platform_cli.download_video(  # 返回 DownloadResult
    "BV1Bu1jzgEaS", "out/video.mp4", cookies=cookies
)
platform_cli.export_cookies_txt("out/cookies.txt", cookies)
```

门面还导出了 `LogEntry`、`ProgressEvent`、`DownloadResult`、`ProxyMode` 等类型，以及 `build_zip`、`export_zip`、`manifest_json`、`to_mozilla_text`、`write_txt` 等 cookies 导出函数。

> 门面版的 `download_video()` 与下节模块级 API **完全等价**：参数同名同义、`on_progress` 原样透传、
> 同样返回 `DownloadResult`、同样抛 `InputError` / `DownloadError` / `MergeError`。
> 两者任选其一即可；门面版只是少写 import，细粒度场景直接用模块级更直观。

### 4.2 模块级 API：`platform_cli.core`

适合需要更细粒度控制（自定义临时目录、显式指定 ffmpeg 搜索目录、只调用其中一步）的调用方：

```python
from platform_cli.core.bilibili.video import download_video
from platform_cli.events import ProgressEvent


def on_progress(event: ProgressEvent) -> None:
    print(event.phase, event.stream, event.percent)


result = download_video(
    "BV1Bu1jzgEaS",
    "out/video.mp4",
    on_progress=on_progress,
    keep_temp=False,
)
print(result.output_path, result.bytes_written, result.elapsed)
```

## 5. 事件模型

`platform_cli/events.py` 定义内核向外界上报状态的唯一通道。内核不关心谁消费这些事件，壳只需实现回调。

### 5.1 `ProgressEvent`

一次进度上报。字段均为只读（`dataclass(frozen=True)`）：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `phase` | `Literal["resolving", "downloading", "merging", "done"]` | 阶段 |
| `stream` | `Literal["video", "audio", "merge", ""]` | 所属流；阶段级事件为空 |
| `current` | `int` | 已完成量（下载阶段为字节数） |
| `total` | `int \| None` | 总量（下载阶段为 Content-Length；未知时 `None`） |
| `percent` | `float \| None` | 百分比 0~100；无法计算时 `None` |
| `message` | `str` | 附加说明 |

用 `ProgressEvent.make(...)` 构造可自动计算百分比（`total` 为 `None` 或 0 时 `percent` 为 `None`）：

```python
from platform_cli.events import ProgressEvent

event = ProgressEvent.make("downloading", stream="video", current=25, total=100)
print(event.percent)  # 25.0
```

### 5.2 `LogEntry`

一条结构化日志：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `level` | `str` | 级别（`INFO` / `WARN` / `Error` 等，原样透传） |
| `message` | `str` | 日志内容 |
| `time` | `float` | 事件时间戳（秒） |

`LogEntry.format()` 返回与既有日志文件一致的 `[时间] [级别] 内容` 行。

### 5.3 `DownloadResult`

下载结果，便于非 CLI 调用方直接取用：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `output_path` | `str` | 合并后的输出文件路径 |
| `temp_dir` | `str` | 临时目录（保存 m4s 分片） |
| `streams` | `dict[str, str]` | 各流的分片路径，如 `{"video": ..., "audio": ...}` |
| `elapsed` | `float` | 耗时（秒） |
| `bytes_written` | `int` | 下载总字节数（Content-Length 可知部分之和） |

`DownloadResult.to_dict()` 转为可序列化字典，便于写 JSON 或走 HTTP 响应。

### 5.4 回调协议与安全派发

```python
from collections.abc import Callable
from platform_cli.events import LogEntry, ProgressEvent

ProgressCallback = Callable[[ProgressEvent], None]
LogCallback = Callable[[LogEntry], None]
```

内核通过 `emit_progress(callback, event)` 与 `emit_log(callback, entry)` 派发事件。这两个函数会**隔离回调异常**——壳的渲染问题不应该杀死下载任务。

```python
from platform_cli.events import ProgressEvent, emit_progress


def on_progress(event: ProgressEvent) -> None: ...


emit_progress(on_progress, ProgressEvent.make("resolving"))
```

`ProgressCallback` 与 `LogCallback` 均已接入实际链路：

- **进度**：`download_video` / `download_m4s` 通过 `on_progress` 参数上报，见 [`docs/bilibili.md`](./bilibili.md)。
- **日志**：`platform_cli.logs.set_log_sink(callback)` 注册回调后，`log()` 每写一条就构造
  `LogEntry(level, message, time)` 并 `emit_log` 派发（打印与缓冲区写入保留）。传 `None` 取消注册。

```python
from platform_cli.events import LogEntry
from platform_cli.logs import set_log_sink


def on_log(entry: LogEntry) -> None:
    panel.append(entry.format())


set_log_sink(on_log)  # 接管
set_log_sink(None)  # 恢复默认（仅 print + 缓冲）
```

## 6. 错误层级

`platform_cli/errors.py` 定义内核异常体系。壳统一捕获 `CoreError` 并转成用户可读消息与退出码；内核内部用具体子类表达失败阶段。

```text
Exception
└── CoreError                    内核异常基类（message / cause）
    ├── InputError               调用方输入非法（如无法识别 BV 号、缺少必填参数）
    ├── AuthError                登录 / 鉴权失败（cookies 缺失、过期、未登录）
    ├── ApiError                 平台接口返回错误（业务 code 非 0、响应结构异常）
    ├── DownloadError            媒体流下载失败（额外带 stage 字段）
    ├── MergeError               音视频合并失败（ffmpeg 缺失或执行出错）
    ├── ExportError              cookies 导出失败（写文件 / ZIP 打包出错）
    └── DependencyError          缺少外部依赖（如 ffmpeg）
```

`CoreError` 含两个属性：

- `message`：用户可读的错误说明，`str(exc)` 返回它（为空时回落到类名）。
- `cause`：底层原始异常（如有），便于日志排查。

`DownloadError` 额外带 `stage`，表示失败阶段（如 `video` / `audio` / `resolving`）。

当前已在内核中实际抛出的异常为 `InputError`、`DownloadError`、`MergeError`；其余子类已定义，供后续业务接入时使用。

```python
from platform_cli.errors import CoreError
from platform_cli.core.bilibili.video import download_video

try:
    download_video("not-a-bvid", "out/video.mp4")
except CoreError as exc:
    print(f"下载失败: {exc}")  # 这里是 InputError
```

## 7. 扩展新的壳

壳的最小职责是：**解析输入 → 调用内核 → 呈现事件与结果**。以新增一个 GUI 壳为例：

1. **实现回调**：把内核事件映射到自己的界面。

   ```python
   from platform_cli.events import LogEntry, ProgressEvent
   from platform_cli.logs import set_log_sink


   def on_progress(event: ProgressEvent) -> None:
       # 例：更新进度条
       progress_bar.set(event.percent or 0)
       status_label.setText(f"{event.phase} {event.stream}")


   def on_log(entry: LogEntry) -> None:
       log_panel.append(entry.format())


   set_log_sink(on_log)  # 注册日志回调；传 None 可恢复默认
   ```

   进度回调通过 `download_video(..., on_progress=on_progress)` 传入；日志回调通过
   `set_log_sink()` 全局注册，注册后每条 `log()` 都会派发。

2. **调用内核 API**：`platform_cli.download_video` 与 `platform_cli.core.bilibili.video.download_video` 等价，任选其一。

3. **捕获结构化异常**：按 `CoreError` 子类分别给出提示与处理方式，不要解析异常文本：

   ```python
   from platform_cli.errors import CoreError, InputError, MergeError

   try:
       result = download_video(url, out, on_progress=on_progress)
   except InputError as exc:
       show_error(f"链接无法识别: {exc}")
   except MergeError as exc:
       show_error(f"合并失败，请检查 ffmpeg: {exc}")
   except CoreError as exc:
       show_error(str(exc))
   ```

4. **配置网络**：在启动时调用一次 `platform_cli.set_proxy_mode(...)`，或对 `platform_cli.core.net.session` 直接操作。

5. **处理日志落盘**：内核只写入 `platform_cli/logs.py` 的缓冲区，何时、写到哪个文件由壳决定：

   ```python
   from platform_cli.logs import entries

   with open("run.log", "w", encoding="utf-8") as f:
       f.writelines("\n".join(entries()))
   ```

   实时呈现则用第 1 步的 `set_log_sink()`；两者可同时使用（回调负责界面，缓冲区负责落盘）。

6. **不要修改内核来适配壳**。如果发现内核缺少某项能力，正确做法是给内核加「中性的参数或事件」，而不是让内核 `import` 你的壳。

> 现成的参考实现：`platform_cli/repl/` 是本项目的第二个壳。它没有复制一套分发逻辑，
> 而是复用 `ACTIONS` / `ACTION_PARAMS` / `apply_args()` / `bilibili_use()`，
> 只额外实现了「命令循环 + 虚拟目录导航 + 参数追问」。新增壳时可照此模式，
> 避免让每个壳各自维护一份动作列表。

### 新增平台适配

新平台的业务逻辑放在 `platform_cli/core/<platform>/`，与 `bilibili` 平级：

1. 在 `platform_cli/core/<platform>/` 下实现登录、数据获取等模块，失败时抛 `platform_cli.errors` 中的异常。
2. 需要上报进度时，接收 `on_progress` 参数并用 `emit_progress` 派发 `ProgressEvent`。
3. 在壳的动作注册表 `platform_cli/cli/actions.py` 中登记该平台的动作（壳侧改动，不影响内核）。
4. 同步更新 [`docs/Platform.md`](./Platform.md) 与平台专属文档。

## 8. 测试组织

测试按内核模块路径组织，便于定位：

```text
tests/
├── core/
│   ├── test_net.py                    网络会话与代理模式
│   └── bilibili/
│       ├── test_login.py              登录
│       ├── test_user.py               用户信息
│       ├── test_video.py              视频取流与合并
│       └── test_download_progress.py  进度事件、回调隔离、结构化异常
├── cli/                               壳侧测试（参数解析、进度渲染）
└── cookiesZIP/                        旧导出接口测试
```

涉及网络的内核改动，请用替身对象（如伪造响应）覆盖，保证默认测试可离线运行。

## 9. 相关文档

- 平台总览：[`docs/Platform.md`](./Platform.md)
- B 站 CLI 与内核 API 用法：[`docs/bilibili.md`](./bilibili.md)
- B 站 DASH m4s 接口字段说明：[`docs/bilibili-mp4.md`](./bilibili-mp4.md)
- 贡献指南（含目录结构与依赖方向规则）：[`CONTRIBUTING.md`](../CONTRIBUTING.md)
- 主 README：[`README.md`](../README.md)
