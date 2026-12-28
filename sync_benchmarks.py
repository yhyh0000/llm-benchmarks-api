#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LLM Benchmarks & Pricing Unified Open API Aggregator (Zero Third-Party Dependencies)
Aggregates live public sources:
  1. OpenRouter Public Models API (real-time input/output/cache pricing & context windows)
  2. LiveBench (latest table_YYYY_MM_DD.csv — reasoning, coding, math, global avg)
  3. SWE-bench (Verified, Lite, Multilingual leaderboards — real-world software engineering)
  4. Aider Polyglot (225-task multi-language coding leaderboard)
  5. EvalPlus (HumanEval+ & MBPP+ coding benchmarks)

Outputs:
  - docs/api/latest.json          (unified models with benchmarks, pricing, value score & Pareto frontier)
  - docs/api/pricing.json         (all live models from OpenRouter with USD & CNY $/1M prices)
  - docs/api/pareto.json          (Pareto-optimal value champions: overall & open-weights)
  - docs/api/models/<slug>.json   (per-model detailed breakdown)
  - docs/badges/<slug>.svg        (embeddable live SVG benchmark + pricing cards for top models)
  - data/latest.csv & data/snapshots/YYYY-MM-DD.csv (UTF-8 BOM CSV archives)
  - README.md                     (auto-updated leaderboard & developer documentation)
