"""Isolated UI fixtures. No files, network access or production records."""
import datetime as dt


def sample():
    today = dt.date.today()
    def day(n):
        return (today - dt.timedelta(days=n)).isoformat()
    subjects = [
        ("power", "北岸园区 · 并网验收", "第二批机柜完成带载测试，实际交付仍取决于变电站验收。"),
        ("memory", "青屿存储 · HBM 供给", "封装线提前试产，良率爬坡仍是下季度出货的主要约束。"),
        ("compute", "云岬计算 · 加速器交付", "整机交付窗口缩短，部分订单从样机转为批量验收。"),
        ("network", "光屿互联 · 光模块", "新一轮网络升级进入验证，尚未披露大批量交付时间。"),
        ("cloud", "远湾云 · 资本开支", "园区投资计划上调，新增支出主要用于电力配套。"),
        ("compute", "晨星算力 · 机柜订单", "新增机柜进入试运行，仍需核对可售算力。"),
        ("power", "云岭园区 · 液冷", "液冷系统通过初测，峰值负载尚待复核。"),
        ("memory", "蓝谷科技 · 先进封装", "扩产计划获批，设备交期仍有不确定性。"),
        ("compute", "极昼云 · GPU 租价", "挂牌价格下调，尚未取得相同期限的成交样本。"),
    ]
    cases, reports, reviews, forecasts = [], [], [], []
    for i, (category, subject, claim) in enumerate(subjects):
        for version in range(1, 4):
            cases.append(dict(case_id=f"LAB-{i+1:02}", category=category, subject=subject,
                version=version, as_of=day(i + 11 * (3 - version)), review_on=day(i-7),
                hypothesis=[subject + "开始跟踪。", "获取首批样本，交叉核对中。", claim][version-1],
                decision="对照实际交付节奏调整情景区间。", alternative="季节性波动也可以解释变化。",
                invalidation="后续披露撤回或实际交付明显低于预期。", change=["初始判断", "新增样本", "更新交付进展"][version-1],
                next="检查下一期正式公告与验收记录。", links=[]))
    for i in range(60):
        for kind in (["weekly", "daily"] if i % 7 == 2 else ["daily"]):
            event = day(i) + "-" + kind
            reports.append(dict(id=event, kind=kind, title=subjects[i%9][2], sources=[18,14,12,16,9,11,7,13,9,6,8,10,5,7][i%14],
                                gaps=[], notify=False, delivery="local"))
            reviews.append(dict(event=event, at=day(i), reviewer="Reviewer B", writer="Analyst A",
                                verdict="approve", reason="引文与合成样本一致，已保留竞争解释。"))
    reviews.append(dict(event=day(1)+"-daily", at=day(1), reviewer="Reviewer B", writer="Analyst A",
                        verdict="reject", reason="初稿将意向订单当成验收，已驳回。"))
    for i in range(12):
        done = i >= 4
        prob = [0.72,0.58,0.43,0.64,0.76,0.38,0.68,0.48,0.62,0.7,0.55,0.32][i]
        actual = i % 3 != 1
        forecasts.append(dict(prediction_id=f"P-LAB-{i:02}", question=subjects[i%9][1], metric="交付完成率",
            threshold=80, operator=">=", unit="%", probability=prob, baseline_probability=0.5,
            deadline=day(i*2-5), status="resolved" if done else ("pending" if i<3 else "awaiting_evidence"),
            brier=(prob-actual)**2 if done else None, baseline_brier=.25 if done else None,
            actual=dict(value=86 if actual else 72, outcome=actual, evidence=[]) if done else None))
    return dict(cases=cases, reports=reports, reviews=reviews, forecasts=forecasts, date=day(0), demo=True)
