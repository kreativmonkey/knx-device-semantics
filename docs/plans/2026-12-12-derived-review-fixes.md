# Phase 9c-3 review fixes

| Finding | Resolution | Regression | Commits |
| --- | --- | --- | --- |
| ETS assignments and R08 | Record module-qualified targets, sources and indexed guards. Resolve native aliases and check settled values. Withhold an unproved preset from the release. | `test_profile_uses_settled_assignment_value`, `test_module_assignments_resolve_local_aliases`, `test_release_withholds_assignment_invalidated_preset`, `test_assignment_can_copy_before_its_source_settles`, `test_reference_chain`, `test_secure_relay_profiles_preserve_the_device_selection` | `6a3a67c`, `2f642ee`, `ee46f41`, `3cf55d9` |
| Hidden selectors | Keep selector placement on explicit and default branches of value-dependent chooses. | `test_hidden_selector_guards_both_branches` | `6a3a67c`, `98cce70` |
| R22 completeness | Store explicit inactive refs and a source-generated activation manifest. Traverse parameter and assignment dependencies. | `test_subset_manifest_detects_lost_activation_and_dependency` | `6a3a67c`, `00b23bb` |
| Channel membership | Preserve ETS placements in the subset and reject swaps. Reused native slots keep local fields together. | `test_channel_membership_rejects_swapped_refs` | `6a3a67c`, `667e319` |
| Checklist claims | Map the four legacy dimmers, four changeover controllers and the brightness sensor. Add a full-fingerprint absence audit. | `test_reviewed_absence_claims_are_corrected` | `667e319`, `5a2cf89` |
| Firmware diff | Compare visibility by ref and report the mapped source locations. | `test_diff_reports_visibility_only` | `6a3a67c` |
| Redundant guards | Test individual conjuncts and remove predicates after proving equivalence across their expansions. | `test_validator_flags_repeated_visibility` | `6a3a67c`, `667e319`, `3027407`, `b3477b9` |
| Compact bundle reader | Validate template, binding and slot references, identify malformed rows and retain the original activation order through packing. | `test_reader_rejects_invalid_rows`, `test_bundle_roundtrip_preserves_the_activation_expression_order` | `6fc8049`, `83edeeb` |
| Scaffold default | Enable derived validation for new entries with ETS facts. Document the legacy migration. | `test_scaffold_enables_derived_activation` | `6a3a67c`, `667e319` |

The covered additions map scene refs on `001B`–`001E` and `004C` to the existing
`XDR-SceneRecall` role, and heating/cooling changeover refs on `0042`, `0043`,
`0049` and `004A` to `XDR-HeatingCoolingSelection`. These old ETS programs leave
the DPT untyped. Their object labels, flags and bit widths support the chosen
roles. The fingerprints retain the missing DPT and validation reports it.

Binding changes reuse regular columns in `04C0`, `0476` and `04C1`. The catalog
keeps irregular native slots explicit. R23's total fell from 67,975 to 67,543
literal selector occurrences. The three apps changed from 11,216 to 11,212,
4,766 to 4,342 and 1,892 to 1,888 respectively.

The absence audit is a review aid. A reachable candidate can share an ETS DPT or a
name fragment with an unrelated feature. The audit prints one candidate per
suspicious claim.

The audit checked 1,418 absence claims and found a candidate for 859. Every
claim had a full fingerprint. The candidate count includes shared DPTs and
needs semantic review before changing coverage.

Canonical and compatible build checks passed for 379 MDT archive occurrences
and 23 catalogued occurrences in the owner's archive. The other two owner
applications (`M-0004` `0000` and `9021`) have no catalog entries.

The R20 review removed 116 source conjuncts, affecting 2,709 expanded occurrences.
Each removal was checked against the remaining terms before the next removal.
R20 warns about 1,016 complete guards in mixed contexts. Those guards still
distinguish a mode in at least one use of their shared source.

Derived activation is enabled in 261 source entries. Eleven owner entries and
the fictional example still use legacy validation. The default can change once
those entries pass the derived checks with reviewed semantics and presets.

| Catalog data | Phase 9c-1 bytes | Review fix bytes |
| --- | ---: | ---: |
| Device and module YAML | 5,142,705 | 5,142,604 |
| 328 published fingerprints | 8,498,659 | 11,232,668 |
| Gzipped 2.0 bundle | 2,636,488 | 3,274,237 |

The compact bundle expands to the same 1.2 view for all 328 final application
versions, including the original order of each activation expression. Compared
with the baseline, the review added 36 blocks for nine corrected checklist claims
and pruned authored guards on 2,493 existing blocks. Application identities,
shared metadata and the mappings of existing blocks match the baseline.
The structural comparison flags 92,717 derived block expressions after adding
selector placement guards and preserving their expression trees.

R08 withholds 3,331 previously exported presets across 103 application versions.
Assignment uncertainty or a changed settled value accounts for 627. The remaining
2,704 lack a visibility proof with the authored settings. The source presets stay
available for review. Every removed preset has a matching R08 finding in the
local delivery evidence. Gira `C030` has 25,220 relevant assignment occurrences
in its fingerprint and no authored presets to change.
