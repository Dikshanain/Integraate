"""Stage 11, Agent 2: annotate issues.json and the TB/elimination rows with plain-English notes -
the only module in the pipeline that calls an LLM (per SESSION_SUMMARY.md), via the one function
(call_llm) that makes the HTTP request. Provider, model, key and base URL are config (.env)
only; OpenRouter and OpenAI both expose the same OpenAI-compatible chat-completions API, so
switching between them is a .env change, never a code change. Advisory only: can note and
explain, never fix, block, compute, or judge whether a number is correct - every fact either
prompt is given (amounts, lineage, linked issues) is already verified by code before it ever
reaches a prompt. Every call's prompt and response are logged to /transcripts.
"""
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv()

TRANSCRIPTS = Path(__file__).resolve().parent.parent / "transcripts"

# Each row's amount, lineage and linked_issues are all code-verified facts, not for the model to
# re-derive - the model only phrases them, so it never has to judge whether a number is correct.
ROW_SYSTEM_PROMPT = (
    "You explain rows of a financial consolidation - trial balance rows and elimination entries "
    "alike - to a human reader. You are given a list of items, each with a key, group_code, "
    "account_name, amount_gbp, lineage (its real source rows, or the policy clause that built "
    "it) and linked_issues (problems code already found that affect this exact group_code, if "
    "any). For each item, write ONE short sentence describing how that amount was built, using "
    "ONLY the lineage and linked_issues given - never state a number, cause or source not "
    "present in the input, and never judge whether the amount is correct. If lineage is empty, "
    "say plainly that this entry has no source rows of its own (for example, it reverses a "
    "balance posted elsewhere) rather than guessing why. If linked_issues is non-empty, mention "
    "that concern plainly. Respond with JSON only: {\"<key>\": \"<one sentence>\", ...} with "
    "exactly one entry per key given, nothing else."
)

# Every fact here (file, line, amount, description, action) is what Stage 1/3 already decided -
# the model restates it for a reader, it never adds a new fact or a verdict on top of it.
ISSUE_SYSTEM_PROMPT = (
    "You annotate a financial consolidation's issues.json, one problem at a time. You are given "
    "a list of problems, each with a key, file, line, amount, description and action (what the "
    "system already did about it: flagged, held, rejected or assumed). For each, write ONE short "
    "plain-English sentence restating what happened and why it matters to a reader, using ONLY "
    "the file, line, amount, description and action given - never invent a cause, a number or a "
    "file not present in the input, and never say whether the action taken was the right one. "
    "Respond with JSON only: {\"<key>\": \"<one sentence>\", ...} with exactly one entry per key "
    "given, nothing else."
)


def _log(model_env_var, system_prompt, user_content, response):
    TRANSCRIPTS.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    path = TRANSCRIPTS / f"agent2_{model_env_var.lower()}_{stamp}.json"
    path.write_text(json.dumps({"system": system_prompt, "user": user_content, "response": response}, indent=2))


def call_llm(user_content, model_env_var, system_prompt):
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
        _log(model_env_var, system_prompt, user_content, content)
        return json.loads(content)
    except Exception as e:
        _log(model_env_var, system_prompt, user_content, f"call failed: {e}")
        return None


def narrate_rows(rows_payload):
    """One grounded sentence per TB/elimination row, keyed the same way the payload was built
    (e.g. "tb:1700", "elim:3"). Empty dict if the model is unavailable - callers substitute their
    own honest fallback text per missing key, never left silently blank."""
    return call_llm(json.dumps(rows_payload), "LLM_MODEL_ISSUE_NARRATION", ROW_SYSTEM_PROMPT) or {}


def narrate_issues(issues_payload):
    """One grounded sentence per issue, keyed "issue:<index>". Empty dict if the model is
    unavailable - same soft-fail contract as narrate_rows."""
    return call_llm(json.dumps(issues_payload), "LLM_MODEL_ISSUE_NARRATION", ISSUE_SYSTEM_PROMPT) or {}
