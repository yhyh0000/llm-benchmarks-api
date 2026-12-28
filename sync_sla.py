#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AI Platform Real-Time Status, SLA & Permanent Outage History Archiver (Zero Third-Party Dependencies).
Monitors 11 official public Statuspage / Cloud Status JSON feeds:
  OpenAI, Anthropic (Claude), Google Cloud (Vertex AI / Gemini), Mistral AI,
  Groq, Cohere, Perplexity, Cursor, GitHub, Cloudflare, Vercel.

Outputs:
  - data/sla/incidents.csv           (permanent deduplicated outage history — survives past 90-day vendor purge!)
  - data/sla/checks/YYYY-MM.csv      (monthly 30-min probe log: status, degraded components, probe latency ms)
  - docs/api/sla.json                (live status + 30d/90d SLA % + 30-day daily uptime strips + recent incidents)
  - docs/api/incidents.json          (full permanent archived incident history)
  - docs/badges/sla-<id>.svg         (11 embeddable live SVG SLA badges)
"""
import concurrent.futures
import csv
import datetime
import html
import json
import os
import ssl
import time
import urllib.parse
import urllib.request

UTC = datetime.timezone.utc
BJT = datetime.timezone(datetime.timedelta(hours=8))
SSL_CTX = ssl._create_unverified_context()

PROVIDERS = [
    {
        "id": "openai",
        "name": "OpenAI",
        "category": "LLM Provider",
        "kind": "statuspage",
        "base": "https://status.openai.com",
    },
    {
        "id": "anthropic",
        "name": "Anthropic (Claude)",
        "category": "LLM Provider",
        "kind": "statuspage",
        "base": "https://status.anthropic.com",
    },
    {
        "id": "google",
        "name": "Google Cloud / Gemini",
        "category": "LLM Provider",
        "kind": "gcp",
        "base": "https://status.cloud.google.com",
    },
    {
        "id": "mistral",
        "name": "Mistral AI",
        "category": "LLM Provider",
        "kind": "statuspage",
        "base": "https://status.mistral.ai",
    },
    {
        "id": "groq",
        "name": "Groq",
        "category": "Inference",
        "kind": "statuspage",
        "base": "https://groqstatus.com",
    },
    {
        "id": "cohere",
        "name": "Cohere",
        "category": "LLM Provider",
        "kind": "statuspage",
        "base": "https://status.cohere.com",
    },
    {
        "id": "perplexity",
        "name": "Perplexity",
        "category": "AI Search",
        "kind": "statuspage",
        "base": "https://status.perplexity.com",
    },
    {
        "id": "cursor",
        "name": "Cursor",
        "category": "AI Coding",
        "kind": "statuspage",
        "base": "https://status.cursor.com",
    },
    {
        "id": "github",
        "name": "GitHub (Copilot)",
        "category": "AI Coding / Infra",
        "kind": "statuspage",
        "base": "https://www.githubstatus.com",
    },
    {
        "id": "cloudflare",
        "name": "Cloudflare",
        "category": "AI Infra",
        "kind": "statuspage",
        "base": "https://www.cloudflarestatus.com",
    },
    {
        "id": "vercel",
        "name": "Vercel",
        "category": "AI Infra",
        "kind": "statuspage",
        "base": "https://www.vercel-status.com",
    },
]

INCIDENT_FIELDS = [
    "id",
    "provider_id",
    "provider_name",
    "title",
    "impact",
    "status",
    "created_at",
    "resolved_at",
    "duration_minutes",
    "url",
]

CHECK_FIELDS = [
    "timestamp_bjt",
    "provider_id",
    "indicator",
    "description",
    "degraded_components",
    "active_incidents",
    "probe_ms",
]

IMPACT_RANK = {"none": 0, "maintenance": 1, "minor": 2, "major": 3, "critical": 4}
STATUS_COLORS = {
    "none": ("#10b981", "Operational"),
    "maintenance": ("#0284c7", "Maintenance"),
    "minor": ("#d97706", "Degraded"),
    "major": ("#ea580c", "Major Outage"),
    "critical": ("#dc2626", "Critical"),
    "unknown": ("#94a3b8", "Unknown"),
}


def parse_iso(ts: str):
    if not ts:
        return None
    s = ts.strip().replace("Z", "+00:00")
    try:
        dt = datetime.datetime.fromisoformat(s)
        return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)
    except Exception:
        return None


def http_get_json(url: str, timeout: int = 12):
    t0 = time.perf_counter()
    req = urllib.request.Request(url, headers={"User-Agent": "LLM-Benchmarks-SLA/1.0"})
    with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as r:
        data = json.loads(r.read().decode("utf-8", errors="ignore"))
    ms = int((time.perf_counter() - t0) * 1000)
    return data, ms


def fetch_provider(p: dict, now_utc: datetime.datetime):
    pid = p["id"]
    pname = p["name"]
    base = p["base"]
    kind = p["kind"]

    if kind == "gcp":
        try:
            raw_list, ms = http_get_json(f"{base}/incidents.json")
            incidents = []
            active = []
            for inc in raw_list[:60]:
                # Keep Gemini / Vertex / AI / Multiple Products incidents
                svc = (inc.get("service_name") or "") + " " + (inc.get("external_desc") or "")
                low = svc.lower()
                if not any(k in low for k in ("vertex", "gemini", "ai", "generative", "multiple", "cloud")):
                    continue
                created = inc.get("begin") or inc.get("created") or ""
                resolved = inc.get("end") or ""
                c_dt = parse_iso(created)
                r_dt = parse_iso(resolved)
                dur = None
                if c_dt and r_dt and r_dt >= c_dt:
                    dur = round((r_dt - c_dt).total_seconds() / 60.0, 1)
                sev = (inc.get("severity") or "medium").lower()
                impact = "critical" if sev == "high" else ("major" if sev == "medium" else "minor")
                is_active = not bool(resolved)
                uri = inc.get("uri") or ""
                url = f"{base}/{uri.lstrip('/')}" if uri else base
                rec = {
                    "id": f"gcp-{inc.get('id') or inc.get('number')}",
                    "provider_id": pid,
                    "provider_name": pname,
                    "title": (inc.get("external_desc") or inc.get("service_name") or "GCP Incident").strip()[:160],
                    "impact": impact,
                    "status": "investigating" if is_active else "resolved",
                    "created_at": created,
                    "resolved_at": resolved,
                    "duration_minutes": dur,
                    "url": url,
                }
                incidents.append(rec)
                if is_active:
                    active.append(rec)

            worst_ind = "none"
            for a in active:
                if IMPACT_RANK.get(a["impact"], 0) > IMPACT_RANK.get(worst_ind, 0):
                    worst_ind = a["impact"]
            return {
                "id": pid,
                "name": pname,
                "category": p["category"],
                "status_url": base,
                "indicator": worst_ind,
                "description": "All Systems Operational" if worst_ind == "none" else f"{len(active)} Active Incident(s)",
                "total_components": 0,
                "degraded_components": [],
                "active_incidents": active,
                "incidents": incidents,
                "probe_ms": ms,
                "ok": True,
            }
        except Exception as e:
            return {
                "id": pid,
                "name": pname,
                "category": p["category"],
                "status_url": base,
                "indicator": "unknown",
                "description": f"Probe error: {str(e)[:60]}",
                "total_components": 0,
                "degraded_components": [],
                "active_incidents": [],
                "incidents": [],
                "probe_ms": 0,
                "ok": False,
            }

    # Standard Atlassian Statuspage v2 API
    try:
        summary, ms = http_get_json(f"{base}/api/v2/summary.json")
        inc_obj, _ = http_get_json(f"{base}/api/v2/incidents.json")
        st = summary.get("status") or {}
        indicator = (st.get("indicator") or "none").lower()
        desc = st.get("description") or "All Systems Operational"
        comps = summary.get("components") or []
        degraded = [
            {"name": c.get("name"), "status": c.get("status")}
            for c in comps
            if (c.get("status") or "operational") != "operational"
        ]

        incidents = []
        active = []
        for inc in inc_obj.get("incidents") or []:
            created = inc.get("created_at") or ""
            resolved = inc.get("resolved_at") or ""
            c_dt = parse_iso(created)
            r_dt = parse_iso(resolved)
            dur = None
            if c_dt and r_dt and r_dt >= c_dt:
                dur = round((r_dt - c_dt).total_seconds() / 60.0, 1)
            elif c_dt and (inc.get("status") or "") not in ("resolved", "postmortem"):
                dur = round(max(0.0, (now_utc - c_dt).total_seconds() / 60.0), 1)
            impact = (inc.get("impact") or "none").lower()
            status_str = (inc.get("status") or "").lower()
            rec = {
                "id": f"{pid}-{inc.get('id')}",
                "provider_id": pid,
                "provider_name": pname,
                "title": (inc.get("name") or "Incident").strip()[:160],
                "impact": impact,
                "status": status_str,
                "created_at": created,
                "resolved_at": resolved,
                "duration_minutes": dur,
                "url": inc.get("shortlink") or base,
            }
            incidents.append(rec)
            if status_str not in ("resolved", "postmortem", "completed"):
                active.append(rec)

        return {
            "id": pid,
            "name": pname,
            "category": p["category"],
            "status_url": base,
            "indicator": indicator,
            "description": desc,
            "total_components": len(comps),
            "degraded_components": degraded[:20],
            "active_incidents": active,
            "incidents": incidents,
            "probe_ms": ms,
            "ok": True,
        }
    except Exception as e:
        return {
            "id": pid,
            "name": pname,
            "category": p["category"],
            "status_url": base,
            "indicator": "unknown",
            "description": f"Probe error: {str(e)[:60]}",
            "total_components": 0,
            "degraded_components": [],
            "active_incidents": [],
            "incidents": [],
            "probe_ms": 0,
            "ok": False,
        }


def merge_permanent_incidents(fetched_results):
    """Merge newly fetched incidents into permanent data/sla/incidents.csv (never loses aged-out incidents)."""
    os.makedirs(os.path.join("data", "sla", "checks"), exist_ok=True)
    csv_path = os.path.join("data", "sla", "incidents.csv")
    by_id = {}

    if os.path.exists(csv_path):
        with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                iid = row.get("id")
                if not iid:
                    continue
                dur = None
                if row.get("duration_minutes") not in (None, ""):
                    try:
                        dur = float(row["duration_minutes"])
                    except Exception:
                        pass
                by_id[iid] = {
                    "id": iid,
                    "provider_id": row.get("provider_id", ""),
                    "provider_name": row.get("provider_name", ""),
                    "title": row.get("title", ""),
                    "impact": row.get("impact", "none"),
                    "status": row.get("status", ""),
                    "created_at": row.get("created_at", ""),
                    "resolved_at": row.get("resolved_at", ""),
                    "duration_minutes": dur,
                    "url": row.get("url", ""),
                }

    new_count = 0
    for res in fetched_results:
        for inc in res.get("incidents", []):
            if inc["id"] not in by_id:
                new_count += 1
            by_id[inc["id"]] = inc

    all_incidents = sorted(by_id.values(), key=lambda x: x.get("created_at") or "", reverse=True)
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=INCIDENT_FIELDS)
        w.writeheader()
        for inc in all_incidents:
            row = dict(inc)
            row["duration_minutes"] = "" if inc["duration_minutes"] is None else inc["duration_minutes"]
            w.writerow(row)

    return all_incidents, new_count


def append_probe_check(fetched_results, bjt_dt):
    ym = bjt_dt.strftime("%Y-%m")
    csv_path = os.path.join("data", "sla", "checks", f"{ym}.csv")
    ts_str = bjt_dt.strftime("%Y-%m-%d %H:%M")
    exists = os.path.exists(csv_path)
    mode = "a" if exists else "w"
    enc = "utf-8" if exists else "utf-8-sig"

    rows = []
    for r in fetched_results:
        rows.append(
            {
                "timestamp_bjt": ts_str,
                "provider_id": r["id"],
                "indicator": r["indicator"],
                "description": r["description"],
                "degraded_components": len(r["degraded_components"]),
                "active_incidents": len(r["active_incidents"]),
                "probe_ms": r["probe_ms"],
            }
        )
    with open(csv_path, mode, encoding=enc, newline="") as f:
        w = csv.DictWriter(f, fieldnames=CHECK_FIELDS)
        if not exists:
            w.writeheader()
        w.writerows(rows)
    return csv_path


def compute_provider_sla(pid: str, all_incidents: list, now_utc: datetime.datetime):
    """Compute 30-day & 90-day incident count, downtime minutes, SLA %, and 30-day daily strip."""
    c30 = now_utc - datetime.timedelta(days=30)
    c90 = now_utc - datetime.timedelta(days=90)
    inc_30 = 0
    inc_90 = 0
    down_30 = 0.0
    down_90 = 0.0

    # 30-day daily strip (oldest -> newest)
    days = [(now_utc - datetime.timedelta(days=i)).strftime("%Y-%m-%d") for i in range(29, -1, -1)]
    day_map = {d: {"date": d, "impact": "none", "incidents": 0, "downtime_min": 0.0} for d in days}

    for inc in all_incidents:
        if inc["provider_id"] != pid:
            continue
        if inc["impact"] == "maintenance":
            continue
        dt = parse_iso(inc["created_at"])
        if not dt:
            continue
        dur = inc["duration_minutes"]
        # Cap unclosed or missing duration sensibly (default 30m for minor if unresolved/missing, max 24h per single incident for SLA calc)
        eff_dur = min(1440.0, dur if (dur is not None and dur >= 0) else 30.0)
        # Weight minor incidents at 0.5x full outage, major/critical at 1.0x for effective SLA calculation
        weight = 1.0 if inc["impact"] in ("major", "critical") else (0.5 if inc["impact"] == "minor" else 0.0)

        if dt >= c90:
            inc_90 += 1
            down_90 += eff_dur * weight
        if dt >= c30:
            inc_30 += 1
            down_30 += eff_dur * weight

        d_str = dt.strftime("%Y-%m-%d")
        if d_str in day_map:
            slot = day_map[d_str]
            slot["incidents"] += 1
            slot["downtime_min"] = round(slot["downtime_min"] + eff_dur, 1)
            if IMPACT_RANK.get(inc["impact"], 0) > IMPACT_RANK.get(slot["impact"], 0):
                slot["impact"] = inc["impact"]

    sla_30 = round(max(0.0, (43200.0 - down_30) / 43200.0 * 100.0), 3)
    sla_90 = round(max(0.0, (129600.0 - down_90) / 129600.0 * 100.0), 3)
    return {
        "incidents_30d": inc_30,
        "incidents_90d": inc_90,
        "downtime_min_30d": round(down_30, 1),
        "downtime_min_90d": round(down_90, 1),
        "sla_30d_pct": sla_30,
        "sla_90d_pct": sla_90,
        "daily_30d": [day_map[d] for d in days],
    }


def render_sla_svg_badge(p_out: dict, update_bjt: str) -> str:
    color, label = STATUS_COLORS.get(p_out["indicator"], ("#94a3b8", "Unknown"))
    name = html.escape(p_out["name"])
    sla30 = f"{p_out['sla_30d_pct']:.2f}%"
    inc30 = p_out["incidents_30d"]
    ts_short = html.escape(update_bjt[5:16])

    # Tiny 30-day uptime spark bars inside the SVG badge
    bars = []
    for i, d in enumerate(p_out["daily_30d"]):
        bc = "#10b981" if d["impact"] == "none" else ("#d97706" if d["impact"] == "minor" else "#dc2626")
        x = 18 + i * 8.6
        bars.append(f'<rect x="{x:.1f}" y="62" width="6" height="14" rx="1.5" fill="{bc}"/>')
    bars_svg = "".join(bars)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="292" height="88" viewBox="0 0 292 88" role="img" aria-label="{name} SLA {sla30}">
  <title>{name} | {label} | 30d SLA {sla30}</title>
  <rect x="0.5" y="0.5" width="291" height="87" rx="10" fill="#ffffff" stroke="#e2e8f0"/>
  <rect x="0.5" y="0.5" width="6" height="87" rx="3" fill="{color}"/>
  <text x="18" y="25" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif" font-size="14" font-weight="700" fill="#0f172a">{name}</text>
  <rect x="196" y="10" width="82" height="20" rx="10" fill="{color}"/>
  <text x="237" y="23" text-anchor="middle" font-family="-apple-system,Segoe UI,sans-serif" font-size="10" font-weight="600" fill="#ffffff">{html.escape(label)}</text>
  <text x="18" y="48" font-family="-apple-system,Segoe UI,sans-serif" font-size="12" fill="#64748b">30d SLA: <tspan font-weight="700" fill="#0f172a">{sla30}</tspan> · Incidents: <tspan font-weight="600" fill="#0f172a">{inc30}</tspan></text>
  <text x="278" y="48" text-anchor="end" font-family="-apple-system,Segoe UI,sans-serif" font-size="10" fill="#94a3b8">{ts_short}</text>
  {bars_svg}
</svg>
"""


