"""Stage 11, Agent 2: narrate issues.json and explain each TB row in plain English - the only
module in the pipeline that calls an LLM (per SESSION_SUMMARY.md), via the one function
(call_llm) that makes the HTTP request. Provider, model, key and base URL are config (.env)
only; OpenRouter and OpenAI both expose the same OpenAI-compatible chat-completions API, so
switching between them is a .env change, never a code change. Advisory only: can note and
explain, never fix, block, compute, or judge whether a number is correct - every fact it's given
(amounts, lineage, linked issues) is already verified by code before it ever reaches a prompt.
Every call's prompt and response are logged to /transcripts.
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

# Each row's amount, lineage and linked_issues are all code-verified facts, not for the model to
# re-derive - the model only phrases them, so it never has to judge whether a number is correct.
ROW_SYSTEM_PROMPT = (
    "You explain single rows of a financial consolidation's trial balance to a human reader. "
    "You are given a list of rows, each with a group_code, account_name, amount_gbp, lineage "
    "(its real source rows or the policy clause that built it) and linked_issues (problems code "
    "already found that affect this exact row, if any). For each row, write ONE short sentence "
    "describing how that balance was built, using ONLY the lineage and linked_issues given - "
    "never state a number, cause or source not present in the input, and never judge whether the "
    "amount is correct. If linked_issues is non-empty, mention that concern plainly in the "
    "sentence. Respond with JSON only: {\"<group_code>\": \"<one sentence>\", ...} with exactly "
    "one entry per group_code given, nothing else."
)


def _log(model_env_var, user_content, response, system_prompt=SYSTEM_PROMPT):
    TRANSCRIPTS.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    path = TRANSCRIPTS / f"agent2_{model_env_var.lower()}_{stamp}.json"
    path.write_text(json.dumps({"system": system_prompt, "user": user_content, "response": response}, indent=2))


def call_llm(user_content, model_env_var, system_prompt=SYSTEM_PROMPT):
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
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ]},
            timeout=30,
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]
        _log(model_env_var, user_content, content, system_prompt)
        return json.loads(content)
    except Exception as e:
        _log(model_env_var, user_content, f"call failed: {e}", system_prompt)
        return None


def narrate_issues(issues):
    result = call_llm(json.dumps(issues), "LLM_MODEL_ISSUE_NARRATION")
    if result is None:
        return {"summary": None, "note": "AI review unavailable for these rows"}
    return result


def narrate_rows(rows_payload):
    result = call_llm(json.dumps(rows_payload), "LLM_MODEL_ISSUE_NARRATION", system_prompt=ROW_SYSTEM_PROMPT)
    if result is None:
        return {"_unavailable": "AI row explanations unavailable - no model configured or the call failed"}
    return result
