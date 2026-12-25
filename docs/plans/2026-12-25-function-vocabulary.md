# Function Vocabulary Implementation Plan

> **For agentic workers:** Implement task by task. Steps use checkbox (`- [ ]`) syntax for tracking.
> **Review gate after Task 2:** stop and report; continue only when the coordinator approves the mapping.

**Goal:** Device, module and library data refer only to a community function vocabulary
(`function`/`point`/`side`); standard IDs live once, as optional mappings in `vocab/functions.yaml`.

**Architecture:** New vocabulary model and loader; a reviewed (block, role) → (function, point,
side) table drives a one-off rewrite of all data; validator, bundle (3.0.0), scaffold and docs
follow. Block IDs never change, so profiles, equivalence contexts and expansion stay stable.

**Tech Stack:** Python 3.12, pydantic, PyYAML/ruamel as already used, pytest, `uv run` in `nix develop`.

**Spec:** `docs/specs/2026-12-25-function-vocabulary-design.md` (read it fully first)

## Global Constraints

- All rules of `AGENTS.md` apply (English, CC0 data, no manufacturer text, relative IDs, code style, strict Pyright).
- Function ID: `<domain>.<name>`, lowercase kebab-case segments, domain from `vocab/domains.yaml`; initial domains `light`, `shading`, `climate`, `ventilation`, `presence`, `energy`, `input`, `system` (add more only with justification in the mapping review).
- Sides: exactly `actuator` and `control`; `side` required on every block.
- `flow` ∈ `control-to-actuator`, `actuator-to-control`, `both`; `senders` ∈ `one`, `many` (default `many`).
- New rules are R26 (flags vs flow, warning) and R27 (`extends`); R20–R25 keep their meaning.
- Properties (`PID-…`/`XPID-…`), block `parameters` maps and `set: {property: …}` are removed.
- Both bundle models move to `bundle_version` `3.0.0`.
- Gates: `just lint`, `just test`, `uv run kds schema export --check`, `just validate`, `just build`.

## Review Focus

- A control-side `light.switch` block must satisfy pairing with an actuator-side `light.dim` block (inherited point) — test in Task 1 (`Vocab.pairs`).
- An extending function that widens an inherited point (`senders: many` over `one`, extra DPT) — R27 error, Task 1.
- Datapoint-level `when` combined with block `when` (AND) in R08/R25 reachability and in profile activation — test in Task 3.
- A scoped DPT equivalence previously keyed by role still suppresses the same R05 warning after migration — Task 3 baseline comparison.
- Same role in different blocks mapped to different points (e.g. scene recall) — correspondence check must use the (block, role) pair plus path overrides, Task 3.

---

### Task 1: Function vocabulary model, loader and vocabulary rules

**Files:**
- Create: `vocab/domains.yaml`, `schema/functions.schema.json` and `schema/domains.schema.json` (via `kds schema export`), `tools/kds/tests/test_functions_vocab.py`, fixtures under `tools/kds/tests/fixtures/functions/`
- Modify: `tools/kds/src/kds/vocab.py` (load `vocab/functions.yaml` into `Vocab`), `tools/kds/src/kds/model.py` (pydantic `Function`, `Point`, `FunctionStandard`, `FunctionsFile`, `DomainsFile`), `tools/kds/src/kds/validate/rules_library.py` (R04, R11, R12, R27 for functions)

**Interfaces:**
- Produces: `Vocab.function(id: str) -> ResolvedFunction | None` where `ResolvedFunction.points: dict[str, Point]` includes inherited points after narrowing; `Vocab.function_chain(id) -> list[str]` (self first, then ancestors); `Vocab.pairs(fn_a: str, fn_b: str, point: str) -> bool` true when both resolve the point from a common ancestor; `Point` fields `id, name, description, translations, dpt: list[str], flow, senders, standard: str | None`.

