"""Stage 11, Agent 2: narrate issues.json in plain English - the single LLM call site in the
whole pipeline (per SESSION_SUMMARY.md). Provider, model, key and base URL are config (.env)
only; OpenRouter and OpenAI both expose the same OpenAI-compatible chat-completions API, so
switching between them is a .env change, never a code change. Advisory only: can note, never
fix, never block, never compute. Every call's prompt and response are logged to /transcripts.
"""
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv()

TRANSCRIPTS = Path(__file__).resolve().parent.parent / "transcripts"

SYSTEM_PROMPT = (
    "You review a financial consolidation's issues.json. Confirm nothing is missing and write "
    "a short, plain-English summary for a human reader. Respond with JSON only: "
    '{"summary": "...", "all_issues_covered": true/false}. Never invent figures or issues.'
)


def _log(model_env_var, user_content, response):
    TRANSCRIPTS.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    path = TRANSCRIPTS / f"agent2_{model_env_var.lower()}_{stamp}.json"
    path.write_text(json.dumps({"system": SYSTEM_PROMPT, "user": user_content, "response": response}, indent=2))


def call_llm(user_content, model_env_var):
    """Returns the parsed JSON response, or None if unconfigured or the call failed - callers
    must soft-fail on None, never invent a result."""
    base_url, api_key, model = os.getenv("LLM_BASE_URL"), os.getenv("LLM_API_KEY"), os.getenv(model_env_var)
    if not (base_url and api_key and model):
        return None
    try:
        resp = requests.post(
            f"{base_url}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            json={"model": model, "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ]},
            timeout=30,
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]
        _log(model_env_var, user_content, content)
        return json.loads(content)
    except Exception as e:
        _log(model_env_var, user_content, f"call failed: {e}")
        return None


def narrate_issues(issues):
    result = call_llm(json.dumps(issues), "LLM_MODEL_ISSUE_NARRATION")
    if result is None:
        return {"summary": None, "note": "AI review unavailable for these rows"}
    return result