"""
import base64
import csv
import datetime
import html
import io
import json
import math
import os
import re
import ssl
import subprocess
import urllib.request

from normalizer import canonical_key, infer_open_weights, infer_provider, pretty_display_name

UTC = datetime.timezone.utc
BJT = datetime.timezone(datetime.timedelta(hours=8))
REPO_SLUG = os.environ.get("GITHUB_REPOSITORY", "yhyh0000/llm-benchmarks-api")
PAGES_BASE = os.environ.get(
    "BENCH_PAGES_BASE",
    f"https://{REPO_SLUG.split('/')[0]}.github.io/{REPO_SLUG.split('/')[1]}",
)
USD_TO_CNY = float(os.environ.get("USD_TO_CNY", "7.25"))

SSL_CTX = ssl._create_unverified_context()


def http_get_bytes(url: str, timeout: int = 20) -> bytes:
    headers = {"User-Agent": "LLM-Benchmarks-OpenAPI/1.0"}
    gh_tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if gh_tok and "api.github.com" in url:
        headers["Authorization"] = f"Bearer {gh_tok}"
        headers["Accept"] = "application/vnd.github+json"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as r:
        return r.read()


def fetch_github_file(owner: str, repo: str, path: str, branch: str = "main") -> bytes:
    """Try raw.githubusercontent.com first (fast on Actions), fallback to GitHub API / gh CLI (reliable on local networks)."""
    if os.environ.get("PREFER_GH_API") != "1":
        raw_url = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{path}"
        try:
            return http_get_bytes(raw_url, timeout=8)
        except Exception:
            pass

        api_url = f"https://api.github.com/repos/{owner}/{repo}/contents/{path}?ref={branch}"
        try:
            meta = json.loads(http_get_bytes(api_url, timeout=12).decode("utf-8", errors="ignore"))
            if meta.get("encoding") == "base64" and meta.get("content"):
                return base64.b64decode(meta["content"])
            if meta.get("sha"):
                blob = json.loads(
                    http_get_bytes(f"https://api.github.com/repos/{owner}/{repo}/git/blobs/{meta['sha']}", timeout=15).decode("utf-8", errors="ignore")
                )
                if blob.get("content"):
                    return base64.b64decode(blob["content"])
        except Exception:
            pass

    # Fallback 2: local gh CLI if available
    gh_bin = os.environ.get("GH_CLI_PATH") or (
        r"C:\Users\Administrator\.gemini\config\plugins\github\skills\github\scripts\gh.cmd"
        if os.name == "nt"
        else "gh"
    )
    if os.path.exists(gh_bin) or gh_bin == "gh":
        res = subprocess.run(
            [gh_bin, "api", f"repos/{owner}/{repo}/contents/{path}?ref={branch}"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if res.returncode == 0 and res.stdout.strip():
            meta = json.loads(res.stdout)
            if meta.get("content"):
                return base64.b64decode(meta["content"])
            if meta.get("sha"):
                b_res = subprocess.run(
                    [gh_bin, "api", f"repos/{owner}/{repo}/git/blobs/{meta['sha']}"],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )
                if b_res.returncode == 0:
                    blob = json.loads(b_res.stdout)
                    return base64.b64decode(blob["content"])

    raise RuntimeError(f"Failed to fetch {owner}/{repo}/{path}")


def fetch_github_dir(owner: str, repo: str, path: str, branch: str = "main"):
    api_url = f"https://api.github.com/repos/{owner}/{repo}/contents/{path}?ref={branch}"
    try:
        return json.loads(http_get_bytes(api_url, timeout=20).decode("utf-8", errors="ignore"))
    except Exception:
        gh_bin = os.environ.get("GH_CLI_PATH") or (
            r"C:\Users\Administrator\.gemini\config\plugins\github\skills\github\scripts\gh.cmd"
            if os.name == "nt"
            else "gh"
        )
        res = subprocess.run(
            [gh_bin, "api", f"repos/{owner}/{repo}/contents/{path}?ref={branch}"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if res.returncode == 0:
            return json.loads(res.stdout)
        raise


def fetch_openrouter_pricing():
    """Fetch live pricing & context window for ~500 models from OpenRouter (no key required)."""
    raw = json.loads(http_get_bytes("https://openrouter.ai/api/v1/models", timeout=25).decode("utf-8", errors="ignore"))
    catalog_by_key = {}
    all_pricing = []

    for m in raw.get("data", []):
        mid = m.get("id") or ""
        if not mid or mid.startswith("~") or any(tag in mid for tag in (":free", ":extended", ":batch", ":tee", ":nitro", ":floor", ":online")):
            continue
        pricing = m.get("pricing") or {}
        try:
            in_tok = float(pricing.get("prompt") or 0)
            out_tok = float(pricing.get("completion") or 0)
            cache_tok = float(pricing.get("input_cache_read") or 0)
        except Exception:
            continue
        if in_tok < 0 or out_tok < 0:
            continue
        in_1m = round(in_tok * 1_000_000, 4)
        out_1m = round(out_tok * 1_000_000, 4)
        cache_1m = round(cache_tok * 1_000_000, 4) if cache_tok > 0 else None
        # Blended standard 3:1 input/output cost per 1M tokens
        blended_1m = round((in_1m * 3 + out_1m) / 4.0, 4) if (in_1m > 0 or out_1m > 0) else 0.0
        ctx_len = int(m.get("context_length") or 0)
        key = canonical_key(mid)
        if not key:
            continue

        provider = infer_provider(mid, mid.split("/")[0] if "/" in mid else "")
        is_open = infer_open_weights(mid, provider=provider, hf_id=m.get("hugging_face_id"))
        rec = {
            "id": mid,
            "key": key,
            "name": m.get("name") or pretty_display_name(key),
            "provider": provider,
            "open_weights": is_open,
            "context_length": ctx_len,
            "input_per_1m_usd": in_1m,
            "output_per_1m_usd": out_1m,
            "blended_per_1m_usd": blended_1m,
            "cache_read_per_1m_usd": cache_1m,
            "blended_per_1m_cny": round(blended_1m * USD_TO_CNY, 3),
        }
        all_pricing.append(rec)

        # Prefer canonical non-variant priced entries when deduplicating by canonical key
        prev = catalog_by_key.get(key)
        is_variant = ":" in mid
        if prev is None or (prev.get("_variant") and not is_variant) or (
            prev["blended_per_1m_usd"] == 0 and blended_1m > 0
        ):
            rec_copy = dict(rec)
            rec_copy["_variant"] = is_variant
            catalog_by_key[key] = rec_copy

    all_pricing.sort(key=lambda x: (x["blended_per_1m_usd"] == 0, x["blended_per_1m_usd"], x["id"]))
    return catalog_by_key, all_pricing


def fetch_livebench():
    """Fetch latest LiveBench CSV table (auto-discovering newest table_YYYY_MM_DD.csv + previous table for broader coverage)."""
    items = fetch_github_dir("LiveBench", "livebench.github.io", "public", branch="main")
    csvs = sorted(
        [x["name"] for x in items if x["name"].startswith("table_") and x["name"].endswith(".csv")]
    )
    if not csvs:
        return {}, ""

    scores = {}
    latest_name = csvs[-1]
    # Load last 2 tables (older first, newest overwrites) so both newest frontier & classic models are covered
    for fname in csvs[-2:]:
        raw = fetch_github_file("LiveBench", "livebench.github.io", f"public/{fname}", branch="main").decode("utf-8", errors="ignore")
        reader = csv.DictReader(io.StringIO(raw))
        for row in reader:
            raw_model = (row.get("model") or "").strip()
            if not raw_model:
                continue
            vals = []
            coding_vals = []
            math_vals = []
            reason_vals = []
            for col, v in row.items():
                if col == "model" or v is None or str(v).strip() == "":
                    continue
                try:
                    fv = float(v)
                except Exception:
                    continue
                vals.append(fv)
                cl = col.lower()
                if any(k in cl for k in ("code", "javascript", "typescript", "python", "lcb")):
                    coding_vals.append(fv)
                elif any(k in cl for k in ("math", "amps", "olympiad", "integral")):
                    math_vals.append(fv)
                elif any(k in cl for k in ("logic", "zebra", "spatial", "web_of_lies", "connection", "consecutive")):
                    reason_vals.append(fv)
            if not vals:
                continue
            global_avg = round(sum(vals) / len(vals), 2)
            key = canonical_key(raw_model)
            if not key:
                continue
            prev = scores.get(key)
            if prev is None or fname == latest_name or global_avg > prev["global"]:
                scores[key] = {
                    "raw_name": raw_model,
                    "global": global_avg,
                    "coding": round(sum(coding_vals) / len(coding_vals), 2) if coding_vals else None,
                    "math": round(sum(math_vals) / len(math_vals), 2) if math_vals else None,
                    "reasoning": round(sum(reason_vals) / len(reason_vals), 2) if reason_vals else None,
                    "table": fname,
                }
    return scores, latest_name


def fetch_swebench():
    """Fetch SWE-bench Verified, Lite, and Multilingual leaderboards."""
    raw = fetch_github_file("SWE-bench", "swe-bench.github.io", "data/leaderboards.json", branch="master").decode("utf-8", errors="ignore")
    obj = json.loads(raw)
    scores = {}
    board_map = {"Verified": "verified", "Lite": "lite", "Multilingual": "multilingual"}

    for board in obj.get("leaderboards", []):
        bname = board.get("name")
        if bname not in board_map:
            continue
        bkey = board_map[bname]
        for r in board.get("results", []):
            raw_name = r.get("model_display") or r.get("name") or ""
            resolved = r.get("resolved")
            if not raw_name or resolved is None:
                continue
            if raw_name.strip().lower() in ("multiple", "unknown", "none", "ensemble", "n/a"):
                continue
            try:
                val = round(float(resolved), 2)
            except Exception:
                continue
            key = canonical_key(raw_name)
            if not key:
                continue
            slot = scores.setdefault(
                key,
                {
                    "raw_name": raw_name,
                    "verified": None,
                    "lite": None,
                    "multilingual": None,
                    "os_model": r.get("os_model"),
                    "model_org": r.get("model_org") or "",
                    "best_agent": r.get("agent") or "",
                },
            )
            if slot[bkey] is None or val > slot[bkey]:
                slot[bkey] = val
                if bkey == "verified":
                    slot["best_agent"] = r.get("agent") or r.get("name") or ""
            if r.get("os_model") is not None:
                slot["os_model"] = r.get("os_model")
            if r.get("model_org"):
                slot["model_org"] = r.get("model_org")
    return scores


def parse_simple_yaml_list(text: str):
    """Minimal zero-dependency parser for Aider's flat YAML list of dicts."""
    items = []
    cur = None
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line.startswith("- "):
            if cur:
                items.append(cur)
            cur = {}
            rest = line[2:].strip()
            if ":" in rest:
                k, v = rest.split(":", 1)
                cur[k.strip()] = v.strip().strip("'\"")
        elif cur is not None and line.startswith("  ") and not line.startswith("    "):
            s = line.strip()
            if ":" in s:
                k, v = s.split(":", 1)
                cur[k.strip()] = v.strip().strip("'\"")
    if cur:
        items.append(cur)
    return items