- [ ] **Step 1: Failing tests** — `test_inherited_points_resolve` (`light.dim` has `switch` from `light.switch`), `test_pairs_across_extends` (`pairs("light.switch","light.dim","switch")`), `test_r27_cycle`, `test_r27_widening_senders_is_error`, `test_r27_extra_dpt_is_error`, `test_r27_narrowing_is_ok`, `test_r11_unknown_domain`, `test_r12_duplicate_standard_fb_side`, `test_r12_distinct_from_suppresses_warning`, `test_r04_unknown_standard_ref` — all on fixture vocabularies.
- [ ] **Step 2: Run** `uv run pytest tools/kds/tests/test_functions_vocab.py -v` — FAIL.
- [ ] **Step 3: Implement** models, loader and rules. `vocab/functions.yaml` may be absent at this point (loader treats it as empty) so the real repo stays green.
- [ ] **Step 4: Run** test file, `just lint`, `just test`, `just validate` — PASS.
- [ ] **Step 5: Commit** `feat: add the function vocabulary model`.

### Task 2: Mapping table (REVIEW GATE)

**Files:**
- Create: `tools/migrate/inventory.py` (lists every (block, role) pair with counts, example files, KO DPTs and flags from fingerprints), `tools/migrate/function-mapping.yaml`, `tools/migrate/functions-draft.yaml` (the function definitions the mapping refers to: names, descriptions, points, dpt, flow, senders, standard, extends, distinct_from, de-DE names)

**Interfaces:**
- Produces: mapping entries `{block, role, function, point, side}` plus optional `overrides: [{file, block_id, function, point, side}]` for path-specific cases (presence light control).

- [ ] **Step 1:** Run the inventory; cover all 218 pairs (assert count in the script output).
- [ ] **Step 2:** Draft the mapping per spec §7.1 rules. Collapse standard actuator/sensor pairs; make multi-block roles their own functions unless meaning differs; `XDR-ExternalMotion` → `presence.occupancy/trigger`; presence switching outputs → `presence.light-control` overrides.
- [ ] **Step 3:** Write a short `tools/migrate/REVIEW.md`: function count by domain, every judgment call (merged or split extension blocks, new domains, uncertain sides), and the list of overrides.
- [ ] **Step 4: Commit** `chore: draft the function mapping`, push the branch, and report with `worker_done`. **Stop here** until the coordinator approves or sends corrections.

### Task 3: Switch semantics to functions and migrate all data

**Files:**
- Create: `tools/migrate/to_functions.py`, `tools/kds/tests/test_function_semantics.py`
- Modify: `tools/kds/src/kds/model.py` (`Block`: `function`, `side`; `Datapoint`: `point`, optional `when`; drop `block`, `role`, `function_types`, `parameters`; profile requirement `{function, side, points}`; equivalence `function` + `point`), `tools/kds/src/kds/validate/rules_refs.py` (R05, R18, new R26), `rules_profiles.py` (R09; property resolution removed from R06), `rules_library.py` (R10), `tools/kds/src/kds/expand.py`, `activation.py`, `validate/reachability.py`, `coverage_audit.py`, `scaffold.py` (wherever `role`/`block` is read), all `devices/`, `modules/`, `examples/`, `library/profiles.yaml`, `vocab/dpt-equivalences.yaml`, `vocab/functions.yaml` (from the approved draft); delete `vocab/extensions.yaml`, `schema/extensions.schema.json`

**Interfaces:**
- Consumes: Task 1 `Vocab.function`, `Vocab.pairs`; Task 2 approved mapping.
- Produces: `to_functions.py --check` exits 0 only when the correspondence (spec §7.3) holds.

