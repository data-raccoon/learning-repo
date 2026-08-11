# Mana Core - Architecture

## Current v1 boundary

Mana Core v1 is a pure-Java library with no Minecraft or Fabric dependencies.
The current repository contains an in-memory positional mana model and
standalone executable Java tests. It does not contain a Fabric entrypoint,
Minecraft resources, networking, persistence, commands, blocks, entities,
client rendering, or a Gradle/Loom project.

The package boundary is `com.manacore.core`. A host may associate a `ManaAPI`
instance with a logical world or dimension, but that association and lifecycle
are not part of the current library.

## Current dependency direction

```text
Host application
    -> ManaAPI
        -> ChunkManaMap
        -> FlowEngine -> GradientCalculator
        -> SphericalGatherer
        -> ManaConfig

Independent contracts:
    ManaConsumer, ManaCreator, ManaStorage
    ManaFlowEvent, ManaGatherEvent, ManaStoreEvent

Shared utilities:
    ManaCoordinates, ManaMath
```

Dependencies point inward toward the storage and calculation primitives. None
of the current classes imports a game engine or loader API.

## Current production inventory

These are all 14 implemented production classes. No other class is part of the
current implementation.

| Class | Current responsibility |
|---|---|
| `ManaMath.java` | Validates and performs non-negative, finite mana arithmetic. |
| `ManaAPI.java` | Synchronized instance facade for positional storage, gathering, pair flow, and immutable configuration replacement. |
| `ManaFlowEvent.java` | Validated immutable flow event value. |
| `ManaGatherEvent.java` | Validated immutable gathering event value. |
| `ManaStoreEvent.java` | Validated immutable storage event value with insert/extract operation. |
| `ManaConsumer.java` | Host-facing contract for gather radius and offered-mana acceptance. |
| `ManaCreator.java` | Host-facing contract for injection radius and mana production rate. |
| `ManaStorage.java` | Host-facing contract for capacity, insertion, extraction, and stored amount. |
| `ManaConfig.java` | Validated immutable flow rate, gather radius, and maximum-storage configuration with defaults. |
| `FlowEngine.java` | Deterministic pair and ordered-edge transfers that do not overshoot equalization. |
| `GradientCalculator.java` | Direction and magnitude calculation between two stored positions. |
| `SphericalGatherer.java` | Capped removal from an inclusive Euclidean sphere in deterministic coordinate order. |
| `ChunkManaMap.java` | Sparse in-memory 3D storage grouped by 16-by-16-by-16 chunks. |
| `ManaCoordinates.java` | Chunk, intra-chunk, floor-division, and packed-key coordinate utilities. |

`ManaAPI` owns one `ChunkManaMap` and one `ManaConfig` reference. Its public
operations are synchronized because `ChunkManaMap` itself is not thread-safe.
Synchronization and state isolation are per `ManaAPI` instance, not global.

The three event records are data values only. The current implementation has no
event bus and does not emit them automatically. Likewise, the three API types
are contracts for host implementations; the core does not register, tick, or
retain consumers, creators, or logical storage objects.

## Storage and calculation rules

- Unset coordinates read as zero.
- `ChunkManaMap` stores only positive finite values and removes entries that
  become invalid or non-positive.
- Negative coordinates use floor-based chunk mapping.
- Pair flow is capped by the requested maximum, available source mana, and the
  amount that would equalize the two positions.
- Multi-edge flow processes the caller-provided edge order.
- Gathering visits an inclusive Euclidean sphere in deterministic nested
  coordinate order, never exceeds `maxTotal`, and preserves non-negative stored
  values.
- Invalid flow or gather limits produce no transfer. Record and configuration
  constructors reject values outside their declared contracts.

The Java sources and standalone tests are the authority for exact signatures,
validation, and return semantics. This document describes those APIs without
adding a second behavioral specification.

## State ownership

Current state is per-instance and in-memory. Creating two `ManaAPI` objects
creates two independent storage maps and configuration references. The core
does not know whether an instance represents a world, dimension, test fixture,
or another host scope. Detailed ownership and future lifecycle responsibilities
are recorded in `docs/STATE_OWNERSHIP.md`.

## Deferred Fabric binding

A deferred Fabric binding may adapt the pure-Java core to Minecraft 26.2 and
Fabric, subject to the pinned versions in the initiative instructions. All of
the following remain future work and must not be described as current v1:

- common and client entrypoints;
- world/dimension lifecycle and instance lookup;
- persistence schema, serialization, migration, and unload behavior;
- server ticks and block/entity adapters for creators, consumers, and storage;
- registries, blocks, items, entities, commands, resources, and packaging;
- custom-payload networking, validation, rate limiting, and synchronization;
- client-only rendering, particles, overlays, screens, and debug UI;
- Minecraft client, integrated-server, and dedicated-server runtime journeys.

The future binding must remain server-authoritative. Common initialization must
not reference client-only classes, and all client-supplied data must be
validated by the server. Those are future adapter constraints, not claims that
such code exists today.

## Incremental evolution seams

Future work must be split into small, independently verifiable tasks suitable
for the admitted coding model. Each task owns exact files, introduces one
cohesive seam, and depends only on already verified artifacts. In particular:

1. Establish the trusted Gradle/Loom scaffold and minimal metadata without
   adding gameplay behavior.
2. Add common and client entrypoint shells in separate tasks, verifying that
   common initialization has no client-class dependency.
3. Add the server-side world/dimension `ManaAPI` host adapter and lifecycle
   tests before any block, command, or networking consumer uses it.
4. Add persistence as its own schema-and-migration task, independent of
   networking and presentation.
5. Add one gameplay adapter at a time (creator, consumer, or storage), with one
   observable behavior and an independent verifier per task.
6. Add networking by payload direction and use case; registration, validation,
   and handling must be explicit and testable without bundling rendering.
7. Add each client visualization or UI surface only after its server payload is
   verified, keeping client-only files isolated.
8. Add resources in exact-file asset tasks, then add runtime journeys only for
   the implemented vertical slice.

A task must not simultaneously introduce lifecycle, persistence, networking,
gameplay content, and client presentation. Public signatures, invalid-input
behavior, authority, integration seams, exact write roots, and independent
verification must be fixed before implementation. This decomposition keeps
each change reviewable and avoids requiring a worker to infer absent APIs.

## Current test seams

The current code is testable without Minecraft:

- storage and coordinate behavior through `ChunkManaMap` and
  `ManaCoordinates`;
- arithmetic behavior through `ManaMath`;
- gradients and transfers through `GradientCalculator` and `FlowEngine`;
- gathering through `SphericalGatherer`;
- facade isolation and synchronization-facing behavior through `ManaAPI`;
- configuration, type contracts, and record validation through their public
  APIs.

The exact current suite inventory and release expectations are defined in
`docs/ACCEPTANCE.md`.
