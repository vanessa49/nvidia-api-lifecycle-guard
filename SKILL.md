---
name: nvidia-api-lifecycle-guard
description: Audit, dynamically validate, diagnose, and safely maintain NVIDIA hosted API or NIM integrations. Use only for NVIDIA API, NVIDIA NIM, integrate.api.nvidia.com, NVIDIA_API_KEY, nvapi-, NVIDIA model availability/errors, NVIDIA embedding/reranking/LLM/VLM/image endpoints, or changes/audits of an AI provider or model fallback chain that includes NVIDIA. Do not use for CUDA, NVIDIA GPU drivers, nvidia-smi, local PyTorch/Ollama/LoRA, or unrelated API/frontend work.
---

# NVIDIA API Lifecycle Guard

Audit first. Treat models returned by `GET /v1/models` as discovered candidates, never as proof that a request works or that a replacement is compatible. Model IDs and model characteristics are time-bounded evidence, not skill-maintained facts.

## Three evidence layers

1. **Static policy:** capability and error taxonomy, secret rules, lifecycle states, response parsing, hard gates, and the ban on automatic model replacement. This skill contains no current hosted-model catalogue, “best model” table, or production recommendation keyed to a model ID.
2. **Dynamic official evidence:** each online audit obtains the current directory and manually resolves selected candidates against only `docs.api.nvidia.com`, `docs.nvidia.com`, `build.nvidia.com`, or `integrate.api.nvidia.com`. Record source URL, domain, retrieval time, page update time if available, fingerprint, and confidence. Do not use search snippets, blogs, or project README as authority for model capability.
3. **Runtime observation:** a separately authorized minimal request verifies current authentication, endpoint/schema, non-stream/stream shape, reasoning/final fields, target language/JSON needs, latency, and project route. Official claims never substitute for a runtime result.

Read [model-profile-schema.md](references/model-profile-schema.md) and [project-compatibility-profile.md](references/project-compatibility-profile.md) when this work is needed.

## Safety boundary

- Keep repository work read-only until the user explicitly asks for a repair.
- Never print, persist, pass as a command-line argument, or copy an API key. Use only `NVIDIA_API_KEY` from the current process environment; report presence and a masked format verdict.
- Do not read a real `.env` file. Static scanning may inspect `.env.example` only.
- Never auto-select or replace a primary model, embedding model, provider, proxy route, cost/rate policy, or hosted/self-hosted architecture. Stop and ask for a decision for those changes.
- Do not run a live smoke test unless the user requested live verification or a repair, a key is already in the environment, and the test is a minimal no-upload request. Never use a production OCR document, medical record, policy, image, video, or multi-page input as a smoke test.

## Workflow

1. Confirm the checkout and working-tree state. Locate a local fixture by its Git remote when a repository name is supplied; do not assume a directory name.
2. Run the static scanner. It excludes secrets, generated output, dependency trees, and binaries by default.

   ```powershell
   python scripts\scan_nvidia_usage.py <repo-path>
   python scripts\scan_nvidia_usage.py <repo-path> --json
   ```

3. Derive a project compatibility profile only from code/config/documentation evidence. Leave a missing requirement as `UNKNOWN_REQUIRES_USER_DECISION`; do not infer it from a model name. Separate text, Vision, embedding, and reranking profiles.
4. For a discovery-only network check, use the probe. It calls only `GET https://integrate.api.nvidia.com/v1/models`, records a count plus project-relevant IDs, and does nothing if the key is absent.

   The probe deliberately disables urllib proxy discovery, including `HTTPS_PROXY`, `HTTP_PROXY`, and `ALL_PROXY`, so it measures NVIDIA direct reachability rather than a project-specific proxy route.

   ```powershell
   python scripts\probe_nvidia_api.py --repo <repo-path> --mode discovery
   python scripts\discover_nvidia_model_profiles.py --repo <repo-path> --max-candidates 5 --json
   ```

5. Resolve current official evidence manually for no more than 3–5 selected candidates. Normalize it into a temporary model profile, then use the profile-driven probe planner. It has no model-ID-specific branches.

   ```powershell
   python scripts\model_probe_planner.py --model-profile <temporary-profile.json> --project-profile <project-profile.json> --reasoning-mode auto --json
   ```

