#!/usr/bin/env python3
"""Minimal, opt-in NVIDIA hosted API probe using only the Python stdlib."""
from __future__ import annotations

import argparse
import json
import os
import re
import socket
import sys
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

from dynamic_model_matching import normalize_nonstream_response, normalize_sse_stream

API_ROOT = "https://integrate.api.nvidia.com"
KEY_RE = re.compile(r"^nvapi-[A-Za-z0-9._-]{8,}$", re.I)
SECRET_RE = re.compile(r"(?:nvapi-[A-Za-z0-9._-]+|Bearer\s+[^\s,;]+)", re.I)


def key_state() -> dict[str, str]:
    key = os.environ.get("NVIDIA_API_KEY", "")
    return {
        "NVIDIA_API_KEY_PRESENT": "YES" if key else "NO",
        "KEY_PREFIX_FORMAT": "PLAUSIBLE" if KEY_RE.match(key) else ("UNRECOGNIZED" if key else "NOT_PRESENT"),
    }


def redact(text: str, limit: int = 180) -> str:
    clean = SECRET_RE.sub("<redacted>", text.replace("\r", " ").replace("\n", " "))
    return clean[:limit]


def classify_http_error(status: int, body: str = "") -> str:
    lower = body.lower()
    if status in (401, 403):
        return "AUTH_FAILED"
    if status == 429:
        return "RATE_LIMITED"
    if status in (500, 502, 503, 504):
        return "UPSTREAM_5XX" if status != 504 else "TIMEOUT"
    if status == 404:
        return "MODEL_CALL_REJECTED"
    if status == 410:
        return "MODEL_CALL_REJECTED"
    if status == 529:
        return "RUNTIME_UNSTABLE"
    if status == 400:
        return "REQUEST_SCHEMA_INVALID" if any(word in lower for word in ("schema", "parameter", "field", "message")) else "MODEL_CALL_REJECTED"
    return "UNKNOWN_FAILURE"


