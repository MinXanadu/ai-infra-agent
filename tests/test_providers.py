import json
from pathlib import Path
import sys
from datetime import datetime, timezone

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import agent
import briefing as b
import providers
import zai_search


@pytest.mark.parametrize("protocol", ["openai","compatible","anthropic","gemini","zai"])
def test_protocols(tmp_path, protocol):
    settings = {"MODEL_PROVIDER":protocol, "MODEL":"example", "TAVILY_API_KEY":"search",
                providers.KEYS[protocol]:"selected", "REVIEW_MODEL":"second"}
    if protocol == "compatible":
        settings.update(MODEL_URL="https://model.example/chat/completions", OPENAI_API_KEY="unrelated",JSON_MODE="off")
    cfg = b.config(tmp_path/"unused",settings)
    def fake(url, body, key=None, headers_extra=None):
        assert "unrelated" not in str((url,body,key,headers_extra))
        if protocol=="gemini":
            assert headers_extra["x-goog-api-key"]=="selected" and "second:generateContent" in url
            assert "systemInstruction" in body
            return {"candidates":[{"content":{"parts":[{"text":"{}"}]}}]}
        assert body["model"]=="second"
        if protocol=="anthropic":
            assert headers_extra["x-api-key"]=="selected" and body["system"]=="check"
            return {"content":[{"type":"text","text":"{}"}]}
        assert key=="selected"
        if protocol=="compatible":
            assert "response_format" not in body
        return {"choices":[{"message":{"content":"{}"}}]}
    assert providers.complete(cfg,fake,"check",{},True)=={}


def test_separate_protocol_no_leak(tmp_path):
    opts=dict(OPENAI_API_KEY="primary",TAVILY_API_KEY="search",REVIEW_MODEL="audit",REVIEW_PROVIDER="anthropic")
    with pytest.raises(ValueError):
        b.config(tmp_path/"none",opts)
    cfg=b.config(tmp_path/"none",{**opts,"REVIEW_API_KEY":"audit-key"})
    assert cfg["REVIEW_URL"]==providers.ENDPOINTS["anthropic"]
    assert cfg["MODEL_URL"]==providers.ENDPOINTS["openai"]
    with pytest.raises(ValueError):
        b.config(tmp_path/"none",{**opts,"MODEL_PROVIDER":"compatible","MODEL_URL":"https://other.example","MODEL":"custom","REVIEW_API_KEY":"review"})


def test_mcp_body_only(monkeypatch):
    def tool(key,service,name,params):
        if name=="web_search_prime":
            return [{"link":"https://news.example/a","publish_date":"2027-01-01","content":"snippet"},
                    {"link":"https://127.0.0.1/a","publish_date":"2027-01-01"}]
        assert params["url"]=="https://news.example/a"
        return {"content":"Verified body. "*12}
    monkeypatch.setattr(zai_search,"tool",tool)
    row,=zai_search.search_news("key",dict(query="AI",max_results=3))["results"]
    assert row["raw_content"].startswith("Verified") and "snippet" not in row["raw_content"]


def test_host_steps_no_credentials(tmp_path,monkeypatch):
    def offline(*args,**kwargs):
        pytest.fail("Host must not make outbound calls")
    monkeypatch.setattr(b,"post",offline)
    monkeypatch.setenv("PUSH_URL","https://do-not-use.example")
    monkeypatch.setenv("OPENAI_API_KEY","unused-key")
    now=datetime(2027,1,2,tzinfo=timezone.utc)
    reply=None
    quote="A local facility accepted its first batch of servers."
    for op in ["search","write","review"]:
        result=agent.step(tmp_path,"daily",now,reply)
        request=json.loads(Path(result["request"]).read_text())
        assert request["operation"]==op and "unused-key" not in str(request)
        if op=="search":
            answer={"results":[dict(url="https://utility.example/report",published_date="2027-01-01",
                                    raw_content=quote+" The second batch is undergoing verification.")]}
        elif op=="write":
            f=dict.fromkeys(b.FIELDS,"Monitor server handover")
            f.update(subject="Test",category="compute",change="initial",citations=[dict(source=1,quote=quote)])
            answer={"findings":[f]}
        else:
            answer=dict(verdict="approve",reason="Checked",checks=dict(evidence=True,scope=True,countercase=True,forecast=True))
        reply=dict(id=request["id"],result=answer)
    with pytest.raises(ValueError):
        agent.step(tmp_path,"daily",now,{**reply,"id":"wrong"})
    assert agent.step(tmp_path,"daily",now,reply)["status"]=="complete"
    assert len(b.desk.dashboard(tmp_path)["cases"])==1
    assert not list(tmp_path.rglob("pending.json"))


def test_harness_process_and_dark_export(tmp_path):
    import subprocess
    import os
    from zoneinfo import ZoneInfo
    from export_dashboard import export
    script = Path(agent.__file__)
    env = {**os.environ, "PUSH_URL":"https://never.example", "OPENAI_API_KEY":"not-sent"}
    day = datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat()
    with subprocess.Popen([sys.executable, "-B", str(script), "stdio", "daily", "--directory", str(tmp_path)],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=env) as child:
        operations = []
        for line in child.stdout:
            req = json.loads(line)
            assert "not-sent" not in line and "never.example" not in line
            if "operation" not in req:
                assert not req["errors"]
                break
            op = req["operation"]
            operations.append(op)
            phrase = "The site is operating under a signed acceptance certificate."
            if op=="search":
                result = {"results":[dict(url="https://issuer.example/news",title="Site notice",
                    published_date=day,raw_content=phrase+" The utility is preparing an additional test.")]}
            elif op=="write":
                item=dict.fromkeys(b.FIELDS,"Facility under review")
                item.update(category="power",subject="Power",change="Initial",citations=[dict(source=1,quote=phrase)])
                result={"findings":[item]}
            else:
                result=dict(verdict="approve",reason="Checked",checks=dict(evidence=True,scope=True,countercase=True,forecast=True))
            print(json.dumps(dict(id=req["id"],result=result)),file=child.stdin,flush=True)
        assert child.wait(timeout=8)==0
    assert operations==["search"]*4+["write","review"]
    target = tmp_path / "snapshot.html"
    export(tmp_path, target, "dark")
    html=target.read_text()
    assert 'data-theme="dark"' in html and 'const embedded=null;' not in html
    assert '"demo": false' in html and 'const attachments={};' not in html
    assert "not-sent" not in html and "never.example" not in html
