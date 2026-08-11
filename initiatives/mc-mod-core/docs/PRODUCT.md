# Mana Core - Product Document

## Audience and Developer Promise

**Target Audience:**
- Mod developers creating magic-themed mods
- Technical integrators building mana-based systems
- Library consumers needing positional resource management

**Developer Promise:**
Mana Core is a pure-Java positional mana resource library that enables mod developers to implement magic mechanics with gradient-based mana flow, gathering, and storage calculations. The core library contains no Minecraft or Fabric dependencies and is designed for server-authoritative integration by mod authors. Future Fabric integration will bind this library to Minecraft worlds.

## Core Loop

1. **Mana Exists:** Mana values are maintained at every 3D coordinate via sparse chunk storage
2. **Mana Flows:** Mana moves along gradients from high to low concentration using deterministic calculation
3. **Mana Gathered:** Consumers collect mana from spherical regions around coordinate centers
4. **Mana Stored:** Collected mana can be managed in finite-capacity logical containers
5. **Mana Created:** Creators inject new mana into the system at specified positions
6. **API Access:** Mod developers integrate via the public facade and type interfaces

## API Interface

**Public API:**
- `com.manacore.core.api.ManaAPI`: World-scoped facade for mana storage, flow, and gathering operations
- `com.manacore.core.api.types.ManaConsumer`: Interface for entities/blocks that consume mana
- `com.manacore.core.api.types.ManaCreator`: Interface for entities/blocks that create mana
- `com.manacore.core.api.types.ManaStorage`: Interface for entities/blocks that store mana
- `com.manacore.core.api.events.ManaFlowEvent`, `ManaGatherEvent`, `ManaStoreEvent`: Event records for mana operations
- `com.manacore.core.config.ManaConfig`: Immutable configuration for flow parameters

**Core Utilities:**
- `com.manacore.core.storage.ChunkManaMap`: Sparse chunk-based positional storage
- `com.manacore.core.storage.ManaCoordinates`: Coordinate and chunk calculation utilities
- `com.manacore.core.flow.FlowEngine`: Gradient-based mana transfer logic
- `com.manacore.core.flow.GradientCalculator`: Direction and magnitude calculation
- `com.manacore.core.gather.SphericalGatherer`: Spherical region mana collection
- `com.manacore.core.ManaMath`: Safe mana arithmetic with validation

## Behavior and Error Handling

**Valid Inputs:**
- Coordinates: Any integer (including negative)
- Mana values: Non-negative finite doubles
- Radii: Non-negative integers (gathering/injection)
- Transfer amounts: Positive finite doubles

**Invalid Input Handling:**
- Invalid coordinates: Return zero or no-op, no exceptions
- Negative mana values: Clamped to zero, removed from storage
- Non-finite values (NaN, Infinity): Treated as invalid, removed from storage
- Negative radius: Returns zero (no gathering)
- Zero or non-finite transfer: Returns zero (no flow)

**Storage Behavior:**
- Sparse storage: Only non-zero mana values consume memory
- Non-positive values: Automatically removed to maintain sparsity
- Overflow: Clamped to Double.MAX_VALUE
- Concurrency: Synchronized facade methods for thread safety

## Scope and Exclusions

**In v1 Scope:**
- Pure Java API library with no Minecraft/Fabric dependencies
- Positional mana storage with chunk-based sparse implementation
- Gradient-based flow calculations
- Spherical gathering logic
- Type interfaces for consumers, creators, and storage
- Immutable configuration
- World-scoped instance isolation

**Explicitly NOT in v1:**
- Minecraft integration (blocks, entities, items) - planned for Fabric binding layer
- Fabric mod loader integration - planned for Fabric binding layer
- Client-side visualization or rendering - planned for Fabric binding layer
- Network packets or synchronization - planned for Fabric binding layer
- Persistent mana storage across sessions - explicitly excluded from v1
- Debug commands or in-game UI - planned for Fabric binding layer
- Game registry integration - planned for Fabric binding layer
- Event bus integration - planned for Fabric binding layer
- Mixin-based modifications - not needed, pure Fabric API planned
- Any Minecraft-class dependencies in core package

## Integration Scenarios

### Scenario 1: Core API Usage
1. Mod developer creates `ManaAPI` instance per world
2. Developer calls `setMana(x, y, z, value)` to inject mana
3. Developer calls `gatherMana(centerX, centerY, centerZ, radius, maxTotal)` to collect
4. Developer calls `flowMana(ax,ay,az, bx,by,bz, maxTransfer)` to move mana
5. System maintains sparse storage and validates all inputs

### Scenario 2: Custom Consumer Implementation
1. Mod developer implements `ManaConsumer` interface
2. Developer provides `gatherRadius()` and `acceptMana()` implementations
3. Developer integrates with their block/entity tick handler
4. Developer uses `ManaAPI.gatherMana()` with consumer's position and radius
5. Accepted mana is tracked via consumer's internal storage

### Scenario 3: Multi-World Isolation
1. Mod creates separate `ManaAPI` instance for overworld
2. Mod creates separate `ManaAPI` instance for nether
3. Mana changes in overworld do not affect nether
4. Each world maintains independent configuration

## Quality Assumptions

### Design Assumptions
- **Assumption:** Chunk-based sparse storage provides sufficient memory efficiency
  - **Validation:** Storage only holds non-zero values; empty chunks are cleaned up
- **Assumption:** Synchronized facade methods prevent concurrent modification
  - **Validation:** Each `ManaAPI` instance synchronizes all public method calls
- **Assumption:** Deterministic iteration order enables predictable behavior
  - **Validation:** Spherical gathering and flow use documented coordinate ordering

### Non-Goals
- No Minecraft-specific code in core package
- No client-server networking in v1
- No persistence mechanisms in v1
- No visualization or rendering code
- No block/entity registration code
