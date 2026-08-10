# Project compatibility profile

The profile represents the project requirement, not a particular NVIDIA model. Derive values from visible code/config/docs; any unsupported inference is `UNKNOWN_REQUIRES_USER_DECISION`.

```text
PROJECT_ID
REQUIRED_CAPABILITY
REQUIRED_ENDPOINT_FAMILY
REQUIRED_LANGUAGES
NONSTREAMING_REQUIRED
STREAMING_REQUIRED
JSON_REQUIRED
TOOL_CALLING_REQUIRED
MULTIMODAL_REQUIRED
MAX_FIRST_BYTE_MS
MAX_TOTAL_LATENCY_MS
EXISTING_REQUEST_SCHEMA
REASONING_POLICY
FALLBACK_COUNT_TARGET
NETWORK_ROUTE
PROXY_CONSTRAINTS
PRIVACY_CONSTRAINTS
REAL_DATA_ALLOWED
QDRANT_DIMENSION_CONSTRAINT (when embedding applies)
```

Create separate profiles where a project has text LLM and Vision language work, or LLM generation and embedding work. A text success cannot satisfy a Vision profile; an LLM generation success cannot satisfy an embedding profile. Qdrant vector dimension is a hard gate, never a preference.

Candidate lifecycle is `DISCOVERED`, `OFFICIAL_PROFILE_RESOLVED`, `ENDPOINT_CLASSIFIED`, `AUTHENTICATED`, `API_COMPATIBLE`, `PROJECT_PLAUSIBLE`, `PROJECT_VALIDATED`, `PRODUCTION_READY`, `REJECTED`, or `UNDETERMINED`. `PRODUCTION_READY` requires every explicitly required gate: correct capability/endpoint/schema, non-stream/stream as required, target language, JSON/tool/multimodal behavior, dimension, latency, route, and privacy constraints.

Rank only hard-gate-passing candidates on availability, stability, latency sample, language suitability, structured-output result, stream correctness, schema fit, fallback diversity, and official-evidence confidence. A single latency measurement is a dated sample, not a persistent performance claim. If no candidate passes, return none—do not fill the list.

Fixture expectations are test cases, not universal rules: the travel fixture infers chat, internal Vite proxy, Chinese, non-stream/stream and JSON requirements; the insurance fixture splits text and Vision/OCR; the Qdrant fixture splits generation and embedding and treats collection dimension as hard-gated.