- [ ] **Step 1: Baseline** — on the pre-migration tree, save `uv run kds validate` output to `local/baseline-validate.txt` (ignored dir).
- [ ] **Step 2: Failing tests** — `test_side_required`, `test_point_must_belong_to_function`, `test_r05_uses_point_dpts`, `test_r05_equivalence_by_function_point`, `test_r09_requirement_satisfied_by_extending_function`, `test_r26_receiver_without_write_flag_warns`, `test_datapoint_when_and_block_when` (datapoint inactive when its own clause fails, active otherwise; reachability honours it), `test_profile_property_setting_rejected`.
- [ ] **Step 3: Implement** model and rule changes; hand-migrate test fixtures and the worked example.
- [ ] **Step 4: Run migration** `uv run python tools/migrate/to_functions.py` then `--check`. Preserve YAML comments and key order (round-trip loader).
- [ ] **Step 5: Verify** — `just validate`: zero errors; diff warnings against the baseline: only R26 is new, none disappeared without an explanation in the PR body. `just test`, `just lint` pass.
- [ ] **Step 6: Commit** in two commits: `feat: describe semantics with functions` (code, tests, fixtures) and `data: migrate to the function vocabulary` (data).

### Task 4: Bundle 3.0.0

**Files:**
- Modify: `tools/kds/src/kds/build.py`, `tools/kds/src/kds/bundle.py`, the reader referenced in README, `schema/bundle.schema.json`, `tools/kds/tests/test_build.py`

**Interfaces:**
- Produces: bundle `vocabulary.functions[]` with `id, name, translations, standard{function_type, actuator, control}, extends, points[]{id, dpt, flow, senders, standard}` and block entries `{function, side, datapoints[]{com_object, point, when?}}` plus resolved `standard_block`/`standard_role` per block/datapoint.

- [ ] **Step 1: Failing tests** — `test_bundle_version_is_3`, `test_block_carries_resolved_standard_ids` (a `light.switch` actuator block exports `FB-Light.20Switching.20Actuator.20Basic` and `DR-1`), `test_function_without_standard_exports_nulls`, reader round-trip for 3.0.
- [ ] **Step 2–4:** Implement, regenerate schema, run gates.
- [ ] **Step 5: Commit** `feat!: publish bundle format 3.0 with functions`.

### Task 5: `kds functions` and scaffold suggestions

**Files:**
- Create: `tools/kds/src/kds/commands/functions.py`, `tools/kds/tests/test_functions_cli.py`
- Modify: `tools/kds/src/kds/cli.py`, `tools/kds/src/kds/scaffold.py`, `tools/kds/tests/test_scaffold*.py`

- [ ] **Step 1: Failing tests** — `kds functions blind` lists `shading.blind` with points, flows and standard IDs; `--domain light` filters; `--lang de-DE` shows German names with English fallback; scaffold output for the fictional fixture contains `# suggest: light.switch/switch (control)` for a transmit-flag DPT 1.001 KO and no suggestion line for an unknown DPT.
- [ ] **Step 2–4:** Implement; ranking: DPT match on preferred DPT > other DPT; side from flags (transmit → sender of the point's flow); KO short name keywords as tie-breaker. Run gates.
- [ ] **Step 5: Commit** `feat: list functions and suggest them while scaffolding`.

### Task 6: Documentation, cleanup and PR

**Files:**
- Modify: `AGENTS.md` (vocabulary section, validator table R04/R05/R06/R09–R12/R18/R26/R27, examples), `CONTRIBUTING.md`, `README.md`, `docs/specs/2026-12-10-knx-device-semantics-design.md` (pointer to the new spec in §6)
- Delete: `tools/migrate/` (keep `function-mapping.yaml` contents in the PR body summary only)

- [ ] **Step 1:** Rewrite docs per spec §10; every YAML example uses `function`/`point`/`side`; include the presence master/slave example.
- [ ] **Step 2:** Rebase on `origin/main`; resolve conflicts (the release-process PR may have touched README/AGENTS.md).
- [ ] **Step 3:** Run all gates.
- [ ] **Step 4: Commit** `docs: explain the function vocabulary`, push, open a PR against `main` with: summary, function count by domain, judgment calls from REVIEW.md, warning diff vs baseline, gate results.
