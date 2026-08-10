# Contributing

Keep changes small and preserve the documented lifecycle and compatibility
semantics. In particular, do not turn model discovery into compatibility proof
and do not add automatic model or fallback replacement.

Before submitting a change, run:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
python scripts\check_public_safety.py
python -m pytest -q -p no:cacheprovider
```

Use synthetic fixtures only. Never commit credentials, private absolute paths,
private-network addresses, raw request or response logs, caches, or machine
state. New runtime dependencies require a clear justification; the existing
runtime is Python standard library only.
