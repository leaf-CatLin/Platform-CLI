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

## 使用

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
- 直接在 `session.py` 的 `proxy_pool` 列表中追加

每次代理切换（含设置模式、换代理、改直连）都会在日志中打印。

## 参与贡献

- 提交代码前请阅读 [贡献指南](./CONTRIBUTING.md)，其中包括分支策略、提交规范、代码风格与测试要求。
- 所有参与者需遵守 [行为准则](./CODE_OF_CONDUCT.md)。
- 使用问题请在 Discussions 讨论，可复现的缺陷请走 Issue 模板。

## 安全

发现安全漏洞请**不要**公开提交 Issue，按 [安全策略](./SECURITY.md) 通过私密通道报告。
请勿在仓库、日志或截图中留下 Cookie、Token 等账号凭据。

## 许可证

本项目基于 [MIT License](./LICENSE) 开源。