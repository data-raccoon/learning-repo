# Mana state ownership

## Current pure-Java ownership

Mana Core v1 is pure-Java with no Minecraft or Fabric dependencies. Each
`ManaAPI` instance owns one in-memory `ChunkManaMap` and one `ManaConfig`
reference. There is no process-global mana map, configuration singleton, world
registry, static instance lookup, persistence store, or client copy.

Creating two `ManaAPI` instances creates two independent state scopes. The core
does not assign either scope to a Minecraft world or dimension; a current host
application decides what an instance represents and retains the reference for
as long as it needs that in-memory state.

## Current concurrency

`ManaAPI` synchronizes its public instance operations because `ChunkManaMap` is
not thread-safe. The lock is per facade instance, so independent instances do
not share a process-wide lock. Direct users of `ChunkManaMap` are responsible
for their own access discipline.

## Current lifecycle and durability

Construction creates empty positional storage and default configuration. State
lives only as long as the `ManaAPI` object remains reachable. Current v1 has no
save, reload, migration, unload callback, or recovery behavior.

## Deferred Fabric binding ownership

The deferred Fabric binding must provide a server-authoritative host adapter.
That adapter, not the pure-Java core, will:

1. choose the authoritative logical world or dimension scope;
2. create or obtain exactly one `ManaAPI` for that scope;
3. route server-side tick, block, entity, command, persistence, and packet work
   to the correct instance;
4. prevent clients from becoming state authorities;
5. remove the association when the scope unloads; and
6. define persistence and migration before claiming state survives reload.

World/dimension lookup, lifecycle events, serialization, and networking must be
separate bounded integration tasks. The lifecycle adapter should be verified
with at least two host scopes before any gameplay adapter depends on it, proving
that storage and configuration remain isolated.
