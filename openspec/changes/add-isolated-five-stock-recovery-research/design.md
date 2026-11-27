## Context

Research only, using a reconstructed provider snapshot and an externally supplied causal stroke engine.

## Goals / Non-Goals

- Goals: annual forward validation, matched ablations, transparent quote assumptions.
- Non-goals: production deployment, canonical metrics, execution fidelity or defining orthodox Chan theory.

## Decisions

- Evaluate chronologically; training labels end strictly before the first evaluation day.
- Close-based score decisions use the next open; dynamic hold rank buffer is fixed before the run.
- Report total-return benchmark and missing-quote diagnostics. No automatic release or promotion.

## Risks / Trade-offs

Historical membership is not established as strict point-in-time and quote accounting does not model all execution or legal entitlement constraints. Treat results as screening, not investable performance.
