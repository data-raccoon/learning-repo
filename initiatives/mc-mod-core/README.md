# MC-Mod staged workflow

Mana world-lifecycle ownership is defined in `docs/STATE_OWNERSHIP.md`.

This directory contains a Fabric 26.2 initiative controlled exclusively by
`orchestration.json`. The root advances one bounded task at a time with the v3
controller in `model-execution-harness/core/`; it does not use `.mc-mod-agents`
state or the manual packet lifecycle in `manage.py`.

## Controller Authority

Use only the initiative controller:

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" model-execution-harness\core\harness.py status initiatives\mc-mod-core --repo .
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" model-execution-harness\core\harness.py run initiatives\mc-mod-core --repo .
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" model-execution-harness\core\harness.py approve initiatives\mc-mod-core --task <task-id> --repo .
```

The manual commands below are retained only as historical reference. They do
not control task eligibility, evidence, approval, or state for this initiative.

## Pinned toolchain

- Minecraft 26.2
- Fabric Loader 0.19.3
- Fabric API 0.154.2+26.2
- Fabric Loom 1.17-SNAPSHOT (`net.fabricmc.fabric-loom`)
- Gradle 9.5.1 through a checked-in wrapper
- Java 25

Changing a pin requires explicit human approval and a schema/template/test update. A generated official Fabric project should supply the Gradle wrapper, including the binary `gradle-wrapper.jar`; a model must not synthesize or download that binary.

## Historical Lifecycle Reference

All Python commands use the repository-required interpreter.

```powershell
& "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\mc-mod\manage.py init --target initiatives/my-mod --id my-mod --profile gemini-auto-free
```

1. Complete `.mc-mod-agents/intent.md`.
2. Pack and route `.mc-mod-agents/tasks/01-mod-architect.task.json` with `model-execution-harness/core/harness.py`.
3. Have the externally scoped writer acknowledge the exact packet, then record a
   packet-bound baseline outside the target before implementation:

   ```powershell
   & "$env:USERPROFILE\.venvs\all\Scripts\python.exe" model-execution-harness\core\harness.py accept packet.json ack.json --worker worker-id
   & "$env:USERPROFILE\.venvs\all\Scripts\python.exe" model-execution-harness\core\harness.py snapshot task.json packet.json ack.json baseline.json --repo .
   ```

   After implementation, require exact changed-file hashes, independent
   root-authored verifiers, and `gate --baseline`. Worker-authored tests are
   supporting evidence only.
4. Review the human-facing design contract and record one approval before broad
   Asset/Engineering/QA materialization. The approval binds only `PRODUCT.md`,
   `ARCHITECTURE.md`, `ACCEPTANCE.md`, and `mod-spec.json`; bounded planning and
   repair work does not require re-approval:

   ```powershell
   & "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\mc-mod\manage.py approve --target initiatives/my-mod
   ```

5. Materialize and complete the Asset task:

   ```powershell
   & "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\mc-mod\manage.py materialize-build --target initiatives/my-mod --profile devstral-small
   ```

6. Record the passing asset gate, then materialize and complete Engineering:

   ```powershell
   & "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\mc-mod\manage.py record-asset-gate --target initiatives/my-mod --gate path\to\asset-gate-result.json
   & "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\mc-mod\manage.py materialize-engineer --target initiatives/my-mod --profile devstral-small
   ```

7. Preserve the passing harness gate output before QA:

   ```powershell
   & "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\mc-mod\manage.py record-build-gate --target initiatives/my-mod --gate path\to\gate-result.json
   & "$env:USERPROFILE\.venvs\all\Scripts\python.exe" initiatives\mc-mod\manage.py materialize-qa --target initiatives/my-mod --profile gemini-auto-free
   ```

QA reads the completed trusted gate evidence. It never repairs findings or claims runtime smoke coverage that was not supplied.

## Safety boundary

Tasks contain exact target-local context slices and exact-file `write_roots`.
Verifier argv is root-authored and fixed; `mod-spec.json` selects verifier IDs
only. For mutating workers, store the harness baseline outside the target and
pass it to `gate --baseline`; this detects unreported writes and deletions in
addition to validating reported hashes. Runner-enforced write roots remain
recommended as the first enforcement layer.

Gradle tests execute project code. Run them in a suitable external sandbox when worker output is not trusted.