def send_optional_outage_alerts(providers_out: list, bjt_str: str):
    """Send optional Feishu/WeCom/DingTalk/Bark/Telegram alert if any monitored AI provider is currently degraded."""
    feishu = os.environ.get("FEISHU_WEBHOOK", "").strip()
    wecom = os.environ.get("WECOM_WEBHOOK", "").strip()
    dingtalk = os.environ.get("DINGTALK_WEBHOOK", "").strip()
    bark = os.environ.get("BARK_URL", "").strip()
    tg_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    tg_chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not any([feishu, wecom, dingtalk, bark, (tg_token and tg_chat)]):
        return

    degraded = [p for p in providers_out if p["indicator"] in ("minor", "major", "critical")]
    if not degraded:
        return

    title = f"⚠️ AI 平台状态异常（{len(degraded)} 家服务波动）"
    lines = [f"巡检时间：{bjt_str}（北京时间）"]
    for p in degraded:
        lines.append(f"- {p['name']}：{p['indicator'].upper()} — {p['description']} ({p['status_url']})")
    body = "\n".join(lines)

    def post(url, payload):
        req = urllib.request.Request(
            url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json; charset=utf-8"},
            method="POST",
        )
        urllib.request.urlopen(req, timeout=10, context=SSL_CTX).read()

    for kind, url, pl in [
        ("Feishu", feishu, {"msg_type": "text", "content": {"text": f"{title}\n{body}"}}),
        ("WeCom", wecom, {"msg_type": "text", "text": {"content": f"{title}\n{body}"}}),
        ("DingTalk", dingtalk, {"msgtype": "text", "text": {"content": f"{title}\n{body}"}}),
    ]:
        if url:
            try:
                post(url, pl)
                print(f"[sla-notify] Sent {kind} alert.")
            except Exception as e:
                print(f"[sla-notify] {kind} err: {e}")

    if bark:
        try:
            u = f"{bark.rstrip('/')}/{urllib.parse.quote(title)}/{urllib.parse.quote(body)}"
            urllib.request.urlopen(u, timeout=10, context=SSL_CTX).read()
        except Exception as e:
            print(f"[sla-notify] Bark err: {e}")

    if tg_token and tg_chat:
        try:
            post(f"https://api.telegram.org/bot{tg_token}/sendMessage", {"chat_id": tg_chat, "text": f"{title}\n{body}"})
        except Exception as e:
            print(f"[sla-notify] Telegram err: {e}")