def fetch_aider_polyglot():
    """Fetch Aider Polyglot 225-task coding leaderboard."""
    raw = fetch_github_file(
        "Aider-AI", "aider", "aider/website/_data/polyglot_leaderboard.yml", branch="main"
    ).decode("utf-8", errors="ignore")
    rows = parse_simple_yaml_list(raw)
    scores = {}
    for r in rows:
        raw_model = r.get("model") or ""
        pr2 = r.get("pass_rate_2")
        if not raw_model or not pr2:
            continue
        try:
            val = round(float(pr2), 2)
        except Exception:
            continue
        cost = None
        if r.get("total_cost"):
            try:
                cost = round(float(r["total_cost"]), 2)
            except Exception:
                pass
        key = canonical_key(raw_model)
        if not key:
            continue
        prev = scores.get(key)
        if prev is None or val > prev["pass_rate_2"]:
            scores[key] = {
                "raw_name": raw_model,
                "pass_rate_2": val,
                "total_cost_usd": cost,
                "edit_format": r.get("edit_format") or "",
            }
    return scores


def fetch_evalplus():
    """Fetch EvalPlus HumanEval+ & MBPP+ scores."""
    raw = fetch_github_file("evalplus", "evalplus.github.io", "results.json", branch="main").decode("utf-8", errors="ignore")
    obj = json.loads(raw)
    scores = {}
    for raw_model, info in obj.items():
        p = info.get("pass@1") or {}
        he_plus = (p.get("humaneval+") or p.get("humaneval"))
        mb_plus = (p.get("mbpp+") or p.get("mbpp"))
        vals = []
        for x in (he_plus, mb_plus):
            if isinstance(x, (int, float)):
                vals.append(float(x))
        if not vals:
            continue
        avg = round(sum(vals) / len(vals), 2)
        key = canonical_key(raw_model)
        if not key:
            continue
        prev = scores.get(key)
        if prev is None or avg > prev["avg"]:
            scores[key] = {
                "raw_name": raw_model,
                "humaneval_plus": round(float(he_plus), 2) if isinstance(he_plus, (int, float)) else None,
                "mbpp_plus": round(float(mb_plus), 2) if isinstance(mb_plus, (int, float)) else None,
                "avg": avg,
            }
    return scores


