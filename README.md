<p align="center"><a href="START.md"><img src="assets/cover.png" width="100%" alt="AI Infrastructure Research"></a></p>

<h3 align="center">复制这段话，发给你的编程助手</h3>

```text
请从以下仓库新建本地副本，按 AGENTS.md 只读验证两个演示案卷。
解释达到 10 MW 需要多少机柜，以及还缺什么证据才能确认通电。不要启动在线服务。
https://github.com/MinXanadu/ai-infrastructure-research
```

<p align="center"><sub>Linux 或 macOS · Python 3.11–3.14 · 离线演示无需密钥</sub></p>

<p align="center">
  <a href="https://github.com/MinXanadu/ai-infrastructure-research/stargazers"><img src="https://img.shields.io/github/stars/MinXanadu/ai-infrastructure-research" alt="GitHub stars"></a>
  <a href="https://github.com/MinXanadu/ai-infrastructure-research/actions/workflows/verify.yml"><img src="https://github.com/MinXanadu/ai-infrastructure-research/actions/workflows/verify.yml/badge.svg" alt="Verify"></a>
  <img src="https://img.shields.io/badge/Python-3.11%20%E2%80%93%203.14-blue" alt="Python 3.11–3.14">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue" alt="MIT"></a>
</p>

<p align="center">简体中文 | <a href="README.en.md">English</a> &nbsp; · &nbsp; <strong><a href="START.md">部署指南</a> · <a href="AGENTS.md">接入 Agent</a></strong> &nbsp; · &nbsp; <a href="#一座机房两道问题">定量案例</a> · <a href="docs/automation.md">自动研究</a></p>

<p align="center">如果这个项目对你有帮助，欢迎点亮右上角的 ★ Star。</p>

## AI Infrastructure Research 是什么？

一座机房规划了 80 个机柜，每柜 120 kW。它能承载 10 MW 吗？如果电力公司已为它预留容量，能说它已经投运吗？

这个工具把 AI 基础设施研究拆成可核对的案卷。你可以改动机柜数量，追溯每个数字的出处，等验收材料公开后再回看原来的判断。在线模式还可跟踪 GPU、HBM、先进封装和云厂商资本开支。

## 研究工作台

![研究概览 · 合成演示数据](assets/dashboard.png)

