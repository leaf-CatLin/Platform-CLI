# Platform-CLI

Platforms` CLI Tools

[![CI](https://github.com/leaf-CatLin/Platform-CLI/actions/workflows/ci.yml/badge.svg)](https://github.com/leaf-CatLin/Platform-CLI/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](./LICENSE)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](./CONTRIBUTING.md)

---

欢迎来到平台的CLI工具，这里主要针对于如[`小红书`](https://www.xiaohongshu.com)，[`哔哩哔哩`](https://www.bilibili.com)
> 具体支持的平台请点击[这里](./docs/Platform.md)跳转

## 环境要求

- Python 3.10 及以上（推荐 3.12）
- Windows / macOS / Linux

## 安装

```bash
git clone git@github.com:leaf-CatLin/Platform-CLI.git
cd Platform-CLI

python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -e .
```

## 架构分层

项目采用「内核 + 壳」两层结构：业务逻辑集中在内核，终端交互集中在壳，二者单向依赖。

| 层 | 位置 | 职责 |
| --- | --- | --- |
| 内核 | `platform_cli/` | 平台接口、下载、cookies 导出、事件与异常模型。不依赖 `argparse`、`input`、`sys.argv` 等终端设施 |
| 壳 | `platform_cli/cli/` | 命令行参数解析、帮助输出、进度呈现、日志落盘。只负责把参数交给内核、把结果呈现给终端 |
| 兼容层 | `session.py`、`RunTimeConfig.py`、`bilibili/`、`cookiesZIP/` | 转发到内核的 shim，旧导入路径继续可用 |

内核入口分两级：`platform_cli`（高层门面，一个动作一个函数）与 `platform_cli.core`（细粒度模块，需要更精确控制时使用）。
分层细节、依赖规则与扩展新壳的步骤见 [`docs/architecture.md`](./docs/architecture.md)。

## 使用

### 命令行调用

```bash
platform-cli <platform> [--Action,-a] [--login,-l] [--output,-o] [--proxy] [--url,-u]
```

当前支持的 Action（以 bilibili 为例）：

- `GetUserInfo`：查看当前登录用户信息
- `DownloadUserInfo`：导出登录 cookies（txt / ZIP）
- `DownloadVideo`：下载视频 DASH m4s 并 ffmpeg 合并为 mp4

代理模式（默认 `auto`）：

- `--proxy auto`（默认）：自动走代理；代理走不通时自动切换代理池中的下一个，全部不可用则报错
- `--proxy auto_with_proxy`：有可用代理就走代理；没有代理则不走代理
- `--proxy no_proxy`：不走代理

代理池配置方式（二者任选）：

- 环境变量 `PLATFORM_CLI_PROXIES`，多个代理用空格 / 逗号 / 分号分隔，例如：
  `http://127.0.0.1:7890,http://127.0.0.1:7891`
- 在内核 `platform_cli/core/net.py` 的 `proxy_pool` 列表中追加（旧 `session.py` 的 `proxy_pool` 指向同一个列表）

每次代理切换（含设置模式、换代理、改直连）都会在日志中打印。

更完整的参数说明与示例见 [`docs/bilibili.md`](./docs/bilibili.md)。

### 交互模式（REPL）

不带任何参数运行，即进入交互式壳：

```bash
platform-cli
# 或
python -m platform_cli.repl
```

交互模式与命令行**功能等价**：它复用同一份动作注册表，缺少的参数会逐项询问，适合边看提示边操作。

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
\bilibili>>> exit
```

内置命令：

| 命令 | 说明 |
| --- | --- |
| `help` / `?` | 显示帮助与当前平台可用动作 |
| `ls` / `dir` | 根目录列出平台，平台内列出动作 |
| `pwd` | 显示当前虚拟路径 |
| `cd <目录>` / `cd ..` / `cd \` | 在平台/动作之间移动 |
| `login [凭证]` | 登录，之后各动作自动复用 cookies |
| `proxy [模式]` | 设置代理模式 |
| `progress on\|off` | 开关进度条 |
| `clear` | 清屏 |
| `exit` / `quit` / `q` | 退出（也可 Ctrl-D） |

也可以省略 `cd`，直接写 `bilibili/DownloadVideo`；动作名大小写不敏感。

> 虚拟目录只用于**发现**动作（平台 → 动作），`output` 等参数仍是真实文件系统路径。
> 在提示符处按 Ctrl-C 只取消当前输入行，不会退出会话。

### 代码调用

不经过命令行，直接调用内核。高层门面把常见动作组合成单个函数，一个动作一个函数，返回值即结果：

```python
import platform_cli
from platform_cli.events import ProgressEvent

platform_cli.set_proxy_mode("no_proxy")

cookies = platform_cli.login_auto("cookies.txt")
info = platform_cli.get_user_info(cookies)
if info:
    print(info.uname, info.mid)


def on_progress(event: ProgressEvent) -> None:
    if event.percent is not None:
        print(f"{event.phase} {event.stream} {event.percent:.1f}%")


result = platform_cli.download_video(  # 返回 DownloadResult
    "BV1Bu1jzgEaS", "out/video.mp4", cookies=cookies, on_progress=on_progress
)
print(result.output_path, result.bytes_written)
```

门面的 `download_video` 与内核模块 [`platform_cli.core.bilibili.video`](./platform_cli/core/bilibili/video.py)
的 `download_video` 完全等价，任选其一；需要只调用其中某一步（如单独取流、单独合并）时用后者：

```python
from platform_cli.core.bilibili.video import resolve_bvid, GetM4sFileUrlCandidates

bvid = resolve_bvid("BV1Bu1jzgEaS")
video_urls, audio_urls = GetM4sFileUrlCandidates(bvid)
```

内核还提供 `platform_cli.events`（进度 / 日志 / 结果模型）与 `platform_cli.errors`（结构化异常层级），
壳只需实现回调即可把内核状态映射成自己的界面（日志可用 `platform_cli.logs.set_log_sink()` 接管）。
详见 [`docs/architecture.md`](./docs/architecture.md)。

## 参与贡献

- 提交代码前请阅读 [贡献指南](./CONTRIBUTING.md)，其中包括目录结构、依赖方向规则、分支策略、提交规范、代码风格与测试要求。
- 所有参与者需遵守 [行为准则](./CODE_OF_CONDUCT.md)。
- 使用问题请在 Discussions 讨论，可复现的缺陷请走 Issue 模板。

## 安全

发现安全漏洞请**不要**公开提交 Issue，按 [安全策略](./SECURITY.md) 通过私密通道报告。
请勿在仓库、日志或截图中留下 Cookie、Token 等账号凭据。

## 许可证

本项目基于 [MIT License](./LICENSE) 开源。
