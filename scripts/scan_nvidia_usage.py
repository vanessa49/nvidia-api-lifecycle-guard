#!/usr/bin/env python3
"""Read-only static audit for NVIDIA hosted API/NIM usage.

The scanner deliberately reports locations and metadata, never source snippets or
secret values. It uses only the Python standard library.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Iterable

IGNORE_DIRS = {
    ".git", "node_modules", "dist", "build", "coverage", ".venv", "venv",
    "__pycache__", ".cache", ".next", ".turbo", "out", "target",
    "generated", "vendor", "third_party", "archive", "_archive",
}
TEXT_EXTENSIONS = {
    ".py", ".ts", ".tsx", ".js", ".mjs", ".cjs", ".json", ".yaml",
    ".yml", ".toml", ".md", ".txt", ".sh", ".ps1", ".html",
}
SPECIAL_NAMES = {"dockerfile", "docker-compose.yml", "docker-compose.yaml", "agents.md", "claude.md"}
EXCLUDED_FILE_NAMES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "composer.lock", "eslint-report.json"}
SIGNAL_RE = re.compile(
    r"integrate\.api\.nvidia\.com|build\.nvidia\.com|NVIDIA_API_KEY|NGC_API_KEY|"
    r"nvapi-|/api/nvidia|/v1/(?:models|chat/completions|completions|responses|embeddings)|"
    r"(?:/ranking|/rerank)|\bNIM\b|\bNVCF\b|nvidia[_-]?models?",
    re.IGNORECASE,
)
ENDPOINT_RE = re.compile(r"(?:/api/nvidia|/v1/(?:models|chat/completions|completions|responses|embeddings)|/(?:ranking|rerank))", re.I)
MODEL_RE = re.compile(
    r"(?:\bmodel(?:_id|Id|Name|_name)?\b\s*[:=]\s*|[\"']model[\"']\s*:\s*)[\"']?([A-Za-z0-9_.-]+/[A-Za-z0-9_.:@+-]+)",
    re.I,
)
QUOTED_MODEL_RE = re.compile(r"[\"']([A-Za-z0-9_.-]+/[A-Za-z0-9_.:@+-]+)[\"']")
BACKTICK_MODEL_RE = re.compile(r"`([A-Za-z0-9_.-]+/[A-Za-z0-9_.:@+-]+)`")
YAML_MODEL_RE = re.compile(r"^\s*-\s*([A-Za-z0-9_.-]+/[A-Za-z0-9_.:@+-]+)\s*(?:#.*)?$", re.M)
URL_RE = re.compile(r"https?://[^\s\"'`]+", re.I)
DIMENSION_RE = re.compile(r"(?:vector_size|size|dimension|dimensions)\s*[=:]\s*(\d{2,5})", re.I)
SECRET_LITERAL_RE = re.compile(r"\bnvapi-[A-Za-z0-9._-]{12,}\b", re.I)


def _read_text(path: Path) -> str | None:
    try:
        if path.stat().st_size > 2_000_000:
            return None
        raw = path.read_bytes()
    except OSError:
        return None
    if b"\x00" in raw[:8192]:
        return None
    return raw.decode("utf-8", errors="replace")


def iter_files(root: Path) -> Iterable[Path]:
    # Prune during traversal rather than filtering rglob results afterwards: large
    # node_modules/build trees must not be walked at all for a light audit.
    for directory, dirs, names in os.walk(root):
        dirs[:] = [name for name in dirs if name.lower() not in IGNORE_DIRS]
        parent = Path(directory)
        for name in names:
            path = parent / name
            if name.lower() in EXCLUDED_FILE_NAMES or name == ".env" or name.startswith(".env.") and name != ".env.example":
                continue
            # Keep JSON configuration, but avoid treating arbitrary application data
            # (geodata, snapshots, generated records) as executable API evidence.
            if path.suffix.lower() == ".json" and not any(token in name.lower() for token in ("config", "model", "provider", "nvidia", "nim", "api")):
                continue
            if path.suffix.lower() in TEXT_EXTENSIONS or name.lower() in SPECIAL_NAMES or name.lower().startswith("dockerfile"):
                yield path


def client_type(text: str, suffix: str) -> str:
    lower = text.lower()
    if "configureserver" in lower or "createplugin" in lower and "vite" in lower:
        return "VITE_MIDDLEWARE"
    if re.search(r"\bnew\s+openai\b|from\s+openai\s+import|openai\(", lower):
        return "OPENAI_SDK"
    if "axios" in lower:
        return "AXIOS"
    if re.search(r"\bfetch\s*\(", lower):
        return "FETCH"
    if "requests." in lower or "import requests" in lower:
        return "REQUESTS"
    if "httpx." in lower or "import httpx" in lower:
        return "HTTPX"
    if "curl " in lower:
        return "CURL"
    return "UNKNOWN"


def classify_endpoint(endpoint: str, text: str, path: Path) -> str:
    endpoint = endpoint.lower()
    source = (endpoint + " " + text[:8000] + " " + path.name).lower()
    if "embedding" in endpoint:
        return "TEXT_EMBEDDING"
    if "rerank" in endpoint or "ranking" in endpoint:
        return "RERANKING"
    if "responses" in endpoint:
        return "LLM_RESPONSES"
    if "chat/completions" in endpoint:
        return "VISION_LANGUAGE" if any(x in source for x in ("vision", "image_url", "multimodal", "ocr")) else "LLM_CHAT"
    if "completions" in endpoint:
        return "LLM_CHAT"
    return "UNKNOWN"


def is_model_id(value: str) -> bool:
    """Reject obvious file paths and MIME types without carrying a model catalogue."""
    if value.startswith(("http", "./", "../")) or value.count("/") != 1:
        return False
    provider, name = value.split("/", 1)
    non_model_roots = {"src", "app", "dist", "build", "public", "design", "test", "tests", "assets", "images", "types", "utils", "constants", "components", "hooks", "stores", "styles", "docs", "doc", "ref", "application", "image", "text"}
    if provider.lower() in non_model_roots or provider[:1].isdigit() or "." in provider:
        return False
    return not any(name.lower().endswith(suffix) for suffix in (".ts", ".tsx", ".js", ".py", ".md", ".json", ".yaml", ".yml", ".html", ".svg", ".png"))


def extract_models(text: str) -> list[str]:
    values = set(MODEL_RE.findall(text))
    if "nvidia" in text.lower() or "integrate.api.nvidia.com" in text.lower():
        # Model chains often use a string array rather than a `model:` property.
        # Restrict array extraction to an explicitly named model/candidate chain so
        # import paths and unrelated quoted strings cannot become phantom models.
        for chain in re.finditer(r"(?:nvidia[_-]?)?(?:model|models|candidate|fallback)[A-Za-z0-9_ -]*(?:=|:)\s*\[", text, re.I):
            block = text[chain.end():chain.end() + 2000].split("]", 1)[0]
            values.update(QUOTED_MODEL_RE.findall(block))
        lines = text.splitlines()
        for index, line in enumerate(lines):
            for value in YAML_MODEL_RE.findall(line):
                context = " ".join(lines[max(0, index - 5):index + 1]).lower()
                if any(token in context for token in ("model", "nvidia", "fallback", "candidate")):
                    values.add(value)
        if "model" in text.lower():
            values.update(BACKTICK_MODEL_RE.findall(text))
    return sorted(value for value in values if is_model_id(value))


def summary_value(value: bool) -> str:
    return "YES" if value else "NO"


def scan(root: Path) -> dict[str, Any]:
    records: list[dict[str, Any]] = []
    docs_models: set[str] = set()
    code_models: set[str] = set()
    qdrant_dimensions: list[int] = []
    all_models: set[str] = set()
    secret_risk = False
    secret_files: list[str] = []
    mismatch = False
    nvidia_usage = False

    for path in iter_files(root):
        text = _read_text(path)
        if text is None:
            continue
        relative = path.relative_to(root).as_posix()
        lower = text.lower()
        is_doc = path.suffix.lower() == ".md" or path.name.lower().startswith("readme")
        models = extract_models(text)
        if is_doc:
            docs_models.update(models)
        else:
            code_models.update(models)
        if "qdrant" in lower:
            qdrant_dimensions.extend(int(x) for x in DIMENSION_RE.findall(text))
        if SECRET_LITERAL_RE.search(text):
            secret_risk = True
            secret_files.append(relative)
        if not SIGNAL_RE.search(text):
            continue

        nvidia_usage = True
        all_models.update(models)
        # Documentation is evidence for drift, not an executable API call site.
        if is_doc:
            continue
        lines = text.splitlines()
        signal_lines = [i + 1 for i, line in enumerate(lines) if SIGNAL_RE.search(line)]
        endpoints = sorted(set(ENDPOINT_RE.findall(text))) or ["UNKNOWN"]
        urls = [u.rstrip(".,;)\"") for u in URL_RE.findall(text) if "nvidia" in u.lower()]
        internal_proxy = "/api/nvidia" in text.lower()
        # A middleware file legitimately contains both its browser-facing route and
        # upstream URL. Preserve the browser route as the call-site base URL.
        base_url = "INTERNAL_PROXY:/api/nvidia" if internal_proxy else (urls[0] if urls else "UNKNOWN")
        ctype = client_type(text, path.suffix)
        credential = "ENV:NVIDIA_API_KEY" if re.search(r"(?:process\.env|os\.environ|getenv|import\.meta\.env).*NVIDIA_API_KEY|NVIDIA_API_KEY", text, re.I) else "UNKNOWN"
        if internal_proxy and ("vite" in lower or "proxy" in lower or "middleware" in lower):
            credential = "PROXY_INJECTED:NVIDIA_API_KEY"
        streaming = "YES" if re.search(r"\bstream\s*[:=]\s*true|text/event-stream|event-stream", text, re.I) else "NO"
        fallback = "YES" if re.search(r"fallback|candidate|model.chain|retry.*model", text, re.I) else "NO"
        timeout_match = re.search(r"(?:timeout|abort.*settimeout)\s*[:=(]\s*([^,}\n]+)", text, re.I)
        timeout = timeout_match.group(1).strip()[:80] if timeout_match else "UNKNOWN"
        retry = "YES" if re.search(r"retry|for\s*\([^)]*model|for\s+\w+\s+in\s+.*model", text, re.I) else "NO"
        production = "UNKNOWN"
        if internal_proxy and re.search(r"configureserver|make.*proxy|vite", text, re.I):
            production = "DEV_OR_PREVIEW_INTERNAL_PROXY"
        if internal_proxy and re.search(r"static.*production|production.*static|edge function|worker", text, re.I):
            production = "STATIC_DEPLOYMENT_PROXY_REQUIRED"

        for line_no in signal_lines[:20] or [1]:
            line = lines[line_no - 1] if lines else ""
            endpoint = next((e for e in endpoints if e.lower() in line.lower()), endpoints[0])
            # Dynamic base-URL clients commonly concatenate `/chat/completions`
            # rather than spell the full `/v1/...` route in the request line.
            if "chat/completions" in line.lower():
                endpoint = "/v1/chat/completions"
            elif re.search(r"(?<!chat)/embeddings\b", line, re.I):
                endpoint = "/v1/embeddings"
            elif "/responses" in line.lower():
                endpoint = "/v1/responses"
            capability = classify_endpoint(endpoint, text, path)
            model_ids = models
            if any("embed" in model.lower() for model in model_ids) and "chat/completions" in endpoint.lower():
                mismatch = True
            if "/v1/v1/" in text:
                mismatch = True
            records.append({
                "file": relative,
                "line": line_no,
                "client_type": ctype,
                "base_url": base_url,
                "endpoint": endpoint,
                "capability": capability,
                "model_source": "STATIC_LITERAL_OR_CONFIG" if model_ids else "RUNTIME_OR_UNKNOWN",
                "model_ids": model_ids,
                "credential_source": credential,
                "streaming": streaming,
                "fallback_behavior": fallback,
                "timeout": timeout,
                "retry_behavior": retry,
                "production_path": production,
            })

    documentation_drift = bool(docs_models and code_models and docs_models != code_models)
    embedding_risk = bool(qdrant_dimensions and any("embed" in model.lower() for model in all_models))
    model_status = []
    sources: dict[str, set[str]] = {}
    caps: dict[str, set[str]] = {}
    endpoints: dict[str, set[str]] = {}
    for record in records:
        for model in record["model_ids"]:
            sources.setdefault(model, set()).add(record["file"])
            caps.setdefault(model, set()).add(record["capability"])
            endpoints.setdefault(model, set()).add(record["endpoint"])
    for model in sorted(all_models):
        model_status.append({
            "MODEL_ID": model,
            "CAPABILITY": ",".join(sorted(caps.get(model, {"UNKNOWN"}))),
            "SOURCE_FILES": sorted(sources.get(model, [])),
            "ADVERTISED": "NOT_RUN",
            "ENDPOINT": ",".join(sorted(endpoints.get(model, {"UNKNOWN"}))),
            "MINIMAL_CALL": "NOT_RUN",
            "STREAMING": "NOT_RUN",
            "PROJECT_COMPATIBILITY": "STATIC_REVIEW_REQUIRED",
            "RECOMMENDATION": "DYNAMICALLY_VALIDATE_BEFORE_CHANGE",
        })
    report = {
        "repo": str(root),
        "summary": {
            "NVIDIA_API_USAGE_FOUND": summary_value(nvidia_usage),
            "CALL_SITES": len(records),
            "MODELS_REFERENCED": len(all_models),
            "NETWORK_PROBE": "NOT_RUN",
            "AUTH_PROBE": "NOT_RUN",
            "MODEL_DISCOVERY": "NOT_RUN",
            "SMOKE_TESTS": "0/0",
            "DOCUMENTATION_CODE_DRIFT": summary_value(documentation_drift),
            "SECRET_EXPOSURE_RISK": summary_value(secret_risk),
            "EMBEDDING_DIMENSION_RISK": summary_value(embedding_risk),
            "CONFIG_UPDATE_REQUIRED": summary_value(documentation_drift or mismatch),
            "AUTOMATIC_FIX_SAFE": "NO" if mismatch or embedding_risk else "YES",
        },
        "call_sites": records,
        "models": model_status,
        "findings": {
            "possible_endpoint_mismatch": mismatch,
            "qdrant_dimensions_found": sorted(set(qdrant_dimensions)),
            "documentation_models_only": sorted(docs_models - code_models),
            "code_models_only": sorted(code_models - docs_models),
            "secret_literal_locations": sorted(secret_files),
        },
    }
    return report


def print_human(report: dict[str, Any]) -> None:
    for key, value in report["summary"].items():
        print(f"{key} = {value}")
    for model in report["models"]:
        print("\nMODEL_ID =", model["MODEL_ID"])
        for key in ("CAPABILITY", "SOURCE_FILES", "ADVERTISED", "ENDPOINT", "MINIMAL_CALL", "STREAMING", "PROJECT_COMPATIBILITY", "RECOMMENDATION"):
            value = ",".join(model[key]) if isinstance(model[key], list) else model[key]
            print(f"{key} = {value}")
    if report["findings"]["documentation_models_only"]:
        print("\nDRIFT_DOCUMENTATION_ONLY_MODELS =", ",".join(report["findings"]["documentation_models_only"]))
    if report["findings"]["code_models_only"]:
        print("DRIFT_CODE_ONLY_MODELS =", ",".join(report["findings"]["code_models_only"]))


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only NVIDIA hosted API/NIM static audit")
    parser.add_argument("repo", type=Path)
    parser.add_argument("--json", action="store_true", help="emit JSON only")
    parser.add_argument("--no-network", action="store_true", help="accepted for workflow symmetry; scanner never uses network")
    args = parser.parse_args()
    root = args.repo.expanduser().resolve()
    if not root.is_dir():
        parser.error(f"repository path is not a directory: {root}")
    report = scan(root)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print_human(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
