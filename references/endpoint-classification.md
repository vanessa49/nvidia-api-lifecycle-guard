# Endpoint classification

Use current official NVIDIA API reference at execution time. This is a routing aid, not a static model catalogue.

| Capability | Typical route | Minimal validation | Compatibility gate |
| --- | --- | --- | --- |
| `LLM_CHAT` | `/v1/chat/completions` | short deterministic messages; choose token budget from current profile | OpenAI chat response and optional SSE parser |
| `LLM_RESPONSES` | `/v1/responses` | one short `input` | Responses response parsing |
| `TEXT_EMBEDDING` | `/v1/embeddings` | one short string | vector dimension matches collection/schema |
| `MULTIMODAL_EMBEDDING` | model-specific retrieval endpoint | no uploads by default | documented modality and vector schema |
| `RERANKING` | documented ranking/rerank route | tiny query/candidate set only when authorized | result order/score schema |
| `VISION_LANGUAGE` | model-specific documented route, often chat-compatible | no user image/document in smoke test | multimodal payload and fallback preserve vision |
| `IMAGE_GENERATION`, `VIDEO_GENERATION`, `SPECIALIZED_NIM` | model-specific | no costly/large generation by default | current official request/response schema |

`GET /v1/models` is discovery only. For hosted NVIDIA API, verify each specific model in current official documentation and then with a minimal request when authorized. For self-hosted NIM, routes can depend on the loaded NIM and its current OpenAPI document.

Known LLM NIM OpenAI-compatible routes include `/v1/chat/completions`, `/v1/completions`, `/v1/responses`, and `/v1/models`; embedding is served only when an embedding model is deployed. Consult NVIDIA's current LLM API reference and Retrieval APIs reference before assigning capability.

Official entry points: <https://docs.api.nvidia.com/nim/reference/llm-apis>, <https://docs.api.nvidia.com/nim/reference/retrieval-apis>, and <https://docs.nvidia.com/nim/large-language-models/latest/api-reference.html> for self-hosted LLM NIM behavior. Check them at execution time rather than copying their model list here.

Never infer a replacement from name similarity. Check modality, request API, response form, streaming/tool behavior, context/output limits, licenses, latency/cost constraints, and embedding dimension before recommending it.
# Dynamic endpoint classification

Do not derive an endpoint from a model ID or directory appearance. Resolve an endpoint family from current NVIDIA official evidence and then verify a matching minimal runtime request. Possible families remain `LLM_CHAT`, `LLM_RESPONSES`, `TEXT_EMBEDDING`, `MULTIMODAL_EMBEDDING`, `RERANKING`, `VISION_LANGUAGE`, `IMAGE_GENERATION`, `VIDEO_GENERATION`, `SPECIALIZED_NIM`, and `UNKNOWN`.

For OpenAI-compatible LLMs, current documentation may support chat completions, completions, responses, or models; this is not evidence that every advertised model supports each route. Embedding, reranking, Vision, image, and video endpoints require their own current official request profile.

Reasoning-capable profiles must include documented/default/control/budget fields before a final compatibility conclusion. Probe planning follows official model page, official API reference, real schema/error feedback, safe OpenAI-compatible defaults, then `UNKNOWN`—in that order.
