from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DOCS = {
    "architecture": ROOT / "docs" / "ARCHITECTURE.md",
    "acceptance": ROOT / "docs" / "ACCEPTANCE.md",
    "ownership": ROOT / "docs" / "STATE_OWNERSHIP.md",
}
PRODUCTION_NAMES = {
    path.name for path in (ROOT / "src" / "main" / "java" / "com" / "manacore" / "core").rglob("*.java")
}
TEST_NAMES = {
    path.name for path in (ROOT / "src" / "test" / "java" / "com" / "manacore" / "core").rglob("*Test.java")
}


def fail(message: str) -> None:
    raise SystemExit(f"core document verification failed: {message}")


def main() -> None:
    texts: dict[str, str] = {}
    for name, path in DOCS.items():
        if not path.is_file():
            fail(f"missing {path.relative_to(ROOT).as_posix()}")
        text = path.read_text(encoding="utf-8")
        if "â" in text:
            fail(f"mojibake remains in {path.relative_to(ROOT).as_posix()}")
        texts[name] = text

    combined = "\n".join(texts.values())
    normalized = combined.lower().replace("‑", "-")
    if "pure-java" not in normalized:
        fail("the pure-Java boundary is not documented")
    if "no minecraft or fabric dependencies" not in normalized:
        fail("the dependency boundary is not stated exactly")
    if "deferred fabric binding" not in normalized:
        fail("the deferred Fabric binding is not explicit")

    missing_production = sorted(name for name in PRODUCTION_NAMES if name not in texts["architecture"])
    if missing_production:
        fail("architecture omits production classes: " + ", ".join(missing_production))
    missing_tests = sorted(name for name in TEST_NAMES if name not in texts["acceptance"])
    if missing_tests:
        fail("acceptance omits test suites: " + ", ".join(missing_tests))

    required_ownership = ("ManaAPI", "host adapter", "in-memory")
    missing_ownership = [item for item in required_ownership if item.lower() not in texts["ownership"].lower()]
    if missing_ownership:
        fail("ownership omits: " + ", ".join(missing_ownership))

    print("pure-Java core documents verified")


if __name__ == "__main__":
    main()
