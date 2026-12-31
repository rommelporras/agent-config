"""Modular pure-stdlib transcript usage and waste-pattern analyzer."""

from .analyzer import analyze_transcript, build_report, collect_transcripts
from .formatters import _parse_args, format_csv, format_markdown, main
from .parsing import (
    CSV_COLUMNS,
    SCHEMA_VERSION,
    _calc_cache_hit_pct,
    _coerce_int,
    _extract_session_id,
    _is_model_step,
    _is_read_only_call,
    _mask_session_id,
    _parse_ts,
    _redact_path,
    _tool_signature,
    _unwrap_scalar,
    unwrap_args,
)

__all__ = [
    "CSV_COLUMNS",
    "SCHEMA_VERSION",
    "_calc_cache_hit_pct",
    "_coerce_int",
    "_extract_session_id",
    "_is_model_step",
    "_is_read_only_call",
    "_mask_session_id",
    "_parse_args",
    "_parse_ts",
    "_redact_path",
    "_tool_signature",
    "_unwrap_scalar",
    "analyze_transcript",
    "build_report",
    "collect_transcripts",
    "format_csv",
    "format_markdown",
    "main",
    "unwrap_args",
]
