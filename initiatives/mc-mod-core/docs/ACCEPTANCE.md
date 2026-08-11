# Mana Core - Acceptance Contract

## Current release boundary

The current v1 deliverable is a pure-Java library with no Minecraft or Fabric
dependencies. Acceptance covers the implemented `com.manacore.core` sources
and eight standalone Java test suites. A Minecraft client, dedicated server,
Fabric entrypoint, Gradle/Loom build, packaged mod, resources, networking,
persistence, gameplay objects, commands, and rendering are not current gates.

## Required document gate

Run the controller-owned verifier from the initiative root:

```text
{python} context/tools/verify_core_docs.py
```

It must confirm the pure-Java boundary, complete production and test
inventories, deferred Fabric boundary, state ownership language, and clean
UTF-8 text without mojibake.

## Current executable suite inventory

All eight existing standalone suites must compile with all current production
sources and exit successfully with Java assertions enabled.

| Suite | Acceptance focus |
|---|---|
| `ManaAPITest.java` | Facade defaults, storage operations, gathering, flow, configuration replacement, null rejection, and independent-instance isolation. |
| `ManaEventsTest.java` | Construction and validation of `ManaFlowEvent`, `ManaGatherEvent`, and `ManaStoreEvent`. |
| `ManaApiTypesTest.java` | Public contracts for `ManaConsumer`, `ManaCreator`, and `ManaStorage`. |
| `ManaConfigTest.java` | Defaults, accessors, equality, and constructor validation. |
| `FlowEngineTest.java` | Pair and ordered-edge flow, caps, conservation, equalization, and invalid-input no-ops. |
| `GradientCalculatorTest.java` | Gradient direction and magnitude, zero gradients, negative coordinates, and record validation. |
| `SphericalGathererTest.java` | Inclusive Euclidean radius, deterministic capped gathering, conservation, negative coordinates, and invalid-input no-ops. |
| `ChunkManaMapTest.java` | Sparse get/set/add/remove behavior, cleanup, invalid values, coordinate packing, chunk boundaries, and `ManaMath`. |

The controller-owned verifier is responsible for selecting the exact compiler
and execution commands. Passing only a subset of these suites is not enough.

## Current behavioral acceptance

### AC-CORE-001: Dependency isolation

- Production and test sources compile without Minecraft or Fabric libraries.
- No current acceptance step requires an absent entrypoint, resource, build
  file, client class, or loader API.

### AC-CORE-002: Instance-owned state

- A new `ManaAPI` starts with empty positional storage and default
  configuration.
- Two `ManaAPI` instances do not observe or mutate each other's storage or
  configuration.
- Replacing one instance's configuration does not replace another's.

### AC-CORE-003: Sparse positional storage

- Unset positions read as zero.
- Positive finite values round-trip at positive, negative, and chunk-boundary
  coordinates.
- Invalid or non-positive stored results leave no sparse entry.
- Removing the last position cleans up its empty chunk.

### AC-CORE-004: Flow

- Flow moves mana from the higher position to the lower position.
- A transfer never exceeds the requested maximum, available source amount, or
  the amount needed to equalize the pair.
- Invalid limits and equal values cause no transfer.
- Ordered multi-edge flow follows the supplied edge iteration order and keeps
  all stored values non-negative.

### AC-CORE-005: Gathering

- Radius zero includes only the center.
- Larger radii use an inclusive Euclidean sphere.
- Gathering stops at `maxTotal`, follows deterministic coordinate order, and
  conserves gathered plus remaining mana.
- Negative radius and non-positive or non-finite limits cause no mutation.

### AC-CORE-006: Values and contracts

- `ManaConfig` and the three event records accept valid values and reject the
  invalid values defined by their constructors.
- `ManaMath` returns safe non-negative results for its validated arithmetic
  operations.
- The three API interfaces retain their current method signatures.

## Evidence

Retain the verifier result and the output showing all eight suites passed. A
documentation claim, source compilation alone, or worker-authored test alone
does not replace the complete controller-owned verification.

## Deferred Fabric binding acceptance

Fabric integration is explicitly deferred. Its future gates must be introduced
only alongside the corresponding implementation. They may eventually cover:

- Gradle/Loom compilation and packaged metadata;
- common/client source-set isolation and entrypoint startup;
- authoritative world/dimension lifecycle binding;
- persistence round trips and migration;
- validated custom payloads and synchronization;
- individual block, entity, command, and resource behavior;
- client rendering and accessibility;
- client and dedicated-server smoke journeys.

None of those future journeys is evidence for the current pure-Java v1. Each
future task should add only the gate for its implemented vertical slice so that
implementation and independent verification remain small and bounded.
