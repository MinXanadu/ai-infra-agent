# 研究工作台 · Research dashboard

[已有 Agent / Host mode](agents.md) · [自定义供应商 / Provider selection](providers.md)

[首页](../README.md) · [English](../README.en.md) · [服务配置 / Service settings](automation.md)

## 1　离线体验 · Offline tour

```sh
python3 -B scripts/briefing.py inbox
```

打开 [127.0.0.1:8765](http://127.0.0.1:8765)。点击「查看演示」可浏览虚构的产业主题、版本、报告、评分及驳回记录。点击「返回工作区」恢复本地数据。页面无第三方脚本。导出的 JSON 包含当前所选工作区的全部面板数据，筛选只影响显示。真实导出请私密保存。

Choose **EN**, then **View demo**. All example companies, numbers, predictions and audit events are fictional. Switch back to see the local portfolio. The export contains the selected workspace's complete dashboard data, regardless of visible filters. Keep live exports private.

- **概览 / Overview**　7、14、30 天曲线分别统计各报告的来源条目与新登记版本。跨报告的重复来源会分别计入。Coverage counts current cases by category. Source counts include repeats across reports.
- **研究案卷 / Cases**　点开一个主题，看历次版本的证据、变化、口径、反证、下次核验及数值门槛。Open a topic for its source links, revisions, quantitative thresholds, competing explanations and next checks.
- **预测回验 / Forecasts**　按状态筛选，检查预测概率、截止日、实际值和误差。The mean Brier score is the average squared difference between probability and binary outcome. Lower is better. Only resolved items count. The default 50% baseline scores 0.25.
- **独立审稿 / Review**　查看撰稿和审稿模型、判定、理由和输入指纹。A rejection blocks the draft, including delivery, case updates and new forecasts. Past due forecasts are checked separately.
- **报告库 / Reports**　查看覆盖缺口与投递状态。真实报告可打开本地 HTML。Delivery status reflects HTTP acceptance, not proof of reading.

## 2　自动运行 · Online cycle

按[配置手册](automation.md)填入模型和搜索密钥。停止上面的独立 inbox 后运行 serve。该命令使用独立目录 local/reports/desk，首次运行从空白账本开始。使用 --directory 时，desk 位于指定报告目录之下。

Configure the selected providers, stop the standalone inbox and run the service. Its desk starts empty. The checkout's teaching cases and other repositories are never scanned for history.

```sh
python3 -B scripts/briefing.py check
python3 -B scripts/briefing.py serve
```

**模型和费用 / Models and costs**　默认撰稿模型为 gpt-4.1-mini，审稿为 gpt-4.1，沿用同一密钥。自定义兼容接口时需确保两个模型都可用。可设置 REVIEW_MODEL；如果另设 REVIEW_URL，需要同时设置 REVIEW_API_KEY。每次成功生成简报通常调用两次模型。审稿使用独立请求、系统指令和上下文，没有写入或推送工具。审稿依据相同的证据片段，无法保证来源独立或结论正确。

The reviewer is a separate model request with its own instructions, no shared conversation and no write tools. By default both roles share a provider and key. Configure REVIEW_MODEL for a compatible provider. A different REVIEW_URL requires an explicit REVIEW_API_KEY. Both roles must support JSON object output. A second opinion on shared source material cannot independently authenticate the source.

**案卷更新 / Revisions**　只有获得批准且出现新正文指纹的判断才会建立或修订案卷。同一类别与标准化主题名关联历史，名称变化可能新建案卷。定量观测要求在同一引文中出现期间、指标、数值、门槛和对应单位。门槛、方向、单位或期间变化另建口径。没有合适数值时使用机制案。每次更新保存原始版本及上一版摘要，重算研究视图，不自动修改手工建立的复杂模型。

Reviewed findings with a new extract fingerprint enter a versioned portfolio. Category and normalized subject identify a case. Renaming a subject can split its history. Numerical observations require a quoted metric, period, actual and target with units. Scope changes get a distinct series. Otherwise the engine uses mechanism cases. It never rewrites manually designed models.

```sh
python3 -B scripts/research_cycle.py --root local/reports/desk --brief
```

在首个通过审稿的简报后运行上面的只读命令。备份整个 local/reports 目录，包含原文片段、审稿意见、案卷版本、登记账本、历史快照和投递回执。不要手工修改账本。Use this read-only command after the first approved report. Back up the entire local/reports tree together.

## 3　历史预测 · Backtesting

有明确、可核验的未来数字披露时，每份简报最多预登记一个二元预测。程序保存时间、概率、阈值、单位、主体、官方披露域名和判定期间。同一主体、指标、单位与期间不重复登记。没有合适预测时允许为空。

For a measurable future disclosure the writer may propose at most one binary prediction per report. The issuer hostname must match a citation and pass review. The model's probability is an estimate. The registration must precede the cutoff, and an exact publication witness must support it.

```sh
python3 -B scripts/briefing.py backtest
```

此命令联网，手动与定时共用每天最多两项的额度。每项一次定向检索，取得合格材料后再由两个独立会话读取结果。两者均看不到原预测概率、方向和彼此答案。仅接受截止日期次日起的指定主机披露，要求引文含主体、期间、指标和紧邻单位的数值。读数冲突、未披露、口径不符都不判负。已登记结果不重新评分写入，后续更正需人工处理。

This network command checks due items without sending reports. Manual and scheduled checks share a two-item daily limit. Each uses one targeted search and up to two separate readings. Neither session sees the prediction direction, probability or the other answer. Both must agree on a dated observation from the designated host published after the cutoff day. Missing, conflicting and mismatched readings stay open. Resolved items are immutable. Corrections require manual review.

## 4　可选导入 · Explicit opt-in migration

仅导入自己获授权的旧版预测。程序默认不导入任何外部历史。先在工作区外创建 bindings.json，仅列出允许进入自动检索的预测 ID、域名和披露期间。示例中的占位值应替换。

Only import authorized forecasts. Create an external bindings file listing the exact IDs, issuer hosts and periods you authorize for future online checks. Replace the placeholders below.

```json
{"P-EXAMPLE-01":{"domain":"issuer.example","period":"2027Q1"}}
```

```sh
python3 -B scripts/import_history.py --source /path/to/own-workspace --bindings /path/to/bindings.json
```

导入本身离线，保留原时间与来源见证，仅复制所选预测和已有结果。缺少可验证的截止前原版、存在冲突、已被修改的账本会被拒绝。之后的在线回验会将预测对象、期间、指标和单位发送给配置的搜索与模型服务。不能授权时请勿导入。

Migration is offline and preserves the original registration witness. No historical scores are fabricated. A missing or late witness, altered ledger or conflicting mapping blocks import. Once imported, the subject, period, metric and unit may be sent to configured providers by later online checks.

## 5　夜间模式与离线快照 · Appearance and offline export

顶部外观按钮切换跟随系统、夜间和浅色模式，偏好保存在浏览器本机。独立报告页跟随系统。Use the top appearance control to cycle through system, dark and light modes. The browser retains the preference. Individual report pages use the system theme.

```sh
python3 -B scripts/export_dashboard.py local/dashboard.html --theme dark
```

将面板、审稿摘要和报告正文嵌入一份本地 HTML，文件名已存在时拒绝覆盖。快照可离线使用，来源链接需要联网。导出内容可能包含敏感研究，请不要提交或公开。This creates a private self-contained HTML snapshot including reports. Use a fresh filename. External citations require a connection. Never commit a live export.
