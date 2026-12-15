# 贡献指南

感谢你愿意为 Platform-CLI 贡献力量。本文档说明参与本项目的方式与规范，请在提交 Issue 或 Pull Request 之前先通读一遍。

- [行为准则](#行为准则)
- [我能做什么](#我能做什么)
- [报告问题](#报告问题)
- [开发环境](#开发环境)
- [目录结构](#目录结构)
- [依赖方向规则](#依赖方向规则)
- [分支与提交规范](#分支与提交规范)
- [代码风格](#代码风格)
- [测试](#测试)
- [提交 Pull Request](#提交-pull-request)
- [安全相关问题](#安全相关问题)

## 行为准则

参与本项目即表示你同意遵守 [行为准则](./CODE_OF_CONDUCT.md)。不友善、人身攻击、歧视性言论一律不接受。

## 我能做什么

| 方式 | 说明 |
| --- | --- |
| 反馈 Bug | 使用 [Bug 报告](https://github.com/leaf-CatLin/Platform-CLI/issues/new/choose) 模板 |
| 提出需求 | 使用 [功能建议](https://github.com/leaf-CatLin/Platform-CLI/issues/new/choose) 模板 |
| 新增平台支持 | 使用 [平台适配](https://github.com/leaf-CatLin/Platform-CLI/issues/new/choose) 模板 |
| 提交代码 | 从 `main` 切出分支，完成后发起 Pull Request |
| 完善文档 | 修正错别字、补充使用示例同样是有效贡献 |

不确定是否值得做？先开一个 Issue 讨论，避免白做工。

## 报告问题

提交 Issue 前请先搜索是否已有相同问题。一个合格的 Bug 报告应包含：

1. 操作系统与 Python 版本（`python -V`）。
2. 本项目版本或提交哈希（`git rev-parse --short HEAD`）。
3. 使用的平台与完整命令行参数。
4. 期望结果与实际结果。
5. 可复现的最小步骤与完整报错信息。

**请勿在 Issue 中粘贴 Cookie、Token、手机号、登录二维码等任何账号凭据。**日志中的敏感字段请先打码。

## 开发环境

本项目使用 Python，推荐 Python 3.12（最低支持3.10版本）。

```bash
git clone git@github.com:leaf-CatLin/Platform-CLI.git
cd Platform-CLI

python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

python -m pip install --upgrade pip
pip install -e .
pip install ruff pytest
```

## 目录结构

项目采用「内核 + 壳」分层，业务逻辑与终端交互分离：

```text
platform_cli/                内核（不依赖终端交互设施）
├── __init__.py              高层门面：login / auth / get_user_info / download_video 等
├── __main__.py              模块入口：python -m platform_cli
├── events.py                事件模型：ProgressEvent / LogEntry / DownloadResult 与回调协议
├── errors.py                异常层级：CoreError 及其子类
├── logs.py                  日志缓冲区与输出
├── core/
│   ├── net.py               带代理池管理的 requests 会话
│   ├── bilibili/
│   │   ├── login.py         登录：自动识别 cookies.txt / json / zip / har
│   │   ├── user.py          用户信息：nav 接口结构化整理
│   │   └── video.py         视频：DASH m4s 取流、下载、ffmpeg 合并
│   └── cookies/
│       ├── txt.py           cookies 文本（Mozilla/Netscape）导出
│       └── zip.py           cookies 自定义（可选加密）ZIP 导出
├── cli/                     壳一：命令行壳（非交互）
│   ├── main.py              参数解析、帮助输出、动作分发、日志落盘
│   ├── actions.py           动作注册表 ACTIONS、参数规格 ACTION_PARAMS、各动作实现
│   ├── output.py            stdout / stderr 输出
│   └── progress.py          终端进度条渲染
└── repl/                    壳二：交互式壳
    ├── entry.py             进程入口（无参数进交互，有参数转交命令行壳）
    ├── session.py           命令循环、虚拟目录导航、按参数规格追问
    └── __main__.py          支持 python -m platform_cli.repl

tests/                       测试
├── conftest.py
├── test_facade.py           门面导出与等价性
├── core/                    内核测试（按内核模块路径组织）
└── cli/                     壳侧测试（参数解析、进度渲染）
```

> 仓库根目录不再有 `main.py`、`session.py`、`RunTimeConfig.py`，也没有 `bilibili/`、`cookiesZIP/` 包：
> 兼容层已全部删除。同一个能力只有一处实现、一个（snake_case）名字。

## 依赖方向规则

分层只允许**单向依赖**，这是保持内核可被多种壳复用的前提：

1. **壳可以依赖内核，内核不得依赖壳。** `platform_cli/core/` 及 `platform_cli/` 下的内核模块不得 `import platform_cli.cli`、`import platform_cli.repl`。
2. **内核不得依赖终端交互设施。** 内核里不出现 `argparse`、`input()`、`sys.argv`、`print()` 呈现逻辑。需要把状态告知外部时，用 `platform_cli.events` 的回调：进度走 `ProgressCallback`，日志走 `platform_cli.logs.log()`（壳通过 `set_log_sink()` 接管呈现），不要自己另造输出通道。
3. **内核不得依赖全局可变配置。** 路径、cookies、密码等全部由调用方显式传参；参数只存在于壳的 `CliContext` 中，内核不读取模块级全局状态。
4. **失败用异常表达，不要静默 `return`。** 内核对外 API 抛 `platform_cli.errors` 中的结构化异常，由壳决定提示文案与退出码。不要再写「记录日志并返回」的包装函数，也不要为同一个能力保留两套命名。
5. **不留兼容层，不留双命名。** 不要新增转发旧路径的 shim 模块，也不要在内核里加 CamelCase 别名或 `Xxx = xxx` 这类兼容赋值。新增能力只写 snake_case 的正式实现。
6. **平台差异逻辑收敛在对应平台模块内**，不要散落在命令入口或壳里。
7. **动作的输入用 `ACTION_PARAMS` 声明，不要在动作处理函数里 `input()`。** 需要新参数时给 `ActionParam` 加一条规格（含 `kind` / `choices` / `default`），命令行壳与交互式壳会自动同步。

新增或修改内核 API 时，同步检查 [`docs/architecture.md`](./docs/architecture.md) 与 [`docs/bilibili.md`](./docs/bilibili.md) 是否需要更新。

## 分支与提交规范

- `main` 为受保护分支，禁止直接推送，所有改动通过 Pull Request 合入。
- 分支命名：`feat/<简短描述>`、`fix/<简短描述>`、`docs/<简短描述>`、`chore/<简短描述>`。
- 提交信息遵循 [Conventional Commits](https://www.conventionalcommits.org/zh-hans/)：

```
<type>(<scope>): <简短说明>

<可选正文：为什么这么改>
```

常用 `type`：`feat`、`fix`、`docs`、`style`、`refactor`、`perf`、`test`、`build`、`ci`、`chore`。
`scope` 建议填写平台名，例如 `feat(bilibili): 支持按 BV 号下载`。

- 一个提交只做一件事，避免把格式化改动和功能改动混在一起。

## 代码风格

- 使用 [Ruff](https://docs.astral.sh/ruff/) 检查与格式化，行宽 88（Ruff 默认）。
- 提交前请执行：

```bash
ruff check . --fix
ruff format .
```

- **CI 会自动修复**：来自本仓库分支的 PR 若存在格式/lint 问题，`Auto Fix` workflow 会自动执行上述命令并把补丁提交回 PR 分支，同时评论提醒作者确认补丁未篡改源代码。来自 fork 的 PR 无法自动回推，需在本地按上述命令修复。
- **维护者配置**：建议在仓库 Settings → Secrets 中配置 `ROBOT_PAT`（机器人账户的 PAT，`contents: write`）。未配置时补丁由 `GITHUB_TOKEN` 推送，GitHub 会把后续 PR workflow 标记为 `action_required` 需人工批准。
- `pyproject.toml` 的 `[tool.ruff.lint] ignore` 中已忽略语义等价的改写类规则（如可变默认参数、类型注解现代化），这类写法不影响 CI，交由评审决定。
- 命名使用小写加下划线；模块内部函数以下划线开头表示私有（公开 API 的既有模块名除外）。
- 公开的函数、类与方法需要写文档字符串，说明参数、返回值与抛出的异常。

## 测试

- 测试使用 `pytest`，内核测试放在 `tests/core/<模块路径>/` 下，壳侧测试放在 `tests/cli/` 下，门面测试为 `tests/test_facade.py`。
- 修复 Bug 时请附带一个能在修复前失败的用例。
- 依赖网络的用例请标记为 `@pytest.mark.integration`，保证默认测试可以离线运行。
- 涉及内核对外行为（进度事件顺序、回调异常隔离、结构化异常）的改动请补充对应用例，可参考 `tests/core/bilibili/test_download_progress.py`。

```bash
pytest -q
```

## 提交 Pull Request

1. 确认分支基于最新的 `main`，并已通过本地 lint 与测试。
2. 按 [PR 模板](.github/PULL_REQUEST_TEMPLATE.md) 填写变更说明、关联 Issue 与验证方式。
3. 保持 PR 聚焦：一个 PR 解决一个问题；体量过大请拆分。
4. 若改动涉及命令行参数、配置文件格式或平台支持列表，请同步更新 `README.md` 与 `docs/`。
5. 若改动涉及内核 API、依赖方向或新增壳，请同步更新 [`docs/architecture.md`](./docs/architecture.md)。
6. 至少一名维护者评审通过后由维护者合并，合并方式为 Squash merge。

评审意见请在原分支继续提交，不要关闭后重开 PR。

## 安全相关问题

请**不要**通过公开 Issue 报告安全漏洞，按 [安全策略](./SECURITY.md) 私下联系维护者。
