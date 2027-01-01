# 自动研究与投递 · Scheduled research and delivery

[已有 Agent / Host mode](agents.md) · [自定义供应商 / Provider selection](providers.md)

[中文](../README.md) · [English](../README.en.md) · [离线安装 / Offline](../START.md) · [示例配置 / Settings](../.env.example)

## 01　启动 · Start

从仓库根目录执行。Linux / macOS，Python 3.11–3.14，系统需有时区数据库。无需安装 Python 包。首次复制后，在本地编辑器中填入所选服务的凭据，避免将密钥放进命令历史。使用独立账号，避免在多人共享主机上直接开放本地收件箱。

Run in the checkout on Linux or macOS with Python 3.11–3.14 and system time zone data. No runtime packages required. Create the file once, then edit it locally. Keep secrets out of terminal history. Use a dedicated account and avoid exposing the inbox on shared hosts.

```sh
(umask 077 && cp -n .env.example .env)
chmod 600 .env
```

| 设置 Setting | 用途 Purpose |
| --- | --- |
| OPENAI_API_KEY | [OpenAI Chat Completions](https://platform.openai.com/docs/api-reference/chat/create) · 默认模型 / default model gpt-4.1-mini |
| TAVILY_API_KEY | [Tavily Search](https://docs.tavily.com/documentation/api-reference/endpoint/search) · 带日期的新闻正文 / dated news extracts |
| MODEL_URL / MODEL | 可选完整接口地址和模型名，需支持 JSON object / optional full compatible endpoint and model with JSON object support |
| TOPICS | 用竖线分隔 1–8 个主题，默认 4 个 / 1–8 pipe-separated topics, four by default |
| LANGUAGE | zh 或 en / zh or en |
| TIMEZONE | 默认 Asia/Shanghai，使用 IANA 时区 / IANA time zone |
| DAILY_AT / WEEKLY_AT | 本地时间 08:00 / 周一 09:30，24 小时制 / local 24-hour times, weekly on Monday |
| QUARTERLY | on 开启季度首月 15 日 10:00 任务 / optional Jan, Apr, Jul, Oct 15 at 10:00 |
| DAILY_PUSH | all 每日通知，important 仅重要事件 / all or important |
| INBOX | on 默认绑定本机 127.0.0.1:8765，off 关闭 / loopback only, off to disable |
| PUSH_URL / PUSH_FORMAT | 可选外部接收端，json 或 discord / optional external destination, json or discord |

环境变量优先。配置文件只接受每行 KEY=value，不解析引号、变量或命令。变更后重启进程。替换 MODEL_URL 或 SEARCH_URL 会把对应密钥交给新地址，只使用已确认的服务。

Environment variables override the file. Use literal KEY=value lines without quotes or shell expansion. Restart after edits. Changing MODEL_URL or SEARCH_URL sends the corresponding key to the new endpoint. Use only trusted providers.

```sh
python3 -B scripts/briefing.py check
python3 -B scripts/briefing.py serve
```

**费用与数据**　check 只校验配置格式。serve 每五分钟检查一次，当日过点会立即运行，停机期间跨日的任务不补跑。每次尝试默认最多四个搜索请求和两次模型调用（撰稿、审稿）。另每天最多核验两项到期预测，每项最多一次检索与两次模型读数。失败后间隔一小时，自动模式每个日期、每类任务最多尝试三次。手动命令可绕过尝试次数限制。搜索商收到主题或待核指标，撰稿和审稿模型会收到来源片段、近期自动案卷摘要或回验所需的指标信息。授权接收端只收到简报。原始证据 JSON 请保留在私有目录。

**Costs and data** · Check validates local configuration only. Serve checks every five minutes and runs outstanding jobs for today, without backfilling prior dates. Each attempt defaults to up to four searches and two model requests (writer and reviewer). Up to two due forecasts per day add one search and at most two readings each. Serve waits an hour on errors. Automatic generation is limited to three attempts per date and report type. Manual runs bypass this cap. Search receives topics or forecast queries. Model providers receive source extracts and recent case summaries or outcome metrics. Only the brief goes to a configured receiver. Keep the evidence JSON private.

## 02　查看和推送 · Delivery

- **浏览器 / Browser**　打开 [本地收件箱](http://127.0.0.1:8765)，允许通知，保持页面打开。每 30 秒刷新，通知仅针对页面打开后到达的新报告。浏览器和系统需要支持通知。Open the inbox and allow notifications. Leave the tab open. It polls every 30 seconds and alerts on new reports only, subject to browser and OS support.
- **远程服务器 / Remote host**　在个人电脑运行 `ssh -N -L 8765:127.0.0.1:8765 user@server`，再打开本地链接。Use the SSH tunnel from your own computer. The inbox has no login and must stay on loopback.
- **Discord**　设置 PUSH_FORMAT=discord 和 PUSH_URL 为频道 Webhook。只发送前 1850 个字符，禁用自动提及。Set PUSH_URL to the channel webhook and PUSH_FORMAT=discord. Messages are truncated to 1,850 characters with mentions disabled.
- **通用 Webhook / Generic webhook**　PUSH_FORMAT=json 通过 HTTPS POST 发送 id、markdown、html。服务端应按 Idempotency-Key 去重。2xx 仅表示 HTTP 接受。远端成功后本地中断可能导致重送。An HTTPS POST carries id, markdown and html. Deduplicate by Idempotency-Key. A 2xx indicates acceptance only. A crash before the local receipt can result in a duplicate.
- **重要事件 / Important only**　important 要求模型标为高重要性、有至少两个不同主机的引文，且至少一份被引正文片段在近七天日报中未出现。仍保存普通日报。不同主机可能转载同一稿，不能视为已经独立核实。High priority needs two cited hostnames and a cited extract unseen in the prior seven days of briefs. Hostnames cannot prove independence. Routine reports remain available.

## 03　长期运行 · Linux service

将仓库克隆到 ~/ai-infrastructure-research，先完成上方配置并停止前台 serve。部署模板使用用户级 systemd。若 Python 不在服务默认 PATH，请在模板中填写 Python 绝对路径。

Clone to ~/ai-infrastructure-research and configure the chosen providers. Stop the foreground process before installing this user service. Use an absolute Python executable path if needed.

```sh
mkdir -p ~/.config/systemd/user
cp deploy/research.service ~/.config/systemd/user/ai-research.service
systemctl --user daemon-reload
systemctl --user enable --now ai-research.service
systemctl --user status ai-research.service
```

注销后仍要运行时，管理员需允许该用户的 lingering。用 `journalctl --user -u ai-research.service` 查看日志，用 `systemctl --user disable --now ai-research.service` 停止并取消自启。

Running after logout requires user lingering on the host. Use the journal command above to inspect logs and the disable command to stop and disable the service.

## 04　复核 · Review

| 命令后缀 / Mode for python3 -B scripts/briefing.py | 行为 / Action |
| --- | --- |
| backtest | 仅检查到期预测，不投递 / due forecasts only, no delivery |
| check | 仅校验本地配置 / validate settings offline |
| daily / weekly / quarterly | 当日手动生成，可能同时投递积压报告 / generate once today and drain pending deliveries |
| tick | 检查今天到期任务并投递 / one scheduler pass and delivery |
| retry | 只重试待投递报告 / retry pending delivery only |
| inbox | 单独启动本地收件箱 / standalone inbox |

报告目录为 `local/reports/YYYY-MM-DD-daily/` 等，含 brief.html、brief.md 和 brief.json。后者记录查询、采集时间、发布日期、来源、每份正文前 2400 个规范化字符及其哈希、引文和覆盖缺口。日、周、季任务同日同类型只保留首份成功结果。每次生成都会尝试投递积压队列。若接收地址变更，先核对 pending.json 与旧地址的关系，程序不会自动转投新地址。

Each date and report type gets one completed folder. Inspect brief.json for queries, collection times, publication dates, source URLs, the first 2,400 normalized characters per extract, hashes, citations and coverage gaps. The first successful version wins. Pending deliveries stay bound to the original destination.

**研究边界**　搜索每个主题最多三条候选。周报和季报另抽取最多十二份历史材料，季度新检索只覆盖近月。日期缺失、正文过短、无可用引文时可能无法生成。摘要不代替正文。没有合格材料或引文核验失败时停止发布并记录错误，部分主题失败时标注缺口。模型可误解真实引文。自动修订与回验只写入[独立工作台](desk.md)。手工案卷请按[研究手册](guide.md)复核。

**Scope** · Each search yields up to three candidates per topic. Weekly and quarterly briefs can add up to twelve archived extracts. Quarterly fresh search covers one month. Missing dates, short bodies or unsupported quotes can prevent publication. Partial coverage is flagged. Models can misinterpret real quotations. Reviewed updates use a [dedicated portfolio](desk.md), separate from manual files. See the [field guide](guide.md) for adjudication.
