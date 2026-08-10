# Audit schema

Use this schema for a concise human report and optional JSON. Omit source snippets that could contain credentials.

## Call site

| Field | Meaning |
| --- | --- |
| `file`, `line` | Static evidence location. |
| `client_type` | `FETCH`, `AXIOS`, `OPENAI_SDK`, `REQUESTS`, `HTTPX`, `CURL`, `VITE_MIDDLEWARE`, or `UNKNOWN`. |
| `base_url`, `endpoint` | Keep internal proxy paths distinct from public NVIDIA URLs. |
| `model_source`, `model_ids` | Literal/config/runtime source and IDs found statically. |
| `credential_source` | Environment/config/proxy injection only; never a value. |
| `streaming`, `fallback_behavior`, `timeout`, `retry_behavior`, `production_path` | Compatibility evidence, or `UNKNOWN`. |

## State model

`DISCOVERED` means a model appeared in directory data. `ENDPOINT_CLASSIFIED` means its capability and route were checked against current official documentation. `AUTHENTICATED` means a request authenticated. `MINIMAL_CALL_PASSED` and `STREAMING_PASSED` require separate minimal tests. `PROJECT_COMPATIBLE` additionally requires request/response, stream, fallback, production-route, documentation, and embedding-dimension checks.

## Summary keys

Use `YES`, `NO`, `PASS`, `FAIL`, `NOT_RUN`, or `NOT_RUN_KEY_MISSING` as applicable:

```text
NVIDIA_API_USAGE_FOUND
CALL_SITES
MODELS_REFERENCED
NETWORK_PROBE
AUTH_PROBE
MODEL_DISCOVERY
SMOKE_TESTS
DOCUMENTATION_CODE_DRIFT
SECRET_EXPOSURE_RISK
EMBEDDING_DIMENSION_RISK
CONFIG_UPDATE_REQUIRED
AUTOMATIC_FIX_SAFE
```

## Error taxonomy

Classify evidence as one of: `KEY_MISSING`, `AUTH_FAILED`, `RATE_LIMITED`, `MODEL_NOT_ADVERTISED`, `MODEL_ENDPOINT_MISMATCH`, `MODEL_CALL_REJECTED`, `REQUEST_SCHEMA_INVALID`, `RESPONSE_SCHEMA_CHANGED`, `STREAMING_PARSE_FAILED`, `NETWORK_UNREACHABLE`, `PROXY_PATH_FAILED`, `LOCAL_PROXY_MISSING`, `TIMEOUT`, `UPSTREAM_5XX`, `DOCUMENTATION_CODE_DRIFT`, `EMBEDDING_DIMENSION_RISK`, or `UNKNOWN_FAILURE`.

Retain HTTP status plus a short redacted error category. Do not retain response bodies or Authorization headers.
# Audit report schema

Report static findings, dynamic official evidence, and runtime results separately. Never write complete user prompts, responses, hidden reasoning, credentials, or Authorization headers.

Required dynamic report fields include `DYNAMIC_DISCOVERY_USED`, `OFFICIAL_PROFILE_RESOLUTION`, `MODEL_PROBE_PLAN`, `REASONING_PROFILE`, `OBSERVED_RESPONSE_FIELDS`, `PROJECT_COMPATIBILITY_PROFILE`, `HARD_GATES`, `CANDIDATE_RANKING`, `PRODUCTION_READY_CANDIDATES`, `UNDETERMINED_CANDIDATES`, `PROFILE_RETRIEVED_AT`, and `PROFILE_STALE`.

Candidate counts distinguish `NEW_CANDIDATES_DISCOVERED`, `NEW_CANDIDATES_PROFILED`, `NEW_CANDIDATES_API_COMPATIBLE`, `NEW_CANDIDATES_PROJECT_VALIDATED`, and `NEW_CANDIDATES_PRODUCTION_READY`.

Additional uncertainty errors are `OFFICIAL_PROFILE_MISSING`, `OFFICIAL_PROFILE_CONFLICTING`, `OFFICIAL_PROFILE_STALE`, `DIRECTORY_ENDPOINT_MISMATCH`, `MODEL_SPECIFIC_PARAMETERS_REQUIRED`, `REASONING_CONTROL_UNKNOWN`, `REASONING_ONLY`, `PROBE_BUDGET_INSUFFICIENT`, `TWO_STAGE_GENERATION_REQUIRED`, `UNKNOWN_RESPONSE_SCHEMA`, `STREAM_REASONING_WITHOUT_FINAL_CONTENT`, `PROJECT_PROFILE_INCOMPLETE`, `PROJECT_HARD_GATE_FAILED`, and `RUNTIME_UNSTABLE`. Keep established classes such as `MODEL_NOT_ADVERTISED`, `MODEL_CALL_REJECTED`, `TIMEOUT`, `UPSTREAM_5XX`, `RATE_LIMITED`, and `AUTH_FAILED`.
