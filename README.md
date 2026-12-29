# 🧠 LLM Benchmarks & Pricing Unified Open API

[![Auto Sync](https://github.com/yhyh0000/llm-benchmarks-api/actions/workflows/sync.yml/badge.svg)](https://github.com/yhyh0000/llm-benchmarks-api/actions/workflows/sync.yml)
[![SLA Monitor](https://github.com/yhyh0000/llm-benchmarks-api/actions/workflows/sla.yml/badge.svg)](https://github.com/yhyh0000/llm-benchmarks-api/actions/workflows/sla.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Models](https://img.shields.io/badge/Benchmarked-273%20Models-0284c7.svg)](#top-35-综合跑分与性价比总榜)
[![Pricing Catalog](https://img.shields.io/badge/Live%20Pricing-326%20Models-10b981.svg)](https://yhyh0000.github.io/llm-benchmarks-api/api/pricing.json)
[![MCP Ready](https://img.shields.io/badge/MCP-Ready-6366f1.svg)](#-ai-agent--mcp-server免-api-key)

> **开源 & 闭源大模型跑分榜 + 实时定价 + 11 大 AI 平台实时可用率 & 永久宕机档案（性能 · 价格 · 稳定性三位一体）**
>
> Free, token-less unified JSON/CSV API aggregating **LiveBench**, **SWE-bench**, **Aider Polyglot**, **EvalPlus**, **OpenRouter live pricing**, and **30-min AI platform SLA & permanent outage history** — with an interactive **Performance vs. Price** quadrant dashboard and zero-dependency MCP Server.

- 🌐 **交互式「性能 vs 价格」象限 & AI 平台 SLA 大屏**：[`https://yhyh0000.github.io/llm-benchmarks-api/`](https://yhyh0000.github.io/llm-benchmarks-api/)
- 📡 **全量统一跑分 + 定价 JSON API（免 Token）**：[`https://yhyh0000.github.io/llm-benchmarks-api/api/latest.json`](https://yhyh0000.github.io/llm-benchmarks-api/api/latest.json)
- 🏆 **帕累托最优性价比模型 API**：[`https://yhyh0000.github.io/llm-benchmarks-api/api/pareto.json`](https://yhyh0000.github.io/llm-benchmarks-api/api/pareto.json)
- ⚡ **11 大 AI 平台实时状态 & 30/90 天 SLA API**：[`https://yhyh0000.github.io/llm-benchmarks-api/api/sla.json`](https://yhyh0000.github.io/llm-benchmarks-api/api/sla.json) · [`incidents.json`](https://yhyh0000.github.io/llm-benchmarks-api/api/incidents.json)
- 💰 **全网 326 模型实时定价 JSON**：[`https://yhyh0000.github.io/llm-benchmarks-api/api/pricing.json`](https://yhyh0000.github.io/llm-benchmarks-api/api/pricing.json)
- 📂 **CSV 开源数据集（跑分 + 永久宕机档案 + 每 30 分钟巡检日志）**：[`data/latest.csv`](https://cdn.jsdelivr.net/gh/yhyh0000/llm-benchmarks-api@main/data/latest.csv) · [`data/sla/incidents.csv`](https://cdn.jsdelivr.net/gh/yhyh0000/llm-benchmarks-api@main/data/sla/incidents.csv) · [DATA_DICTIONARY.md](DATA_DICTIONARY.md)
- 🤖 **AI / LLM 友好接口**：[`llms.txt`](https://yhyh0000.github.io/llm-benchmarks-api/llms.txt) · [`openapi.json`](https://yhyh0000.github.io/llm-benchmarks-api/openapi.json) · [`mcp_server.py`](mcp_server.py)

---

## 📊 数据概览（更新时间：2026-12-29 15:33 北京时间）

| 指标 | 数值 |
|---|---|
| 已归一化入榜模型数（开源 / 闭源） | **273**（🟢 113 / 🔵 160） |
| 成功匹配实时定价的模型数 | **74** |
| 帕累托最优性价比冠军数（🏆） | **13**（综合最优）/ **9**（开源最优） |
| 实时定价库总模型数（OpenRouter） | **326** |
| 数据源 | LiveBench (`table_2026_06_25.csv`) · SWE-bench · Aider Polyglot · EvalPlus · OpenRouter |

---

## 🏷️ 可嵌入实时 SVG 跑分 & AI 平台 SLA 徽章卡片

<p>
  <img src="https://yhyh0000.github.io/llm-benchmarks-api/badges/gpt-5-5.svg" alt="GPT 5.5" />
  <img src="https://yhyh0000.github.io/llm-benchmarks-api/badges/claude-fable-5.svg" alt="Claude Fable 5" />
  <img src="https://yhyh0000.github.io/llm-benchmarks-api/badges/claude-opus-4-8.svg" alt="Claude Opus 4.8" />
  <img src="https://yhyh0000.github.io/llm-benchmarks-api/badges/sla-openai.svg" alt="OpenAI SLA" />
  <img src="https://yhyh0000.github.io/llm-benchmarks-api/badges/sla-anthropic.svg" alt="Anthropic SLA" />
  <img src="https://yhyh0000.github.io/llm-benchmarks-api/badges/sla-cursor.svg" alt="Cursor SLA" />
</p>

---

## 🚀 免费公共 JSON API（免注册、免 Key）

```bash
# 获取全部归一化模型跑分、定价与帕累托最优标记
curl -s https://yhyh0000.github.io/llm-benchmarks-api/api/latest.json

# 只看“花同样钱性能最强”的帕累托性价比冠军
curl -s https://yhyh0000.github.io/llm-benchmarks-api/api/pareto.json
```

```python
import pandas as pd

# 一行代码用 Pandas 加载最新统一跑分与价格表
df = pd.read_csv("https://cdn.jsdelivr.net/gh/yhyh0000/llm-benchmarks-api@main/data/latest.csv")
print(df[df["is_pareto_optimal"] == True][["name", "composite_score", "blended_per_1m_usd"]])
```

---

## 🤖 AI Agent / MCP Server（免 API Key）

内置零第三方依赖的 [mcp_server.py](mcp_server.py)，让 **Claude / Cursor / Antigravity** 直接按预算选模型、查多榜跑分与实时价格：

```json
{
  "mcpServers": {
    "llm-benchmarks": {
      "command": "python",
      "args": ["/path/to/llm-benchmarks-api/mcp_server.py"]
    }
  }
}
```

---

## Top 35 综合跑分与性价比总榜

> 🏆 表示该模型位于 **帕累托最优前沿（Pareto Frontier）** —— 在同等或更低价格下，没有任何模型综合跑分超过它。完整 273 个模型请查看 [在线大屏](https://yhyh0000.github.io/llm-benchmarks-api/) 或 [`latest.json`](https://yhyh0000.github.io/llm-benchmarks-api/api/latest.json)。

| # | 模型 | 厂商 | 类型 | 综合分 | LiveBench | SWE-Verified | Aider | EvalPlus | 综合价($/1M) | 上下文 |
|---:|------|------|------|------:|---------:|------------:|------:|---------:|-----------:|------:|
| 1 | **GPT 5.5** 🏆 | openai | 🔵 闭源 | **80.53** | 80.53 | - | - | - | $11.25 | 1050K |
| 2 | **Claude Fable 5** | anthropic | 🔵 闭源 | **80.13** | 80.13 | - | - | - | $20.00 | 1000K |
| 3 | **Claude Opus 4.8** 🏆 | anthropic | 🔵 闭源 | **79.81** | 79.81 | - | - | - | $10.00 | 1000K |
| 4 | **GPT 5.4** 🏆 | openai | 🔵 闭源 | **78.8** | 78.8 | - | - | - | $5.62 | 1050K |
| 5 | **Doubao Seed Code** | bytedance | 🔵 闭源 | **78.8** | - | 78.8 | - | - | - | - |
| 6 | **Gemini 3.1 Pro** 🏆 | google | 🔵 闭源 | **78.15** | 78.15 | - | - | - | $4.50 | 1048K |
| 7 | **Gemini 3 Pro** | google | 🔵 闭源 | **77.4** | - | 77.4 | - | - | $4.50 | 131K |
| 8 | **Claude Opus 4.7** | anthropic | 🔵 闭源 | **77.04** | 77.04 | - | - | - | $10.00 | 1000K |
| 9 | **o3 Pro** | openai | 🔵 闭源 | **76.41** | - | - | 84.9 | - | - | - |
| 10 | **GPT 5** 🏆 | openai | 🔵 闭源 | **76.4** | - | 74.4 | 88.0 | - | $3.44 | 400K |
| 11 | **Claude Opus 4.5** | anthropic | 🔵 闭源 | **75.86** | 72.94 | 79.2 | - | - | $10.00 | 200K |
| 12 | **Claude Sonnet 5** | anthropic | 🔵 闭源 | **75.51** | 75.51 | - | - | - | $4.00 | 1000K |
| 13 | **Gemini 3.5 Flash** 🏆 | google | 🔵 闭源 | **75.44** | 75.44 | - | - | - | $3.38 | 1048K |
| 14 | **Claude Opus 4.6** | anthropic | 🔵 闭源 | **75.35** | 75.13 | 75.6 | - | - | $10.00 | 1000K |
| 15 | **GPT 5.1 Codex Max** | openai | 🔵 闭源 | **74.36** | 74.36 | - | - | - | $3.44 | 400K |
| 16 | **Gemini 3 Flash** 🏆 | google | 🔵 闭源 | **74.33** | 73.05 | 75.8 | - | - | $1.12 | 1048K |
| 17 | **Qwen3.7 Max** | qwen | 🟢 开源 | **74.1** | 74.1 | - | - | - | $2.21 | 1000K |
| 18 | **GPT 5.2** | openai | 🔵 闭源 | **74.07** | 75.19 | 72.8 | - | - | $4.81 | 128K |
| 19 | **Gemini 3 Pro Preview 11 2025** | google | 🔵 闭源 | **73.55** | 73.55 | - | - | - | - | - |
| 20 | **GPT 5.2 Codex** | openai | 🔵 闭源 | **73.46** | 74.03 | 72.8 | - | - | $4.81 | 400K |
| 21 | **Claude Sonnet 4.6** | anthropic | 🔵 闭源 | **73.41** | 73.41 | - | - | - | $6.00 | 1000K |
| 22 | **GLM 5.2** 🏆 | zhipu | 🟢 开源 | **73.38** | 73.38 | - | - | - | $1.07 | 1048K |
| 23 | **GPT 5.3 Codex** | openai | 🔵 闭源 | **73.18** | 73.18 | - | - | - | $4.81 | 400K |
| 24 | **DeepSeek V4 Pro** 🏆 | deepseek | 🟢 开源 | **72.55** | 72.55 | - | - | - | $1.04 | 1048K |
| 25 | **Grok 4** | x-ai | 🔵 闭源 | **71.64** | - | - | 79.6 | - | - | - |
| 26 | **GPT 5 Pro** | openai | 🔵 闭源 | **71.29** | 71.29 | - | - | - | $3.44 | 400K |
| 27 | **Claude Sonnet 4.5** | anthropic | 🔵 闭源 | **71.13** | 67.91 | 74.8 | - | - | $6.00 | 1000K |
| 28 | **Kimi K2.6** | moonshot | 🟢 开源 | **70.9** | 70.9 | - | - | - | $1.34 | 262K |
| 29 | **GPT 5.4 Nano** 🏆 | openai | 🔵 闭源 | **70.85** | 70.85 | - | - | - | $0.46 | 400K |
| 30 | **GLM 5.1** | zhipu | 🟢 开源 | **70.62** | 70.62 | - | - | - | $3.01 | 204K |
| 31 | **GLM 5** | zhipu | 🟢 开源 | **70.61** | 68.7 | 72.8 | - | - | $0.93 | 204K |
| 32 | **Undisclosed** | other | 🔵 闭源 | **70.6** | - | 70.6 | - | - | - | - |
| 33 | **Kimi K2.5** | moonshot | 🟢 开源 | **69.93** | 69.16 | 70.8 | - | - | $1.20 | 262K |
| 34 | **Claude Opus 4** | anthropic | 🔵 闭源 | **69.7** | - | 73.2 | 72.0 | - | - | - |
| 35 | **Qwen3 Coder 480B A35b** | qwen | 🟢 开源 | **69.6** | - | 69.6 | - | - | - | - |

---

## 🔗 我的免 Token 免费开源 API 矩阵

| 项目 | 在线大屏 | 免费 JSON API |
|---|---|---|
| 🧠 **LLM Benchmarks & Pricing API**（本仓库） | [在线象限大屏](https://yhyh0000.github.io/llm-benchmarks-api/) | [`latest.json`](https://yhyh0000.github.io/llm-benchmarks-api/api/latest.json) |
| 🌏 **China 72-City Air Quality Open Data** | [全国空气质量大屏](https://yhyh0000.github.io/aqi-crawler/) | [`latest.json`](https://yhyh0000.github.io/aqi-crawler/api/latest.json) |

## 📄 License

代码与归档脚本采用 [MIT License](LICENSE)；各评测分数版权归 LiveBench、SWE-bench、Aider、EvalPlus 及 OpenRouter 原机构所有。
