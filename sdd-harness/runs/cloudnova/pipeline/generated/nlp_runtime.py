"""Load the selected NL→SQL plugin. Copied into DIR/pipeline/generated/nlp_runtime.py."""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path

from generated.codes import (
    DEFAULT_NLP_MODEL,
    ENV_NLP_MODEL,
    ERR_PLUGIN_ERROR,
    ERR_PLUGIN_INVALID,
    ERR_PLUGIN_LOAD,
    ERR_UNKNOWN_MODEL,
)

ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = ROOT / "models"
CONFIG_PATH = ROOT / "nlp_model.json"
CATALOG_PATHS = (ROOT / "models.json", MODELS_DIR / "models.json")


def catalog_default() -> str:
    for path in CATALOG_PATHS:
        if not path.is_file():
            continue
        try:
            mid = json.loads(path.read_text(encoding="utf-8")).get("default")
            if mid:
                return str(mid)
        except (OSError, json.JSONDecodeError):
            continue
    return DEFAULT_NLP_MODEL


def selected_id() -> str:
    """HARNESS_NLP_MODEL if set, else nlp_model.json id, else catalog default nl2sql."""
    env = (os.environ.get(ENV_NLP_MODEL) or "").strip()
    if env:
        return env
    if CONFIG_PATH.is_file():
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            mid = data.get("id") or data.get("default")
            if mid:
                return str(mid)
        except (OSError, json.JSONDecodeError):
            pass
    return catalog_default()


def compile_question(question: str, ctx: dict) -> dict:
    mid = selected_id()
    path = MODELS_DIR / f"{mid}.py"
    if not path.is_file():
        return {
            "sql": "",
            "assumptions": [],
            "error": {
                "code": ERR_UNKNOWN_MODEL,
                "message": f"no NLP plugin {mid!r} at {path}. Drop models/{mid}.py or set {ENV_NLP_MODEL}.",
            },
        }
    spec = importlib.util.spec_from_file_location(f"harness_nlp_{mid}", path)
    if spec is None or spec.loader is None:
        return {
            "sql": "",
            "assumptions": [],
            "error": {"code": ERR_PLUGIN_LOAD, "message": f"could not load {path}"},
        }
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except Exception as exc:
        return {
            "sql": "",
            "assumptions": [],
            "error": {"code": ERR_PLUGIN_LOAD, "message": str(exc)},
        }
    fn = getattr(mod, "compile_question", None)
    if not callable(fn):
        return {
            "sql": "",
            "assumptions": [],
            "error": {
                "code": ERR_PLUGIN_INVALID,
                "message": f"{path.name} must define compile_question(question, ctx)",
            },
        }
    try:
        out = fn(question, ctx) or {}
    except Exception as exc:
        return {
            "sql": "",
            "assumptions": [],
            "error": {"code": ERR_PLUGIN_ERROR, "message": str(exc)},
        }
    if "sql" not in out:
        out["sql"] = ""
    if "assumptions" not in out:
        out["assumptions"] = []
    if "error" not in out:
        out["error"] = None
    out["model"] = mid
    return out
