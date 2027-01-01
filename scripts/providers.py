"""Model transports. Provider keys are scoped to an explicitly selected protocol."""
import json
from urllib.parse import quote, urlsplit

ENDPOINTS = {
    "openai": "https://api.openai.com/v1/chat/completions",
    "anthropic": "https://api.anthropic.com/v1/messages",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
    "zai": "https://api.z.ai/api/paas/v4/chat/completions",
    "compatible": "",
}
KEYS = dict(openai="OPENAI_API_KEY", anthropic="ANTHROPIC_API_KEY", gemini="GEMINI_API_KEY",
            zai="GLM_API_KEY", compatible="MODEL_API_KEY")


def configure(cfg, explicit):
    name = cfg["MODEL_PROVIDER"]
    if name not in ENDPOINTS:
        raise ValueError("Unsupported MODEL_PROVIDER")
    if name != "openai" and "MODEL" not in explicit:
        raise ValueError("Set MODEL for selected provider")
    endpoint = explicit.get("MODEL_URL") or ENDPOINTS[name]
    if not endpoint:
        raise ValueError("MODEL_URL required")
    cfg["MODEL_URL"] = endpoint
    if "REVIEW_MODEL" not in explicit and (name != "openai" or "MODEL" in explicit):
        cfg["REVIEW_MODEL"] = cfg["MODEL"]
    protocol = cfg["REVIEW_PROVIDER"] or name
    if protocol not in ENDPOINTS:
        raise ValueError("Unsupported REVIEW_PROVIDER")
    if protocol != name:
        if not explicit.get("REVIEW_MODEL"):
            raise ValueError("Choose REVIEW_MODEL for the separate provider")
        cfg["REVIEW_URL"] = cfg["REVIEW_URL"] or ENDPOINTS[protocol]
        if not cfg["REVIEW_URL"]:
            raise ValueError("Separate reviewer requires URL")
    cfg["REVIEW_PROVIDER"] = protocol
    token = cfg["MODEL_API_KEY"] or cfg[KEYS[name]]
    if name == "compatible" and not token and urlsplit(endpoint).hostname in ("127.0.0.1", "::1"):
        token = "local"
    # Legacy name used internally by the transport. Never change os.environ.
    cfg["OPENAI_API_KEY"] = token
    if cfg["SEARCH_PROVIDER"] == "zai":
        cfg["TAVILY_API_KEY"] = cfg["GLM_API_KEY"]
        cfg["SEARCH_URL"] = "https://api.z.ai/api/mcp/web_search_prime/mcp"
    elif cfg["SEARCH_PROVIDER"] != "tavily":
        raise ValueError("Unsupported SEARCH_PROVIDER")


def complete(cfg, send, instructions, context, reviewer=False):
    provider = cfg["REVIEW_PROVIDER"] if reviewer else cfg["MODEL_PROVIDER"]
    url = (cfg["REVIEW_URL"] if reviewer else "") or cfg["MODEL_URL"]
    key = (cfg["REVIEW_API_KEY"] if reviewer else "") or cfg["OPENAI_API_KEY"]
    model = cfg["REVIEW_MODEL"] if reviewer else cfg["MODEL"]
    if "_host" in cfg:
        return cfg["_host"]("review" if reviewer else "write", {"instructions":instructions,"context":context})
    content = json.dumps(context, ensure_ascii=False)
    if provider == "anthropic":
        response = send(url, {"model": model, "system": instructions, "max_tokens": 6000,
                              "messages":[{"role":"user","content":content}]},
                        headers_extra={"x-api-key":key,"anthropic-version":"2023-06-01"})
        raw = "".join(b["text"] for b in response["content"] if b["type"] == "text")
    elif provider == "gemini":
        url = url.replace("{model}", quote(model, safe=""))
        response = send(url, {"systemInstruction":{"parts":[{"text":instructions}]},
            "contents":[{"role":"user","parts":[{"text":content}]}],
            "generationConfig":{"responseMimeType":"application/json"}}, headers_extra={"x-goog-api-key":key})
        raw = "".join(p.get("text","") for p in response["candidates"][0]["content"]["parts"] if not p.get("thought"))
    else:
        payload = {"model":model,"messages":[{"role":"system","content":instructions},{"role":"user","content":content}]}
        if cfg["JSON_MODE"] == "on":
            payload["response_format"] = {"type":"json_object"}
        if provider == "zai":
            payload["thinking"] = {"type":"disabled"}
        response = send(url, payload, key)
        raw = response["choices"][0]["message"]["content"]
    return json.loads(raw.strip().removeprefix("```json").removesuffix("```").strip())


def search(cfg, send, payload):
    if "_host" in cfg:
        return cfg["_host"]("search", payload)
    if cfg["SEARCH_PROVIDER"] == "zai":
        from zai_search import search_news
        return search_news(cfg["GLM_API_KEY"], payload)
    return send(cfg["SEARCH_URL"], payload, cfg["TAVILY_API_KEY"])
