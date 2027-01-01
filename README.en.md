<p align="center"><a href="START.md"><img src="assets/cover.png" width="100%" alt="AI Infrastructure Research"></a></p>

<h3 align="center">Copy this prompt and send it to your coding agent</h3>

```text
Clone the repository below into a new directory. Follow AGENTS.md to verify both demos read-only.
Explain how many racks reach 10 MW and what would prove commissioning. Keep online services off.
https://github.com/MinXanadu/ai-infrastructure-research
```

<p align="center"><sub>Linux or macOS · Python 3.11–3.14 · No API keys needed for the demo</sub></p>

<p align="center">
  <a href="https://github.com/MinXanadu/ai-infrastructure-research/stargazers"><img src="https://img.shields.io/github/stars/MinXanadu/ai-infrastructure-research" alt="GitHub stars"></a>
  <a href="https://github.com/MinXanadu/ai-infrastructure-research/actions/workflows/verify.yml"><img src="https://github.com/MinXanadu/ai-infrastructure-research/actions/workflows/verify.yml/badge.svg" alt="Verify"></a>
  <img src="https://img.shields.io/badge/Python-3.11%20%E2%80%93%203.14-blue" alt="Python 3.11–3.14">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue" alt="MIT"></a>
</p>

<p align="center"><a href="README.md">简体中文</a> | English &nbsp; · &nbsp; <strong><a href="START.md">Setup</a> · <a href="AGENTS.md">Agent guide</a></strong> &nbsp; · &nbsp; <a href="#one-site-two-questions">Worked example</a> · <a href="docs/automation.md">Automation</a></p>

<p align="center">If you find AI Infrastructure Research useful, give it a ★ on GitHub.</p>

## What AI Infrastructure Research is

A site plans to install 80 racks at 120 kW each. Can it deliver 10 MW of IT load? If the utility has reserved capacity, can you count the site as operational?

Each research case connects a claim to its sources, assumptions and follow-up checks. Change the rack count, trace a number to the original record, then revisit the conclusion when acceptance documents arrive. Scheduled reports also cover GPUs, HBM, advanced packaging and cloud spending.

## Research dashboard

![Research dashboard with synthetic data](assets/dashboard.png)

