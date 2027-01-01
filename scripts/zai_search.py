"""Z.AI MCP adapter. Use dated search hits and retrieved page text, never a search snippet."""
import ipaddress
import json
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler


class RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def tool(key, service, name, arguments):
    url = "https://api.z.ai/api/mcp/" + service + "/mcp"
    headers = {"Authorization": "Bearer " + key, "Content-Type": "application/json",
               "Accept": "application/json, text/event-stream"}
    opener = build_opener(RejectRedirects)
    def rpc(method, seq, params):
        message = dict(jsonrpc="2.0", method=method, params=params)
        if seq:
            message["id"] = seq
        req = Request(url, json.dumps(message).encode(), headers)
        with opener.open(req, timeout=70) as res:
            if res.headers.get("mcp-session-id"):
                headers["mcp-session-id"] = res.headers["mcp-session-id"]
            if not seq:
                return
            raw = res.read(8_000_001)
            if len(raw) > 8_000_000:
                raise ValueError("MCP response too large")
            text = raw.decode()
            events = [s[5:].strip() for s in text.splitlines() if s.startswith("data:")]
            for line in events or [text]:
                if line == "[DONE]":
                    continue
                data = json.loads(line)
                if data.get("id") == seq and "result" in data:
                    return data["result"]
        raise RuntimeError("Invalid MCP response")
    rpc("initialize", 1, dict(protocolVersion="2024-11-05", capabilities={},
                              clientInfo=dict(name="ai-infrastructure-research", version="1.0")))
    rpc("notifications/initialized", None, {})
    response = rpc("tools/call", 2, dict(name=name, arguments=arguments))
    if response.get("isError"):
        if "1310" in str(response) or "429" in str(response):
            raise RuntimeError("Z.AI quota exhausted")
        raise RuntimeError("MCP tool rejected request")
    value = response["content"][0]["text"]
    for _ in range(2):
        if not isinstance(value, str):
            break
        try:
            value = json.loads(value)
        except ValueError:
            break
    return value


def search_news(key, payload):
    params = {"search_query":payload["query"], "content_size":"medium",
              "search_recency_filter":{"day":"oneDay","week":"oneWeek","month":"oneMonth"}.get(
                  payload.get("time_range"), "noLimit")}
    if payload.get("include_domains"):
        params["search_domain_filter"] = payload["include_domains"][0]
    hits = tool(key, "web_search_prime", "web_search_prime", params)
    if isinstance(hits, dict):
        hits = hits.get("results") or hits.get("data") or hits.get("search_result", [])
    if not isinstance(hits, list):
        raise ValueError("Unknown search format")
    found = []
    for hit in hits[:payload["max_results"]]:
        url = hit.get("link") or hit.get("url") or ""
        u = urlsplit(url)
        if u.scheme != "https" or not u.hostname or u.username or "." not in u.hostname:
            continue
        if u.hostname.endswith((".local", ".localhost", ".internal")):
            continue
        try:
            ipaddress.ip_address(u.hostname)
        except ValueError:
            pass
        else:
            continue
        try:
            result = tool(key, "web_reader", "webReader",
                          {"url":url, "return_format":"markdown","timeout":25})
        except (OSError, ValueError):
            continue
        if isinstance(result, str):
            result = {"content":result}
        page = result.get("data", result)
        if not isinstance(page, dict):
            continue
        date = (hit.get("publish_date") or hit.get("published_date") or hit.get("publish_time")
                or page.get("publishedTime") or page.get("published_time"))
        text = page.get("content") or page.get("markdown")
        if date and isinstance(text, str) and len(text.strip()) >= 80:
            found.append(dict(url=url, published_date=date, title=hit.get("title"), raw_content=text))
    return {"results":found}
