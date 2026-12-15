# 架构说明：内核与壳的分层

> 本文档说明 Platform-CLI 在「核心与壳分离」重构后的分层结构、依赖规则、声明式参数规格、事件与异常模型，
> 以及如何基于内核扩展新的壳或新的平台。
> 对应源码：[`platform_cli/`](../platform_cli/)、[`platform_cli/cli/`](../platform_cli/cli/)、[`platform_cli/repl/`](../platform_cli/repl/)。

---

## 1. 为什么分层

早期版本把业务逻辑、参数解析、终端打印混在同一个入口里，导致：

- 想接入 GUI、HTTP 服务或第三方脚本时，只能复用命令行进程，无法直接调用业务逻辑；
- 进度、日志、错误提示的呈现方式被写死在业务代码中；
- 单元测试必须绕过 `argparse` 与 `input()`。

重构把**做什么**（内核）与**怎么展示**（壳）分开：内核只处理平台接口与数据，壳只处理输入解析与呈现。

重构同时**移除了全部兼容层**：旧入口 `main.py`、`session.py`、`RunTimeConfig.py` 与旧包 `bilibili/`、`cookiesZIP/`
都已删除，内核里也没有 CamelCase 别名。同一个能力只有一处实现、一个名字。

## 2. 分层结构

```text
+-------------------------------------------------------------------+
|  壳（终端交互层，二者平级，互不依赖）                             |
+-------------------------------------------------------------------+
|  platform_cli/cli/     命令行壳：argparse 解析 argv，执行后退出   |
|    main.py            参数解析、帮助输出、动作分发、日志落盘      |
|    actions.py         动作注册表 ACTIONS、参数规格 ACTION_PARAMS  |
|    output.py          stdout / stderr 输出                        |
|    progress.py        终端进度条渲染                              |
+-------------------------------------------------------------------+
|  platform_cli/repl/    交互式壳：读-求值循环、目录式导航          |
|    entry.py           进程入口（无参数进交互，有参数转交命令行壳）|
|    session.py         命令循环、虚拟目录、按规格追问参数          |
+-------------------------------------------------------------------+
                          |
                          |  依赖方向：只允许壳 -> 内核，禁止反向
                          v
+-------------------------------------------------------------------+
|  内核（业务层）  platform_cli/                                    |
|    __init__.py        高层门面（一个动作一个函数）                |
|    events.py          事件模型与回调协议                          |
|    errors.py          结构化异常层级                              |
|    logs.py            日志缓冲区                                  |
|    __main__.py        模块入口（python -m platform_cli）          |
|    core/net.py        代理会话                                    |
|    core/bilibili/     login.py / user.py / video.py               |
|    core/cookies/      txt.py / zip.py                             |
+-------------------------------------------------------------------+
```

各模块职责：

| 模块 | 职责 |
| --- | --- |
| `platform_cli/__init__.py` | 高层门面。把内核各模块的细碎调用组合成「一个动作一个函数」，供 GUI / HTTP / 脚本直接调用 |
| `platform_cli/events.py` | 事件与回调协议。定义内核向外界上报状态的唯一通道 |
| `platform_cli/errors.py` | 异常层级。内核用具体子类表达失败阶段 |
| `platform_cli/logs.py` | 日志缓冲区。内核只写入缓冲，落盘与否由壳决定 |
| `platform_cli/__main__.py` | `python -m platform_cli` 的入口：无参数进交互式壳，带参数转交命令行壳 |
| `platform_cli/core/net.py` | 网络内核。带代理池管理、失败自动切换代理的共享 `Session` |
| `platform_cli/core/bilibili/login.py` | 登录。自动识别 cookies.txt / json / zip / har / dict |
| `platform_cli/core/bilibili/user.py` | 用户信息。把 nav 接口返回整理成 `UserInfo` |
| `platform_cli/core/bilibili/video.py` | 视频。DASH m4s 取流、下载、ffmpeg 合并 |
| `platform_cli/core/cookies/txt.py` | cookies 文本导出（Mozilla/Netscape） |
| `platform_cli/core/cookies/zip.py` | cookies ZIP 导出（含可选传统 PKWARE 加密） |

### 2.1 两个壳与一份注册表

壳可以有多个，彼此平级、互不依赖，都只向下依赖内核：