**Explore without API keys.** Run `python3 -B scripts/briefing.py inbox`, open the [local dashboard](http://127.0.0.1:8765), switch to English and choose **View demo**. Choose dark, light or system appearance. Compare versions, filter forecasts by status and inspect reviews. The demo stays separate from local research.

Online, a second model session checks citations, scope, competing explanations and forecast terms. Approved new evidence updates the local portfolio. Two independent readings of issuer results must agree before scoring a due prediction.

[Case revisions, independent review and backtesting →](docs/desk.md)

## Offline demo

Run inside the checkout without keys or network access. Both teaching cases are synthetic and separate from the online workflow.

```bash
python3 -B scripts/verify_system.py && python3 -B scripts/research_cycle.py --brief
```

Look for `"integrity": "PASS"` and `"case_count": 2`, then inspect `results`. On a fresh checkout, `changed: true` means there is no saved local report yet. Both commands are read-only. The `-B` flag suppresses bytecode caches.

[Server setup and troubleshooting →](START.md)　 [Download ZIP →](https://github.com/MinXanadu/ai-infrastructure-research/archive/refs/heads/main.zip)

## One site, two questions

### 01　Can planned IT load reach 10 MW?

The [synthetic site record](data/demo/site.json) lists 80 planned racks at 120 kW each. The [load case](data/research/cases/DEMO-LOAD.json) varies the count from 60 to 100 while holding rated power constant.

| Rollout | Racks | IT load | Gap to 10 MW |
| :-- | --: | --: | --: |
| Phase one | 60 | 7.20 MW | −2.80 MW |
| **Base** | **80** | **9.60 MW** | **−0.40 MW** |
| First crossing | 84 | 10.08 MW | +0.08 MW |
| Expansion | 100 | 12.00 MW | +2.00 MW |

The engine returns `assumption_sensitive`. Dividing 10,000 by 120 yields about 83.33. Whole racks put the first crossing at **84 racks**. Request the accepted rack count next. This calculation covers rated IT load only. Cooling and actual consumption remain unmeasured.

### 02　Does a power reservation prove commissioning?

The [power case](data/research/cases/DEMO-POWER.json) reads the same record. The reservation is documented, but the acceptance field is empty. Grid work could be delayed, or the site may be live with paperwork still pending. Keep both explanations open and request a dated utility acceptance record and a signed load test. The engine leaves the probability unspecified.

## Already have an agent?

Give Hermes, your personal agent or a custom harness the repository URL and [AGENTS.md](AGENTS.md). A host with shell access, search, page reading and isolated review can reuse its tools **without configuring project credentials**. The project never scans private profiles or inherits delivery routes in host mode.

```sh
python3 -B scripts/agent.py plan
```

[Host protocol](docs/agents.md) · [Standalone provider guide](docs/providers.md)

## Scheduled research

**Choose the model and search independently.** Use OpenAI, Anthropic, Gemini, Z.AI or a compatible endpoint with Tavily or Z.AI search to follow GPUs, memory, advanced packaging, power and cloud capital spending. Each finding includes a matched excerpt, a competing explanation, a reversal condition and a next check.

| Asia/Shanghai | Research task | Output |
| --- | --- | --- |
| Daily 08:00 | Search the last day and filter undated or snippet-only results | Daily brief |
| Monday 09:30 | Compare archived extracts with a fresh seven-day search | Weekly review |
| Jan, Apr, Jul, Oct 15 at 10:00 · optional | Review the 90-day archive with a month of fresh search | Quarterly brief |

Use a regular Linux or macOS account with Git and Python 3.11–3.14.

```bash
git clone --depth 1 https://github.com/MinXanadu/ai-infrastructure-research.git
cd ai-infrastructure-research
(umask 077 && cp -n .env.example .env)
```

For the default setup, set `OPENAI_API_KEY` and `TAVILY_API_KEY` in `.env`. Scheduled requests may incur charges. Starting after a scheduled time runs today's outstanding work immediately.

```bash
python3 -B scripts/briefing.py check && python3 -B scripts/briefing.py serve
```

Open the [local inbox](http://127.0.0.1:8765), allow notifications and leave the tab open. HTML, Markdown and evidence JSON live under `local/reports/`. Configure a Discord or generic webhook for remote delivery when the tab is closed. Without a destination, reports stay local.

[Server and delivery setup →](docs/automation.md)　 [Research limits →](#limits)

## Research workflow

| Stage | Capability | Entry point |
| :-- | :-- | :-- |
| Check evidence | Validate file hashes, supplied publication dates, field bindings and units | [Verifier](scripts/verify_system.py) |
| Compare scenarios | Compute ranges, one-at-a-time sensitivity and bracketed thresholds | [Driver model](scripts/driver_model.py) |
| Plan follow-up | Surface leads, falsifiers and checks due | [Case index](scripts/research_tick.py) · [Watch list](scripts/watch_due.py) |
| Preserve decisions | Register versions, compare inputs and save Markdown and JSON snapshots | [Research cycle](scripts/research_cycle.py) |
| Evaluate outcomes | Review original errors and separately register and score binary forecasts | [Registration](scripts/forecast_register.py) · [Review](scripts/forecast_review.py) |
| Track events | Maintain local candidates, evidence gates and status transitions | [Alert ledger](scripts/alert_machine.py) |

<details>
<summary><strong>More commands and report paths</strong></summary>

```bash
python3 -B scripts/research_tick.py --compact
python3 -B scripts/watch_due.py
python3 -B scripts/research_cycle.py --review
python3 -B scripts/forecast_review.py
```

To save a report in a writable copy, run `python3 scripts/research_cycle.py --apply`. Read `output/research-current.md` or parse `output/research-current.json`. Historical snapshots live in `output/research-history/`. Repeating the command with unchanged inputs creates no extra snapshot.

</details>

## Limits

- **Coverage** · Only synthetic examples ship with the project. Live briefs use new extracts and maintain their own portfolio under local/reports/desk, separate from manual workspaces. Excerpt matching cannot establish truth or source independence.
- **Evidence** · A passing check establishes local consistency. Analysts still assess source reliability, comparability and causality. Missing outcomes remain unresolved.
- **Interpretation** · Input assumptions determine the range. It carries no confidence level. One-at-a-time sensitivity can miss interactions. For research use only.
- **Local writes** · Work in a separate copy. Git tracks the starter ledgers. Keep personal research out of public commits.
- **Language** · JSON exposes English field names. Generated Markdown headings and some operator messages are in Chinese.

---

[Deployment](START.md) · [Create a case](docs/guide.md) · [Agent skill](agent/skills/ai-infrastructure-intelligence/SKILL.md) · [Test runs](https://github.com/MinXanadu/ai-infrastructure-research/actions) · [MIT License](LICENSE) © MinXanadu

The code, documentation and bundled synthetic examples are MIT licensed. Any third-party materials you add retain their own terms.
