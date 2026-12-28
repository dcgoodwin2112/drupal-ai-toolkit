"""Exercise Copilot setup and the generated hooks in disposable workspaces."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import unquote

import data_dir
import reviewers


class SetupTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.parent = Path(tmp.name)
        self.root = self.parent / "team's toolkit"
        self.records = self.parent / "private/contributions"
        self.records.mkdir(parents=True)
        self.env = os.environ.copy()
        for key in ("CONTRIB_DATA_DIR", "EVAL_DDEV_DIR"):
            self.env.pop(key, None)
        for folder in (".claude/skills", ".github/prompts", ".github/copilot-templates"):
            shutil.copytree(data_dir.TOOLKIT / folder, self.root / folder)
        (self.root / "scripts/contrib").mkdir(parents=True)
        for name in ("setup_copilot", "data_dir", "runlog", "copilot_runlog"):
            script = Path("scripts/contrib") / (name + ".py")
            shutil.copyfile(data_dir.TOOLKIT / script, self.root / script)
        shutil.copyfile(data_dir.TOOLKIT / "REVIEWERS.md", self.root / "REVIEWERS.md")

    def setup_cli(self, *args, success=True):
        result = subprocess.run([sys.executable, "-B", "scripts/contrib/setup_copilot.py", *args],
                                cwd=self.root, env=self.env, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0 if success else 1, result.stdout + result.stderr)
        return result

    def test_layouts_and_tracking(self):
        for workspace, flags in ((self.root, []), (self.parent, ["--parent"])):
            with self.subTest(workspace=workspace):
                records = self.parent / ("parent-data" if flags else "standalone-data")
                (records / "contributions").mkdir(parents=True)
                (self.root / ".contrib-data-dir").write_text("../" + records.name)
                runs = records / "contributions/runs"
                args = [*flags, "--tracking", "--reviewers"]
                skills = workspace / ".github/skills"
                self.setup_cli(*args, "--dry-run")
                self.setup_cli(*args, "--verify", success=False)
                self.assertFalse(skills.exists())
                self.assertFalse(runs.exists())
                self.setup_cli(*args)
                self.setup_cli(*args, "--verify")
                self.assertNotIn("created:", self.setup_cli(*args).stdout)
                adapters = list(skills.glob("*/SKILL.md"))
                self.assertEqual(len(adapters), 7 if flags else 1)
                for adapter in adapters:
                    text = adapter.read_text()
                    target = unquote(re.search(r"\]\((.*?)\)", text)[1])
                    self.assertEqual((adapter.parent / target).resolve(),
                                     self.root.resolve() / ".github/prompts" / (adapter.parent.name + ".prompt.md"))
                self.assertIn("Stop at Checkpoint A", (skills / "ai-contrib-plan/SKILL.md").read_text())
                hooks = json.loads((workspace / ".github/hooks/drupal-activity.json").read_text())["hooks"]
                for i, (event, fields) in enumerate([
                    ("userPromptSubmitted", {"prompt": "/ai-contrib-plan private-text"}),
                    ("postToolUse", {"toolName": "view", "toolArgs": "private-text"}),
                    ("postToolUseFailure", {"toolName": "bash", "toolArgs": {}, "error": "private-error"}),
                    ("agentStop", {}),
                ]):
                    payload = dict(fields, sessionId="private-session", timestamp=1770000000000 + i)
                    subprocess.run(["bash", "-c", hooks[event][0]["bash"]], input=json.dumps(payload),
                                   cwd=workspace / hooks[event][0]["cwd"], env=self.env, text=True, check=True)
                record, = runs.glob("*/*.json")
                self.assertNotIn("private-", record.read_text())
                self.assertEqual(json.loads(record.read_text())["skill"], "ai-contrib-plan")
                self.assertEqual(json.loads(record.read_text())["tool_calls"], {"view": 1, "bash": 1})
        roles = reviewers.load(self.root)
        self.assertFalse(reviewers.resolve(roles, {"client"})[1])
        self.assertIn("final-adversarial", reviewers.resolve(roles, set())[1])

    def test_tracking_requires_consistent_persistent_location(self):
        self.env["CONTRIB_DATA_DIR"] = "../private"
        self.assertIn(".contrib-data-dir", self.setup_cli("--tracking", success=False).stderr)
        (self.root / ".contrib-data-dir").write_text("../private")
        self.env["CONTRIB_DATA_DIR"] = "../other"
        (self.parent / "other/contributions").mkdir(parents=True)
        self.assertIn("disagree", self.setup_cli("--tracking", success=False).stderr)
        self.assertFalse((self.root / ".github/hooks").exists())

    def test_hook_warns_without_blocking_or_disclosing_input(self):
        for directory in ("../missing", "../private"):
            with self.subTest(directory=directory):
                (self.root / ".contrib-data-dir").write_text(directory)
                result = subprocess.run([sys.executable, "-B", "scripts/contrib/copilot_runlog.py", "prompt"],
                                        cwd=self.root, env=self.env, input="private-input", capture_output=True,
                                        text=True, check=True)
                self.assertEqual(len(result.stderr.splitlines()), 1)
                self.assertIn("Copilot activity skipped:", result.stderr)
                self.assertNotIn("private-input", result.stderr)
                self.assertFalse((self.records / "runs").exists())

    def test_defaults_and_conflicts(self):
        agents = self.parent / "AGENTS.md"
        agents.write_text("existing")
        self.setup_cli("--parent", "--tracking", success=False)
        self.assertFalse((self.parent / ".github").exists())
        roster = self.root / "REVIEWERS.local.md"
        roster.write_text("custom")
        self.setup_cli("--parent", "--reviewers", success=False)
        self.assertFalse((self.parent / ".github").exists())
        self.setup_cli("--parent")
        self.assertEqual(agents.read_text(), "existing")
        self.assertEqual(roster.read_text(), "custom")
        self.assertFalse((self.parent / ".github/hooks").exists())
        plan = self.parent / ".github/skills/ai-contrib-plan/SKILL.md"
        plan.write_text("custom")
        self.setup_cli("--parent", success=False)
        self.assertEqual(plan.read_text(), "custom")

    def test_linked_destination(self):
        (self.parent / ".github").symlink_to(self.records, target_is_directory=True)
        self.setup_cli("--parent", success=False)
        self.assertEqual(list(self.records.iterdir()), [])

    def test_existing_hook_blocks_install(self):
        (self.root / ".contrib-data-dir").write_text("../private")
        hook = self.parent / ".github/hooks/drupal-activity.json"
        hook.parent.mkdir(parents=True)
        hook.write_text('{"hooks": {}}')
        self.setup_cli("--parent", "--tracking", success=False)
        self.assertFalse((self.parent / ".github/skills").exists())
        self.assertEqual(hook.read_text(), '{"hooks": {}}')


if __name__ == "__main__":
    unittest.main()