def main():
    now_utc = datetime.datetime.now(UTC)
    now_bjt = now_utc.astimezone(BJT)
    bjt_str = now_bjt.strftime("%Y-%m-%d %H:%M")

    print(f"[SLA] Polling {len(PROVIDERS)} official AI & infra status feeds...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        fetched = list(pool.map(lambda p: fetch_provider(p, now_utc), PROVIDERS))

    all_incidents, new_cnt = merge_permanent_incidents(fetched)
    check_csv = append_probe_check(fetched, now_bjt)

    os.makedirs(os.path.join("docs", "api"), exist_ok=True)
    os.makedirs(os.path.join("docs", "badges"), exist_ok=True)

    providers_out = []
    for r in fetched:
        sla = compute_provider_sla(r["id"], all_incidents, now_utc)
        p_out = {
            "id": r["id"],
            "name": r["name"],
            "category": r["category"],
            "status_url": r["status_url"],
            "indicator": r["indicator"],
            "description": r["description"],
            "total_components": r["total_components"],
            "degraded_components": r["degraded_components"],
            "active_incidents": r["active_incidents"],
            "probe_ms": r["probe_ms"],
            "badge_svg": f"badges/sla-{r['id']}.svg",
            **sla,
        }
        providers_out.append(p_out)
        svg = render_sla_svg_badge(p_out, bjt_str)
        with open(os.path.join("docs", "badges", f"sla-{r['id']}.svg"), "w", encoding="utf-8") as f:
            f.write(svg)

    op_cnt = sum(1 for p in providers_out if p["indicator"] == "none")
    deg_cnt = sum(1 for p in providers_out if p["indicator"] in ("minor", "major", "critical"))
    avg_sla_30 = round(sum(p["sla_30d_pct"] for p in providers_out) / len(providers_out), 3) if providers_out else 100.0

    sla_payload = {
        "schema_version": "1.0",
        "update_time_bjt": bjt_str,
        "summary": {
            "total_providers": len(providers_out),
            "operational_count": op_cnt,
            "degraded_count": deg_cnt,
            "avg_sla_30d_pct": avg_sla_30,
            "total_archived_incidents": len(all_incidents),
        },
        "providers": providers_out,
        "recent_incidents": all_incidents[:80],
    }

    with open(os.path.join("docs", "api", "sla.json"), "w", encoding="utf-8") as f:
        json.dump(sla_payload, f, ensure_ascii=False, indent=2)

    with open(os.path.join("docs", "api", "incidents.json"), "w", encoding="utf-8") as f:
        json.dump(
            {"update_time_bjt": bjt_str, "count": len(all_incidents), "incidents": all_incidents},
            f,
            ensure_ascii=False,
            indent=2,
        )

    send_optional_outage_alerts(providers_out, bjt_str)
    print(
        f"[SLA] Done! {op_cnt}/{len(providers_out)} operational, {deg_cnt} degraded, archived {len(all_incidents)} total incidents (+{new_cnt} new), logged to {check_csv}."
    )


if __name__ == "__main__":
    main()