**无需密钥即可体验。** 在项目根目录运行 `python3 -B scripts/briefing.py inbox`，打开 [本地工作台](http://127.0.0.1:8765) 并选择「查看演示」。点顶部外观按钮切换夜间、浅色和跟随系统。切换 7、14、30 天的研究活动，点开案卷对比旧判断，或按回验状态筛选预测。演示资料与实际研究分开。

开启在线服务后，独立审稿会核对引文、研究口径、反例和预测条件。通过后，新证据进入本机版本账本。到期预测由两次互不知晓对方结论的读数核验。没有可靠结果的预测继续待证。

[自动修订、审稿与历史回验 →](docs/desk.md)

## 离线体验

在仓库根目录执行，无需密钥或网络。两个教学案卷均为虚构数据，独立于在线研究。

```bash
python3 -B scripts/verify_system.py && python3 -B scripts/research_cycle.py --brief
```

首条命令输出的 JSON 应包含 `"integrity": "PASS"` 和 `"case_count": 2`。随后查看 `results`。第一次出现 `changed: true` 表示尚未保存本地报告。以上两项检查只读，`-B` 会禁止生成字节码缓存。

[服务器安装与排错 →](START.md)　 [不使用 Git，下载 ZIP →](https://github.com/MinXanadu/ai-infrastructure-research/archive/refs/heads/main.zip)

## 一座机房，两道问题

### 01　规划的 IT 负载能达到 10 MW 吗？

[模拟站点记录](data/demo/site.json)给出 80 个计划机柜，每柜额定负载 120 kW。[负载案卷](data/research/cases/DEMO-LOAD.json)把机柜数量设为 60–100 个，保持单柜功率不变。

| 部署情景 | 机柜 | IT 负载 | 相对 10 MW |
| :-- | --: | --: | --: |
| 首期 | 60 | 7.20 MW | −2.80 MW |
| **基准** | **80** | **9.60 MW** | **−0.40 MW** |
| 首次达标 | 84 | 10.08 MW | +0.08 MW |
| 扩容 | 100 | 12.00 MW | +2.00 MW |

模型返回 `assumption_sensitive`。10,000 ÷ 120 ≈ 83.33，机柜按整数计，所以至少需要 **84 柜**。下一步最值得核对的是最终验收数量。这里计算的是额定 IT 负载，未计入制冷，也没有测量实际用电。

### 02　电力预留能证明已经投运吗？

[通电案卷](data/research/cases/DEMO-POWER.json)读的是同一份记录。预留状态已填写，验收字段为空。电网工程可能延期，也可能已经通电但记录尚未公开。此时保留两种解释，请求带日期的送电验收和带载测试记录。程序不会替缺失的证据生成投运概率。

## 已经有自己的 Agent？

把仓库链接交给 Hermes、个人 Agent 或自建 harness，让它读取 [AGENTS.md](AGENTS.md)。能执行命令、检索、读原文和独立审稿的宿主可以直接使用自己的工具，**无需为本项目另配密钥**。项目不扫描个人配置，也不接管宿主的推送权限。

```sh
python3 -B scripts/agent.py plan
```

[宿主协议与零配置接入](docs/agents.md) · [独立部署与模型选择](docs/providers.md)

## 自动研究

**模型和搜索服务可独立选择。** 独立部署支持 OpenAI、Anthropic、Gemini、Z.AI 及自定义兼容接口，可搭配 Tavily 或 Z.AI 搜索。服务定时检索 GPU、HBM、先进封装、电力和云厂商资本开支。每条判断附带原文短引、竞争解释、翻转条件和下一步核验建议。

| 北京时间 | 工作内容 | 交付 |
| --- | --- | --- |
| 每天 08:00 | 检索最近一天的报道，过滤缺失正文或日期的结果 | 日报 |
| 周一 09:30 | 结合近七天的本地材料与新检索，比较变化 | 周报 |
| 季度首月 15 日 10:00 · 可选 | 回顾 90 天本地材料，补查近月信息 | 季度简报 |

使用 Linux 或 macOS、Git 和 Python 3.11–3.14。建议在新的普通用户目录中运行。

```bash
git clone --depth 1 https://github.com/MinXanadu/ai-infrastructure-research.git
cd ai-infrastructure-research
(umask 077 && cp -n .env.example .env)
```

以下为默认配置示例，其他供应商见[配置表](docs/providers.md)。在 `.env` 填入 `OPENAI_API_KEY` 和 `TAVILY_API_KEY`，再启动。服务到点后会调用计费接口，首次启动若已过当天计划时间，会立即执行当天任务。

```bash
python3 -B scripts/briefing.py check && python3 -B scripts/briefing.py serve
```

打开 [本地工作台](http://127.0.0.1:8765)，允许通知并保持页面打开。生成的 HTML、Markdown 和证据 JSON 存在 `local/reports/`。需要关掉浏览器后仍推送到其他设备，可增加一个 Discord 或通用 Webhook 地址。没有配置地址时，研究结果只送到本机。

[服务器常驻与推送设置 →](docs/automation.md)　 [研究方法与使用边界 →](#使用边界)

## 从问题到回验

| 研究环节 | 可以做什么 | 入口 |
| :-- | :-- | :-- |
| 核对证据 | 检查文件哈希、已提供的披露日期、JSON 字段绑定与单位 | [系统检查](scripts/verify_system.py) |
| 比较情景 | 计算上下界、单变量敏感度和可定位的阈值 | [驱动模型](scripts/driver_model.py) |
| 安排取证 | 列出待核线索、反证条件与到期观察项 | [案卷索引](scripts/research_tick.py) · [观察清单](scripts/watch_due.py) |
| 保留判断 | 登记新版本、对比输入变化、生成 Markdown 和 JSON 快照 | [研究循环](scripts/research_cycle.py) |
| 回看结果 | 按原版检查误差，单独登记并评估二元预测 | [预测登记](scripts/forecast_register.py) · [结果回验](scripts/forecast_review.py) |
| 跟踪事件 | 记录候选事件、证据门槛与状态变化，默认留在本地 | [事件账本](scripts/alert_machine.py) |

<details>
<summary><strong>常用命令与输出路径</strong></summary>

```bash
python3 -B scripts/research_tick.py --compact
python3 -B scripts/watch_due.py
python3 -B scripts/research_cycle.py --review
python3 -B scripts/forecast_review.py
```

需要保存报告时，在自己的可写副本中执行 `python3 scripts/research_cycle.py --apply`。打开 `output/research-current.md` 阅读，或让 Agent 解析 `output/research-current.json`。历史快照保存在 `output/research-history/`。相同输入重复执行不会新增快照。

</details>

## 使用边界

- **资料范围**　仓库只附合成样例。在线简报使用新抓取材料，仅自动维护 local/reports/desk 中的研究历史，手工工作区保持独立。引文匹配仅检查文字存在，无法独立认定事实或消息来源相互独立。
- **证据质量**　`PASS` 表示本地检查通过。来源真实性、口径和因果关系仍需人工核实。缺少结果证据时，回验保留未决状态。
- **模型解释**　情景范围由输入假设决定，不能当作置信区间。单变量分析可能遗漏交互影响。结果仅用于研究。
- **本地写入**　用独立副本保存自己的资料。示例账本受 Git 跟踪，写入后请勿把个人记录推回公共仓库。

---

[接入手册](START.md) · [自建案卷](docs/guide.md) · [研究技能](agent/skills/ai-infrastructure-intelligence/SKILL.md) · [测试记录](https://github.com/MinXanadu/ai-infrastructure-research/actions) · [MIT 许可](LICENSE) © MinXanadu

代码、文档和随附合成示例按 MIT 许可发布。自行接入的第三方资料遵循各自的授权条款。