def _request(url: str, key: str, method: str = "GET", payload: dict[str, Any] | None = None, timeout: float = 12.0) -> tuple[int, dict[str, str], bytes]:
    """Make one direct request without inheriting HTTP(S)_PROXY settings."""
    headers = {"Accept": "application/json", "User-Agent": "nvidia-api-lifecycle-guard/1"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    data = None
    if payload is not None:
        data = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = Request(url, data=data, headers=headers, method=method)
    # NVIDIA discovery and smoke probes intentionally measure the direct hosted
    # route. Passing an empty handler prevents urllib from discovering proxy
    # environment variables such as HTTPS_PROXY, HTTP_PROXY, or ALL_PROXY.
    opener = build_opener(ProxyHandler({}))
    with opener.open(request, timeout=timeout) as response:  # nosec B310: caller controls only a probe URL in tests; production uses API_ROOT
        return response.status, dict(response.headers.items()), response.read(16_384)


def safe_config_models(path: Path | None) -> list[str]:
    """Read only named model fields; never use config-held credentials."""
    if path is None or not path.is_file():
        return []
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    values = re.findall(r"(?:model(?:_id|_name)?\s*[:=]\s*|^\s*-\s*)([A-Za-z0-9_.-]+/[A-Za-z0-9_.:@+-]+)", raw, re.I | re.M)
    return sorted(set(values))


def endpoint_for(capability: str) -> tuple[str, dict[str, Any]]:
    if capability == "llm-chat":
        return "/v1/chat/completions", {
            "messages": [{"role": "user", "content": "Reply with OK."}],
            # This generic fallback is intentionally not used as a final
            # reasoning-model compatibility verdict. A resolved profile may
            # require a larger total budget or a reasoning-off probe.
            "max_tokens": 32,
            "temperature": 0,
            "stream": False,
        }
    if capability == "llm-responses":
        return "/v1/responses", {"input": "Reply with OK.", "max_output_tokens": 1}
    if capability == "text-embedding":
        return "/v1/embeddings", {"input": "ok", "encoding_format": "float"}
    raise ValueError(f"unsupported minimal smoke capability: {capability}")


def discovery(args: argparse.Namespace, result: dict[str, Any]) -> None:
    state = key_state()
    result.update(state)
    result["NETWORK_PROBE"] = "NOT_RUN"
    result["AUTH_PROBE"] = "NOT_RUN"
    result["MODEL_DISCOVERY"] = "NOT_RUN"
    if args.no_network:
        result["NETWORK_PROBE"] = "NOT_RUN_NO_NETWORK"
        return
    key = os.environ.get("NVIDIA_API_KEY", "")
    if not key:
        result["NETWORK_PROBE"] = "NOT_RUN_KEY_MISSING"
        return
    try:
        status, _, body = _request(API_ROOT + "/v1/models", key, timeout=args.timeout)
        result["NETWORK_PROBE"] = "PASS"
        result["HTTP_STATUS"] = status
        result["AUTH_PROBE"] = "PASS"
        decoded = json.loads(body.decode("utf-8", errors="replace"))
        data = decoded.get("data", []) if isinstance(decoded, dict) else []
        ids = sorted(str(item.get("id")) for item in data if isinstance(item, dict) and item.get("id"))
        relevant = set(args.model or []) | set(safe_config_models(args.config))
        result["MODEL_DISCOVERY"] = "PASS"
        result["MODEL_COUNT"] = len(ids)
        result["PROJECT_MODELS_ADVERTISED"] = sorted(relevant.intersection(ids))
        result["PROJECT_MODELS_NOT_ADVERTISED"] = sorted(relevant.difference(ids))
    except HTTPError as exc:
        body = exc.read(1024).decode("utf-8", errors="replace")
        result.update({"NETWORK_PROBE": "FAIL", "AUTH_PROBE": "FAIL" if exc.code in (401, 403) else "NOT_CONFIRMED", "MODEL_DISCOVERY": "FAIL", "HTTP_STATUS": exc.code, "ERROR_CLASS": classify_http_error(exc.code, body), "ERROR_SUMMARY": redact(body or str(exc))})
    except (URLError, socket.timeout, TimeoutError) as exc:
        reason = getattr(exc, "reason", exc)
        result.update({"NETWORK_PROBE": "FAIL", "MODEL_DISCOVERY": "FAIL", "ERROR_CLASS": "TIMEOUT" if isinstance(reason, socket.timeout) else "NETWORK_UNREACHABLE", "ERROR_SUMMARY": redact(str(reason))})


def smoke(args: argparse.Namespace, result: dict[str, Any]) -> None:
    state = key_state()
    result.update(state)
    result["SMOKE_TESTS"] = "0/1"
    if args.no_network:
        result["SMOKE_TESTS"] = "NOT_RUN_NO_NETWORK"
        return
    key = os.environ.get("NVIDIA_API_KEY", "")
    if not key:
        result["SMOKE_TESTS"] = "NOT_RUN_KEY_MISSING"
        return
    if not args.model or len(args.model) != 1:
        result["ERROR_CLASS"] = "UNKNOWN_FAILURE"
        result["ERROR_SUMMARY"] = "smoke requires exactly one explicit --model; no model is auto-selected"
        return
    try:
        endpoint, payload = endpoint_for(args.capability)
    except ValueError as exc:
        result.update({"ERROR_CLASS": "MODEL_ENDPOINT_MISMATCH", "ERROR_SUMMARY": str(exc)})
        return
    payload["model"] = args.model[0]
    try:
        status, headers, body = _request(API_ROOT + endpoint, key, method="POST", payload=payload, timeout=args.timeout)
        decoded = json.loads(body.decode("utf-8", errors="replace"))
        observation = normalize_nonstream_response(decoded)
        result.update({"HTTP_STATUS": status, "ENDPOINT": endpoint, "CAPABILITY": args.capability,
                       "MINIMAL_CALL": "PASS", "SMOKE_TESTS": "1/1",
                       "OBSERVED_RESPONSE_FIELDS": observation["observed_fields"],
                       "REASONING_PROFILE": {"RESULT": observation["RESULT"],
                                             "FINAL_CONTENT_RECEIVED": "YES" if observation["final_content_received"] else "NO",
                                             "REASONING_CONTENT_RECEIVED": "YES" if observation["reasoning_content_received"] else "NO",
                                             "UNKNOWN_FIELDS": observation["unknown_fields"]}})
        if observation["RESULT"] == "UNKNOWN_RESPONSE_SCHEMA":
            result.update({"MINIMAL_CALL": "FAIL", "SMOKE_TESTS": "0/1", "ERROR_CLASS": "UNKNOWN_RESPONSE_SCHEMA"})
        if args.capability == "text-embedding":
            vector = (((decoded.get("data") or [{}])[0]).get("embedding")) if isinstance(decoded, dict) else None
            result["EMBEDDING_DIMENSION"] = len(vector) if isinstance(vector, list) else "UNKNOWN"
        if args.check_streaming:
            stream_payload = dict(payload)
            stream_payload["stream"] = True
            status2, headers2, body2 = _request(API_ROOT + endpoint, key, method="POST", payload=stream_payload, timeout=args.timeout)
            content_type = headers2.get("Content-Type", "").lower()
            result["STREAMING"] = "PASS" if status2 == 200 and ("event-stream" in content_type or b"data:" in body2) else "FAIL"
            if result["STREAMING"] == "PASS":
                stream_observation = normalize_sse_stream(body2)
                result["OBSERVED_STREAM_FIELDS"] = stream_observation["observed_stream_fields"]
                result["STREAM_RESULT"] = stream_observation["RESULT"]
    except HTTPError as exc:
        body = exc.read(1024).decode("utf-8", errors="replace")
        result.update({"HTTP_STATUS": exc.code, "ENDPOINT": endpoint, "ERROR_CLASS": classify_http_error(exc.code, body), "ERROR_SUMMARY": redact(body or str(exc)), "MINIMAL_CALL": "FAIL"})
    except (URLError, socket.timeout, TimeoutError) as exc:
        result.update({"ERROR_CLASS": "TIMEOUT" if isinstance(exc, socket.timeout) else "NETWORK_UNREACHABLE", "ERROR_SUMMARY": redact(str(exc)), "MINIMAL_CALL": "FAIL"})


def print_human(result: dict[str, Any]) -> None:
    for key in sorted(result):
        value = result[key]
        if isinstance(value, (list, dict)):
            value = json.dumps(value, ensure_ascii=False)
        print(f"{key} = {value}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Safe minimal NVIDIA hosted API discovery/smoke probe")
    parser.add_argument("--repo", required=True, type=Path, help="repository context; never modified")
    parser.add_argument("--mode", choices=("discovery", "smoke"), required=True)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--no-network", action="store_true")
    parser.add_argument("--model", action="append", help="explicit model ID; repeat only for discovery relevance")
    parser.add_argument("--capability", choices=("llm-chat", "llm-responses", "text-embedding"), default="llm-chat")
    parser.add_argument("--timeout", type=float, default=12.0)
    parser.add_argument("--check-streaming", action="store_true")
    parser.add_argument("--config", type=Path, help="optional config used only to extract model IDs, never credentials")
    parser.add_argument("--discover-candidates", action="store_true", help="record that dynamic directory evidence is required; does not auto-select models")
    parser.add_argument("--resolve-official-profiles", action="store_true", help="require manual review of current NVIDIA official pages")
    parser.add_argument("--project-profile", type=Path, help="optional read-only project compatibility JSON")
    parser.add_argument("--reasoning-mode", choices=("auto", "on", "off"), default="auto")
    parser.add_argument("--max-candidates", type=int, default=5)
    parser.add_argument("--profile-ttl-hours", type=float, default=24.0)
    parser.add_argument("--runtime-validation-ttl-hours", type=float, default=24.0)
    args = parser.parse_args()
    if not args.repo.expanduser().resolve().is_dir():
        parser.error("--repo must be an existing directory")
    if args.timeout <= 0 or args.timeout > 60:
        parser.error("--timeout must be between 0 and 60 seconds")
    if not 1 <= args.max_candidates <= 5 or args.profile_ttl_hours <= 0 or args.runtime_validation_ttl_hours <= 0:
        parser.error("candidate count must be 1--5 and TTLs must be positive")
    result: dict[str, Any] = {"MODE": args.mode, "REPO": str(args.repo.expanduser().resolve()), "NO_REPOSITORY_WRITES": "YES"}
    if args.mode == "discovery":
        discovery(args, result)
    else:
        smoke(args, result)
    result["DYNAMIC_DISCOVERY_USED"] = "YES" if args.discover_candidates else "NO"
    result["OFFICIAL_PROFILE_RESOLUTION"] = "MANUAL_NVIDIA_OFFICIAL_EVIDENCE_REQUIRED" if args.resolve_official_profiles else "NOT_REQUESTED"
    result["REASONING_MODE"] = args.reasoning_mode
    result["PROFILE_TTL_HOURS"] = args.profile_ttl_hours
    result["RUNTIME_VALIDATION_TTL_HOURS"] = args.runtime_validation_ttl_hours
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print_human(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
