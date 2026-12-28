# -*- coding: utf-8 -*-
"""
Canonical LLM model name normalizer & vendor/open-weight classifier.
Maps messy leaderboard model strings (from LiveBench, SWE-bench, Aider, EvalPlus, OpenRouter)
into clean canonical keys so benchmark scores and live pricing align accurately.
"""
import re

OPEN_WEIGHT_PROVIDERS = {
    "deepseek",
    "qwen",
    "meta-llama",
    "mistralai",
    "google-gemma",
    "z-ai",
    "thudm",
    "moonshotai",
    "minimax",
    "01-ai",
    "nvidia",
    "allenai",
    "nousresearch",
    "microsoft",
    "cohere",
    "baichuan",
    "internlm",
    "stepfun",
    "bytedance",
    "tencent",
}

CLOSED_MODEL_PREFIXES = (
    "gpt-",
    "o1",
    "o3",
    "o4",
    "chatgpt",
    "claude-",
    "gemini-",
    "grok-",
    "nova-",
    "sonar",
)

OPEN_MODEL_PREFIXES = (
    "deepseek",
    "qwen",
    "qwq",
    "llama",
    "mistral",
    "mixtral",
    "codestral",
    "devstral",
    "pixtral",
    "gemma",
    "glm",
    "kimi",
    "minimax",
    "yi-",
    "phi-",
    "nemotron",
    "olmo",
    "internlm",
    "opencoder",
    "starcoder",
    "command-",
    "step-",
    "hunyuan",
    "seed-",
)


def infer_provider(raw_name: str, explicit_org: str = "") -> str:
    s = f"{explicit_org} {raw_name}".lower()
    rules = [
        ("anthropic", ("claude", "anthropic")),
        ("openai", ("openai", "gpt-", "gpt ", "o1-", "o1 ", "o3-", "o3 ", "o4-", "chatgpt")),
        ("google", ("gemini", "gemma", "google")),
        ("deepseek", ("deepseek",)),
        ("qwen", ("qwen", "qwq", "alibaba")),
        ("x-ai", ("grok", "x-ai", "xai")),
        ("meta", ("llama", "meta-llama", "meta ")),
        ("mistral", ("mistral", "mixtral", "codestral", "devstral", "magistral")),
        ("moonshot", ("kimi", "moonshot")),
        ("zhipu", ("glm", "z-ai", "zhipu", "thudm")),
        ("minimax", ("minimax",)),
        ("amazon", ("nova-", "amazon")),
        ("microsoft", ("phi-", "microsoft")),
        ("nvidia", ("nemotron", "nvidia")),
        ("cohere", ("command-", "cohere")),
        ("bytedance", ("doubao", "seed-", "bytedance")),
        ("tencent", ("hunyuan", "hy4", "tencent")),
        ("perplexity", ("sonar", "perplexity")),
    ]
    for prov, keys in rules:
        if any(k in s for k in keys):
            return prov
    return (explicit_org or "other").strip().lower() or "other"


def infer_open_weights(raw_name: str, provider: str = "", hf_id=None, explicit_os=None) -> bool:
    if explicit_os is True:
        return True
    if explicit_os is False:
        return False
    if hf_id:
        return True
    low = raw_name.lower()
    if any(p in low for p in CLOSED_MODEL_PREFIXES) and "gemma" not in low:
        # Gemini/Claude/GPT/o3/Grok are proprietary (except gpt-oss)
        if "gpt-oss" in low:
            return True
        return False
    if any(p in low for p in OPEN_MODEL_PREFIXES):
        return True
    if provider in OPEN_WEIGHT_PROVIDERS:
        return True
    return False


def strip_agent_prefix(name: str) -> str:
    """For SWE-bench entries like 'Agentless + Claude 3.7 Sonnet' or 'SWE-agent + GPT-4o', extract model part."""
    s = (name or "").strip()
    if " + " in s:
        parts = [p.strip() for p in s.split(" + ") if p.strip()]
        # Pick the part that looks most like a model name
        for p in reversed(parts):
            if any(
                k in p.lower()
                for k in (
                    "claude",
                    "gpt",
                    "o1",
                    "o3",
                    "o4",
                    "gemini",
                    "deepseek",
                    "qwen",
                    "llama",
                    "grok",
                    "glm",
                    "kimi",
                    "minimax",
                    "mistral",
                    "devstral",
                    "nova",
                    "sonnet",
                    "opus",
                    "haiku",
                )
            ):
                return p
        return parts[-1]
    return s