| 壳 | 位置 | 形态 |
| --- | --- | --- |
| 命令行壳 | `platform_cli/cli/` | `argparse` 解析 argv，**非交互**、一次性执行后退出 |
| 交互式壳 | `platform_cli/repl/` | 读-求值循环，目录式导航 + 动作直呼 + 按规格追问参数 |

两者共用 `actions.py`（动作注册表 `ACTIONS`、参数规格 `ACTION_PARAMS`）、`output.py` 与 `progress.py`，
并且**交互式壳不重复实现业务分发**：

- 参数规格 `ACTION_PARAMS` / `params_for()` 声明「某动作需要哪些输入、该怎么问」，
  交互式壳据此追问，命令行壳用同一份数据生成 `--format` 这类选项；
- 动作执行复用 `apply_args()` + `bilibili_use()`，因此提示文案、退出码、日志落盘规则与命令行壳天然一致。

`platform_cli/repl/__init__.py` 只做导出，**导入时不得启动循环**；
进入交互请调用 `platform_cli.repl.entry.main()`、`python -m platform_cli.repl` 或 `python -m platform_cli`。

### 2.2 入口一览

| 启动方式 | 行为 |
| --- | --- |
| `platform-cli ...` | 控制台脚本，指向 `platform_cli.cli.main:main`，命令行壳 |
| `python -m platform_cli ...` | 同上；不带参数时进入交互式壳 |
| `platform-cli`（无参数） | 进入交互式壳 |
| `python -m platform_cli.repl` | 交互式壳（等价写法） |

> 版本号仍是 `0.0.1`，`argparse` 的 `prog` 仍为 `plarform`（历史拼写，为不打断既有脚本输出而保留）。

## 3. 依赖规则

分层能否维持，取决于下面这几条约束是否被遵守：

1. **单向依赖**：壳可以依赖内核，内核不得依赖壳。`platform_cli/core/` 与内核模块中不得出现 `import platform_cli.cli`、`import platform_cli.repl`。
2. **内核不依赖终端设施**：内核里不出现 `argparse`、`input()`、`sys.argv`、`print()` 呈现逻辑。
3. **内核不依赖全局可变配置**：路径、cookies、密码等全部由调用方显式传参。参数只存在于壳的 `CliContext` 中，
   内核不读取任何模块级全局状态。
4. **失败用异常表达**：内核对外 API 抛出 `platform_cli.errors` 中的结构化异常，由壳决定提示文案与退出码。
   不要再提供「记录日志并返回」的包装函数。
5. **不留兼容层，不留双命名**：不新增转发旧路径的 shim 模块，也不为同一个能力保留 CamelCase 与 snake_case 两套名字。
   旧路径已删除，需要迁移的调用方请直接改用内核路径。

> 注：`platform_cli/logs.py` 的 `log()` 默认仍会 `print` 一行到 stdout 以保持既有命令行观感。
> 壳若要接管日志呈现，调用一次 `platform_cli.logs.set_log_sink(callback)` 注册
> `LogCallback` 即可：此后每条日志都会构造 `LogEntry(level, message, time)` 派发给回调
> （打印与缓冲区写入保留，回调异常被 `emit_log` 隔离）。传 `None` 恢复默认行为。

## 4. 声明式参数规格 `ACTION_PARAMS`

动作需要哪些输入，用数据而不是代码描述，放在 `platform_cli/cli/actions.py`。
一份规格同时驱动两个壳：命令行壳据此生成选项，交互式壳据此逐项询问。

### 4.1 `ActionParam` 字段

```python
@dataclass(frozen=True)
class ActionParam:
    name: str  # 对应的 CliContext 字段名
    prompt: str  # 交互式询问时的提示语（不含冒号）
    options: tuple[str, ...] = ()  # 命令行别名，如 ("-o", "--output")
    required: bool = True  # 必填项缺失时交互式壳会追问
    kind: str = "text"  # text | choice | secret
    choices: tuple[tuple[str, str], ...] = ()  # (取值, 中文说明)，仅 kind="choice"
    default: str = ""  # 默认值（choice 用于预选，text 用于回填）
    when: tuple[str, str] | None = None  # 生效条件 (字段名, 期望值)，满足才询问
```