def extract_version_tokens(s: str):
    return re.findall(r"\d+(?:\.\d+)?", s)


def match_pricing(key: str, or_catalog: dict):
    """Find best exact/version-safe pricing match in OpenRouter catalog for a canonical key."""
    if key in or_catalog:
        return or_catalog[key]
    key_vers = extract_version_tokens(key)
    candidates = []
    for k, v in or_catalog.items():
        if k.startswith(key + "-") or key.startswith(k + "-"):
            # Never cross-match different model versions (e.g. claude-haiku-3 vs claude-haiku-4.5)
            if key_vers != extract_version_tokens(k):
                continue
            candidates.append((abs(len(k) - len(key)), v))
    if candidates:
        candidates.sort(key=lambda x: x[0])
        if candidates[0][0] <= 10:
            return candidates[0][1]
    return None


def compute_pareto(models: list, open_only: bool = False):
    """Identify Pareto-optimal models (highest composite_score for any price ceiling, modern benchmarks only)."""
    pool = [
        m
        for m in models
        if m["blended_per_1m_usd"] is not None
        and m["blended_per_1m_usd"] > 0
        and m["composite_score"] is not None
        and m.get("has_modern_benchmark")
        and (not open_only or m["open_weights"])
    ]
    pool.sort(key=lambda x: (x["blended_per_1m_usd"], -x["composite_score"]))
    frontier = []
    best_so_far = -1.0
    for m in pool:
        if m["composite_score"] > best_so_far:
            frontier.append(m["key"])
            best_so_far = m["composite_score"]
    return set(frontier)