def canonical_key(raw_name: str) -> str:
    """
    Normalize a model name from any leaderboard into a stable matching key.
    Examples:
      'claude-opus-4-6-thinking-auto-high-effort' -> 'claude-opus-4.6'
      'Claude 4.6 Opus'                           -> 'claude-opus-4.6'
      'anthropic/claude-opus-4.6'                 -> 'claude-opus-4.6'
      'DeepSeek-R1-0528'                          -> 'deepseek-r1-0528'
      'openai/gpt-5.2-codex'                      -> 'gpt-5.2-codex'
      'Gemini 2.5 Pro Preview 06-05'              -> 'gemini-2.5-pro'
    """
    s = strip_agent_prefix(raw_name).strip()
    if not s:
        return ""

    # Drop provider prefix (e.g. 'anthropic/claude-opus-4.6' -> 'claude-opus-4.6')
    if "/" in s:
        s = s.split("/")[-1]
    # Drop OpenRouter variant tags (:free, :thinking, :nitro, :tee, :beta)
    if ":" in s:
        s = s.split(":")[0]

    s = s.lower()
    # Remove parenthetical annotations like (high), (medium), (2025-05-14), (no thinking)
    s = re.sub(r"\([^)]*\)", " ", s)
    # Normalize separators to hyphen
    s = re.sub(r"[\s_]+", "-", s)
    s = re.sub(r"[^a-z0-9.\-]+", "", s)
    s = re.sub(r"-+", "-", s).strip("-")

    # Remove thinking / effort / reasoning / budget suffixes
    s = re.sub(r"-(?:xhigh|high|medium|med|low|minimal|auto|max)-effort\b", "", s)
    s = re.sub(r"-thinking(?:-\d+k)?(?:-(?:high|medium|low|auto|xhigh))?\b", "", s)
    s = re.sub(r"-(?:xhigh|high|medium|low|minimal)$", "", s)
    s = re.sub(r"-(?:preview|exp|experimental|beta|latest|instruct|chat|it)$", "", s)
    # Remove 8-digit dates like -20251101 or -2025-05-14 or -06-05 (keep -0528 for deepseek-r1-0528? normalize to base for better joining)
    s = re.sub(r"-20\d{2}-?\d{2}-?\d{2}\b", "", s)
    s = re.sub(r"-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])\b", "", s)
    s = re.sub(r"-(?:preview|exp|experimental|beta|latest|instruct)$", "", s)

    # Normalize version numbers with hyphens: 3-5 -> 3.5, 4-6 -> 4.6, 2-5 -> 2.5
    s = re.sub(r"(?<=\b[a-z]-)(\d)-(\d)(?=-|$)", r"\1.\2", s)
    s = re.sub(r"(?<=claude-)(\d)-(\d)(?=-|$)", r"\1.\2", s)
    s = re.sub(r"(?<=opus-)(\d)-(\d)(?=-|$)", r"\1.\2", s)
    s = re.sub(r"(?<=sonnet-)(\d)-(\d)(?=-|$)", r"\1.\2", s)
    s = re.sub(r"(?<=haiku-)(\d)-(\d)(?=-|$)", r"\1.\2", s)
    s = re.sub(r"(?<=gemini-)(\d)-(\d)(?=-|$)", r"\1.\2", s)
    s = re.sub(r"(?<=gpt-)(\d)-(\d)(?=-|$)", r"\1.\2", s)
    s = re.sub(r"(?<=grok-)(\d)-(\d)(?=-|$)", r"\1.\2", s)
    s = re.sub(r"(?<=qwen)(\d)-(\d)(?=-|$)", r"\1.\2", s)
    s = re.sub(r"(?<=deepseek-v)(\d)-(\d)(?=-|$)", r"\1.\2", s)

    # Unify Claude word order: 'claude-4.5-sonnet' / 'claude-3.7-sonnet' -> 'claude-sonnet-4.5' / 'claude-sonnet-3.7'
    m = re.match(r"^claude-(\d+(?:\.\d+)?)-(opus|sonnet|haiku)(.*)$", s)
    if m:
        s = f"claude-{m.group(2)}-{m.group(1)}{m.group(3)}"

    # Unify Qwen naming: 'qwen-2.5-72b' -> 'qwen2.5-72b', 'qwen-3-235b' -> 'qwen3-235b'
    s = re.sub(r"^qwen-(\d)", r"qwen\1", s)
    # Unify DeepSeek: 'deepseek-chat-v3' -> 'deepseek-v3', 'deepseek-reasoner' -> 'deepseek-r1'
    s = s.replace("deepseek-chat-v3", "deepseek-v3")
    if s == "deepseek-reasoner":
        s = "deepseek-r1"

    s = re.sub(r"-+", "-", s).strip("-")
    return s


def pretty_display_name(key: str) -> str:
    """Turn canonical key like 'claude-opus-4.6' into crisp display name 'Claude Opus 4.6'."""
    special = {
        "gpt": "GPT",
        "o1": "o1",
        "o3": "o3",
        "o4": "o4",
        "ai": "AI",
        "r1": "R1",
        "v3": "V3",
        "v3.1": "V3.1",
        "v3.2": "V3.2",
        "k2": "K2",
        "k2.5": "K2.5",
        "k3": "K3",
        "k3.2": "K3.2",
        "glm": "GLM",
        "qwq": "QwQ",
        "oss": "OSS",
        "vl": "VL",
        "moe": "MoE",
    }
    parts = key.split("-")
    out = []
    for p in parts:
        if p in special:
            out.append(special[p])
        elif re.match(r"^\d+b$", p):
            out.append(p.upper())
        elif p.startswith("qwen"):
            out.append("Qwen" + p[4:])
        elif p == "deepseek":
            out.append("DeepSeek")
        elif p == "minimax":
            out.append("MiniMax")
        else:
            out.append(p.capitalize())
    return " ".join(out)