| 字段 | 说明 |
| --- | --- |
| `name` | 对应 `CliContext` 的字段名，动作处理函数据此取值 |
| `prompt` | 交互式壳的询问提示语 |
| `options` | 命令行别名元组；交互式壳也用它们解析 `-u BV号` 这类内联写法 |
| `required` | 是否必填。必填项缺失时交互式壳继续追问，留空则取消该次动作 |
| `kind` | 输入类型，决定交互式壳怎么问、命令行壳怎么生成选项 |
| `choices` | `kind="choice"` 时的候选，元素是 `(取值, 中文说明)` |
| `default` | 默认值；`choice` 用它预选，缺失时回填 |
| `when` | 条件生效：元组 `(字段名, 期望值)`，只有该字段已等于期望值时才询问本项（如密码仅在 `format=zip` 时问） |

`kind` 的三种取值：

| `kind` | 行为（命令行壳） | 行为（交互式壳） |
| --- | --- | --- |
| `text` | 生成普通选项，如 `--output/-o` | 提示 `prompt:` 后读一行 |
| `choice` | 生成带 `choices` 的选项，如 `--format/-f {txt,zip}` | 列出编号与中文说明让用户选；非法输入重新询问 |
| `secret` | 生成普通选项，如 `--zip-password/-p` | 读取密码类输入，不把明文回显到日志 |

### 4.2 当前规格

| 动作 | 参数 | 说明 |
| --- | --- | --- |
| `GetUserInfo` | `login`（可选，`-l/--login`） | 登录凭证 |
| | `output`（可选，`-o/--output`） | 用户信息导出路径；留空则不导出 |
| `DownloadUserInfo` | `login`（可选，`-l/--login`） | 登录凭证 |
| | `output`（**必填**，`-o/--output`） | 导出路径（`cookies.txt` / `.zip`） |
| | `format`（`choice`，默认 `txt`，`-f/--format`） | `txt` = cookies.txt；`zip` = 自定义 ZIP（仅本软件可加载） |
| | `password`（`secret`，可选，`-p/--zip-password`，`when=("format", "zip")`） | ZIP 密码，仅 `format=zip` 时使用；留空表示不加密 |
| `DownloadVideo` | `url`（**必填**，`-u/--url`） | 视频链接（BV 号或 URL） |
| | `output`（**必填**，`-o/--output`） | 输出文件，如 `out/video.mp4` |

> 命令行侧 `--format` 的 argparse 默认值是空串，`bilibili_download_user_info()` 内部回落到 `txt`；
> 也就是说 `--format` 不传等价于 `--format txt`。交互式壳则把 `default="txt"` 作为提问时的预选值。

#### 交互式壳的追问规则

`ACTION_PARAMS` 只是「数据」，**该不该问**由交互式壳按统一规则判定（`_should_ask()`），这是本轮简化的核心：

| 参数类别 | 交互式壳行为 |
| --- | --- |
| 必填项（`required=True`） | **一定追问**；直接回车跳过视为取消本次动作 |
| 可选项且带 `when` 条件 | 仅当条件成立时追问。例：`password` 的 `when=("format", "zip")`，选 `txt` 就完全不问密码 |
| 其余可选项 | **不追问**，缺省即不提供 |

两条由此得出的具体行为：

- `login` **不会**被每个动作重复追问 —— 身份由交互式壳自身的 `login` 命令统一管理，动作执行时复用会话里的 cookies。
- `kind="secret"` 的参数用 `getpass.getpass()` 读取，输入**不回显**；日志里也不会出现明文。

`ACTION_PARAMS` 的结构是「平台 → 动作 → 参数规格元组」，与 `ACTIONS` 一一对应：

```python
ACTION_PARAMS: dict[str, dict[str, tuple[ActionParam, ...]]] = {
    "BILIBILI": {
        "DownloadUserInfo": (
            ActionParam("login", "登录凭证", ("-l", "--login"), False),
            ActionParam("output", "导出路径(cookies.txt/.zip)", ("-o", "--output")),
            ActionParam(
                "format",
                "导出方式",
                ("-f", "--format"),
                kind="choice",
                choices=(("txt", "cookies.txt导出"), ("zip", "自定义ZIP导出")),
                default="txt",
            ),
            ActionParam(
                "password",
                "ZIP密码(留空不加密)",
                ("-p", "--zip-password"),
                False,
                "secret",
                (),
                "",
                ("format", "zip"),
            ),
        ),
        # ...
    }
}
```

