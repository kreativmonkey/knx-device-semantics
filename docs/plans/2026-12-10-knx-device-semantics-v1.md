# KNX Device Semantics v1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Stand up the `knx-device-semantics` repository: the `kds` tool (fingerprint, vocab, scaffold, validate, diff, build), the agent-ready contribution rules, and the first data set covering the owner's devices with the reference scenario working end to end.

**Architecture:** Hand-written YAML sources (`devices/`, `modules/`, `vocab/extensions.yaml`, `library/profiles.yaml`) are checked by a validator against generated, ID-only fingerprints of each application version and against a vocabulary generated from `knx_master.xml`. `kds build` compiles everything into one JSON bundle that consumers pin. Pydantic models are the single source for the source-file schemas.

**Tech Stack:** Python ≥ 3.12, uv, lxml (streaming `iterparse`), ruamel.yaml (round-trip, keeps comments), pydantic v2, argparse, pytest, ruff, pyright strict, Nix flake + justfile, GitHub Actions.

**Spec:** `docs/specs/2026-12-10-knx-device-semantics-design.md` (read it before any task).

## Global Constraints

- English everywhere: files, IDs, names, docs, commit messages, validator output. Other languages only as optional `translations` keyed by KNX language code (`de-DE`).
- Tooling licence MIT (`LICENSE`), data licence CC0-1.0 (`LICENSE-DATA`, covers `vocab/`, `library/`, `devices/`, `modules/`). No dependency on any `xknxeditor` package (they are GPL-2.0-only).
- Never commit manufacturer files (`.knxprod`, `.knxproj`, application XML, `knx_master.xml`) or any manufacturer text other than a short `name` (≤ 60 chars). `.gitignore` excludes `*.knxprod`, `*.knxproj`, `local/`.
- IDs in YAML and fingerprints are **relative**: the application ID prefix plus `_` is stripped (`M-00FA_A-A012-55-E5F5_O-611_R-1` → `O-611_R-1`).
- Application number and version are strings of upper-case hex as they appear in the ID (`"A012"`, `"55"`), never YAML integers. (Plan decision replacing `0xA012` in the spec's example.)
- Extension IDs: roles `XDR-<PascalCase>`, blocks `XFB-<PascalCase>`, properties `XPID-<kebab-case>`; library profile types dotted lower-case (`button.short-switch-long-blind`).
- Style: ruff (rules E, W, F, I, UP, B, SIM, RUF; double quotes; 2-space indent; line length 100), pyright strict, every public function typed.
- All Python commands via `uv run`; recurring tasks via `just`; tooling via `nix develop`.
- Owner's product data for local work: `/home/sebastian/.local/share/xknx-editor/knxprod/e34801f1fae161a032acac2f3411c455770d135081a2d609c815b48dc008b300.knxprod` (contains every application in spec §9 plus `knx_master.xml`). Application XML files reach 73 MB: parsing must stream.

## Review Focus

1. A 70 MB application XML (OpenKNX) — expect `kds fingerprint` to finish in under a minute with bounded memory. Test: Task 2 `test_reader_streams_large_file` (synthetic file with 50 000 ComObjects, peak RSS growth < 300 MB, < 30 s).
2. Application without `en-US` translation (OpenKNX is `de-DE` only) — expect scaffold names from the default language, not empty. Test: Task 8 `test_scaffold_falls_back_to_default_language`.
3. Same version seen again with a different hash — expect validation error R15 naming both hashes, not silent overwrite. Test: Task 3 `test_fingerprint_refuses_other_hash`.
4. A module name template that matches no KO for some instance — expect error R16 naming the instance, not a silently smaller bundle. Test: Task 6 `test_template_missing_instance_is_error`.
5. Scaffold run twice on a half-filled `semantics.yaml` — expect filled roles and comments untouched, only new items appended. Test: Task 8 `test_scaffold_keeps_filled_entries`.

---

### Task 1: Repository skeleton, dev shell, CI

**Files:**
- Create: `flake.nix`, `justfile`, `pyproject.toml`, `.gitignore`, `LICENSE` (MIT), `LICENSE-DATA` (CC0-1.0 text), `CLAUDE.md` (single line: `@AGENTS.md`), `AGENTS.md` (stub: purpose + commands; completed in Task 11), `tools/kds/src/kds/__init__.py` (`__version__ = "0.1.0"`), `tools/kds/src/kds/cli.py`, `tools/kds/src/kds/py.typed`, `.github/workflows/ci.yml`
- Test: `tools/kds/tests/test_cli.py`

**Interfaces:**
- Produces: console script `kds` → `kds.cli:main(argv: list[str] | None = None) -> int`; subcommands registered via `argparse` subparsers, each in its own module with `register(subparsers) -> None`.

- [ ] Step 1: Use the `nix-dev-env` skill to write `flake.nix` (python 3.12, uv, just) and `justfile` with recipes `test`, `lint` (ruff check + ruff format --check + pyright), `validate` (`uv run kds validate`), `build` (`uv run kds build`), `scaffold file *args`, `fingerprint file *args`.
- [ ] Step 2: Write `test_version_flag`: `main(["--version"])` prints `kds 0.1.0` and returns 0.
- [ ] Step 3: Run `uv run pytest tools/kds/tests/test_cli.py -v` → FAIL.
- [ ] Step 4: Implement `main`; `pyproject.toml` (hatchling, package dir `tools/kds/src`, deps lxml, ruamel.yaml, pydantic>=2; dev: pytest, ruff, pyright; ruff/pyright config per Global Constraints).
- [ ] Step 5: Tests pass; `just lint` clean.
- [ ] Step 6: CI workflow: on push/PR run `uv sync`, `just lint`, `just test`, `just validate`, `just build`. Commit `chore: set up repository and kds skeleton`.

### Task 2: Product data reader

**Files:**
- Create: `tools/kds/src/kds/appdata.py`, `tools/kds/src/kds/source.py`
- Create fixtures (hand-written, fictional manufacturer `M-FFFF`): `tools/kds/tests/fixtures/M-FFFF_A-0001-10-ABCD.xml`, `tools/kds/tests/fixtures/sample.knxprod` (built by a test helper from the XML, not committed binary — use a `conftest.py` fixture that zips it into `tmp_path`)
- Test: `tools/kds/tests/test_source.py`

**Interfaces:**
- Produces (`kds.appdata`):
  - `@dataclass(frozen=True) AppId(manufacturer: str, number: str, version: str, hash: str, suffix: str | None)`; `parse_app_id(full: str) -> AppId` (`"M-0083_A-0138-21-F18E-O0072"` → suffix `"O0072"`); `AppId.full -> str`.
  - `relative_id(full_id: str, app: AppId) -> str`.
  - `ChannelInfo(id: str, number: str | None, name: str, text: str | None)`; `ModuleDefInfo(id: str, name: str)`; `ComObjectInfo(id: str, object_id: str, number: int, name: str, text: str | None, function_text: str | None, dpt: str | None, size: str | None, flags: str, channel: str | None)` — `flags` is the subset of `"CRWTUI"` that is enabled, ref attributes override object attributes; `ParameterInfo(id: str, parameter_id: str, name: str, text: str | None, kind: Literal["enum","number","text","other"], values: tuple[int, ...] | None, minimum: float | None, maximum: float | None)`.
  - `ApplicationData(app_id: AppId, name: str, default_language: str, channels, module_defs, com_objects, parameters)` (tuples).
- Produces (`kds.source`): `list_applications(path: Path) -> list[str]` (full IDs; accepts `.knxprod`, `.knxproj`, `.xml`); `read_application(path: Path, app_id: str | None = None, language: str = "en-US") -> ApplicationData`. Texts come from the `language` translation when present, else the default language.

- [ ] Step 1: Fixture XML: 2 channels (`CH-1`, `CH-BTN`), one ModuleDef, ComObjects `BTN_1In1`, `BTN_2In1` (DPST-1-1), a switch KO `O-10` with two refs, an enum ParameterType (values 0,1,3) and a number type (0..255), `Languages/Language Identifier="en-US"` translating one KO Text, default language `de-DE`. Channel membership via `Dynamic/Channel/.../ComObjectRefRef` and `ParameterRefRef`.
- [ ] Step 2: Tests: `test_parse_app_id_variants` (with and without suffix), `test_relative_id`, `test_reads_channels_and_kos` (KO `O-10_R-1` has channel `CH-1`, flags `"CWT"`, DPT from ref), `test_enum_values` (`(0, 1, 3)`), `test_translation_preferred` and `test_default_language_fallback`, `test_list_applications_in_knxprod`, `test_reader_streams_large_file` (Review Focus 1; generate the file in `tmp_path`, mark `@pytest.mark.slow`, included in CI).
- [ ] Step 3: Run → FAIL. Step 4: Implement with `lxml.etree.iterparse` on the zip member stream, clearing elements after use; two passes are allowed (static section, then Dynamic for channel membership). Step 5: Run → PASS. Step 6: Commit `feat: read application data from knxprod, knxproj and xml`.

### Task 3: Fingerprints

**Files:** Create `tools/kds/src/kds/fingerprint.py`, `tools/kds/src/kds/commands/fingerprint.py`; Test `tools/kds/tests/test_fingerprint.py`

**Interfaces:**
- Consumes: `ApplicationData`, `read_application`.
- Produces: `make_fingerprint(app: ApplicationData) -> dict[str, Any]` with keys `format` (=1), `application_id`, `manufacturer`, `application_number`, `version`, `hash`, `channels[{id,name}]`, `module_defs[{id,name}]`, `com_objects[{id,object,number,name,dpt,size,flags,channel}]`, `parameters[{id,parameter,name,kind,values,minimum,maximum}]` — lists sorted by `id`, no `text` fields; `fingerprint_path(root: Path, app: AppId, variant: str) -> Path` = `devices/<manufacturer>/<number>-<variant>/fingerprints/<version>.json`; `write_fingerprint(app, root, variant) -> Path`; `load_fingerprint(path) -> Fingerprint` (typed wrapper with `ko_by_id`, `param_by_id`, `channel_ids`, `ko_names`).
- CLI: `kds fingerprint <source> [--app <full id>|--all] --variant <name> [--root .]`; `--all` requires an existing `application.yaml` mapping to find the variant, otherwise errors.

- [ ] Tests: `test_fingerprint_has_no_texts`, `test_fingerprint_sorted_and_stable` (two runs byte-identical, JSON indent 2, trailing newline), `test_fingerprint_refuses_other_hash` (Review Focus 3: existing file with hash `ABCD`, new with `EEEE` → raises `FingerprintConflict` mentioning both; `--force` overwrites).
- [ ] Run → FAIL; implement; run → PASS; commit `feat: write ID-only fingerprints`.

### Task 4: Standard vocabulary

**Files:** Create `tools/kds/src/kds/vocab.py`, `tools/kds/src/kds/commands/vocab.py`, fixture `tools/kds/tests/fixtures/knx_master_min.xml` (hand-written: 3 DatapointRoles, FunctionType FT-1 with 2 FunctionPoints, 1 FunctionalBlock with 2 parameters, DPT 1 with DPST-1-1 and DPST-1-8); Test `tools/kds/tests/test_vocab.py`

**Interfaces:**
- Produces: `build_standard_vocab(master: Path) -> dict` written to `vocab/standard.yaml` with sections `datapoint_roles[{id,number,name}]`, `function_types[{id,number,text,status,function_points[{id,text,role,dpt,characteristics}]}]`, `functional_blocks[{id,name,object_type,properties[{id}]}]`, `datapoint_types[{id,number,name,subtypes[{id,number,name}]}]`; `load_vocab(root: Path) -> Vocab` merging `vocab/standard.yaml` and `vocab/extensions.yaml`, with lookups `role(id)`, `block(id)`, `property(id)`, `function_type(id)`, `dpts_for_role(role_id) -> set[str]` (union of FunctionPoint DPTs for standard roles, `dpt` field for extensions).
- CLI: `kds vocab update <knx_master.xml | .knxprod>` (reads `knx_master.xml` from inside a `.knxprod`).

- [ ] Tests: `test_vocab_from_master`, `test_vocab_from_knxprod`, `test_dpts_for_role`, `test_extension_lookup`. Run → FAIL; implement; PASS; commit `feat: generate standard vocabulary from knx_master`.

### Task 5: Source-file models and JSON Schemas

**Files:** Create `tools/kds/src/kds/model.py`, `tools/kds/src/kds/repo.py`, `tools/kds/src/kds/commands/schema.py`, `schema/*.json` (generated); Test `tools/kds/tests/test_model.py`

**Interfaces:**
- Produces (`kds.model`, pydantic, `extra="forbid"` everywhere):
  - `Translation(title: str | None, name: str | None, description: str | None)`; translations field type `dict[LanguageCode, Translation]`, `LanguageCode` pattern `^[a-z]{2}-[A-Z]{2}$`.
  - `ApplicationFile(manufacturer, application_number, name, variant, versions: list[str], includes: list[ModuleInclude] = [])`; `ModuleInclude(module: str, instances: str  # "1..8", addressing: Literal["name_template","offset","module_def"], module_def: str | None, ko_offset: int | None, param_offset: int | None)`.
  - `Condition(param: str, in_: list[int] | None (alias "in"), not_in: list[int] | None)`; `When(all: list[Condition] | None, any: list[Condition] | None)`.
  - `Datapoint(com_object: str, role: str, name: str | None (≤60), verification: Verification | None)`; `ParamMapping(property: str, param: str, map: dict[int, int] | None)`; `Block(id, block, function_types: list[str] = [], channel: str | None, when: When | None, datapoints, parameters = [], verification | None)`; `SemanticsFile(verification: Verification, blocks: list[Block])`; `Verification = Literal["device","documentation","inferred"]`.
  - `ProfileSetting(property: str | None, param: str | None, value: int)` (exactly one of property/param); `Profile(id, implements: str, title: str, translations = {}, scope: Scope, set: list[ProfileSetting], provides: list[str], verification)`; `Scope(channel: str | None, module: str | None, instance: int | None)`; `ProfilesFile(profiles: list[Profile])`.
  - `ExtensionRole(id, name, description, dpt: list[str], rationale, standard_candidate: str | None, translations = {})`; `ExtensionBlock(id, name, description, roles: list[str], rationale, standard_candidate, translations)`; `ExtensionProperty(id, name, description, rationale, standard_candidate, translations)`; `ExtensionsFile(roles, blocks, properties)`.
  - `LibraryProfileType(id, title, description, translations, requires: list[RequiredBlock])`; `RequiredBlock(block: str, roles: list[str])`; `LibraryProfilesFile(profile_types)`.
  - `ModuleFile(id: str  # "openknx/virtual-button", name, ko_template_vars: list[str] = ["n"])`; module `semantics.yaml`/`profiles.yaml` reuse `SemanticsFile`/`ProfilesFile`, IDs may contain `{n}`.
- Produces (`kds.repo`): `load_repo(root: Path) -> Repo` with `applications: dict[Path, AppEntry]` (`AppEntry(dir, application, semantics, profiles, fingerprints: dict[str, Fingerprint])`), `modules: dict[str, ModuleEntry]`, `vocab: Vocab`, `library: LibraryProfilesFile`; YAML parse errors become `Finding(rule="R01", ...)`.
- CLI: `kds schema export` writes `schema/<model>.schema.json`; CI fails if output differs (`kds schema export --check`).

- [ ] Tests: one valid and one invalid sample per model; `test_schema_export_check`. Run → FAIL; implement; PASS; commit `feat: source-file models and schemas`.

### Task 6: Module and instance expansion

**Files:** Create `tools/kds/src/kds/expand.py`; Test `tools/kds/tests/test_expand.py`

**Interfaces:**
- Consumes: `Repo`, `Fingerprint`.
- Produces: `expand_application(repo: Repo, entry: AppEntry, version: str) -> ExpandedApplication` with `blocks: list[ExpandedBlock]` (all IDs concrete, block `id` prefixed `<module-id>#<n>/` for module blocks) and `profiles: list[ExpandedProfile]`, plus `findings: list[Finding]`.
- Name-template addressing: in module files `com_object` may be `name:BTN_{n}In1`; resolution finds the KO whose fingerprint `name` equals the rendered template; if several refs of the same object match, take the one listed in the module file's optional `ref` suffix, else the first by `id` and emit warning R16w. Offset addressing: `O-{n}` arithmetic = `number + ko_offset + (n-1)*stride` with `stride` declared in `ModuleInclude` (add field `stride: int | None`).

- [ ] Tests: `test_name_template_expands_all_instances` (fixture BTN_1/BTN_2), `test_template_missing_instance_is_error` (Review Focus 4: instances `1..3`, only 2 exist → R16 naming instance 3), `test_offset_addressing`. Run → FAIL; implement; PASS; commit `feat: expand module instances`.

### Task 7: Validator

**Files:** Create `tools/kds/src/kds/validate/__init__.py`, `rules_refs.py`, `rules_library.py`, `rules_profiles.py`, `rules_text.py`, `tools/kds/src/kds/commands/validate.py`; Test `tools/kds/tests/validate/test_*.py` (one file per rules module)

**Interfaces:**
- Produces: `Finding(rule: str, severity: Literal["error","warning"], file: Path, yaml_path: str, message: str)`; `validate(root: Path, paths: list[Path] | None = None) -> list[Finding]`; CLI prints `file:yaml_path: R07 error: message`, exit 1 on any error.
- Rules (the numbering is public; AGENTS.md lists the same table):

| Rule | Check |
|---|---|
| R01 | file parses and matches its schema |
| R02 | every channel / KO / parameter / ModuleDef ID exists in the fingerprint of every covered version |
| R03 | every listed version has a fingerprint; no fingerprint without listed version |
| R04 | every block / role / FunctionType / property ID exists in the vocabulary |
| R05 | KO DPT main number ∈ main numbers of `dpts_for_role` (warning when KO has no DPT) |
| R06 | `map` keys and profile `set` values allowed by the parameter (enum values or min..max) |
| R07 | local ids unique per file; `provides` and `when.param` reference existing items |
| R08 | with a profile's `set` applied, every provided block's `when` is satisfied |
| R09 | `implements` names a library profile type; provided blocks cover its `requires` (block + roles) |
| R10 | every extension and library entry is used by at least one device or module |
| R11 | extension IDs follow the prefix rules; IDs/names contain no manufacturer ID or application `name` |
| R12 | near-duplicates: roles with overlapping DPT and `difflib` name ratio ≥ 0.8; blocks with identical role sets (warning) |
| R13 | English `title`/`name`/`description` present; translation keys are language codes |
| R14 | `name` ≤ 60 chars; no other free-text fields (schema `extra="forbid"` + check) |
| R15 | fingerprint hash conflict for a version |
| R16 | module template/offset resolves for every declared instance |

- [ ] Tests: for each rule one passing and one failing case built in `tmp_path` from the Task 2 fixture fingerprint (helper `make_repo(tmp_path, **files)` in `tests/validate/conftest.py`). Run → FAIL; implement; PASS; commit `feat: validator with numbered rules`.

### Task 8: Scaffold

**Files:** Create `tools/kds/src/kds/scaffold.py`, `tools/kds/src/kds/commands/scaffold.py`; Test `tools/kds/tests/test_scaffold.py`

**Interfaces:**
- Consumes: `read_application`, `write_fingerprint`, ruamel round-trip.
- Produces: `scaffold(app: ApplicationData, root: Path, variant: str, channels: list[str] | None = None) -> Path` — writes fingerprint, creates/extends `application.yaml` (adds the version), creates `semantics.yaml` with one commented-out block stub per channel listing its KOs as `# - com_object: O-10_R-1  # <number> <name> | <text> | <dpt>` and `profiles.yaml` (`profiles: []`). Comments may hold texts (local help); the validator ignores comments, but the contribution rules (Task 11) tell contributors to delete unused comment lines before committing; `--channel` limits output (needed for 8 000-KO OpenKNX apps).
- CLI: `kds scaffold <source> --app <full id> --variant <name> [--channel CH-BTN ...]`.

- [ ] Tests: `test_scaffold_creates_files`, `test_scaffold_keeps_filled_entries` (Review Focus 5), `test_scaffold_falls_back_to_default_language` (Review Focus 2), `test_scaffold_channel_filter`. Run → FAIL; implement; PASS; commit `feat: scaffold device entries`.

### Task 9: Version diff

**Files:** Create `tools/kds/src/kds/diff.py`, `tools/kds/src/kds/commands/diff.py`; Test `tools/kds/tests/test_diff.py`

**Interfaces:** `diff_fingerprints(old: Fingerprint, new: Fingerprint) -> FingerprintDiff(added: dict[str, list[str]], removed: dict[str, list[str]], changed: dict[str, list[str]])` keyed by `channels|com_objects|parameters`; `changed` = same ID, different DPT/flags/values. CLI `kds diff <app-dir> <old> <new>` also lists which YAML entries reference removed IDs.

- [ ] Tests: `test_diff_added_removed_changed`, `test_diff_reports_affected_entries`. Run → FAIL; implement; PASS; commit `feat: diff application versions`.

### Task 10: Release bundle

**Files:** Create `tools/kds/src/kds/build.py`, `tools/kds/src/kds/commands/build.py`, `schema/bundle.schema.json` (from a pydantic `Bundle` model); Test `tools/kds/tests/test_build.py`

**Interfaces:** `build_bundle(root: Path, data_version: str) -> dict` = `{bundle_version: "1.0.0", data_version, vocabulary: {standard, extensions}, library: {profile_types}, applications: [{manufacturer, application_number, version, hash, name, blocks, profiles}]}` with expanded, concrete IDs; refuses to build when `validate` has errors. CLI `kds build [--out dist/knx-device-semantics.json] [--data-version YYYY.MM.DD]` (default today).

- [ ] Tests: `test_bundle_matches_schema`, `test_build_refuses_invalid_repo`, `test_bundle_deterministic`. Run → FAIL; implement; PASS; commit `feat: build release bundle`. Add a release workflow: on tag `v*` run build and attach the bundle to the GitHub release.

### Task 11: Contribution docs and worked example

**Files:** Complete `AGENTS.md`; create `CONTRIBUTING.md`, `README.md`, `examples/M-FFFF/0001-example/` (application, semantics, profiles, fingerprint built from the Task 2 fixture), `vocab/extensions.yaml` + `library/profiles.yaml` entries the example needs (the example counts as a user for R10); Test `tools/kds/tests/test_examples.py`

- [ ] `AGENTS.md` sections: purpose (one paragraph), golden rules (Global Constraints restated as rules), the decision order for vocabulary (standard → existing library → new extension with rationale), the R01–R16 table, the exact command sequence for adding a device (`kds vocab update` if needed → `kds scaffold` → fill → delete comment lines → `kds validate` → `kds build`), how to add a firmware version (`kds fingerprint` + `kds diff`), module/instance addressing with the OpenKNX virtual-button as the example, verification levels and when to use each, what never to commit.
- [ ] `CONTRIBUTING.md`: the same workflow for humans with a short walkthrough of the example; `README.md`: what it is, consumer usage of the bundle, licences.
- [ ] Test `test_examples_validate_clean`: `validate(examples root)` → no errors. `validate` must treat `examples/` like `devices/`. Commit `docs: contribution rules and worked example`.

### Task 12: Vocabulary and fingerprints for the owner's devices

**Files:** `vocab/standard.yaml`; for every application in spec §9: `devices/<M>/<number>-<variant>/application.yaml` + `fingerprints/<version>.json` (scaffold with `--channel` filters to avoid giant stubs for OpenKNX; semantics/profiles may stay empty for now).

- [ ] Run `uv run kds vocab update <owner knxprod>`; `uv run kds scaffold <owner knxprod> --app <id> --variant <variant>` per application. Variants: `raumcontroller`, `sensor-wire-pm-logic-button-bi`, `logic`, `meter` (v03 and v10 in one dir if their structure allows, else `meter-beta`), Intesis `paacknx1i`, MDT: `switch-6f-power`, `switch-24f-blind-12f`, `switch-6f-power-v2` (A0211), `switch-12f-current`, `blind-4f`, `blind-8f-travel`, `presence-mr16`, `motion-ts55`, `motion-55`, `glass-button-ii-smart`, `ip-interface-router`, `ip-interface-secure`; M-0085 `smart-touch-3g`, `button-lcd-55`; M-0008 `dali-gateway-colour-2f`; M-009E `motion-2ch`; M-015B `comfoconnect`.
- [ ] `just validate` clean (empty semantics are valid); commit `data: fingerprints for initial devices`.

### Task 13: Reference scenario data

**Files:** `modules/openknx/virtual-button/{module,semantics,profiles}.yaml`, `devices/M-00FA/A012-raumcontroller/*`, `devices/M-0077/000C-paacknx1i/*` (binary inputs), `devices/M-0083/{0011,00C0,0211,0317}-*/*` (switch channels), `devices/M-0083/{0029,0128}-*/*` (blind channels), needed `vocab/extensions.yaml` and `library/profiles.yaml` entries; Test `tools/kds/tests/test_reference_scenario.py`

- [ ] Research each device's behaviour from the manufacturer's public documentation (MDT manuals, OpenKNX `VirtualButton` docs on GitHub, Intesis PAACKNX1i manual) and the fingerprint; set `verification: documentation`.
- [ ] Required library entries at minimum: extension role for the raw push-button signal between input and logic device (Intesis binary input → OpenKNX virtual button input), library profile types `actuator.switch`, `actuator.blind`, `input.push-button-raw`, `button.short-switch-long-blind`.
- [ ] Test `test_reference_chain` builds the bundle and asserts: Intesis has a block with the raw-button role; RaumController virtual button instance 1 has profile implementing `button.short-switch-long-blind` providing DR-1 and DR-5/DR-6 KOs; each listed MDT switch app has `FB-Light.20Switching.20Actuator.20Basic` blocks with DR-1/DR-2 per channel; each blind app has `FB-Sunblind.20Actuator.20Basic` blocks with DR-5/DR-6 per channel.
- [ ] `just validate` clean; commit `data: reference scenario`.

### Task 14: Remaining devices (parallelisable per manufacturer)

**Files:** semantics/profiles for: OpenKNX Logic, Sensor-Wire-PM-Logic-Button-BI, Meter; MDT presence/motion (006C/006D/006E), glass push-button (018A); M-0085 Smart Touch, push-button LCD; M-0008 DALI gateway; M-009E motion sensor; M-015B ComfoConnect. IP interfaces stay fingerprint-only.

- [ ] Same research and verification rules as Task 13; reuse library entries; every new extension needs `rationale` and `standard_candidate` when one is close. Keep it "as small as possible, as large as necessary": channels whose meaning is generic logic (OpenKNX logic gates) get no semantics unless a library profile type describes them.
- [ ] `just validate` clean per manufacturer; one commit per manufacturer `data: <manufacturer> devices`.
