# Frontier v3 offline validation
Refs #50. Base: a18b1dfc4d3022279b235f125e5a8a3425a788c9.

## Changes
Six existing nodes changed; four broken v2 gate/Confirmed nodes removed; eight routing/identity nodes added (137 -> 141 nodes). Preserve main-specific battle entry anchor, NormlBattle routing and postbattle exit, plus all unrelated desc/doc. Changed node blocks formatted with the repository Prettier configuration, not a whole-file rewrite.
Manifest adds guarded `node_remove` support: compare all non-doc fields before deletion, absent node is idempotent; semantic drift conflicts. Regression tests cover deletion at first/middle/last/only position, documentation drift, semantic conflict, legacy text-edit compatibility and satisfied markers not bypassing required deletion.

## Actual offline results
- `python3 tools/test_season_frontier_v3.py`: 8/8, exit 0. Covers both bright/grey overlap directions, double-confirm enable, budget fail-closed, truly disabled path, no inverse/direct Enable, hub switching, pure identity and all unrelated nodes unchanged.
- `python3 tools/test_manifest_node_remove.py`: 5/5, exit 0 (includes four deletion-position cases).
- `python3 tools/eventbattle_frontier_test.py assets/resource/base/pipeline/EventBattle.json`: 24 PASS, exit 0; baseline legacy test 21 PASS, exit 0. Legacy assertions intentionally described v2 and initially failed with removed-node KeyError on v3; adapted dual-version graph checks while retaining all historical decision simulations. This was test schema obsolescence, not ignored target failure.
- Target replay described below: source + stripped-docs both pass, all four steps exit 0 and second apply changes no bytes.

## Manifest baseline (not all-green)
Full-table `python3 patches/apply_patches.py --check --resource-dir assets/resource/base/pipeline` exits **2** on both baseline and this branch. Existing statuses are unchanged: 7 CONFLICT (`gacha-free-nobadge-collect-v2`, `-v3`, `-v4`, `-v5`, `-v6`, `collect-teleport-loop-cap`, `eventbattle-frontier-gate-20261208`); 2 PENDING (`global-victory-return`, `gacha-free-nobadge-collect`). No unrelated entry was changed or applied. Historical v2's APPLIED marker is not proof that v2 semantics work.
Target-only isolated main-derived trees (also repeated with desc/doc stripped): check PENDING -> apply -> check APPLIED -> second apply APPLIED with unchanged SHA256; all commands exit 0 and resulting non-documentation semantics equal the branch. This scoped result does not make the full table green and is not production validation.

## Safety and acceptance
No deployment, emulator, ADB, live-resource access, merge, issue closure or main push in this delivery. Source documentation and unrelated nodes preserved. Public changes and issue/PR/commit text inspected for sensitive identifiers. Revert this branch's independent commit and remove its manifest registration to roll back; do not replay old inverse-based gates as a claimed fix. Resource loading reported previously is not a real-run acceptance result.

## Keep OPEN
Fresh event/season with uncleared frontier, >=3 tickets and no manual pre-clear. One script run must advance >=2 consecutive stages with Settlement_Victory, Egress_Next DONE, per-battle ticket changes and clean exit. Not yet exercised; do not merge or close.
