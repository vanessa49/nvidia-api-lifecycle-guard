from __future__ import annotations

import copy
import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import dynamic_model_matching as matching


def fixture(name: str) -> dict:
    return json.loads((ROOT / "tests" / "fixtures" / name).read_text(encoding="utf-8"))


def resolved_profile() -> dict:
    profile = fixture("profile_complete.json")
    source = matching.official_source_record(
        "https://docs.api.nvidia.com/nim/reference/llm-apis",
        retrieved_at="2026-08-04T00:00:00Z",
        material={"endpoint": "/v1/chat/completions"}, confidence="HIGH",
    )
    return matching.add_official_evidence(profile, source)


class DynamicProfileTests(unittest.TestCase):
    def test_complete_official_profile_resolves(self):
        profile = resolved_profile()
        now = datetime(2026, 8, 4, 1, tzinfo=timezone.utc)
        self.assertEqual(matching.resolve_official_profile(profile, now=now), "RESOLVED")
        self.assertEqual(profile["EVIDENCE"]["official_sources"][0]["SOURCE_DOMAIN"], "docs.api.nvidia.com")

    def test_missing_and_conflicting_profile_are_not_guessed(self):
        self.assertEqual(matching.resolve_official_profile(fixture("profile_incomplete.json")), "INCOMPLETE")
        self.assertEqual(matching.resolve_official_profile(fixture("profile_conflicting.json")), "CONFLICTING")

    def test_stale_and_fingerprint_change(self):
        profile = resolved_profile()
        now = datetime(2026, 8, 6, tzinfo=timezone.utc)
        self.assertEqual(matching.resolve_official_profile(profile, ttl_hours=24, now=now), "STALE")
        old = matching.fingerprint({"x": 1})
        self.assertTrue(matching.fingerprint_changed(old, {"x": 2}))

    def test_directory_profiles_are_current_limited_and_not_catalogued(self):
        profiles = matching.profiles_from_directory(
            {"data": [{"id": "example/new"}, {"id": "example/old"}, {"id": "example/third"}]},
            source_url="https://integrate.api.nvidia.com/v1/models", max_candidates=2,
        )
        self.assertEqual([p["MODEL_ID"] for p in profiles], ["example/new", "example/old"])
        self.assertTrue(all(p["DISCOVERY"]["advertised"] == "YES" for p in profiles))
        removed = matching.profiles_from_directory({"data": [{"id": "example/new"}]}, source_url="https://integrate.api.nvidia.com/v1/models", selected_ids=["example/old"])
        self.assertEqual(removed, [])
        self.assertFalse(hasattr(matching, "CURRENT_NVIDIA_MODELS"))

    def test_only_official_domains_can_be_evidence(self):
        with self.assertRaises(ValueError):
            matching.official_source_record("https://example.invalid/model-card")


class ReasoningParsingTests(unittest.TestCase):
    def test_content_and_reasoning_are_summarized_without_text(self):
        result = matching.normalize_nonstream_response({"choices": [{"message": {"reasoning_content": "private chain", "content": "final answer"}, "finish_reason": "stop"}]})
        self.assertEqual(result["RESULT"], "FINAL_CONTENT_RECEIVED")
        self.assertTrue(result["reasoning_content_received"])
        self.assertNotIn("private chain", json.dumps(result))
        self.assertNotIn("final answer", json.dumps(result))

    def test_reasoning_only_and_unknown_response_are_distinct(self):
        only = matching.normalize_nonstream_response({"choices": [{"message": {"reasoning_content": "hidden"}}]})
        self.assertEqual(only["RESULT"], "REASONING_ONLY")
        unknown = matching.normalize_nonstream_response({"unexpected": {"shape": 1}})
        self.assertEqual(unknown["RESULT"], "UNKNOWN_RESPONSE_SCHEMA")

    def test_sse_delta_reasoning_then_final(self):
        raw = 'data: {"choices":[{"delta":{"reasoning_content":"hidden"}}]}\n\ndata: {"choices":[{"delta":{"content":"final"}}]}\n\ndata: [DONE]\n'
        result = matching.normalize_sse_stream(raw)
        self.assertEqual(result["RESULT"], "STREAM_COMPLETED")
        self.assertIn("choices[0].delta.reasoning_content", result["observed_stream_fields"])
        self.assertIn("choices[0].delta.content", result["observed_stream_fields"])
        self.assertNotIn("hidden", json.dumps(result))

    def test_sse_done_without_final_and_budget_insufficient(self):
        reasoning = matching.normalize_sse_stream('data: {"choices":[{"delta":{"reasoning_content":"hidden"}}]}\n\ndata: [DONE]\n')
        self.assertEqual(reasoning["RESULT"], "STREAM_REASONING_WITHOUT_FINAL_CONTENT")
        empty = matching.normalize_sse_stream("data: [DONE]\n")
        self.assertEqual(empty["RESULT"], "STREAM_TERMINATED_WITHOUT_FINAL_CONTENT")
        self.assertEqual(matching.assess_probe_budget(16, 16), "PROBE_BUDGET_INSUFFICIENT")

    def test_reasoning_off_and_two_stage_plan(self):
        profile = resolved_profile()
        profile["REASONING_PROFILE"]["two_stage_generation_required"] = "YES"
        plan = matching.plan_model_probe(profile, {"STREAMING_REQUIRED": "NO"}, reasoning_mode="off")
        self.assertEqual(plan["extra_body"]["reasoning"], "off")
        self.assertEqual(plan["TWO_STAGE_GENERATION_REQUIRED"], "YES")
        self.assertNotIn("PROBE_BUDGET_INSUFFICIENT", plan["errors"])


class ProjectCompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.profile = resolved_profile()
        self.base_runtime = {"nonstreaming_pass": True, "streaming_pass": True, "json_pass": True,
                             "tool_calling_pass": True, "multimodal_pass": False, "target_language_pass": True,
                             "latency_ms": 100, "embedding_dimension": 1024}

    def test_streaming_is_a_gate_only_when_required(self):
        runtime = {**self.base_runtime, "streaming_pass": False}
        required = {"REQUIRED_CAPABILITY": "LLM_CHAT", "STREAMING_REQUIRED": "YES"}
        self.assertEqual(matching.evaluate_project_compatibility(self.profile, runtime, required)["PRODUCTION_READY"], "NO")
        not_required = {"REQUIRED_CAPABILITY": "LLM_CHAT", "STREAMING_REQUIRED": "NO"}
        self.assertEqual(matching.evaluate_project_compatibility(self.profile, runtime, not_required)["PRODUCTION_READY"], "YES")

    def test_language_json_vision_dimension_and_timeout_are_hard_gates(self):
        cases = [
            ({"REQUIRED_LANGUAGES": ["zh"]}, {"target_language_pass": False}),
            ({"JSON_REQUIRED": "YES"}, {"json_pass": False}),
            ({"MULTIMODAL_REQUIRED": "YES"}, {"multimodal_pass": False}),
            ({"QDRANT_DIMENSION_CONSTRAINT": 768}, {"embedding_dimension": 1024}),
            ({"MAX_TOTAL_LATENCY_MS": 50}, {"latency_ms": 100}),
        ]
        for project, override in cases:
            with self.subTest(project=project):
                result = matching.evaluate_project_compatibility(self.profile, {**self.base_runtime, **override}, project)
                self.assertEqual(result["PRODUCTION_READY"], "NO")

    def test_529_is_unstable_and_410_needs_directory_absence_to_retire(self):
        unstable = matching.evaluate_project_compatibility(self.profile, {**self.base_runtime, "http_status": 529}, {"JSON_REQUIRED": "YES"})
        self.assertEqual(unstable["ERROR_CLASS"], "RUNTIME_UNSTABLE")
        absent = copy.deepcopy(self.profile)
        absent["DISCOVERY"]["advertised"] = "NO"
        retired = matching.evaluate_project_compatibility(absent, {**self.base_runtime, "http_status": 410}, {"JSON_REQUIRED": "YES"})
        self.assertEqual(retired["ERROR_CLASS"], "CONFIRMED_RETIRED")

    def test_no_candidate_is_never_invented_and_profile_unknown_is_undetermined(self):
        self.assertEqual(matching.rank_candidates([]), [])
        result = matching.evaluate_project_compatibility(self.profile, self.base_runtime, {})
        self.assertEqual(result["LIFECYCLE_STAGE"], "UNDETERMINED")


if __name__ == "__main__":
    unittest.main()
