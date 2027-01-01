# 从样例到独立案卷 · From demo to independent case

[部署 · Setup](../START.md)　/　[定量模板 · Quantitative](../data/research/cases/DEMO-LOAD.json)　/　[机制模板 · Mechanism](../data/research/cases/DEMO-POWER.json)

## 01　新建工作区 · Start outside the checkout

在项目根目录运行。以下练习演示一座虚构的 B 站点，机柜计划由 80 改为 90。命令创建全新目录，保留仓库样例不动。后续的 --root 参数指向独立研究数据，脚本仍从仓库运行。

Run from the repository root. This exercise creates a synthetic site B with 90 planned racks and leaves the starter cases untouched. The --root option below selects an independent research directory.

```sh
python3 - <<'PY'
import hashlib, json
from pathlib import Path

root = Path("../site-b")
root.mkdir(exist_ok=False)
site = json.loads(Path("data/demo/site.json").read_text())
site.update(site="Demo B", planned_racks=90)
source = root / "site-v1.json"
source.write_text(json.dumps(site, indent=2) + "\n")
case = json.loads(Path("data/research/cases/DEMO-LOAD.json").read_text())
case.update(case_id="SITE-B", scope="Synthetic Demo B / rated IT load")
case["inputs"]["racks"].update(base=90, rationale="Synthetic rollout around 90 racks")
case["evidence"]["site"].update(path=source.name, sha256=hashlib.sha256(source.read_bytes()).hexdigest())
(root / "draft.json").write_text(json.dumps(case, indent=2))
PY
python3 -B scripts/research_cycle.py --root ../site-b --register ../site-b/draft.json --apply
python3 -B scripts/research_cycle.py --root ../site-b --brief
python3 -B scripts/research_cycle.py --root ../site-b --apply
python3 -B scripts/research_cycle.py --root ../site-b --review
```

基准为 **10,800 kW**，区间仍为 7,200–12,000 kW。基准越过门槛，但情景仍跨越门槛。打开 ../site-b/output/research-current.md。这里仅初始化研究循环，完整系统检查和观察、预测工具仍使用完整安装目录。

The base moves to **10,800 kW**. The 7,200–12,000 kW range still straddles the threshold. Open ../site-b/output/research-current.md. This minimal directory supports the research cycle. Use a full installation for the system verifier, watch list and binary forecasts.

## 02　接入真实来源 · Bring your own evidence

- **范围 / Scope**　重写问题、对象、期间、截止日和回验日期。Define the entity, period, as_of date, decision and later review_on date. Remove demo assumptions and scenarios.
- **来源 / Sources**　保存有权使用的原件，引用相对路径、SHA-256 和可得日期。Store authorized files under the selected root. Bind numeric fields with a JSON pointer array. Preserve the original bytes and record publication or first availability.
- **单位 / Units**　显式转换单位。Use compatible units and explicit scale factors. The model treats kW and MW as different symbols. A missing denominator calls for a mechanism case.
- **反证 / Falsification**　写明最强竞争解释和能推翻它的记录。Name the alternative, falsifier and next query. Keep the evidence assessment tied to a source ID.

## 03　修订与回验 · Revise and review

新版本保留 case_id，version 加一，revision_of 取上一版案卷的规范化摘要。使用新证据文件名，避免覆盖旧证据。可用下列命令读取上例的摘要。

Keep the ID, increment version and set revision_of to the previous case digest. Use a fresh filename for revised evidence. Compute the prior digest for the example with this command.

```sh
python3 -B - <<'PY'
import json, sys
from pathlib import Path
sys.path.insert(0, "scripts")
from research_cycle import digest
print(digest(json.loads(Path("../site-b/data/research/cases/SITE-B.json").read_text())))
PY
```

用新草稿重复登记，再运行 --review。结果文件为工作区的 data/research/outcomes.json，以案卷 ID 为键。验证结果必须晚于原版登记日，且期间和单位匹配。机制案保留人工裁决。

Register the revised draft and run --review. Outcomes in data/research/outcomes.json are keyed by case ID. Supply value, unit, period, observed_at, evidence IDs and a sources mapping with path and sha256. Observation must follow original registration and be available by the review date. Mechanism cases require qualitative review. See [review tests](../tests/test_research_cycle.py) for examples.
