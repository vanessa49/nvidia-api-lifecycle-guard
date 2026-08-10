# NVIDIA API Lifecycle Guard

NVIDIA API Lifecycle Guard is a small, standard-library Python toolkit for
auditing and safely validating NVIDIA hosted API or NIM integrations. It keeps
model discovery, official evidence, runtime observations, compatibility gates,
reasoning-aware response parsing, and fallback evaluation separate.

It deliberately does **not** maintain a model catalogue or automatically
replace a model, provider, embedding dimension, proxy route, or fallback chain.

## Install for development

The runtime scripts have no third-party dependencies. The offline test suite
requires `pytest`:

```powershell
python -m pip install -r requirements-dev.txt
$env:PYTHONDONTWRITEBYTECODE='1'
python -m pytest -q -p no:cacheprovider
```

## Use

Run static scanning locally, then use current official documentation and an
explicitly authorized minimal runtime probe when needed:

```powershell
python scripts\scan_nvidia_usage.py <repository-path> --json
python scripts\probe_nvidia_api.py --repo <repository-path> --mode discovery
python scripts\model_probe_planner.py --model-profile <profile.json> --project-profile <project.json> --json
```

`NVIDIA_API_KEY` is read only from the process environment. Do not put a key in
source, command-line arguments, reports, or committed configuration. Discovery
from `/v1/models` is not proof of endpoint or project compatibility.

See [SKILL.md](SKILL.md) for the operational workflow and
[references](references) for compatibility, endpoint, and report schemas.

## Development checks

```powershell
python scripts\check_public_safety.py
python -m pytest -q -p no:cacheprovider
```

The public-safety check rejects machine-specific paths, RFC1918 addresses,
credential-shaped literals, and generated artifacts from the intended public
tree. It deliberately allows only the documented synthetic key-like test
literals required by the regression fixtures.

## License

Licensed under the [Apache License 2.0](LICENSE). SPDX identifier:
`Apache-2.0`.