6. Classify lifecycle evidence independently: `DISCOVERED`, `OFFICIAL_PROFILE_RESOLVED`, `ENDPOINT_CLASSIFIED`, `AUTHENTICATED`, `API_COMPATIBLE`, `PROJECT_PLAUSIBLE`, `PROJECT_VALIDATED`, `PRODUCTION_READY`, `REJECTED`, or `UNDETERMINED`. Only explicit project hard gates permit `PRODUCTION_READY`.
7. Only when live verification is authorized, call one named model with the smallest matching request. Test non-streaming before streaming. For embeddings, send one short string, record only vector dimension, and compare it with the existing Qdrant schema before considering any model change.

   ```powershell
   python scripts\probe_nvidia_api.py --repo <repo-path> --mode smoke --model <model-id> --capability llm-chat
   python scripts\probe_nvidia_api.py --repo <repo-path> --mode smoke --model <model-id> --capability text-embedding --check-streaming
   ```

8. Parse reasoning-aware responses without retaining hidden content: recognize `message.content`, `message.reasoning_content`, `delta.content`, `delta.reasoning_content`, `text`, `output_text`, finish reasons, and `[DONE]`. Record field presence/length/shape only. `REASONING_ONLY`, an under-sized token budget, or an official two-stage requirement is not an ordinary empty response or proof of retirement.
9. Interpret failures with the error taxonomy, not as a blanket "model retired" verdict. A 401/403 normally blocks trying more NVIDIA models; 404 can be a model, endpoint, or route issue; 529/a single timeout are runtime-stability evidence; 429 and 5xx are transient unless corroborated. Use `CONFIRMED_RETIRED` only with current directory absence plus 410, or an official retirement statement.

## Evidence freshness and candidate advice

- Default TTLs: directory 5–30 minutes, official profile 24 hours, runtime validation 24 hours unless the project specifies otherwise. Include retrieval time, source, fingerprint, and TTL in any cache/report; stale evidence is `STALE`.
- Force a refresh after 404/410, schema mismatch, unknown reasoning fields, directory disappearance, official-page change, or a project-chain change. Never persist a cache in the audited repository by default.
- Candidate flow is `live directory → capability filter → official profile → endpoint compatibility → project hard gates → model-specific probes → micro-benchmark → ranking`. Rank only candidates already through hard gates and label one latency sample as a sample, not a long-term conclusion.
- Give candidates, rejected/undetermined reasons, and evidence. Never automatically edit a business model/fallback chain.

## Project-route checks

- Treat a relative route such as `/api/nvidia` as an internal proxy, not an NVIDIA endpoint. Inspect its Vite/worker/server middleware rewrite, credential injection, development and production availability, and upstream route separately.
- Preserve a deliberately separated NVIDIA-direct and Pollinations-proxy egress strategy unless the user explicitly asks to alter it. Do not remove `axios` `proxy: false` or disabled keep-alive merely because they look unusual.
- For OpenAI SDKs, inspect `baseURL`/`base_url`, not only literal NVIDIA URLs. Check fetch, Axios, requests/httpx/curl, serverless/worker middleware, model YAML/JSON/TOML, and documentation.
- For fallback chains, report order, retry condition, timeout budget, and output/streaming compatibility. A Vision failure is not permission to fall back to a text-only model.

## Repair gate

When the user explicitly asks for a repair, automatically make only a verified low-risk correction: duplicate `/v1/v1`, base-URL/full-endpoint misuse, missing bounded timeout, a wrong environment-variable read, secret/header logging, an exposed browser key, or documentation that clearly contradicts the actual route. Re-run targeted tests afterward.

Stop and present an evidence-backed choice before changing a primary model, supplier, embedding model/dimension, Qdrant collection, proxy/egress, deployment architecture, output behavior, cost/concurrency policy, or an empirically confirmed network strategy.

## Examples

Trigger: "检查这个项目的 NVIDIA API 现在还能不能用。", "这个 NVIDIA 模型是不是下线了？", "审计仓库里的 NVIDIA 模型、endpoint 和 fallback。", "修复 NVIDIA API 404，但不要自动换主模型。", "确认 embedding 模型变化会不会破坏现有 Qdrant。"

Do not trigger: "检查 CUDA 是否安装正确。", "为什么 nvidia-smi 看不到显卡？"
