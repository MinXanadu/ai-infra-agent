![AI Infra Agent · 从芯片与机柜到电网](assets/cover.png)

<div align="center">

**简体中文**　 /　 [English](README.en.md)

# AI 产业链研究工具

从一条披露追到原始证据，算清关键假设变化时，结论会在哪里翻转。

[![Verify](https://github.com/MinXanadu/ai-infra-agent/actions/workflows/verify.yml/badge.svg)](https://github.com/MinXanadu/ai-infra-agent/actions/workflows/verify.yml)
![Python](https://img.shields.io/badge/Python-3.11–3.14-237893)
![Offline](https://img.shields.io/badge/运行依赖-Python_标准库-07665e)
[![MIT](https://img.shields.io/badge/License-MIT-d59b45)](LICENSE)

[快速部署](#快速部署)　·　[案例拆解](#一座机房两道问题)　·　[Agent 接入](AGENTS.md)　·　[研究指南](docs/guide.md)　·　[使用边界](#使用边界)

</div>

AI Infra Agent 给研究员和编程 Agent 提供一套可复算的命令行工具。你提供问题、相互竞争的解释和本地证据，程序检查来源文件、单位与日期，计算情景区间，记录每一版判断，等结果出现后再回验。

适合研究机柜交付、GPU 供给、显存需求和电力约束。仓库带有两个**完全虚构**的教学案例，可直接离线运行。

## 快速部署

在 Linux 或 macOS 的普通用户终端运行。准备 Git 和 Python 3.11–3.14，无需数据库、GPU、模型密钥或常驻服务。

```bash
git clone --depth 1 https://github.com/MinXanadu/ai-infra-agent.git
cd ai-infra-agent
python3 -B scripts/verify_system.py && python3 -B scripts/research_cycle.py --brief
```

首条命令输出的 JSON 应包含 `"integrity": "PASS"` 和 `"case_count": 2`。随后查看 `results`。第一次出现 `changed: true` 表示尚未保存本地报告。以上两项检查只读，`-B` 会禁止生成字节码缓存。

**交给 Agent**　把下面这段话和仓库地址一起发给它。

> 在新目录拉取仓库，先读 AGENTS.md。只读验证后，解释 DEMO-LOAD 为什么要到第 84 个机柜才能达到 10 MW，再用 DEMO-POWER 说明还缺哪份验收记录。注明案卷版本、证据路径和日期。不要联网补数、写入或推送。

[服务器安装与排错 →](START.md)　 [不使用 Git，下载 ZIP →](https://github.com/MinXanadu/ai-infra-agent/archive/refs/heads/main.zip)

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

- **资料范围**　公开版只附合成样例。真实数据、私有研究、供应商插件、账号和调度配置均未随包提供。实时检索和模型推理由接入方配置。
- **证据质量**　`PASS` 表示本地检查通过。来源真实性、口径和因果关系仍需人工核实。缺少结果证据时，回验保留未决状态。
- **模型解释**　情景范围由输入假设决定，不能当作置信区间。单变量分析可能遗漏交互影响。结果仅用于研究。
- **本地写入**　用独立副本保存自己的资料。示例账本受 Git 跟踪，写入后请勿把个人记录推回公共仓库。

---

[接入手册](START.md) · [自建案卷](docs/guide.md) · [研究技能](agent/skills/ai-infrastructure-intelligence/SKILL.md) · [测试记录](https://github.com/MinXanadu/ai-infra-agent/actions) · [MIT 许可](LICENSE) © MinXanadu

代码、文档和随附合成示例按 MIT 许可发布。自行接入的第三方资料遵循各自的授权条款。
