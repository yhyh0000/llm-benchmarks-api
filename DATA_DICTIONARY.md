# 数据字典与评分口径说明 (Data Dictionary & Methodology)

本仓库每日自动聚合全球主流开源与闭源大模型的客观跑分榜与实时 API 定价，清洗为统一的标准化 JSON/CSV。

## 1. 数据源说明
- **LiveBench**（`LiveBench/livebench.github.io`）：无数据污染月更综合评测（数学、编程、推理、数据分析、指令遵循），自动拉取最新 `table_YYYY_MM_DD.csv`。
- **SWE-bench**（`SWE-bench/swe-bench.github.io`）：真实 GitHub Issue 修复率（Verified / Lite / Multilingual），按同一模型的最高公开成绩归并。
- **Aider Polyglot**（`Aider-AI/aider`）：225 题多语言真实代码编辑评测（`pass_rate_2`）。
- **EvalPlus**（`evalplus/evalplus.github.io`）：HumanEval+ 与 MBPP+ 强化单元测试通过率均值。
- **OpenRouter Public API**（`openrouter.ai/api/v1/models`）：实时输入/输出/缓存单价与上下文窗口长度。
- **11 大 AI 与基础设施官方状态源**（OpenAI、Anthropic、Google Cloud/Gemini、Mistral、Groq、Cohere、Perplexity、Cursor、GitHub、Cloudflare、Vercel）：每 30 分钟自动巡检并将全部历史故障永久归档到 `data/sla/incidents.csv` 与 `data/sla/checks/YYYY-MM.csv`，突破官方 90 天过期清除限制。

## 2. 核心计算指标
- **综合分 (`composite_score`, 0–100)**：按已覆盖评测榜加权平均（LiveBench 0.35 / SWE-bench Verified 0.35 / Aider Polyglot 0.25 / EvalPlus 0.15，缺失项自动按现有权重归一化）。
- **综合单价 (`blended_per_1m_usd`)**：按业界标准 **3:1 输入/输出比例** 加权：`(input_per_1m * 3 + output_per_1m) / 4`。
- **性价比指数 (`value_score`)**：`composite_score / log10(blended_per_1m_usd * 10 + 2)`，越高代表同等花销下综合能力越强。
- **帕累托最优 (`is_pareto_optimal` / `is_pareto_open`)**：若在“价格 ≤ 该模型”的所有模型中，没有任何模型综合分比它更高，则标记为 `true`（性价比前沿冠军）。

## 3. BibTeX 引用
```bibtex
@dataset{llm_benchmarks_open_api_2026,
  author       = {yhyh0000},
  title        = {LLM Benchmarks and Pricing Unified Open API},
  year         = {2026},
  publisher    = {GitHub},
  url          = {https://github.com/yhyh0000/llm-benchmarks-api}
}
```
