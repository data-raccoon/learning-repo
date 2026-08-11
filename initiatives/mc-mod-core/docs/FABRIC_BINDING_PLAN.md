# Fabric 26.2 Binding Plan for ManaCore

## Scope and invariants

This document defines an implementation-ready, staged plan for advancing the current pure-Java ManaCore v1 into a Fabric binding for Minecraft 26.2. The plan preserves the core as host-agnostic and clearly distinguishes proposed Fabric adapter types and files from current code.

**Grounded Current State:**
- PRODUCT.md: Pure-Java positional mana resource library, no Minecraft/Fabric dependencies
- ARCHITECTURE.md: 14 production classes in `com.manacore.core`, no entrypoints, no Minecraft classes
- STATE_OWNERSHIP.md: Each `ManaAPI` instance owns in-memory `ChunkManaMap` and `ManaConfig`; no persistence
- Pinned versions: Minecraft 26.2, Fabric Loader 0.19.3, Fabric API 0.154.2+26.2, Fabric Loom 1.17-SNAPSHOT, Gradle 9.5.1, Java 25

**Integration Boundary:** The existing `ManaAPI`-owned in-memory state is the integration boundary. Current core APIs remain intact and unchanged. All future work is proposed or deferred; no absent type, resource, entrypoint, or API is claimed as current implementation.

**Invariants:**
- Core remains host-agnostic with no Minecraft or Fabric dependencies
- Server owns all game state; client is a dumb terminal
- No client-only classes loaded by common initialization
- All gameplay logic that affects state must run on the server
- Client may predict for smoothness but must reconcile with server authority

## Existing core contract

The current core consists of 14 production classes in `com.manacore.core` with no entrypoints and no Minecraft classes. Each `ManaAPI` instance owns in-memory `ChunkManaMap` and `ManaConfig`. There is no persistence. The `ManaAPI`-owned in-memory state serves as the integration boundary, and current core APIs remain intact and unchanged throughout the binding process.

## Target Fabric boundary

**Bootstrap and Version Revalidation:**
Establish the Gradle/Loom scaffold and verify pinned version compatibility before any gameplay code. Proposed files: `build.gradle`, `settings.gradle`, `gradle.properties`, `fabric.mod.json`, Gradle wrapper. Constraints: Do not add gameplay behavior, entrypoints, or resources. Do not change pinned versions. Verify compilation succeeds with current core sources.

**Entrypoint and Lifecycle Design:**
Add common and client entrypoint shells with server-authoritative lifecycle ownership for `ManaAPI` instances. Proposed files: common `ModInitializer` entrypoint, client `ClientModInitializer` entrypoint, server-side world/dimension lifecycle adapter. Constraints: Common entrypoint must not reference client-only classes. Client entrypoint must be annotated with `@Environment(EnvType.CLIENT)`. World lifecycle adapter must be in common source set. No gameplay behavior, networking, persistence, or resources.

**Persistence:**
Implement server-authoritative mana state persistence across world save/reload. Proposed files: persistence handler, chunk-based serialization. Constraints: Persistence must be server-only. Must validate all loaded data. Must handle chunk load/unload without data loss. Must not persist client-only state. Schema version must be explicitly stored and checked.

**Networking:**
Add validated custom-payload networking for client-server synchronization. Proposed files: payload registration, server-to-client mana sync, client-to-server action packets. Constraints: Must use Fabric API networking. Must validate all client-supplied data. Must not trust client to modify server state. Must handle malformed packets without crashing. Must not send sensitive data to client.

**Client Presentation:**
Add client-only rendering, particles, and UI for mana visualization. Proposed files: particle definitions, renderer, HUD overlay, debug screen. Constraints: All client code must be in `client/` package or subclasses. All client classes must be annotated with `@Environment(EnvType.CLIENT)`. Client must not modify server state. Client must not create or own `ManaAPI` instances. Client must handle missing or stale data gracefully.

**Later Gameplay Adapters:**
Add server-side block/entity adapters implementing core type interfaces for mana creators, consumers, and storage. Proposed files: block classes, block entity classes implementing `ManaCreator`, `ManaConsumer`, `ManaStorage` interfaces. Constraints: All gameplay logic must be server-only. Block entities must validate all operations. Must use lifecycle adapter for `ManaAPI` instance lookup. Must not expose `ManaAPI` to client. Each adapter type must be a separate implementation task.

## Delivery sequence

Bootstrap/version revalidation first, then entrypoint and lifecycle design, then persistence, then networking, then client presentation, then later gameplay adapters.

Each milestone depends on the previous. Within milestones, tasks may have sub-dependencies but must own exact files and have independent verification. All proposed work remains explicitly proposed or deferred; no current implementation exists for any Fabric integration.

## Verification gates

**Bootstrap/version revalidation:** `./gradlew compileJava` succeeds, `./gradlew compileClientJava` succeeds, no Minecraft or Fabric classes referenced in core package.

**Entrypoint and lifecycle design:** Both entrypoints compile, common initialization has zero client-class dependencies, no `ManaAPI` instances created outside server lifecycle.

**Persistence:** Save/reload round-trip test passes, migration test from v1 empty state to v2 persistent state passes, corruption test handles invalid data gracefully.

**Networking:** Packet registration succeeds, server-to-client sync works, client-to-server action validation works, malformed packet test passes, rate limit test passes.

**Client presentation:** Client compilation succeeds, particles render correctly, HUD displays accurate data, debug screen works, no client-class loading on dedicated server.

**Later gameplay adapters:** Build succeeds, blocks can be placed, block entities tick and perform expected mana operations, mana state changes visible, no client-class loading on dedicated server.

## Risks and decisions

All Fabric integration work is explicitly proposed or deferred. Bootstrap/version revalidation, lifecycle ownership, persistence, networking, client presentation, and later gameplay adapters remain milestone-level proposed or deferred work.

Human decisions required to authorize the first bootstrap-only implementation task:
1. Confirm Gradle wrapper binary source and checksum for bootstrap
2. Approve initial mod version string for fabric.mod.json
3. Confirm package structure for binding layer
4. Confirm `ManaAPI` instance lifecycle semantics
5. Approve persistence format and schema versioning strategy
6. Approve which gameplay adapter type to implement first
Only after these decisions are approved may the bootstrap task be materialized.
