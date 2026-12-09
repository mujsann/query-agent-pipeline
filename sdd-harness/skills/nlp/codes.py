"""Typed error codes and numeric policy shared by ask, plugins, and evals.

Copied to generated/codes.py. Keep string values stable — they are the public
JSON contract (`error.code`) graded by G-FAIL-* and CHECK-H-*.
"""

from __future__ import annotations

from decimal import Decimal

ERR_EMPTY_QUESTION = "empty_question"
ERR_EMPTY_SCHEMA = "empty_schema"
ERR_UNSUPPORTED = "unsupported_question"
ERR_UNSUPPORTED_COLUMN = "unsupported_column"
ERR_INVALID_SQL = "invalid_sql"
ERR_AMBIGUOUS = "ambiguous_unresolved"
ERR_UNKNOWN_MODEL = "unknown_model"
ERR_PLUGIN_LOAD = "plugin_load"
ERR_PLUGIN_INVALID = "plugin_invalid"
ERR_PLUGIN_ERROR = "plugin_error"
ERR_MODEL_NOT_CONFIGURED = "model_not_configured"
ERR_MODEL_HTTP = "model_http"
ERR_MODEL_ERROR = "model_error"
ERR_EMPTY_SQL = "empty_sql"

PLUGIN_ERROR_CODES = frozenset(
    {
        ERR_UNSUPPORTED_COLUMN,
        ERR_PLUGIN_ERROR,
        ERR_PLUGIN_LOAD,
        ERR_PLUGIN_INVALID,
        ERR_UNKNOWN_MODEL,
    }
)
SCHEMA_FAIL_CODES = frozenset({ERR_UNSUPPORTED_COLUMN, ERR_UNSUPPORTED})
DATE_FAIL_CODES = frozenset({ERR_AMBIGUOUS, ERR_UNSUPPORTED})

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_EMPTY_QUESTION = 2

QUERY_LANGUAGE = "sqlite"
UNIT_USD = "USD"
ZERO = Decimal("0")
MONEY_QUANT = Decimal("0.01")
PERCENT_QUANT = Decimal("0.1")
PERCENT_SCALE = Decimal("100")
CSAT_LE_MAX = 2

DEFAULT_NLP_MODEL = "nl2sql"
ENV_NLP_MODEL = "HARNESS_NLP_MODEL"
ENV_NLP_ENDPOINT = "HARNESS_NLP_ENDPOINT"

KIND_CLOUDNOVA = "cloudnova"
KIND_GENERIC = "generic"
KIND_UNKNOWN = "unknown"
