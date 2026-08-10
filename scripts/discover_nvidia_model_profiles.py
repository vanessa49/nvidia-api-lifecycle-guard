#!/usr/bin/env python3
"""Discover temporary NVIDIA model profiles without a static model catalogue.

This tool deliberately stops at directory evidence.  A Codex workflow resolves
the selected 3--5 candidates against current NVIDIA official documentation and
Build/model-card pages; this avoids brittle HTML scraping and unsupported claims.
"""
from __future__ import annotations

import argparse
import json
import os
import socket
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError

import probe_nvidia_api as probe
from dynamic_model_matching import profiles_from_directory, utc_now


def run(args: argparse.Namespace) -> dict[str, Any]:
    result: dict[str, Any] = {
        "REPO": str(args.repo.resolve()),
        "NO_REPOSITORY_WRITES": "YES",
        "DYNAMIC_DISCOVERY_USED": "YES",
        "OFFICIAL_PROFILE_RESOLUTION": "NOT_RUN_MANUAL_NVIDIA_OFFICIAL_EVIDENCE_REQUIRED",
        "PROFILE_RETRIEVED_AT": "UNKNOWN",
        "PROFILE_STALE": "NO",
        "NEW_CANDIDATES_DISCOVERED": 0,
        "NEW_CANDIDATES_PROFILED": 0,
        "NEW_CANDIDATES_API_COMPATIBLE": 0,
        "NEW_CANDIDATES_PROJECT_VALIDATED": 0,
        "NEW_CANDIDATES_PRODUCTION_READY": 0,
        **probe.key_state(),
    }
    if args.no_network:
        result["MODEL_DISCOVERY"] = "NOT_RUN_NO_NETWORK"
        return result
    key = os.environ.get("NVIDIA_API_KEY", "")
    if not key:
        result["MODEL_DISCOVERY"] = "NOT_RUN_KEY_MISSING"
        return result
    try:
        status, _, body = probe._request(probe.API_ROOT + "/v1/models", key, timeout=args.timeout)
        decoded = json.loads(body.decode("utf-8", errors="replace"))
        timestamp = utc_now()
        profiles = profiles_from_directory(
            decoded if isinstance(decoded, dict) else {},
            source_url=probe.API_ROOT + "/v1/models",
            selected_ids=args.model,
            max_candidates=args.max_candidates,
            retrieved_at=timestamp,
        )
        result.update({
            "HTTP_STATUS": status,
            "MODEL_DISCOVERY": "PASS",
            "PROFILE_RETRIEVED_AT": timestamp,
            "NEW_CANDIDATES_DISCOVERED": len(profiles),
            "PROFILES": profiles,
        })
    except HTTPError as exc:
        body = exc.read(1024).decode("utf-8", errors="replace")
        result.update({"MODEL_DISCOVERY": "FAIL", "HTTP_STATUS": exc.code,
                       "ERROR_CLASS": probe.classify_http_error(exc.code, body),
                       "ERROR_SUMMARY": probe.redact(body or str(exc))})
    except json.JSONDecodeError as exc:
        result.update({"MODEL_DISCOVERY": "FAIL", "ERROR_CLASS": "UNKNOWN_RESPONSE_SCHEMA",
                       "ERROR_SUMMARY": probe.redact(str(exc))})
    except (URLError, socket.timeout, TimeoutError) as exc:
        result.update({"MODEL_DISCOVERY": "FAIL",
                       "ERROR_CLASS": "TIMEOUT" if isinstance(exc, socket.timeout) else "NETWORK_UNREACHABLE",
                       "ERROR_SUMMARY": probe.redact(str(exc))})
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Safely discover temporary NVIDIA model profiles")
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--model", action="append", help="explicit current candidate ID; no automatic selection")
    parser.add_argument("--max-candidates", type=int, default=5)
    parser.add_argument("--profile-ttl-hours", type=float, default=24.0)
    parser.add_argument("--timeout", type=float, default=12.0)
    parser.add_argument("--no-network", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if not args.repo.resolve().is_dir():
        parser.error("--repo must be an existing directory")
    if not 1 <= args.max_candidates <= 5:
        parser.error("--max-candidates must be between 1 and 5")
    if args.timeout <= 0 or args.timeout > 60 or args.profile_ttl_hours <= 0:
        parser.error("timeout must be 0--60 and profile TTL must be positive")
    result = run(args)
    print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else "\n".join(f"{key} = {value}" for key, value in sorted(result.items()) if key != "PROFILES"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