> 关键变化：动作处理函数不再自己打印菜单并 `input("请选择(1/2):")`。
> 导出方式与 ZIP 密码来自 `CliContext`，命令行壳由 `--format` / `--zip-password` 填充，
> 交互式壳按 `kind="choice"` / `kind="secret"` 的规格询问；非法 choice 的重试逻辑集中在交互式壳的通用参数收集器里。
> `password` 带 `when=("format", "zip")`，因此只有导出方式选了 `zip` 才会追问密码。

辅助函数：

| 函数 | 说明 |
| --- | --- |
| `supported_platforms()` | 已注册的平台名列表 |
| `actions_for(platform)` | 某平台的动作表（未知平台返回空表，大小写不敏感） |
| `params_for(platform, action)` | 某动作的参数规格（未知返回空元组，大小写不敏感） |

## 5. 两种调用入口

### 5.1 高层门面：`platform_cli`

适合「只想完成一个动作」的调用方。函数直接返回结果：

```python
import platform_cli

platform_cli.set_proxy_mode("no_proxy")

cookies = platform_cli.login("cookies.txt")
info = platform_cli.get_user_info(cookies)
result = platform_cli.download_video(  # 返回 DownloadResult
    "BV1Bu1jzgEaS", "out/video.mp4", cookies=cookies
)
platform_cli.export_cookies_txt("out/cookies.txt", cookies)
```

门面还导出了 `LogEntry`、`ProgressEvent`、`DownloadResult`、`ProxyMode` 等类型，以及 `build_zip`、`export_zip`、`manifest_json`、`to_mozilla_text`、`write_txt` 等 cookies 导出函数。

> 门面版的 `download_video()` 与下节模块级 API **完全等价**：参数同名同义、`on_progress` 原样透传、
> 同样返回 `DownloadResult`、同样抛 `InputError` / `DownloadError` / `MergeError`。
> 两者任选其一即可；门面版只是少写 import，细粒度场景直接用模块级更直观。

### 5.2 模块级 API：`platform_cli.core`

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

### 5.3 内核 API 命名

同一能力只有一个名字，全部 snake_case：

```python
from platform_cli.core.bilibili import login, user, video
from platform_cli.core.cookies import build_zip, export_zip, to_mozilla_text, write_txt
from platform_cli.core import net
```

| 模块 | 公开函数 |
| --- | --- |
| `core/bilibili/login.py` | `use` / `auto` / `auth` / `login_from_cookies_dist` / `login_from_cookies_file` / `login_from_har` / `login_from_json` / `login_from_zip` |
| `core/bilibili/user.py` | `get_user_info` |
| `core/bilibili/video.py` | `resolve_bvid` / `get_m4s_file_url` / `get_m4s_file_url_candidates` / `download_m4s_file` / `download_m4s` / `find_ffmpeg` / `merge_file` / `download_video` |
| `core/cookies/txt.py` | `to_mozilla_text` / `write_txt` |
| `core/cookies/zip.py` | `manifest_json` / `build_zip` / `export_zip` |

> `video.main()` 与 `video.MergeFile()` 已随兼容层一并删除：前者是只能记日志、无法区分失败原因的旧一键流程，
> 后者是吞掉异常、没有返回值的包装。需要「一键下载」请用 `download_video()`，
> 需要合并请用 `merge_file()`（失败抛 `MergeError`）。

## 6. 事件模型

`platform_cli/events.py` 定义内核向外界上报状态的唯一通道。内核不关心谁消费这些事件，壳只需实现回调。

### 6.1 `ProgressEvent`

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

### 6.2 `LogEntry`

一条结构化日志：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `level` | `str` | 级别（`INFO` / `WARN` / `Error` 等，原样透传） |
| `message` | `str` | 日志内容 |
| `time` | `float` | 事件时间戳（秒） |

`LogEntry.format()` 返回与既有日志文件一致的 `[时间] [级别] 内容` 行。

### 6.3 `DownloadResult`

