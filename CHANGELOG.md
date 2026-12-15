# 更新日志

本项目的所有重要变更都会记录在此文件中。

格式参照 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [Unreleased]

### 新增

- **内核包 `platform_cli`**：业务逻辑从命令行入口剥离为可复用的内核，不依赖 `argparse`、`input()`、`sys.argv`、`print()` 等终端交互设施，业务函数改为显式接收参数而非读取全局配置。
  - `platform_cli/core/net.py`：带代理池管理与失败自动切换的 `requests.Session`。
  - `platform_cli/core/bilibili/{login,user,video}.py`：登录、用户信息、视频取流与下载合并。
  - `platform_cli/core/cookies/{txt,zip}.py`：cookies 文本（Mozilla/Netscape）与自定义（可选加密）ZIP 导出，纯函数、无交互。
  - `platform_cli/logs.py`：日志缓冲区，由壳决定是否落盘；支持注册 `LogCallback` 接管呈现。
- **高层门面 `platform_cli`**：`login_auto`、`get_user_info`、`download_video`、`export_cookies_txt`、`export_cookies_zip`、`set_proxy_mode`、`log_entries`，一个动作一个函数。其中 `download_video` 与内核同名函数完全等价（透传进度回调、返回 `DownloadResult`、抛结构化异常）。
- **事件模型 `platform_cli/events.py`**：`ProgressEvent`（阶段 / 流 / 已下载量 / 总量 / 百分比 / 说明）、`LogEntry`、`DownloadResult`，以及 `ProgressCallback` / `LogCallback` 回调协议与 `emit_progress` / `emit_log` 安全派发。
- **日志回调**：`platform_cli.logs.set_log_sink(callback)` 注册后，每条日志除 `print` 与写入缓冲区外，还会构造 `LogEntry` 派发给壳（回调异常被隔离）；传 `None` 恢复默认。
- **异常体系 `platform_cli/errors.py`**：`CoreError` 基类，下分 `InputError` / `AuthError` / `ApiError` / `DownloadError` / `MergeError` / `ExportError` / `DependencyError`；新的内核 API 以抛异常代替静默返回（旧 `MergeFile` / `main()` 保留「记录日志并返回」的既有行为）。
- **结构化下载 API**：`platform_cli.core.bilibili.video.download_video()` 支持进度回调，上报 `resolving → downloading → merging → done` 全流程，返回 `DownloadResult`（输出路径 / 临时目录 / 分流路径 / 耗时 / 字节数）；配套 `download_m4s()`、`resolve_bvid()`、`find_ffmpeg()`、`merge_file()`。
- `DownloadM4SFile()` 追加可选的 `on_progress` 与 `stream` 参数，按分块上报下载进度；原签名与行为保持不变，旧调用方无需改动。
- CLI 壳 `platform_cli/cli/`：负责终端参数解析、动作分发、输出与进度呈现，与内核分层；内核不感知终端呈现方式。
- **交互式壳 `platform_cli/repl/`**：第二种终端界面，与命令行壳平级。目录式导航（`cd` / `ls` / `pwd`）+ 动作名直呼，缺少的参数逐项询问；复用命令行壳的动作注册表与 `apply_args()`，提示文案、退出码、日志落盘规则完全一致。
  - 启动方式：`platform-cli`（不带参数）、`python -m platform_cli.repl`。
  - 内置命令：`help`、`ls`、`pwd`、`cd`、`login`、`proxy`、`progress`、`clear`、`exit`。
  - 动作参数规格 `ACTION_PARAMS` / `params_for()` 声明「某动作需要哪些输入、怎么问」，两种壳共用。
  - 导入 `platform_cli.repl` 无副作用；提示符处 Ctrl-C 只取消当前行，Ctrl-D 正常退出并返回最后一条命令的退出码。

### 变更

- `platform-cli` 不带任何参数时进入交互式壳；带参数时行为与之前完全一致。
- 旧顶层模块 `session.py`、`RunTimeConfig.py`、`bilibili/`、`cookiesZIP/` 改为兼容 shim，只转发到内核；旧导入路径与 CamelCase API 保持可用。
- 网络会话、登录、用户信息、下载、cookies 导出的实现位置迁至 `platform_cli/`，日志改由 `platform_cli.logs` 统一缓冲。
- 测试按内核模块路径重新组织到 `tests/core/`，断言未改动。

### 计划中

- 平台适配模块的基础框架
- 统一登录态与凭据存储
- 命令输出的 JSON 格式支持

## [0.1.0] - 2026-12-05

### 新增

- 项目初始化，确定目录结构与文档体系
- 支持平台清单文档 [docs/Platform.md](./docs/Platform.md)
- 贡献指南、行为准则、安全策略
- Issue 与 Pull Request 模板
- GitHub Actions 持续集成与 Dependabot 依赖更新

[Unreleased]: https://github.com/leaf-CatLin/Platform-CLI/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/leaf-CatLin/Platform-CLI/releases/tag/v0.1.0
