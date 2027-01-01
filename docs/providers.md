# 模型与检索 · Provider guide

已有 Agent 可跳过本页，直接使用 [宿主模式 / Host mode](agents.md)。独立部署时，先复制 .env.example 至 .env，限制文件权限。不要在聊天、日志或 Git 中保存凭据。

For standalone use, copy .env.example to .env, restrict file permissions and configure the desired model ID. Environment variables override file entries. Use the exact ID your account serves.

| MODEL_PROVIDER | Interface | Key | Additional settings |
| --- | --- | --- | --- |
| openai | Chat Completions | OPENAI_API_KEY | Default gpt-4.1-mini with gpt-4.1 review if no MODEL is supplied |
| compatible | OpenAI-compatible Chat Completions | MODEL_API_KEY | MODEL and complete MODEL_URL required. Local loopback accepts a keyless server |
| anthropic | Anthropic Messages | ANTHROPIC_API_KEY | MODEL required |
| gemini | Google generateContent | GEMINI_API_KEY | MODEL required |
| zai | Z.AI Chat Completions | GLM_API_KEY | MODEL required. Defaults to the standard API. Only select an eligible endpoint for your plan |

For a different model provider, choose compatible, specify the full endpoint including the chat route and use that provider's own MODEL_API_KEY. Set JSON_MODE=off when a compatible endpoint rejects response_format. The model must still return parseable JSON. Native protocols keep their own output settings. Generic MODEL_API_KEY overrides provider-specific keys. Do not point a provider's URL at an unrelated host.

```dotenv
MODEL_PROVIDER=compatible
MODEL_URL=https://your-provider.example/v1/chat/completions
MODEL=your-model-id
MODEL_API_KEY=
SEARCH_PROVIDER=tavily
TAVILY_API_KEY=
```

```dotenv
MODEL_PROVIDER=zai
MODEL=your-glm-model
GLM_API_KEY=
SEARCH_PROVIDER=zai
```

**检索独立选择 / Search**　tavily 使用 TAVILY_API_KEY。zai 使用 GLM_API_KEY 连接 Z.AI Web Search Prime 与 Web Reader，需要账户具备对应权限。可混合供应商。搜索请求可能附带多次网页正文读取。MCP 工具调用、模型和搜索可有不同额度。模型额度不代表检索可用。

Search and generation are independent. Z.AI uses the global Web Search Prime and Web Reader MCP services. Both require access and may consume quota in addition to each search. Date or body missing means the hit is excluded. Rate limits and unsupported models are not silently rerouted.

**审稿 / Review**　指定自定义 MODEL 后，默认使用同一模型的新请求审稿。可设置 REVIEW_MODEL。跨协议审稿需指定 REVIEW_PROVIDER、REVIEW_MODEL、REVIEW_API_KEY，兼容协议另填完整 REVIEW_URL。相同模型的新会话不能保证独立的知识来源。

For custom models, review uses a fresh request with the same model unless REVIEW_MODEL is supplied. A different protocol requires REVIEW_PROVIDER, REVIEW_MODEL and a dedicated REVIEW_API_KEY. Compatible review also requires REVIEW_URL. Endpoint overrides are trusted configuration. Use only endpoints you control or trust.

**验证 / Diagnostics**　`python3 -B scripts/briefing.py check` 只验证本地配置。真实请求受服务商权限、模型格式、计费和限额约束。Protocol tests use fixture responses. They cannot certify access to any live provider.
