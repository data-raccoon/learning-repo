# Next Tasks

## Evidence

- `docs/PRODUCT.md` defines the current v1 deliverable as a pure-Java library with no Minecraft or Fabric dependencies.
- All 14 files below `src/main/java/com/manacore/core/` compile with the available JDK.
- All eight standalone suites below `src/test/java/com/manacore/core/` compile and pass.
- `docs/ARCHITECTURE.md` and `docs/ACCEPTANCE.md` still describe deferred Fabric entrypoints, networking, blocks, client rendering, and runtime journeys as current v1 behavior.
- `mod-spec.json` names all 14 production files but only one of the eight existing test files in `engineer_artifacts`.
- The discarded follow-up tasks would have changed metadata to resource paths that do not exist and entrypoint classes that do not exist.

## Task 1: Reconcile the pure-Java core contract

### Objective

Make the architecture and acceptance contracts describe the implemented core library and clearly move the Fabric binding layer to deferred work.

### Exact write roots

- `docs/ARCHITECTURE.md`
- `docs/ACCEPTANCE.md`
- `docs/STATE_OWNERSHIP.md`

### Files to inspect

- `docs/PRODUCT.md`
- All production files below `src/main/java/com/manacore/core/`
- The eight existing suites below `src/test/java/com/manacore/core/`

### Exact API contract

- Preserve the signatures and semantics of `ManaAPI`, `ChunkManaMap`, `ManaCoordinates`, `FlowEngine`, `GradientCalculator`, `SphericalGatherer`, `ManaConfig`, the three API types, and the three event records.
- State that this v1 is pure-Java and has no Minecraft or Fabric dependencies.
- Describe world/dimension ownership as a responsibility of a future host adapter; the core owns only each `ManaAPI` instance and its in-memory state.
- Describe Fabric entrypoints, resources, networking, persistence, client rendering, commands, blocks, and entities only as deferred binding-layer work.

### Client/server implications

There is no client or server code in this task. The future server-authoritative Fabric adapter is deferred and must keep client classes out of common initialization.

### Acceptance criteria

- The three documents agree with `docs/PRODUCT.md` and the named current Java APIs.
- Current acceptance is executable using the eight existing standalone Java suites.
- No current-v1 claim requires an absent class, resource, entrypoint, Gradle project, Minecraft runtime, or Fabric API.
- The documents contain no mojibake box-drawing or arrow text.

### Independent verification

Run `{python} context/tools/verify_core_docs.py`; it checks the required core/deferred boundaries, current API inventory, test inventory, and document encoding.

### Forbidden

- Do not edit Java, tests, assets, metadata, schemas, or controller state.
- Do not add Fabric implementation to the current v1.
- Do not change public API behavior.

## Task 2: Complete the core artifact inventory

### Objective

Make `mod-spec.json` enumerate every existing pure-Java production and test artifact without inventing entrypoints or changing resources and version pins.

### Exact write roots

- `mod-spec.json`

### Files to inspect

- `mod-spec.json`
- All `.java` files below `src/main/java/com/manacore/core/`
- All `.java` files below `src/test/java/com/manacore/core/`

### Exact API contract

- `engineer_artifacts` must equal the complete deterministic inventory of the 14 current production files followed by the eight current test files, each in lexicographic path order.
- Preserve every field outside `engineer_artifacts`, including Fabric/version pins, `mod_id`, `resource_namespace`, `run_argv`, creative artifacts, and verifier IDs.
- Do not add `entrypoints`; the current classes do not exist and the core scope has no entrypoint.

### Client/server implications

None. This is metadata reconciliation for a pure-Java core with no Minecraft or Fabric dependencies.

### Acceptance criteria

- Every declared engineering artifact exists at its exact target-local path.
- Every current production and test Java file is declared exactly once.
- The complete source set compiles, and all eight standalone test suites pass.
- No resource is renamed or moved.

### Independent verification

Run `{python} context/tools/verify_core_inventory.py`; it compares the manifest with the filesystem, checks preserved metadata, compiles the complete source set, and executes every suite.

### Forbidden

- Do not edit source, tests, documents, schemas, assets, or controller state.
- Do not add nonexistent build files, Fabric entrypoints, client classes, or resource paths.
- Do not change pinned versions, identifiers, creative artifacts, or verifier IDs.

## Deferred

- Decide whether this initiative remains a pure-Java library or advances to the Fabric binding layer before changing the Fabric-only `mod-spec` schema, entrypoint requirements, Gradle/Loom scaffold, resources, or runtime gates.
- A checked-in Gradle 9.5.1 wrapper and Fabric packaging are not part of these two reconciliation tasks; the wrapper binary must be supplied by a trusted root process rather than synthesized by a model.
