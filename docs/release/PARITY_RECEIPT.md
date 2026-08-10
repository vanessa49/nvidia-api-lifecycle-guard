# Public parity receipt

## Frozen source baseline

- Source authority location: redacted from the public copy.
- SOURCE_NON_GENERATED_FILE_COUNT: `26`
- SOURCE_PHYSICAL_FILE_COUNT: `28` (including two excluded pre-existing bytecode artifacts)
- SOURCE_TREE_SHA256: `321c8d543fadd438b651c13284c57f0914759e2ffaba645e8082517b0e84f196`
- SOURCE_MUTATED: `NO`

The public candidate contains byte-identical copies of all 26 non-generated
source files. The source aggregate is calculated from sorted relative paths as
`path + TAB + per-file SHA-256 + CRLF`, then SHA-256 hashed.

## Required parity result

```text
SOURCE_TEST_COUNT=28
SOURCE_PASS_COUNT=28
PUBLIC_TEST_COUNT=28
PUBLIC_PASS_COUNT=28
TESTS_REMOVED=NO
TESTS_WEAKENED=NO
DISCOVERY_PARITY=PASS
DYNAMIC_MATCHING_PARITY=PASS
COMPATIBILITY_PARITY=PASS
REASONING_PARSE_PARITY=PASS
FALLBACK_PARITY=PASS
PUBLIC_PARITY=PASS
```

## Evidence

The source suite and the public suite each passed all 28 offline tests with
bytecode generation and pytest cache writing disabled. The copied source files
also matched their corresponding source SHA-256 values individually.

The retained regression contracts cover discovery and availability
classification, dynamic model matching, project compatibility profiling,
reasoning-aware response parsing, fallback generation and evaluation, and the
static scanner/probe fixtures. No live NVIDIA call was made.

## Expected textual differences

The public tree adds Apache-2.0 licensing, development dependency declaration,
CI, contribution and security guidance, and a publishable-tree safety guard.
`SOURCE_BASELINE.md` redacts the local source-authority path while preserving
the source count, aggregate hash, and test result. These are documentation and
release-boundary additions only; copied runtime, reference, agent manifest,
fixture, and regression-test content is unchanged.
