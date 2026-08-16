from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import unittest


PACK_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = PACK_ROOT.parents[1]
MANIFEST_PATH = PACK_ROOT / "agent-pack.json"


def load_pack_validator():
    path = REPOSITORY_ROOT / "agent-packs" / "validate.py"
    spec = importlib.util.spec_from_file_location("agent_pack_validator", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load validator from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TabletopCampaignPackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))

    def test_manifest_passes_canonical_validator(self) -> None:
        validator = load_pack_validator()
        self.assertEqual([], validator.validate_manifest(MANIFEST_PATH))

    def test_all_declared_components_exist_and_are_files(self) -> None:
        for components in self.manifest["components"].values():
            for component in components:
                path = PACK_ROOT / component["path"]
                self.assertTrue(path.is_file(), component)

    def test_skill_frontmatter_has_only_name_and_description(self) -> None:
        skills = self.manifest["components"]["skills"]
        for skill in skills:
            path = PACK_ROOT / skill["path"]
            text = path.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("---\n"), path)
            _, frontmatter, body = text.split("---", 2)
            keys = {
                line.split(":", 1)[0].strip()
                for line in frontmatter.splitlines()
                if line.strip()
            }
            self.assertEqual({"name", "description"}, keys, path)
            self.assertIn(f"name: {skill['id']}", frontmatter, path)
            self.assertTrue(body.strip(), path)

    def test_workflows_require_human_approval(self) -> None:
        for workflow in self.manifest["components"]["workflows"]:
            text = (PACK_ROOT / workflow["path"]).read_text(encoding="utf-8").lower()
            self.assertIn("human", text, workflow)
            self.assertTrue("approve" in text or "accept" in text, workflow)

    def test_daggerheart_profile_rejects_embedded_rules(self) -> None:
        profile = (PACK_ROOT / "resources/daggerheart/profile.md").read_text(encoding="utf-8").lower()
        self.assertIn("do not copy", profile)
        self.assertIn("table ruling", profile)
        self.assertIn("unofficial", profile)


if __name__ == "__main__":
    unittest.main()
