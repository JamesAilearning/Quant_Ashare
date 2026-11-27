## Why

Isolate stock-selection and holding policy changes before considering any canonical or production change.

## What Changes

- Add a research-only rolling annual runner and synthetic timing tests.
- Compare base versus confirmed-stroke features and dynamic versus fixed holding periods with identical quote accounting.
- Do not change production, canonical metrics, order submission or data ingestion.

## Capabilities

### New Capabilities
- `isolated-five-stock-research`: controlled research-only model and hold-policy comparisons.

### Modified Capabilities
- None.

## Impact

New isolated files under `research/recovery_lab`. Runtime and report contracts are unchanged.
