"""Hosted-model plugin. Point HARNESS_NLP_ENDPOINT at any NL→SQL service.

POST JSON: {question, columns, status_map, briefing_questions}
Expect JSON: {sql} or {error: {code, message}, assumptions?}

No extra Python deps. Swap models by changing the endpoint, not ask.py.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

ENV_NLP_ENDPOINT = "HARNESS_NLP_ENDPOINT"
HTTP_TIMEOUT_SEC = 30
HTTP_CONTENT_TYPE = "application/json"
ERR_MODEL_NOT_CONFIGURED = "model_not_configured"
ERR_MODEL_HTTP = "model_http"
ERR_MODEL_ERROR = "model_error"
ERR_EMPTY_SQL = "empty_sql"


def compile_question(question: str, ctx: dict) -> dict:
    url = (os.environ.get(ENV_NLP_ENDPOINT) or "").strip()
    if not url:
        return {
            "sql": "",
            "assumptions": [],
            "error": {
                "code": ERR_MODEL_NOT_CONFIGURED,
                "message": f"http plugin needs {ENV_NLP_ENDPOINT} (POST JSON → {{sql}}).",
            },
        }
    body = json.dumps(
        {
            "question": question,
            "columns": ctx.get("columns") or [],
            "status_map": ctx.get("status_map") or {},
            "briefing_questions": ctx.get("briefing_questions") or [],
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": HTTP_CONTENT_TYPE, "Accept": HTTP_CONTENT_TYPE},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_SEC) as resp:
            payload = json.loads(resp.read().decode("utf-8") or "{}")
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        return {
            "sql": "",
            "assumptions": [],
            "error": {"code": ERR_MODEL_HTTP, "message": str(exc)},
        }
    if payload.get("error"):
        err = payload["error"]
        if not isinstance(err, dict):
            err = {"code": ERR_MODEL_ERROR, "message": str(err)}
        return {
            "sql": str(payload.get("sql") or ""),
            "assumptions": list(payload.get("assumptions") or []),
            "error": err,
        }
    sql = str(payload.get("sql") or "").strip()
    if not sql:
        return {
            "sql": "",
            "assumptions": list(payload.get("assumptions") or []),
            "error": {"code": ERR_EMPTY_SQL, "message": "endpoint returned no sql"},
        }
    return {
        "sql": sql,
        "assumptions": list(payload.get("assumptions") or ["http plugin"]),
        "error": None,
    }