下载结果，便于非 CLI 调用方直接取用：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `output_path` | `str` | 合并后的输出文件路径 |
| `temp_dir` | `str` | 临时目录（保存 m4s 分片） |
| `streams` | `dict[str, str]` | 各流的分片路径，如 `{"video": ..., "audio": ...}` |
| `elapsed` | `float` | 耗时（秒） |
| `bytes_written` | `int` | 下载总字节数（Content-Length 可知部分之和） |

`DownloadResult.to_dict()` 转为可序列化字典，便于写 JSON 或走 HTTP 响应。

### 6.4 回调协议与安全派发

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

## 7. 错误层级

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

### 7.1 壳的退出码映射

命令行壳把异常映射为进程退出码，脚本可据此分支处理：

| 退出码 | 常量 | 触发场景 |
| --- | --- | --- |
| `0` | `EXIT_OK` | 成功 |
| `1` | `EXIT_ERROR` | 一般执行失败（含 `DownloadError` / `MergeError`、未知动作） |
| `2` | `EXIT_USAGE` | 参数用法错误（含 `InputError`） |
| `3` | `EXIT_DEPENDENCY` | 缺少外部依赖（`DependencyError`） |
| `4` | `EXIT_AUTH` | 未登录 / 鉴权失败 |

## 8. 扩展新的壳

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

7. **不要复制动作列表**。新壳应当复用 `ACTIONS` 与 `ACTION_PARAMS`，而不是自己维护一份；
   需要新输入时给 `ActionParam` 加字段，让所有壳一起受益。

> 现成的参考实现：`platform_cli/repl/` 是本项目的第二个壳。它没有复制一套分发逻辑，
> 而是复用 `ACTIONS` / `ACTION_PARAMS` / `apply_args()` / `bilibili_use()`，
> 只额外实现了「命令循环 + 虚拟目录导航 + 按规格追问」。新增壳时可照此模式。

### 8.1 新增平台适配

新平台的业务逻辑放在 `platform_cli/core/<platform>/`，与 `bilibili` 平级：

1. 在 `platform_cli/core/<platform>/` 下实现登录、数据获取等模块，失败时抛 `platform_cli.errors` 中的异常。
2. 需要上报进度时，接收 `on_progress` 参数并用 `emit_progress` 派发 `ProgressEvent`。
3. 在 `platform_cli/cli/actions.py` 登记该平台：先写动作处理函数，再加到 `ACTIONS`，最后补 `ACTION_PARAMS`
   的参数规格（含 `kind` / `choices` / `default`）。两个壳会自动识别新平台与新动作。
4. 同步更新 [`docs/Platform.md`](./Platform.md) 与平台专属文档。

### 8.2 新增一个动作

1. 在内核里实现业务函数，失败抛结构化异常，需要进度时接收 `on_progress`。
2. 在 `platform_cli/cli/actions.py` 写 `xxx_到_yyy` 形式的处理函数：从 `CliContext` 取参数 → 调内核 → 交给 `output` 呈现 → 返回退出码。
3. 在 `ACTIONS` 里登记，在 `ACTION_PARAMS` 里声明参数（`name` 要对应 `CliContext` 字段）。
4. 若需要新的输入类型（如多选），扩展 `ActionParam` 的 `kind`，并在交互式壳的参数收集器里实现对应问法。

## 9. 测试组织

测试按内核模块路径组织，便于定位：

```text
tests/
├── conftest.py
├── test_facade.py                     门面导出与等价性
├── core/
│   ├── test_net.py                    网络会话与代理模式
│   └── bilibili/
│       ├── test_login.py              登录
│       ├── test_user.py               用户信息
│       ├── test_video.py              视频取流与合并
│       └── test_download_progress.py  进度事件、回调隔离、结构化异常
└── cli/                               壳侧测试（参数解析、进度渲染）
```

涉及网络的内核改动，请用替身对象（如伪造响应）覆盖，保证默认测试可离线运行。

## 10. 相关文档

- 平台总览：[`docs/Platform.md`](./Platform.md)
- B 站 CLI 与内核 API 用法：[`docs/bilibili.md`](./bilibili.md)
- B 站 DASH m4s 接口字段说明：[`docs/bilibili-mp4.md`](./bilibili-mp4.md)
- 贡献指南（含目录结构与依赖方向规则）：[`CONTRIBUTING.md`](../CONTRIBUTING.md)
- 主 README：[`README.md`](../README.md)
