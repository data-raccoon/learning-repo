from __future__ import annotations

from pathlib import Path
import tomllib
import unittest


CORE = Path(__file__).resolve().parents[1]
ADAPTER = CORE / "adapters" / "vibe"


class VibeControllerAdapterTests(unittest.TestCase):
    def test_windows_controller_requires_managed_git_bash(self) -> None:
        agent_path = ADAPTER / "agents" / "harness_orchestrator.toml"
        with agent_path.open("rb") as stream:
            agent = tomllib.load(stream)

        enabled_tools = agent["enabled_tools"]
        self.assertIn("git_bash", enabled_tools)
        self.assertIn("git_bash_output", enabled_tools)
        self.assertNotIn("powershell", enabled_tools)
        self.assertNotIn("powershell_output", enabled_tools)
        self.assertNotIn("bash", enabled_tools)
        self.assertEqual("ask", agent["tools"]["git_bash"]["permission"])
        self.assertEqual(
            "always", agent["tools"]["git_bash_output"]["permission"]
        )
        self.assertNotIn("powershell", agent["tools"])
        self.assertNotIn("powershell_output", agent["tools"])
        self.assertNotIn("bash", agent["tools"])

    def test_prompt_uses_git_bash_as_powershell_transport(self) -> None:
        prompt = (
            ADAPTER / "prompts" / "harness_orchestrator.md"
        ).read_text(encoding="utf-8")

        self.assertIn("emit the `git_bash` tool call immediately", prompt)
        self.assertIn("use `git_bash_output`", prompt)
        self.assertIn("powershell.exe -NoProfile -Command", prompt)
        self.assertNotIn("emit the `powershell`", prompt)
        self.assertNotIn("emit the `bash` tool call", prompt)

    def test_prompt_points_authors_to_v3_contract(self) -> None:
        prompt = (
            ADAPTER / "prompts" / "harness_orchestrator.md"
        ).read_text(encoding="utf-8")

        self.assertIn("orchestration.schema.json", prompt)
        self.assertIn("examples/orchestration.json", prompt)
        self.assertIn("exactly `id`, `state`, `task`, and `blocked`", prompt)
        self.assertIn("Do not\ninvent a verifier or verifier path", prompt)


if __name__ == "__main__":
    unittest.main()
