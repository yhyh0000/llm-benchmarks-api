#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Zero-dependency MCP Server for LLM Benchmarks & Pricing Unified API (JSON-RPC 2.0 over stdio).
No API Key required — reads directly from the free public GitHub Pages JSON endpoints.

Tools:
  - get_top_models(limit, open_weights_only, sort_by)
  - get_model_benchmark(model)
  - recommend_by_budget(max_blended_usd_per_1m, open_weights_only, min_context_k)
  - compare_models(models)
"""
import json
import os
import sys
import urllib.request

from normalizer import canonical_key

API_BASE = os.environ.get(
    "LLM_BENCH_API_BASE", "https://yhyh0000.github.io/llm-benchmarks-api/api"
).rstrip("/")


def fetch_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "LLM-Benchmarks-MCP/1.0"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode("utf-8", errors="ignore"))


TOOLS = [
    {
        "name": "get_top_models",
        "description": "Get top-ranked open & closed LLMs sorted by composite_score, livebench, swebench_verified, aider_polyglot, or value_score.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "default": 10},
                "open_weights_only": {"type": "boolean", "default": False},
                "sort_by": {
                    "type": "string",
                    "enum": ["composite_score", "livebench", "swebench_verified", "aider_polyglot", "value_score"],
                    "default": "composite_score",
                },
            },
        },
    },
    {
        "name": "get_model_benchmark",
        "description": "Look up unified benchmark scores (LiveBench, SWE-bench, Aider, EvalPlus) and real-time $/1M token pricing for a specific LLM.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "model": {"type": "string", "description": "Model name or slug, e.g. 'claude-opus-4.6', 'deepseek-r1', 'gpt-5'."}
            },
            "required": ["model"],
        },
    },
    {
        "name": "recommend_by_budget",
        "description": "Recommend the highest-performing LLMs within a maximum blended price ($ per 1M tokens) and optional open-weights/context constraints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "max_blended_usd_per_1m": {"type": "number", "description": "Maximum blended price in USD per 1M tokens (3:1 input/output)."},
                "open_weights_only": {"type": "boolean", "default": False},
                "min_context_k": {"type": "integer", "default": 0, "description": "Minimum context window in K tokens (e.g. 128)."},
            },
            "required": ["max_blended_usd_per_1m"],
        },
    },
    {
        "name": "compare_models",
        "description": "Compare 2 to 6 LLMs side-by-side on benchmarks, pricing, context length, and value score.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "models": {"type": "array", "items": {"type": "string"}}
            },
            "required": ["models"],
        },
    },
    {
        "name": "get_ai_platform_status",
        "description": "Check real-time operational status and 30d/90d SLA uptime for 11 major AI & infra platforms (OpenAI, Anthropic, Google Gemini, Mistral, Groq, Cohere, Perplexity, Cursor, GitHub, Cloudflare, Vercel).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "provider": {"type": "string", "description": "Optional provider id (e.g. 'openai', 'anthropic', 'cursor'). Omit for all 11 platforms."}
            },
        },
    },
    {
        "name": "get_recent_outages",
        "description": "Query the permanent historical outage/incident archive for AI platforms (including incidents older than vendors' 90-day Statuspage window).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "provider": {"type": "string", "description": "Optional provider id filter (e.g. 'openai', 'anthropic')."},
                "limit": {"type": "integer", "default": 15}
            },
        },
    },
]


def find_model(query: str, models: list):
    ck = canonical_key(query)
    q = (query or "").strip().lower()
    for m in models:
        if m["key"] == ck or m["slug"] == ck or m["name"].lower() == q:
            return m
    for m in models:
        if ck and (ck in m["key"] or q in m["name"].lower()):
            return m
    return None


def handle_tool(name: str, args: dict):
    latest = fetch_json(f"{API_BASE}/latest.json")
    models = latest.get("models", [])

    if name == "get_top_models":
        limit = max(1, min(30, int(args.get("limit") or 10)))
        open_only = bool(args.get("open_weights_only", False))
        sort_by = args.get("sort_by") or "composite_score"
        pool = [m for m in models if (not open_only or m["open_weights"])]

        def metric(m):
            if sort_by in ("composite_score", "value_score"):
                return m.get(sort_by) if m.get(sort_by) is not None else -1
            v = (m.get("benchmarks") or {}).get(sort_by)
            return v if v is not None else -1

        pool = [m for m in pool if metric(m) >= 0]
        pool.sort(key=metric, reverse=True)
        return {"update_time_bjt": latest.get("update_time_bjt"), "sort_by": sort_by, "models": pool[:limit]}

    if name == "get_model_benchmark":
        m = find_model(args.get("model", ""), models)
        if not m:
            return {"error": f"Model not found: {args.get('model')}"}
        return {"update_time_bjt": latest.get("update_time_bjt"), "model": m}

    if name == "recommend_by_budget":
        budget = float(args.get("max_blended_usd_per_1m", 5.0))
        open_only = bool(args.get("open_weights_only", False))
        min_ctx = int(args.get("min_context_k") or 0) * 1000
        pool = [
            m
            for m in models
            if m.get("blended_per_1m_usd") is not None
            and 0 < m["blended_per_1m_usd"] <= budget
            and (not open_only or m["open_weights"])
            and (m.get("context_length") or 0) >= min_ctx
        ]
        pool.sort(key=lambda x: -x["composite_score"])
        return {
            "update_time_bjt": latest.get("update_time_bjt"),
            "max_blended_usd_per_1m": budget,
            "recommended": pool[:10],
        }

    if name == "compare_models":
        out = []
        for q in (args.get("models") or [])[:6]:
            m = find_model(q, models)
            out.append(m if m else {"query": q, "error": "not_found"})
        return {"update_time_bjt": latest.get("update_time_bjt"), "comparison": out}

    if name == "get_ai_platform_status":
        sla = fetch_json(f"{API_BASE}/sla.json")
        prov = (args.get("provider") or "").strip().lower()
        provs = sla.get("providers", [])
        if prov:
            provs = [p for p in provs if prov in p["id"] or prov in p["name"].lower()]
        return {"update_time_bjt": sla.get("update_time_bjt"), "summary": sla.get("summary"), "providers": provs}

    if name == "get_recent_outages":
        sla = fetch_json(f"{API_BASE}/sla.json")
        prov = (args.get("provider") or "").strip().lower()
        limit = max(1, min(50, int(args.get("limit") or 15)))
        incs = sla.get("recent_incidents", [])
        if prov:
            incs = [i for i in incs if prov in i["provider_id"] or prov in i["provider_name"].lower()]
        return {"update_time_bjt": sla.get("update_time_bjt"), "incidents": incs[:limit]}

    raise ValueError(f"Unknown tool: {name}")


def send(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main():
    for raw in sys.stdin:
        raw = raw.strip()
        if not raw:
            continue
        try:
            msg = json.loads(raw)
        except Exception:
            continue
        req_id = msg.get("id")
        method = msg.get("method", "")
        params = msg.get("params") or {}
        if method == "initialize":
            send(
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "protocolVersion": "2024-11-05",
                        "capabilities": {"tools": {}},
                        "serverInfo": {"name": "llm-benchmarks-api", "version": "1.0.0"},
                    },
                }
            )
        elif method == "notifications/initialized":
            continue
        elif method == "tools/list":
            send({"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}})
        elif method == "tools/call":
            try:
                res = handle_tool(params.get("name", ""), params.get("arguments") or {})
                send(
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {"content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=2)}]},
                    }
                )
            except Exception as exc:
                send(
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {"isError": True, "content": [{"type": "text", "text": str(exc)}]},
                    }
                )
        elif req_id is not None:
            send({"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}})


if __name__ == "__main__":
    main()
