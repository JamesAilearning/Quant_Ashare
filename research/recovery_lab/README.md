# Five-stock recovery study (research only)

This standalone runner is not the canonical Qlib backtest or a production strategy. It compares two models (price/liquidity/relative market features, with and without causally confirmed stroke features) under identical opens, scores and portfolio rules. Holding policies are fixed 3, fixed 5 and buffered dynamic rank exit (keep while rank <= 12). CSI300 total return is the benchmark. All folds start from cash; 2026 is partial through the frozen membership cutoff. This experiment does not yet include a matched Alpha158 model comparison.

Historical membership and features are reconstructed snapshots, not verified point-in-time archives. Stock and benchmark price series come from the supplied provider. Quotes are not executable fills: missing opens prevent simulated orders; exchange limit queues, lots, stamp-duty changes, exit rights, impact, and corporate-event semantics are not independently modeled. Last observed marks are carried when quotes are absent, with coverage counts. Results must not be used as official performance or deployment evidence.

Test: from this directory, run `python -B -m unittest -v test_research_runner`.

Run in a new output directory: `python -I -B research_runner.py --provider <provider-directory> --chan-core <reviewed-causal-engine-py> --out <new-output-directory>`. The Chan core is an external input and is not distributed here. The runner records its SHA-256; keep the provider snapshot, core, code and dependency versions unchanged when resuming. Do not commit local panels, model files or results.

Attribution: `python -B attribution_aligned.py <completed-output-directory> --provider <same-provider-directory>`. This replays all saved folds, checks all costed cells against their receipts, compares paired five-session open quotes and reruns the same policies under zero fees for a diagnostic counterfactual. A fixed holding rule may repurchase the same stock at the same open; this reflects a literal fixed horizon, not an optimized alternative.
