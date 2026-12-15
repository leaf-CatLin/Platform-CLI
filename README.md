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

项目采用「内核 + 壳」结构：业务逻辑集中在内核，终端交互集中在壳，依赖方向严格单向。

| 层 | 位置 | 职责 |
| --- | --- | --- |
| 内核 | `platform_cli/` | 平台接口、下载、cookies 导出、事件与异常模型。不依赖 `argparse`、`input`、`sys.argv` 等终端设施 |
| 命令行壳 | `platform_cli/cli/` | 命令行参数解析、帮助输出、动作分发、进度呈现、日志落盘。非交互，一次性执行后退出 |
| 交互式壳 | `platform_cli/repl/` | 读-求值循环，目录式导航 + 动作直呼 + 按参数规格追问 |

两个壳彼此平级、互不依赖，都只向下依赖内核；它们共用同一份动作注册表 `ACTIONS` 与声明式参数规格 `ACTION_PARAMS`，
**不存在兼容层，也不保留双命名的旧接口**。

内核入口分两级：`platform_cli`（高层门面，一个动作一个函数）与 `platform_cli.core`（细粒度模块，需要更精确控制时使用）。
分层细节、依赖规则、参数规格与扩展新壳的步骤见 [`docs/architecture.md`](./docs/architecture.md)。

## 使用

### 命令行调用

安装后由控制台脚本 `platform-cli` 启动（等价于 `python -m platform_cli`）：

```bash
platform-cli <platform> [--Action,-a] [--login,-l] [--output,-o] \
              [--format,-f {txt,zip}] [--zip-password,-p] \
              [--Download-log] [--proxy] [--url,-u] [--no-progress]
```

当前支持的 Action（以 bilibili 为例）：

- `GetUserInfo`：查看当前登录用户信息（可选 `-o` 导出 JSON）
- `DownloadUserInfo`：导出登录 cookies，`--format txt`（默认）或 `--format zip` 配合 `--zip-password`
- `DownloadVideo`：下载视频 DASH m4s 并 ffmpeg 合并为 mp4

代理模式（默认 `auto`）：

- `--proxy auto`（默认）：自动走代理；代理走不通时自动切换代理池中的下一个，全部不可用则报错
- `--proxy auto_with_proxy`：有可用代理就走代理；没有代理则不走代理
- `--proxy no_proxy`：不走代理

代理池配置方式（二者任选）：

- 环境变量 `PLATFORM_CLI_PROXIES`，多个代理用空格 / 逗号 / 分号分隔，例如：
  `http://127.0.0.1:7890,http://127.0.0.1:7891`
- 在内核 `platform_cli/core/net.py` 的 `proxy_pool` 列表中追加

每次代理切换（含设置模式、换代理、改直连）都会在日志中打印。

日志落盘：`--Download-log <路径>` 显式指定；未指定但 `-o/--output` 非空时，日志统一写到
`log/<产物名>.log`（如 `-o out/video.mp4` → `log/video.log`，不会覆盖产物本身，也不会在产物目录散落 `.log`）。

退出码（便于脚本判断失败原因）：`0` 成功、`1` 执行失败、`2` 参数用法错误、`3` 缺少依赖（如 ffmpeg）、`4` 未登录/鉴权失败。

```bash
# 查看用户信息并把结果 JSON 写到文件
platform-cli bilibili -a GetUserInfo -l cookies.txt -o user_info.json

# 导出 cookies.txt
platform-cli bilibili -a DownloadUserInfo -l cookies.txt -o out/cookies.txt

# 导出加密 ZIP
platform-cli bilibili -a DownloadUserInfo -l cookies.txt -o out/cookies.zip -f zip -p 你的密码

# 下载视频并合并为 mp4
platform-cli bilibili -a DownloadVideo -u BV1Bu1jzgEaS -o out/video.mp4
```

更完整的参数说明与示例见 [`docs/bilibili.md`](./docs/bilibili.md)。

### 交互模式（REPL）

不带任何参数运行，即进入交互式壳：

```bash
platform-cli
# 或
python -m platform_cli
# 或
python -m platform_cli.repl
```

交互模式与命令行**功能等价**：它复用同一份动作注册表与参数规格，缺少的参数会按 `ACTION_PARAMS` 追问，
适合边看提示边操作。追问只发生在必要的时候 —— 必填项一定问，带条件的可选项（如只在导出 ZIP 时才问密码）
按条件问，其余不打扰；登录身份由 `login` 命令统一管理，不会每个动作重复问。密码输入不回显。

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

cookies = platform_cli.login("cookies.txt")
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
from platform_cli.core.bilibili.video import (
    get_m4s_file_url_candidates,
    resolve_bvid,
)

bvid = resolve_bvid("BV1Bu1jzgEaS")
video_urls, audio_urls = get_m4s_file_url_candidates(bvid)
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
