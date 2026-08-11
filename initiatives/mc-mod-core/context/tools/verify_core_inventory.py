from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SPEC = ROOT / "mod-spec.json"
EXPECTED_FIXED = {
    "schema_version": 2,
    "mod_id": "manacore",
    "engine": "Fabric",
    "minecraft_version": "26.2",
    "fabric_loader_version": "0.19.3",
    "fabric_api_version": "0.154.2+26.2",
    "fabric_loom_version": "1.17-SNAPSHOT",
    "gradle_version": "9.5.1",
    "java_version": "25",
    "resource_namespace": "mana-core",
    "run_argv": ["{gradle}", "runClient"],
    "creative_artifacts": [
        "src/main/resources/assets/mana-core/lang/en_us.json",
        "src/client/resources/assets/mana-core/particles/mana_flow.json",
        "src/client/resources/assets/mana-core/textures/particle/mana_particle.png",
    ],
    "verifiers": ["compile-common", "compile-client", "unit-tests", "build"],
}
TEST_CLASSES = (
    "com.manacore.core.api.ManaAPITest",
    "com.manacore.core.api.events.ManaEventsTest",
    "com.manacore.core.api.types.ManaApiTypesTest",
    "com.manacore.core.config.ManaConfigTest",
    "com.manacore.core.flow.FlowEngineTest",
    "com.manacore.core.flow.GradientCalculatorTest",
    "com.manacore.core.gather.SphericalGathererTest",
    "com.manacore.core.storage.ChunkManaMapTest",
)


def fail(message: str) -> None:
    raise SystemExit(f"core inventory verification failed: {message}")


def java_inventory() -> list[str]:
    main = sorted(path.relative_to(ROOT).as_posix() for path in (ROOT / "src/main/java/com/manacore/core").rglob("*.java"))
    tests = sorted(path.relative_to(ROOT).as_posix() for path in (ROOT / "src/test/java/com/manacore/core").rglob("*.java"))
    return main + tests


def main() -> None:
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    for key, expected in EXPECTED_FIXED.items():
        if spec.get(key) != expected:
            fail(f"preserved field changed: {key}")
    if "entrypoints" in spec:
        fail("entrypoints must not be invented for the core-only scope")

    expected_inventory = java_inventory()
    if spec.get("engineer_artifacts") != expected_inventory:
        fail("engineer_artifacts does not equal the complete deterministic Java inventory")
    missing = [item for item in expected_inventory if not (ROOT / item).is_file()]
    if missing:
        fail("declared artifacts are missing: " + ", ".join(missing))

    javac = shutil.which("javac")
    java = shutil.which("java")
    if not javac or not java:
        fail("java and javac must be available")
    with tempfile.TemporaryDirectory(prefix="mc-mod-core-") as output:
        subprocess.run([javac, "-d", output, *[str(ROOT / item) for item in expected_inventory]], check=True)
        for test_class in TEST_CLASSES:
            subprocess.run([java, "-cp", output, test_class], check=True)

    print("core artifact inventory and test suites verified")


if __name__ == "__main__":
    main()
