# Dynamic model profile schema

This is a temporary evidence record for one audit, never a static model catalogue. Values expressing a capability use `YES`, `NO`, `UNKNOWN`, `CONFLICTING`, or `NOT_APPLICABLE`; missing documentation means `UNKNOWN`, not `NO`.

```text
MODEL_ID
DISCOVERY: advertised, discovery_source, retrieved_at
HOSTING: hosted_available, self_hosted_available, hosting_evidence
CAPABILITY: endpoint_family, endpoint_path, chat, responses_api, streaming,
  tool_calling, structured_output, multimodal, embedding, reranking
REQUEST_PROFILE: supported_parameters, documented_defaults,
  recommended_parameters, extra_body, message_role_constraints,
  minimum_practical_max_tokens, stop_controls
REASONING_PROFILE: reasoning_supported, reasoning_default,
  reasoning_control_method, reasoning_enable_value, reasoning_disable_value,
  reasoning_budget_parameter, reasoning_output_fields, final_answer_fields,
  streaming_reasoning_fields, two_stage_generation_required
LANGUAGE_AND_TASK: documented_languages, documented_primary_uses,
  instruction_following, json_claim, long_context_claim
EVIDENCE: official_sources, source_timestamps, contradictions, confidence,
  PROFILE_STATUS, ttl_hours
RUNTIME_OBSERVATION: observed_response_fields, observed_stream_fields,
  finish_reasons, latency_ms, error_class, retrieved_at
```

Every entry in `official_sources` must contain `SOURCE_DOMAIN`, `SOURCE_URL_OR_IDENTIFIER`, `RETRIEVED_AT`, `SOURCE_LAST_UPDATED`, `SOURCE_FINGERPRINT`, and `EVIDENCE_CONFIDENCE`. Only these authoritative domains are accepted: `docs.api.nvidia.com`, `docs.nvidia.com`, `build.nvidia.com`, and `integrate.api.nvidia.com`.

`/v1/models` creates `DISCOVERED` records only. A Codex workflow manually reads a current API reference plus Build/model-card evidence and records contradictions rather than guessing. `PROFILE_STATUS` is `RESOLVED`, `INCOMPLETE`, `CONFLICTING`, or `STALE`.

Default TTLs are 5–30 minutes for discovery, 24 hours for official profile evidence, and 24 hours for runtime validation. Refresh after 404/410, schema mismatch, unknown reasoning fields, directory disappearance, official-page change, or project-chain change. Reports contain fingerprints and metadata only: no keys, prompts, full answers, or reasoning text.

## Reasoning-safe runtime normalization

Record only fields, types, and lengths for `message.content`, `message.reasoning_content`, `delta.content`, `delta.reasoning_content`, `text`, `output_text`, finish reason, and `[DONE]`. Possible outcomes are `FINAL_CONTENT_RECEIVED`, `REASONING_CONTENT_RECEIVED`, `REASONING_ONLY`, `EMPTY_SUCCESS_RESPONSE`, `STREAM_COMPLETED`, `STREAM_TERMINATED_WITHOUT_FINAL_CONTENT`, and `UNKNOWN_RESPONSE_SCHEMA`.

If reasoning consumes an under-sized test budget, report `PROBE_BUDGET_INSUFFICIENT`; never infer an incompatible model. If official evidence requires a second generation stage, record `TWO_STAGE_GENERATION_REQUIRED = YES`.
