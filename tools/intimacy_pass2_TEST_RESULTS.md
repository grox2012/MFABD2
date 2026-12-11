# Intimacy Pass2 offline validation
Refs #51. Base: a18b1dfc4d3022279b235f125e5a8a3425a788c9.

## Changes
Sub_Intimacy_Pass2 now checks an independent open signal at max=0 without inverse; Pass2Gate inserts one UpdateTag(-1) action before the existing reset chain. The original Pass2 counter remains 0 -> 1, second exhaustion fails closed. Three existing nodes changed (one documentation-only), one node added (109 -> 110); all other nodes, routes, timeouts and LinesOverlay identical to baseline. Changed node blocks formatted with repository Prettier configuration.

## Actual offline results
- `python3 tools/test_intimacy_pass2.py`: 7/7, exit 0. Baseline fault reproduction, first-pass level fence, one-shot open, talkability, no inverse And subreferences, unchanged routes/nodes and counter max=0/negative support.
- `python3 tools/talk_overlay_guard_test.py assets/resource/base/pipeline/Daily.json <absent-frame>`: baseline/current both 25 PASS, exit 0; frame remeasurement explicitly SKIP. Adapted only total-node accounting to allow the added Pass2 signal; no overlay node changes. Before this adaptation the legacy hardcoded 109-node assertion was the only mismatch on the 110-node branch.
- Existing `tools/talkfix3_test.py` via a temporary offline adapter that removes live interface discovery and uses its documented fallback regex: baseline/current both 20 PASS, exit 0. No live directory was read; fixtures, graph and simulator otherwise unchanged. Original file is not modified.
- Target replay described below: source + stripped-docs both pass, all four steps exit 0 and second apply changes no bytes.

## Manifest baseline (not all-green)
Full-table `python3 patches/apply_patches.py --check --resource-dir assets/resource/base/pipeline` exits **2** on both baseline and this branch. Existing statuses are unchanged: 7 CONFLICT (`gacha-free-nobadge-collect-v2`, `-v3`, `-v4`, `-v5`, `-v6`, `collect-teleport-loop-cap`, `eventbattle-frontier-gate-20261208`); 2 PENDING (`global-victory-return`, `gacha-free-nobadge-collect`). No unrelated entry was changed or applied. Historical v2's APPLIED marker is not proof that v2 semantics work.
Target-only isolated main-derived trees (also repeated with desc/doc stripped): check PENDING -> apply -> check APPLIED -> second apply APPLIED with unchanged SHA256; all commands exit 0 and resulting non-documentation semantics equal the branch. This scoped result does not make the full table green and is not production validation.

## Safety and acceptance
No deployment, emulator, ADB, live-resource access, merge, issue closure or main push in this delivery. Source documentation and unrelated nodes preserved. Public changes and issue/PR/commit text inspected for sensitive identifiers. Revert this branch's independent commit and remove its manifest registration to roll back; do not replay old inverse-based gates as a claimed fix. Resource loading reported previously is not a real-run acceptance result.

## Keep OPEN
A complete real talk segment must show Up_Any never succeeds while first-pass Pass2=0, and reaches the second pass or supplies equivalent complete-segment evidence. LinesOverlay is unchanged; natural X triggering remains separately unverified. Do not merge or close.
