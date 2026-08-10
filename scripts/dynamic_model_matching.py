#!/usr/bin/env python3
"""Dynamic, evidence-backed NVIDIA model profiling helpers.

This module has no static hosted-model catalogue. Callers supply discovery,
official-profile, and runtime evidence for the current audit only.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
from typing import Any, Iterable
from urllib.parse import urlparse

TRISTATE = {"YES", "NO", "UNKNOWN", "CONFLICTING", "NOT_APPLICABLE"}
OFFICIAL_DOMAINS = {
    "docs.api.nvidia.com",
    "docs.nvidia.com",
    "build.nvidia.com",
    "integrate.api.nvidia.com",
}
LIFECYCLE_STAGES = {
    "DISCOVERED", "OFFICIAL_PROFILE_RESOLVED", "ENDPOINT_CLASSIFIED",
    "AUTHENTICATED", "API_COMPATIBLE", "PROJECT_PLAUSIBLE",
    "PROJECT_VALIDATED", "PRODUCTION_READY", "REJECTED", "UNDETERMINED",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def fingerprint(value: Any) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _tri(value: Any) -> str:
    if value is True:
        return "YES"
    if value is False:
        return "NO"
    return value if value in TRISTATE else "UNKNOWN"


def empty_model_profile(model_id: str, *, advertised: bool = True, discovery_source: str = "UNKNOWN", retrieved_at: str | None = None) -> dict[str, Any]:
    """Create a temporary profile with evidence fields but no model assumptions."""
    timestamp = retrieved_at or utc_now()
    return {
        "MODEL_ID": model_id,
        "DISCOVERY": {"advertised": _tri(advertised), "discovery_source": discovery_source, "retrieved_at": timestamp},
        "HOSTING": {"hosted_available": "UNKNOWN", "self_hosted_available": "UNKNOWN", "hosting_evidence": []},
        "CAPABILITY": {
            "endpoint_family": "UNKNOWN", "endpoint_path": "UNKNOWN", "chat": "UNKNOWN", "responses_api": "UNKNOWN",
            "streaming": "UNKNOWN", "tool_calling": "UNKNOWN", "structured_output": "UNKNOWN", "multimodal": "UNKNOWN",
            "embedding": "UNKNOWN", "reranking": "UNKNOWN",
        },
        "REQUEST_PROFILE": {
            "supported_parameters": [], "documented_defaults": {}, "recommended_parameters": {}, "extra_body": {},
            "message_role_constraints": "UNKNOWN", "minimum_practical_max_tokens": "UNKNOWN", "stop_controls": "UNKNOWN",
        },
        "REASONING_PROFILE": {
            "reasoning_supported": "UNKNOWN", "reasoning_default": "UNKNOWN", "reasoning_control_method": "UNKNOWN",
            "reasoning_enable_value": "UNKNOWN", "reasoning_disable_value": "UNKNOWN", "reasoning_budget_parameter": "UNKNOWN",
            "reasoning_output_fields": [], "final_answer_fields": [], "streaming_reasoning_fields": [],
            "two_stage_generation_required": "UNKNOWN",
        },
        "LANGUAGE_AND_TASK": {
            "documented_languages": [], "documented_primary_uses": [], "instruction_following": "UNKNOWN",
            "json_claim": "UNKNOWN", "long_context_claim": "UNKNOWN",
        },
        "EVIDENCE": {
            "official_sources": [], "source_timestamps": [], "contradictions": [], "confidence": "UNKNOWN",
            "PROFILE_STATUS": "INCOMPLETE", "ttl_hours": 24,
        },
        "RUNTIME_OBSERVATION": {
            "observed_response_fields": [], "observed_stream_fields": [], "finish_reasons": [], "latency_ms": "UNKNOWN",
            "error_class": "UNKNOWN", "retrieved_at": "UNKNOWN",
        },
    }


def official_source_record(url: str, *, source_last_updated: str = "UNKNOWN", retrieved_at: str | None = None, material: Any | None = None, confidence: str = "UNKNOWN") -> dict[str, str]:
    domain = urlparse(url).netloc.lower()
    if domain not in OFFICIAL_DOMAINS:
        raise ValueError(f"non-official NVIDIA source domain rejected: {domain}")
    return {
        "SOURCE_DOMAIN": domain,
        "SOURCE_URL_OR_IDENTIFIER": url,
        "RETRIEVED_AT": retrieved_at or utc_now(),
        "SOURCE_LAST_UPDATED": source_last_updated,
        "SOURCE_FINGERPRINT": fingerprint(material if material is not None else {"url": url, "last_updated": source_last_updated}),
        "EVIDENCE_CONFIDENCE": confidence,
    }


def add_official_evidence(profile: dict[str, Any], source: dict[str, str]) -> dict[str, Any]:
    """Attach manually resolved NVIDIA-only evidence; never scrape unstable pages."""
    if source.get("SOURCE_DOMAIN") not in OFFICIAL_DOMAINS:
        raise ValueError("official source domain is not allowlisted")
    evidence = profile.setdefault("EVIDENCE", {})
    evidence.setdefault("official_sources", []).append(source)
    evidence.setdefault("source_timestamps", []).append(source["RETRIEVED_AT"])
    return profile


def resolve_official_profile(profile: dict[str, Any], *, ttl_hours: float = 24, now: datetime | None = None) -> str:
    """Return RESOLVED, INCOMPLETE, CONFLICTING, or STALE without guessing."""
    evidence = profile.get("EVIDENCE", {})
    if evidence.get("contradictions"):
        evidence["PROFILE_STATUS"] = "CONFLICTING"
        return "CONFLICTING"
    sources = evidence.get("official_sources", [])
    capability = profile.get("CAPABILITY", {})
    if not sources or capability.get("endpoint_family", "UNKNOWN") == "UNKNOWN" or capability.get("endpoint_path", "UNKNOWN") == "UNKNOWN":
        evidence["PROFILE_STATUS"] = "INCOMPLETE"
        return "INCOMPLETE"
    retrieved = sources[-1].get("RETRIEVED_AT", "")
    if profile_is_stale(retrieved, ttl_hours, now=now):
        evidence["PROFILE_STATUS"] = "STALE"
        return "STALE"
    evidence["PROFILE_STATUS"] = "RESOLVED"
    return "RESOLVED"


def profile_is_stale(retrieved_at: str, ttl_hours: float, *, now: datetime | None = None) -> bool:
    try:
        timestamp = datetime.fromisoformat(retrieved_at.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return True
    current = now or datetime.now(timezone.utc)
    return current - timestamp > timedelta(hours=ttl_hours)


def fingerprint_changed(previous: str, current_material: Any) -> bool:
    return previous != fingerprint(current_material)


def profiles_from_directory(directory_payload: dict[str, Any], *, source_url: str, selected_ids: Iterable[str] | None = None, max_candidates: int = 5, retrieved_at: str | None = None) -> list[dict[str, Any]]:
    """Turn live `/v1/models` data into DISCOVERED-only profiles."""
    discovered = [str(item.get("id")) for item in directory_payload.get("data", []) if isinstance(item, dict) and item.get("id")]
    chosen = sorted(set(discovered))
    if selected_ids:
        wanted = set(selected_ids)
        chosen = [model_id for model_id in chosen if model_id in wanted]
    chosen = chosen[:max(0, min(max_candidates, 5))]
    timestamp = retrieved_at or utc_now()
    source = official_source_record(source_url, retrieved_at=timestamp, material={"models": chosen}, confidence="HIGH")
    profiles = []
    for model_id in chosen:
        profile = empty_model_profile(model_id, advertised=True, discovery_source=source_url, retrieved_at=timestamp)
        add_official_evidence(profile, source)
        profiles.append(profile)
    return profiles


def _summarize(value: Any) -> dict[str, Any]:
    if value is None:
        return {"present": "NO", "type": "null", "length": 0}
    if isinstance(value, str):
        return {"present": "YES", "type": "string", "length": len(value)}
    if isinstance(value, (list, dict)):
        return {"present": "YES", "type": type(value).__name__, "length": len(value)}
    return {"present": "YES", "type": type(value).__name__, "length": "NOT_APPLICABLE"}


def _record_field(summary: dict[str, Any], name: str, value: Any, kind: str) -> None:
    if value is None:
        return
    summary["observed_fields"].append(name)
    summary["field_summaries"][name] = _summarize(value)
    if kind == "final" and bool(value):
        summary["final_content_received"] = True
    if kind == "reasoning" and bool(value):
        summary["reasoning_content_received"] = True


def normalize_nonstream_response(payload: Any) -> dict[str, Any]:
    """Summarize response schema without retaining response or reasoning text."""
    summary: dict[str, Any] = {"observed_fields": [], "field_summaries": {}, "finish_reasons": [], "unknown_fields": [], "final_content_received": False, "reasoning_content_received": False}
    if not isinstance(payload, dict):
        summary.update({"RESULT": "UNKNOWN_RESPONSE_SCHEMA", "error_class": "UNKNOWN_RESPONSE_SCHEMA"})
        return summary
    known_top = {"choices", "text", "output_text", "output", "id", "model", "usage", "created", "object"}
    summary["unknown_fields"] = sorted(str(key) for key in payload if key not in known_top)
    _record_field(summary, "text", payload.get("text"), "final")
    _record_field(summary, "output_text", payload.get("output_text"), "final")
    choices = payload.get("choices")
    if isinstance(choices, list):
        for index, choice in enumerate(choices):
            if not isinstance(choice, dict):
                continue
            if choice.get("finish_reason") is not None:
                summary["finish_reasons"].append(str(choice["finish_reason"]))
            message = choice.get("message")
            if isinstance(message, dict):
                _record_field(summary, f"choices[{index}].message.content", message.get("content"), "final")
                _record_field(summary, f"choices[{index}].message.reasoning_content", message.get("reasoning_content"), "reasoning")
            _record_field(summary, f"choices[{index}].text", choice.get("text"), "final")
    output = payload.get("output")
    if isinstance(output, list):
        for index, item in enumerate(output):
            if isinstance(item, dict):
                _record_field(summary, f"output[{index}].text", item.get("text"), "final")
                _record_field(summary, f"output[{index}].output_text", item.get("output_text"), "final")
    if summary["final_content_received"]:
        summary["RESULT"] = "FINAL_CONTENT_RECEIVED"
    elif summary["reasoning_content_received"]:
        summary["RESULT"] = "REASONING_ONLY"
    elif summary["observed_fields"] or choices == []:
        summary["RESULT"] = "EMPTY_SUCCESS_RESPONSE"
    else:
        summary["RESULT"] = "UNKNOWN_RESPONSE_SCHEMA"
        summary["error_class"] = "UNKNOWN_RESPONSE_SCHEMA"
    return summary


def normalize_sse_stream(raw: str | bytes) -> dict[str, Any]:
    """Summarize OpenAI-style SSE without keeping event content."""
    text = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else raw
    aggregate: dict[str, Any] = {"observed_stream_fields": [], "field_summaries": {}, "finish_reasons": [], "unknown_fields": [], "final_content_received": False, "reasoning_content_received": False, "done": False}
    for line in text.splitlines():
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            aggregate["done"] = True
            continue
        try:
            event = json.loads(data)
        except json.JSONDecodeError:
            aggregate["unknown_fields"].append("malformed_sse_data")
            continue
        if not isinstance(event, dict):
            aggregate["unknown_fields"].append("non_object_sse_event")
            continue
        known_top = {"choices", "id", "model", "created", "object", "usage"}
        aggregate["unknown_fields"].extend(str(key) for key in event if key not in known_top)
        choices = event.get("choices")
        if not isinstance(choices, list):
            aggregate["unknown_fields"].append("sse_choices_missing")
            continue
        for index, choice in enumerate(choices):
            if not isinstance(choice, dict):
                aggregate["unknown_fields"].append("non_object_sse_choice")
                continue
            if choice.get("finish_reason") is not None:
                aggregate["finish_reasons"].append(str(choice["finish_reason"]))
            delta = choice.get("delta")
            if not isinstance(delta, dict):
                continue
            for field, kind in (("content", "final"), ("reasoning_content", "reasoning")):
                value = delta.get(field)
                if value is None:
                    continue
                name = f"choices[{index}].delta.{field}"
                if name not in aggregate["observed_stream_fields"]:
                    aggregate["observed_stream_fields"].append(name)
                aggregate["field_summaries"][name] = _summarize(value)
                if kind == "final" and bool(value):
                    aggregate["final_content_received"] = True
                if kind == "reasoning" and bool(value):
                    aggregate["reasoning_content_received"] = True
    aggregate["finish_reasons"] = sorted(set(aggregate["finish_reasons"]))
    aggregate["unknown_fields"] = sorted(set(aggregate["unknown_fields"]))
    if aggregate["final_content_received"]:
        aggregate["RESULT"] = "STREAM_COMPLETED" if aggregate["done"] else "FINAL_CONTENT_RECEIVED"
    elif aggregate["reasoning_content_received"]:
        aggregate["RESULT"] = "STREAM_REASONING_WITHOUT_FINAL_CONTENT" if aggregate["done"] else "REASONING_ONLY"
    elif aggregate["done"]:
        aggregate["RESULT"] = "STREAM_TERMINATED_WITHOUT_FINAL_CONTENT"
    else:
        aggregate["RESULT"] = "UNKNOWN_RESPONSE_SCHEMA"
    return aggregate


def assess_probe_budget(total_token_budget: Any, reasoning_token_budget: Any) -> str:
    """Classify a stated budget without treating an under-sized probe as model failure."""
    if not isinstance(total_token_budget, int) or not isinstance(reasoning_token_budget, int):
        return "UNKNOWN"
    return "PROBE_BUDGET_INSUFFICIENT" if total_token_budget <= reasoning_token_budget else "SUFFICIENT"


def default_project_profile(project_id: str = "UNKNOWN") -> dict[str, Any]:
    return {
        "PROJECT_ID": project_id, "REQUIRED_CAPABILITY": "UNKNOWN_REQUIRES_USER_DECISION",
        "REQUIRED_ENDPOINT_FAMILY": "UNKNOWN_REQUIRES_USER_DECISION", "REQUIRED_LANGUAGES": [],
        "NONSTREAMING_REQUIRED": "UNKNOWN_REQUIRES_USER_DECISION", "STREAMING_REQUIRED": "UNKNOWN_REQUIRES_USER_DECISION",
        "JSON_REQUIRED": "UNKNOWN_REQUIRES_USER_DECISION", "TOOL_CALLING_REQUIRED": "UNKNOWN_REQUIRES_USER_DECISION",
        "MULTIMODAL_REQUIRED": "UNKNOWN_REQUIRES_USER_DECISION", "MAX_FIRST_BYTE_MS": "UNKNOWN_REQUIRES_USER_DECISION",
        "MAX_TOTAL_LATENCY_MS": "UNKNOWN_REQUIRES_USER_DECISION", "EXISTING_REQUEST_SCHEMA": "UNKNOWN_REQUIRES_USER_DECISION",
        "REASONING_POLICY": "UNKNOWN_REQUIRES_USER_DECISION", "FALLBACK_COUNT_TARGET": "UNKNOWN_REQUIRES_USER_DECISION",
        "NETWORK_ROUTE": "UNKNOWN_REQUIRES_USER_DECISION", "PROXY_CONSTRAINTS": "UNKNOWN_REQUIRES_USER_DECISION",
        "PRIVACY_CONSTRAINTS": "UNKNOWN_REQUIRES_USER_DECISION", "REAL_DATA_ALLOWED": "NO_FOR_PROBES",
    }


def derive_project_profile(scan_report: dict[str, Any], project_id: str = "UNKNOWN") -> dict[str, Any]:
    """Derive only directly evidenced properties; leave all other gates unknown."""
    profile = default_project_profile(project_id)
    sites = scan_report.get("call_sites", [])
    endpoints = {site.get("endpoint") for site in sites if isinstance(site, dict)}
    capabilities = {site.get("capability") for site in sites if isinstance(site, dict)}
    streaming = {site.get("streaming") for site in sites if isinstance(site, dict)}
    bases = {site.get("base_url") for site in sites if isinstance(site, dict)}
    if "LLM_CHAT" in capabilities:
        profile["REQUIRED_CAPABILITY"] = "LLM_CHAT"
    if "/v1/chat/completions" in endpoints:
        profile["REQUIRED_ENDPOINT_FAMILY"] = "CHAT_COMPLETIONS"
        profile["EXISTING_REQUEST_SCHEMA"] = "CHAT_COMPLETIONS"
    if "YES" in streaming:
        profile["STREAMING_REQUIRED"] = "YES"
    if "NO" in streaming:
        profile["NONSTREAMING_REQUIRED"] = "YES"
    if any(isinstance(base, str) and base.startswith("INTERNAL_PROXY:") for base in bases):
        profile["NETWORK_ROUTE"] = "INTERNAL_PROXY"
    return profile


def _profile_value(profile: dict[str, Any], section: str, field: str, default: Any = "UNKNOWN") -> Any:
    return profile.get(section, {}).get(field, default)


def plan_model_probe(model_profile: dict[str, Any], project_profile: dict[str, Any], *, reasoning_mode: str = "auto") -> dict[str, Any]:
    """Build a model-specific plan from evidence fields, never a model ID branch."""
    capability = model_profile.get("CAPABILITY", {})
    request = model_profile.get("REQUEST_PROFILE", {})
    reasoning = model_profile.get("REASONING_PROFILE", {})
    endpoint = capability.get("endpoint_path", "UNKNOWN")
    family = capability.get("endpoint_family", "UNKNOWN")
    plan: dict[str, Any] = {
        "MODEL_ID": model_profile.get("MODEL_ID", "UNKNOWN"), "endpoint": endpoint, "endpoint_family": family,
        "request_schema": "UNKNOWN", "messages": [], "temperature": 0, "top_p": "UNKNOWN", "max_tokens": "UNKNOWN",
        "stream": False, "extra_body": {}, "reasoning_mode": reasoning_mode, "expected_response_fields": [],
        "expected_stream_fields": [], "success_conditions": [], "fallback_conditions": [], "errors": [],
        "TWO_STAGE_GENERATION_REQUIRED": reasoning.get("two_stage_generation_required", "UNKNOWN"),
    }
    if endpoint == "UNKNOWN" or family == "UNKNOWN":
        plan["errors"].append("OFFICIAL_PROFILE_MISSING")
        return plan
    if family in {"LLM_CHAT", "CHAT_COMPLETIONS"}:
        plan["request_schema"] = "CHAT_COMPLETIONS"
        plan["messages"] = [{"role": "system", "content": "Reply concisely."}, {"role": "user", "content": "Reply with OK."}]
    elif family in {"LLM_RESPONSES", "RESPONSES"}:
        plan["request_schema"] = "RESPONSES"
        plan["messages"] = "Reply with OK."
    elif family == "TEXT_EMBEDDING":
        plan["request_schema"] = "EMBEDDINGS"
        plan["messages"] = "ok"
    else:
        plan["errors"].append("MODEL_SPECIFIC_PARAMETERS_REQUIRED")
    defaults = request.get("documented_defaults", {}) if isinstance(request.get("documented_defaults"), dict) else {}
    recommended = request.get("recommended_parameters", {}) if isinstance(request.get("recommended_parameters"), dict) else {}
    plan["temperature"] = recommended.get("temperature", defaults.get("temperature", 0))
    plan["top_p"] = recommended.get("top_p", defaults.get("top_p", "UNKNOWN"))
    minimum = request.get("minimum_practical_max_tokens", "UNKNOWN")
    base_tokens = recommended.get("max_tokens", defaults.get("max_tokens", 32))
    if isinstance(minimum, int):
        base_tokens = max(base_tokens if isinstance(base_tokens, int) else 32, minimum)
    reasoning_enabled = reasoning_mode == "on" or (reasoning_mode == "auto" and reasoning.get("reasoning_default") == "YES")
    if reasoning_mode == "off":
        if reasoning.get("reasoning_disable_value") == "UNKNOWN":
            plan["errors"].append("REASONING_CONTROL_UNKNOWN")
        else:
            method = reasoning.get("reasoning_control_method")
            if isinstance(method, str) and method != "UNKNOWN":
                plan["extra_body"][method] = reasoning["reasoning_disable_value"]
    elif reasoning_enabled:
        budget_name = reasoning.get("reasoning_budget_parameter")
        budget = recommended.get(budget_name, 128) if isinstance(budget_name, str) and budget_name != "UNKNOWN" else 128
        if not isinstance(budget, int):
            plan["errors"].append("REASONING_CONTROL_UNKNOWN")
        else:
            plan["max_tokens"] = max(base_tokens if isinstance(base_tokens, int) else 256, budget + 64, 256)
            if isinstance(budget_name, str) and budget_name != "UNKNOWN":
                plan["extra_body"][budget_name] = budget
    if plan["max_tokens"] == "UNKNOWN":
        plan["max_tokens"] = base_tokens if isinstance(base_tokens, int) else 32
    if reasoning_enabled and assess_probe_budget(plan["max_tokens"], plan["extra_body"].get(reasoning.get("reasoning_budget_parameter"), 0)) == "PROBE_BUDGET_INSUFFICIENT":
        plan["errors"].append("PROBE_BUDGET_INSUFFICIENT")
    plan["expected_response_fields"] = reasoning.get("final_answer_fields", []) or ["message.content", "text", "output_text"]
    plan["expected_stream_fields"] = reasoning.get("streaming_reasoning_fields", []) + ["delta.content", "[DONE]"]
    plan["success_conditions"] = ["FINAL_CONTENT_RECEIVED", "RESPONSE_SCHEMA_MATCH"]
    if project_profile.get("STREAMING_REQUIRED") == "YES":
        plan["success_conditions"].append("STREAM_COMPLETED")
    if project_profile.get("JSON_REQUIRED") == "YES":
        plan["success_conditions"].append("JSON_PARSE_SUCCESS")
    plan["fallback_conditions"] = ["AUTH_FAILED", "RATE_LIMITED", "TIMEOUT", "UPSTREAM_5XX", "RUNTIME_UNSTABLE"]
    return plan


def evaluate_project_compatibility(model_profile: dict[str, Any], runtime: dict[str, Any], project: dict[str, Any]) -> dict[str, Any]:
    """Apply explicit hard gates. Unknown project requirements never become YES."""
    gates: dict[str, str] = {}
    capability = model_profile.get("CAPABILITY", {})
    required_capability = project.get("REQUIRED_CAPABILITY")
    if required_capability not in (None, "UNKNOWN_REQUIRES_USER_DECISION", "UNKNOWN"):
        gates["capability"] = "PASS" if capability.get("endpoint_family") in {required_capability, "CHAT_COMPLETIONS" if required_capability == "LLM_CHAT" else required_capability} else "FAIL"
    for requirement, runtime_key, gate in (("NONSTREAMING_REQUIRED", "nonstreaming_pass", "nonstreaming"), ("STREAMING_REQUIRED", "streaming_pass", "streaming"), ("JSON_REQUIRED", "json_pass", "json"), ("TOOL_CALLING_REQUIRED", "tool_calling_pass", "tool_calling"), ("MULTIMODAL_REQUIRED", "multimodal_pass", "multimodal")):
        if project.get(requirement) == "YES":
            gates[gate] = "PASS" if runtime.get(runtime_key) is True else "FAIL"
    if project.get("REQUIRED_LANGUAGES"):
        gates["language"] = "PASS" if runtime.get("target_language_pass") is True else "FAIL"
    expected_dimension = project.get("QDRANT_DIMENSION_CONSTRAINT")
    if isinstance(expected_dimension, int):
        gates["embedding_dimension"] = "PASS" if runtime.get("embedding_dimension") == expected_dimension else "FAIL"
    if project.get("MAX_TOTAL_LATENCY_MS") not in (None, "UNKNOWN_REQUIRES_USER_DECISION") and isinstance(runtime.get("latency_ms"), (int, float)):
        gates["latency"] = "PASS" if runtime["latency_ms"] <= project["MAX_TOTAL_LATENCY_MS"] else "FAIL"
    error = runtime.get("error_class")
    if error in {"TIMEOUT", "UPSTREAM_5XX", "RATE_LIMITED"} or runtime.get("http_status") == 529:
        gates["stability"] = "FAIL"
        error = "RUNTIME_UNSTABLE"
    retired = runtime.get("http_status") == 410 and model_profile.get("DISCOVERY", {}).get("advertised") == "NO"
    if retired:
        return {"HARD_GATES": gates, "LIFECYCLE_STAGE": "REJECTED", "ERROR_CLASS": "CONFIRMED_RETIRED", "PRODUCTION_READY": "NO"}
    if any(value == "FAIL" for value in gates.values()):
        return {"HARD_GATES": gates, "LIFECYCLE_STAGE": "REJECTED", "ERROR_CLASS": error or "PROJECT_HARD_GATE_FAILED", "PRODUCTION_READY": "NO"}
    if not gates:
        return {"HARD_GATES": gates, "LIFECYCLE_STAGE": "UNDETERMINED", "ERROR_CLASS": "PROJECT_PROFILE_INCOMPLETE", "PRODUCTION_READY": "NO"}
    return {"HARD_GATES": gates, "LIFECYCLE_STAGE": "PRODUCTION_READY", "ERROR_CLASS": "UNKNOWN", "PRODUCTION_READY": "YES"}


def rank_candidates(candidates: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Rank only already gate-passing candidates; one latency sample is not a trend."""
    ranked = []
    weights = {"availability": 2, "stability": 2, "language_suitability": 1, "structured_output_success": 1, "streaming_correctness": 1, "schema_compatibility": 2, "fallback_diversity": 1, "official_support_confidence": 1}
    for candidate in candidates:
        if candidate.get("PRODUCTION_READY") != "YES":
            continue
        factors = candidate.get("RANKING_FACTORS", {})
        score = sum(weights[key] for key in weights if factors.get(key) is True)
        ranked.append({**candidate, "CANDIDATE_SCORE": score, "LATENCY_NOTE": "single runtime sample; not long-term performance"})
    return sorted(ranked, key=lambda item: (-item["CANDIDATE_SCORE"], str(item.get("MODEL_ID", ""))))
