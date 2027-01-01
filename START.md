# 服务器与 Agent 部署 · Server and agent setup

[已有 Agent / Host mode](docs/agents.md) · [自定义供应商 / Provider selection](docs/providers.md)

[中文首页](README.md)　/　[English overview](README.en.md)　/　[Agent instructions](AGENTS.md)

> **自动研究与定时推送 · Scheduled research and delivery**　[两把密钥启动 · Two-key setup](docs/automation.md)
>
> 以下步骤用于离线复算，独立于在线服务。The following checks work offline.

## 1　准备环境 · Environment

使用普通账号和新的目录。Linux 服务器只需 Git 和 Python 3.11–3.14。使用 ZIP 时解压后进入项目目录，从第二段开始。所有命令均在项目根目录运行。若服务器默认 Python 较旧，可将下文的 python3 换成 python3.11。

Use a new directory under a regular account. Install Git and Python 3.11–3.14. For a ZIP, extract it and start at the second block in the project root. Substitute python3.11 if the default interpreter is older.

```sh
git clone --depth 1 https://github.com/MinXanadu/ai-infrastructure-research.git
cd ai-infrastructure-research
```

```sh
unset AI_INFRA_ROOT ALERT_MACHINE_ROOT AI_INFRA_ONESHOT_APPROVE
export PYTHONUTF8=1
python3 --version
python3 -B scripts/verify_system.py && python3 -B scripts/research_cycle.py --brief
python3 -B scripts/research_tick.py --compact
```

## 2　验收 · Acceptance

| 检查 Check | 预期 Expected | 含义 Meaning |
| --- | --- | --- |
| verify_system | `PASS` · 2 cases · 2 versions | 文件和案卷可读取，原始版本可追溯 / Consistent demo files and archived versions |
| DEMO-LOAD | `9600 kW` · `assumption_sensitive` | 低高值跨越阈值 / Range straddles 10 MW |
| DEMO-POWER | `method: mechanism` | 等待带载验收 / Load test still needed |
| research_tick | `status: analyzed` · `detail_required: true` | 继续读案卷 / Open the full cases |

Agent 要检查 JSON 中的 status，尤其是研究索引，即使命令退出码为零也可能报告 needs_agent_repair。首次运行没有已保存报告，输入变化标志为真。样例日期固定，到期标志随系统日期变化。

Agents should inspect JSON status. The index can return needs_agent_repair even with exit code zero. The first run has no saved report. Demo dates are fixed, while due flags follow the system date.

## 3　独立工作区 · Separate writable copy

可选步骤。以下命令从 Git 中导出干净副本，不含远端配置。选择尚不存在的目录，执行后在副本内操作。无需开放端口。若通过 ZIP 安装，另解压一份即可。

Optional. Export a clean working copy without Git remotes to a new directory. Run subsequent commands inside that copy. No open port is required. ZIP users can extract a second copy.

```sh
mkdir ../infra-work && git archive HEAD | tar -x -C ../infra-work
cd ../infra-work
python3 -B scripts/verify_system.py && python3 -B scripts/research_cycle.py --apply
python3 -B scripts/research_cycle.py --check-current --brief
python3 -B scripts/research_cycle.py --review
```

报告位于 output/research-current.md 和同名 JSON。首次保存后，未改动输入时应显示 changed 为 false。回验没有真实结果时 resolved 为 0。升级时在新目录验证，保留原目录里的 data、state、output 和本地证据，避免直接覆盖。

Read output/research-current.md and the matching JSON. After saving, unchanged inputs give changed=false. With no observed outcomes, resolved is zero. Verify upgrades in a fresh directory. Back up data, state, output and your evidence together before migrating.

## 4　排错 · Troubleshooting

| 现象 Symptom | 处理 Action |
| --- | --- |
| Python version / encoding | 用 Python 3.11–3.14，设置 PYTHONUTF8=1 / Select a supported interpreter and enable UTF-8 |
| artifact integrity mismatch | 核对换行符、文件和账本版本，用新副本重试 / Compare line endings and ledger versions with a fresh checkout |
| blocked_evidence | 检查来源路径、日期、哈希与单位，保留旧证据 / Check source paths, dates, hashes and units. Preserve prior evidence |
| run.lock | 先确认是否仍有写入进程，避免并发写入 / Check for an active writer before recovery. Serialize writes |
| Permission denied | 只读使用 -B，保存用自己的可写副本 / Use -B for read-only runs and a user-owned copy for writes |

## 5　开发测试 · Development tests

只在全新副本运行样例回归测试。安装 pytest 需要包索引或本地缓存。日常使用无需安装任何包。

Run the fixture suite in a fresh checkout. Installing pytest needs a package index or local cache. Normal execution uses only the standard library.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-tests.txt
.venv/bin/python -m pytest -q
```

[自建案卷 · Create a case →](docs/guide.md)