def render_model_svg_badge(m: dict, update_date: str) -> str:
    color = "#10b981" if m["open_weights"] else "#0284c7"
    tag = "Open Weights" if m["open_weights"] else "Proprietary"
    name = html.escape(m["name"][:24])
    score = html.escape(str(m["composite_score"]))
    price = (
        f"${m['blended_per_1m_usd']:.2f}/1M"
        if m["blended_per_1m_usd"] is not None and m["blended_per_1m_usd"] > 0
        else "N/A"
    )
    swe = f"{m['benchmarks'].get('swebench_verified')}%" if m["benchmarks"].get("swebench_verified") is not None else "-"
    lb = str(m["benchmarks"].get("livebench")) if m["benchmarks"].get("livebench") is not None else "-"
    pareto_pill = (
        '<rect x="208" y="61" width="76" height="17" rx="8.5" fill="#fef3c7"/><text x="246" y="73" text-anchor="middle" font-family="-apple-system,Segoe UI,sans-serif" font-size="9.5" font-weight="700" fill="#b45309">Pareto Best</text>'
        if m.get("is_pareto_optimal")
        else f'<text x="284" y="73" text-anchor="end" font-family="-apple-system,Segoe UI,sans-serif" font-size="10" fill="#94a3b8">{html.escape(update_date)}</text>'
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="300" height="90" viewBox="0 0 300 90" role="img" aria-label="{name} Score {score}">
  <title>{name} | Composite {score} | {price}</title>
  <rect x="0.5" y="0.5" width="299" height="89" rx="10" fill="#ffffff" stroke="#e2e8f0"/>
  <rect x="0.5" y="0.5" width="6" height="89" rx="3" fill="{color}"/>
  <text x="18" y="26" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif" font-size="14" font-weight="700" fill="#0f172a">{name}</text>
  <rect x="212" y="11" width="74" height="20" rx="10" fill="{color}"/>
  <text x="249" y="24" text-anchor="middle" font-family="-apple-system,Segoe UI,sans-serif" font-size="10" font-weight="600" fill="#ffffff">{tag}</text>
  <text x="18" y="66" font-family="-apple-system,Segoe UI,sans-serif" font-size="27" font-weight="800" fill="{color}">{score}</text>
  <text x="86" y="53" font-family="-apple-system,Segoe UI,sans-serif" font-size="11" fill="#64748b">Blended: <tspan font-weight="600" fill="#0f172a">{html.escape(price)}</tspan></text>
  <text x="86" y="72" font-family="-apple-system,Segoe UI,sans-serif" font-size="11" fill="#64748b">SWE: <tspan font-weight="600" fill="#0f172a">{html.escape(swe)}</tspan> · LB: <tspan font-weight="600" fill="#0f172a">{html.escape(lb)}</tspan></text>
  {pareto_pill}
</svg>
"""


def render_readme(payload: dict):
    st = payload["stats"]
    models = payload["models"]
    upd = payload["update_time_bjt"]
    pareto_models = [m for m in models if m.get("is_pareto_optimal")]
    pareto_models.sort(key=lambda x: x["composite_score"], reverse=True)
    cdn_base = f"https://cdn.jsdelivr.net/gh/{REPO_SLUG}@main"

    def fmt_row(idx, m):
        b = m["benchmarks"]
        ow = "🟢 开源" if m["open_weights"] else "🔵 闭源"
        price = f"${m['blended_per_1m_usd']:.2f}" if m["blended_per_1m_usd"] is not None else "-"
        ctx = f"{m['context_length'] // 1000}K" if m["context_length"] else "-"
        star = " 🏆" if m.get("is_pareto_optimal") else ""
        return (
            f"| {idx} | **{m['name']}**{star} | {m['provider']} | {ow} | **{m['composite_score']}** | "
            f"{b.get('livebench') if b.get('livebench') is not None else '-'} | "
            f"{b.get('swebench_verified') if b.get('swebench_verified') is not None else '-'} | "
            f"{b.get('aider_polyglot') if b.get('aider_polyglot') is not None else '-'} | "
            f"{b.get('evalplus') if b.get('evalplus') is not None else '-'} | {price} | {ctx} |"
        )

    top_table = (
        "| # | 模型 | 厂商 | 类型 | 综合分 | LiveBench | SWE-Verified | Aider | EvalPlus | 综合价($/1M) | 上下文 |\n"
        "|---:|------|------|------|------:|---------:|------------:|------:|---------:|-----------:|------:|\n"
        + "\n".join(fmt_row(i, m) for i, m in enumerate(models[:35], 1))
    )

    sample_badges = "".join(
        f'  <img src="{PAGES_BASE}/badges/{m["slug"]}.svg" alt="{m["name"]}" />\n'
        for m in models[:3]
    )

    readme = f"""# 🧠 LLM Benchmarks & Pricing Unified Open API

[![Auto Sync](https://github.com/{REPO_SLUG}/actions/workflows/sync.yml/badge.svg)](https://github.com/{REPO_SLUG}/actions/workflows/sync.yml)
[![SLA Monitor](https://github.com/{REPO_SLUG}/actions/workflows/sla.yml/badge.svg)](https://github.com/{REPO_SLUG}/actions/workflows/sla.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Models](https://img.shields.io/badge/Benchmarked-{st['total_benchmarked_models']}%20Models-0284c7.svg)](#top-35-综合跑分与性价比总榜)
[![Pricing Catalog](https://img.shields.io/badge/Live%20Pricing-{st['pricing_catalog_count']}%20Models-10b981.svg)]({PAGES_BASE}/api/pricing.json)
[![MCP Ready](https://img.shields.io/badge/MCP-Ready-6366f1.svg)](#-ai-agent--mcp-server免-api-key)

> **开源 & 闭源大模型跑分榜 + 实时定价 + 11 大 AI 平台实时可用率 & 永久宕机档案（性能 · 价格 · 稳定性三位一体）**
>
> Free, token-less unified JSON/CSV API aggregating **LiveBench**, **SWE-bench**, **Aider Polyglot**, **EvalPlus**, **OpenRouter live pricing**, and **30-min AI platform SLA & permanent outage history** — with an interactive **Performance vs. Price** quadrant dashboard and zero-dependency MCP Server.

- 🌐 **交互式「性能 vs 价格」象限 & AI 平台 SLA 大屏**：[`{PAGES_BASE}/`]({PAGES_BASE}/)
- 📡 **全量统一跑分 + 定价 JSON API（免 Token）**：[`{PAGES_BASE}/api/latest.json`]({PAGES_BASE}/api/latest.json)
- 🏆 **帕累托最优性价比模型 API**：[`{PAGES_BASE}/api/pareto.json`]({PAGES_BASE}/api/pareto.json)
- ⚡ **11 大 AI 平台实时状态 & 30/90 天 SLA API**：[`{PAGES_BASE}/api/sla.json`]({PAGES_BASE}/api/sla.json) · [`incidents.json`]({PAGES_BASE}/api/incidents.json)
- 💰 **全网 {st['pricing_catalog_count']} 模型实时定价 JSON**：[`{PAGES_BASE}/api/pricing.json`]({PAGES_BASE}/api/pricing.json)
- 📂 **CSV 开源数据集（跑分 + 永久宕机档案 + 每 30 分钟巡检日志）**：[`data/latest.csv`]({cdn_base}/data/latest.csv) · [`data/sla/incidents.csv`]({cdn_base}/data/sla/incidents.csv) · [DATA_DICTIONARY.md](DATA_DICTIONARY.md)
- 🤖 **AI / LLM 友好接口**：[`llms.txt`]({PAGES_BASE}/llms.txt) · [`openapi.json`]({PAGES_BASE}/openapi.json) · [`mcp_server.py`](mcp_server.py)

---

## 📊 数据概览（更新时间：{upd} 北京时间）

| 指标 | 数值 |
|---|---|
| 已归一化入榜模型数（开源 / 闭源） | **{st['total_benchmarked_models']}**（🟢 {st['open_weights_count']} / 🔵 {st['closed_count']}） |
| 成功匹配实时定价的模型数 | **{st['priced_benchmarked_models']}** |
| 帕累托最优性价比冠军数（🏆） | **{st['pareto_optimal_count']}**（综合最优）/ **{st['pareto_open_count']}**（开源最优） |
| 实时定价库总模型数（OpenRouter） | **{st['pricing_catalog_count']}** |
| 数据源 | LiveBench (`{payload['sources']['livebench_table']}`) · SWE-bench · Aider Polyglot · EvalPlus · OpenRouter |

---

## 🏷️ 可嵌入实时 SVG 跑分 & AI 平台 SLA 徽章卡片

<p>
{sample_badges}  <img src="{PAGES_BASE}/badges/sla-openai.svg" alt="OpenAI SLA" />
  <img src="{PAGES_BASE}/badges/sla-anthropic.svg" alt="Anthropic SLA" />
  <img src="{PAGES_BASE}/badges/sla-cursor.svg" alt="Cursor SLA" />
</p>

---

## 🚀 免费公共 JSON API（免注册、免 Key）

```bash
# 获取全部归一化模型跑分、定价与帕累托最优标记
curl -s {PAGES_BASE}/api/latest.json

# 只看“花同样钱性能最强”的帕累托性价比冠军
curl -s {PAGES_BASE}/api/pareto.json
```

```python
import pandas as pd

# 一行代码用 Pandas 加载最新统一跑分与价格表
df = pd.read_csv("{cdn_base}/data/latest.csv")
print(df[df["is_pareto_optimal"] == True][["name", "composite_score", "blended_per_1m_usd"]])
```

---

## 🤖 AI Agent / MCP Server（免 API Key）

内置零第三方依赖的 [mcp_server.py](mcp_server.py)，让 **Claude / Cursor / Antigravity** 直接按预算选模型、查多榜跑分与实时价格：

```json
{{
  "mcpServers": {{
    "llm-benchmarks": {{
      "command": "python",
      "args": ["/path/to/llm-benchmarks-api/mcp_server.py"]
    }}
  }}
}}
```

---

## Top 35 综合跑分与性价比总榜

> 🏆 表示该模型位于 **帕累托最优前沿（Pareto Frontier）** —— 在同等或更低价格下，没有任何模型综合跑分超过它。完整 {st['total_benchmarked_models']} 个模型请查看 [在线大屏]({PAGES_BASE}/) 或 [`latest.json`]({PAGES_BASE}/api/latest.json)。

{top_table}

---

## 🔗 我的免 Token 免费开源 API 矩阵

| 项目 | 在线大屏 | 免费 JSON API |
|---|---|---|
| 🧠 **LLM Benchmarks & Pricing API**（本仓库） | [在线象限大屏]({PAGES_BASE}/) | [`latest.json`]({PAGES_BASE}/api/latest.json) |
| 🌏 **China 72-City Air Quality Open Data** | [全国空气质量大屏](https://yhyh0000.github.io/aqi-crawler/) | [`latest.json`](https://yhyh0000.github.io/aqi-crawler/api/latest.json) |

## 📄 License

代码与归档脚本采用 [MIT License](LICENSE)；各评测分数版权归 LiveBench、SWE-bench、Aider、EvalPlus 及 OpenRouter 原机构所有。
"""
    with open("README.md", "w", encoding="utf-8") as f:
        f.write(readme)


def main():
    now_bjt = datetime.datetime.now(BJT)
    bjt_str = now_bjt.strftime("%Y-%m-%d %H:%M")
    date_str = now_bjt.strftime("%Y-%m-%d")

    print("[1/5] Fetching OpenRouter live pricing catalog...")
    or_catalog, all_pricing = fetch_openrouter_pricing()
    print(f"      Loaded {len(all_pricing)} live models ({len(or_catalog)} canonical keys).")

    print("[2/5] Fetching LiveBench latest leaderboard...")
    livebench, lb_table = fetch_livebench()
    print(f"      Loaded {len(livebench)} models from {lb_table}.")

    print("[3/5] Fetching SWE-bench Verified/Lite/Multilingual...")
    swebench = fetch_swebench()
    print(f"      Loaded {len(swebench)} models.")

    print("[4/5] Fetching Aider Polyglot & EvalPlus...")
    aider = fetch_aider_polyglot()
    evalplus = fetch_evalplus()
    print(f"      Aider={len(aider)} models, EvalPlus={len(evalplus)} models.")

    # Merge all canonical keys appearing in at least 1 benchmark
    all_keys = sorted(set(livebench) | set(swebench) | set(aider) | set(evalplus))
    merged = []

    for key in all_keys:
        if len(key) < 2 or key.isdigit():
            continue
        lb = livebench.get(key)
        swe = swebench.get(key)
        aid = aider.get(key)
        ep = evalplus.get(key)
        pr = match_pricing(key, or_catalog)

        # Build calibrated benchmark vector (modern frontier benchmarks prioritized over saturated EvalPlus)
        scores_for_avg = []
        weights = []
        has_modern = False
        if lb and lb.get("global") is not None:
            scores_for_avg.append(lb["global"])
            weights.append(0.40)
            has_modern = True
        if swe and swe.get("verified") is not None:
            scores_for_avg.append(swe["verified"])
            weights.append(0.35)
            has_modern = True
        elif swe and swe.get("lite") is not None:
            scores_for_avg.append(swe["lite"])
            weights.append(0.25)
            has_modern = True
        if aid and aid.get("pass_rate_2") is not None:
            scores_for_avg.append(aid["pass_rate_2"] * 0.90)
            weights.append(0.25)
            has_modern = True
        if ep and ep.get("avg") is not None:
            scores_for_avg.append(ep["avg"] * 0.68)
            weights.append(0.10 if has_modern else 1.0)

        if not scores_for_avg:
            continue

        composite = round(sum(s * w for s, w in zip(scores_for_avg, weights)) / sum(weights), 2)
        raw_hint = (
            (pr["id"] if pr else "")
            or (lb["raw_name"] if lb else "")
            or (swe["raw_name"] if swe else "")
            or (aid["raw_name"] if aid else "")
            or (ep["raw_name"] if ep else "")
        )
        explicit_org = (swe.get("model_org") if swe else "") or (pr["provider"] if pr else "")
        provider = infer_provider(raw_hint or key, explicit_org)
        explicit_os = swe.get("os_model") if (swe and swe.get("os_model") is not None) else None
        open_w = pr["open_weights"] if pr else infer_open_weights(raw_hint or key, provider=provider, explicit_os=explicit_os)

        in_1m = pr["input_per_1m_usd"] if pr else None
        out_1m = pr["output_per_1m_usd"] if pr else None
        blended = pr["blended_per_1m_usd"] if pr else None
        cache_1m = pr["cache_read_per_1m_usd"] if pr else None
        ctx_len = pr["context_length"] if pr else 0

        # Value score: rewards high score at low blended $/1M (higher is better)
        value_score = None
        if blended is not None and blended > 0:
            value_score = round(composite / math.log10(blended * 10.0 + 2.0), 2)

        slug = re.sub(r"[^a-z0-9\-]+", "-", key).strip("-")
        merged.append(
            {
                "key": key,
                "slug": slug,
                "name": pretty_display_name(key),
                "provider": provider,
                "open_weights": bool(open_w),
                "openrouter_id": pr["id"] if pr else None,
                "context_length": ctx_len,
                "input_per_1m_usd": in_1m,
                "output_per_1m_usd": out_1m,
                "blended_per_1m_usd": blended,
                "blended_per_1m_cny": round(blended * USD_TO_CNY, 3) if blended is not None else None,
                "cache_read_per_1m_usd": cache_1m,
                "composite_score": composite,
                "value_score": value_score,
                "benchmark_count": len(scores_for_avg),
                "has_modern_benchmark": has_modern,
                "is_pareto_optimal": False,
                "is_pareto_open": False,
                "benchmarks": {
                    "livebench": lb["global"] if lb else None,
                    "livebench_coding": lb["coding"] if lb else None,
                    "livebench_math": lb["math"] if lb else None,
                    "livebench_reasoning": lb["reasoning"] if lb else None,
                    "swebench_verified": swe["verified"] if swe else None,
                    "swebench_lite": swe["lite"] if swe else None,
                    "swebench_multilingual": swe["multilingual"] if swe else None,
                    "aider_polyglot": aid["pass_rate_2"] if aid else None,
                    "evalplus": ep["avg"] if ep else None,
                    "humaneval_plus": ep["humaneval_plus"] if ep else None,
                    "mbpp_plus": ep["mbpp_plus"] if ep else None,
                },
                "raw_aliases": sorted(
                    set(
                        x
                        for x in (
                            lb["raw_name"] if lb else None,
                            swe["raw_name"] if swe else None,
                            aid["raw_name"] if aid else None,
                            ep["raw_name"] if ep else None,
                            pr["id"] if pr else None,
                        )
                        if x
                    )
                ),
            }
        )

    # Sort by composite_score desc, then benchmark_count desc, then cheapest
    merged.sort(
        key=lambda x: (
            -x["composite_score"],
            -x["benchmark_count"],
            x["blended_per_1m_usd"] if x["blended_per_1m_usd"] is not None else 9999,
        )
    )

    pareto_all = compute_pareto(merged, open_only=False)
    pareto_open = compute_pareto(merged, open_only=True)
    for m in merged:
        m["is_pareto_optimal"] = m["key"] in pareto_all
        m["is_pareto_open"] = m["key"] in pareto_open

    # Output directories
    os.makedirs(os.path.join("docs", "api", "models"), exist_ok=True)
    os.makedirs(os.path.join("docs", "badges"), exist_ok=True)
    os.makedirs(os.path.join("data", "snapshots"), exist_ok=True)

    open_cnt = sum(1 for m in merged if m["open_weights"])
    priced_cnt = sum(1 for m in merged if m["blended_per_1m_usd"] is not None and m["blended_per_1m_usd"] > 0)
    payload = {
        "schema_version": "1.0",
        "repo": REPO_SLUG,
        "update_time_bjt": bjt_str,
        "usd_to_cny": USD_TO_CNY,
        "sources": {
            "openrouter": "https://openrouter.ai/api/v1/models",
            "livebench_table": lb_table,
            "swebench": "SWE-bench/swe-bench.github.io (Verified/Lite/Multilingual)",
            "aider": "Aider-AI/aider (polyglot_leaderboard.yml)",
            "evalplus": "evalplus/evalplus.github.io (HumanEval+/MBPP+)",
        },
        "stats": {
            "total_benchmarked_models": len(merged),
            "open_weights_count": open_cnt,
            "closed_count": len(merged) - open_cnt,
            "priced_benchmarked_models": priced_cnt,
            "pareto_optimal_count": len(pareto_all),
            "pareto_open_count": len(pareto_open),
            "pricing_catalog_count": len(all_pricing),
        },
        "models": merged,
    }

    with open(os.path.join("docs", "api", "latest.json"), "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    with open(os.path.join("docs", "api", "pricing.json"), "w", encoding="utf-8") as f:
        json.dump(
            {
                "update_time_bjt": bjt_str,
                "usd_to_cny": USD_TO_CNY,
                "count": len(all_pricing),
                "models": all_pricing,
            },
            f,
            ensure_ascii=False,
            indent=2,
        )

    with open(os.path.join("docs", "api", "pareto.json"), "w", encoding="utf-8") as f:
        json.dump(
            {
                "update_time_bjt": bjt_str,
                "overall_pareto_frontier": [m for m in merged if m["is_pareto_optimal"]],
                "open_weights_pareto_frontier": [m for m in merged if m["is_pareto_open"]],
            },
            f,
            ensure_ascii=False,
            indent=2,
        )

    # Per-model JSON + SVG badges for top 40 models (plus all Pareto models)
    badge_targets = {m["slug"] for m in merged[:40]} | {m["slug"] for m in merged if m["is_pareto_optimal"] or m["is_pareto_open"]}
    for m in merged:
        with open(os.path.join("docs", "api", "models", f"{m['slug']}.json"), "w", encoding="utf-8") as f:
            json.dump({"update_time_bjt": bjt_str, **m}, f, ensure_ascii=False, indent=2)
        if m["slug"] in badge_targets:
            svg = render_model_svg_badge(m, date_str)
            with open(os.path.join("docs", "badges", f"{m['slug']}.svg"), "w", encoding="utf-8") as f:
                f.write(svg)

    # Write CSV archives (latest.csv + daily snapshot)
    csv_cols = [
        "date",
        "key",
        "name",
        "provider",
        "open_weights",
        "composite_score",
        "value_score",
        "is_pareto_optimal",
        "is_pareto_open",
        "benchmark_count",
        "livebench",
        "swebench_verified",
        "swebench_lite",
        "aider_polyglot",
        "evalplus",
        "input_per_1m_usd",
        "output_per_1m_usd",
        "blended_per_1m_usd",
        "blended_per_1m_cny",
        "context_length",
        "openrouter_id",
    ]
    csv_rows = []
    for m in merged:
        b = m["benchmarks"]
        csv_rows.append(
            {
                "date": date_str,
                "key": m["key"],
                "name": m["name"],
                "provider": m["provider"],
                "open_weights": m["open_weights"],
                "composite_score": m["composite_score"],
                "value_score": m["value_score"] if m["value_score"] is not None else "",
                "is_pareto_optimal": m["is_pareto_optimal"],
                "is_pareto_open": m["is_pareto_open"],
                "benchmark_count": m["benchmark_count"],
                "livebench": b["livebench"] if b["livebench"] is not None else "",
                "swebench_verified": b["swebench_verified"] if b["swebench_verified"] is not None else "",
                "swebench_lite": b["swebench_lite"] if b["swebench_lite"] is not None else "",
                "aider_polyglot": b["aider_polyglot"] if b["aider_polyglot"] is not None else "",
                "evalplus": b["evalplus"] if b["evalplus"] is not None else "",
                "input_per_1m_usd": m["input_per_1m_usd"] if m["input_per_1m_usd"] is not None else "",
                "output_per_1m_usd": m["output_per_1m_usd"] if m["output_per_1m_usd"] is not None else "",
                "blended_per_1m_usd": m["blended_per_1m_usd"] if m["blended_per_1m_usd"] is not None else "",
                "blended_per_1m_cny": m["blended_per_1m_cny"] if m["blended_per_1m_cny"] is not None else "",
                "context_length": m["context_length"] or "",
                "openrouter_id": m["openrouter_id"] or "",
            }
        )

    for out_csv in (os.path.join("data", "latest.csv"), os.path.join("data", "snapshots", f"{date_str}.csv")):
        with open(out_csv, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=csv_cols)
            w.writeheader()
            w.writerows(csv_rows)

    render_readme(payload)
    print(
        f"[5/5] Done! Merged {len(merged)} benchmarked models ({priced_cnt} priced, {len(pareto_all)} Pareto optimal), generated {len(badge_targets)} SVG badges & CSVs."
    )


if __name__ == "__main__":
    main()
