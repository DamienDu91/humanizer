"""French scoring and package-isolation tests.

Run with: python3 -m unittest discover -s tests
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = json.loads((ROOT / "tests" / "fixtures-fr.json").read_text(encoding="utf-8"))
HOOK = ROOT / "scripts" / "humanizer-hook.py"

_spec = importlib.util.spec_from_file_location("humanizer_lint_fr", ROOT / "scripts" / "humanizer-lint.py")
lint_module = importlib.util.module_from_spec(_spec)
sys.modules["humanizer_lint_fr"] = lint_module
_spec.loader.exec_module(lint_module)
lint = lint_module.lint


def run_hook(event: dict, env: dict | None = None) -> subprocess.CompletedProcess:
    full_env = {k: v for k, v in os.environ.items() if k != "HUMANIZER_HOOK"}
    full_env.update(CLAUDE_PLUGIN_DATA=tempfile.gettempdir(), **(env or {}))
    return subprocess.run([sys.executable, str(HOOK)], input=json.dumps(event),
                          capture_output=True, text=True, env=full_env, timeout=10)


class FrenchFixtures(unittest.TestCase):
    def test_ai_passages_are_flagged(self):
        for key in ("ai", "holdout_ai"):
            for text in FIXTURES[key]:
                with self.subTest(key=key, text=text[:50]):
                    self.assertTrue(lint(text)["flagged"], lint(text))

    def test_human_passages_pass(self):
        for key in ("human", "holdout_human"):
            for text in FIXTURES[key]:
                with self.subTest(key=key, text=text[:50]):
                    self.assertFalse(lint(text)["flagged"], lint(text)["findings"][:5])

    def test_fixtures_are_detected_as_french(self):
        for text in FIXTURES["ai"] + FIXTURES["human"]:
            with self.subTest(text=text[:40]):
                self.assertEqual(lint(text)["language"], "fr")


class FrenchRules(unittest.TestCase):
    def test_paired_dashes_are_allowed_in_french(self):
        text = "Le site — refait en 2024 — tourne sur Adobe Commerce. Nous avons migré le catalogue — 4 200 références — sans coupure."
        self.assertEqual(lint(text)["hard_tells"], [])
        self.assertFalse(lint(text)["flagged"])

    def test_dashes_still_flagged_in_english(self):
        self.assertTrue(lint("The site — rebuilt in 2024 — runs on Adobe Commerce. We moved the catalog without downtime and kept every price.")["flagged"])

    def test_crowded_incises_are_scored(self):
        text = "Le projet — lancé en mars — avance. Le budget — validé hier — tient. L'équipe — réduite — suit. La date — fixée — reste. Le test — long — passe."
        self.assertGreater(lint(text)["features"]["dashes"], 0)

    def test_numeric_correction_is_not_a_fake_contrast(self):
        for text in ("Ce n'est pas 10 %, mais 15 %.", "Ce n'est pas mardi, c'est le 12 décembre."):
            with self.subTest(text=text):
                self.assertNotIn("§1", lint(text)["hard_tells"])

    def test_fake_contrast_is_hard(self):
        self.assertIn("§1", lint("Ce n'est pas un outil, c'est un partenaire de croissance.")["hard_tells"])

    def test_domain_vocabulary_and_uncertainty_pass(self):
        for text in ("Le pipeline CRM contient 42 leads.", "Le traitement pourrait réduire les délais."):
            with self.subTest(text=text):
                self.assertFalse(lint(text)["flagged"])

    def test_pattern_named_in_quotes_or_after_such_as_passes(self):
        self.assertFalse(lint("Les expressions « dans un monde où » et « c'est là que tout se joue » reviennent souvent dans les brouillons de la semaine.")["flagged"])
        self.assertFalse(lint("Les tournures telles que levier, enjeu ou écosystème reviennent trop souvent dans les rapports du trimestre dernier chez nous.")["flagged"])

    def test_chatbot_residue_is_hard(self):
        self.assertIn("§22", lint("Bien sûr ! Voici la version demandée.")["hard_tells"])

    def test_french_hook_blocks_ai_prose_write_and_allows_human(self):
        ai = run_hook({"hook_event_name": "PreToolUse", "tool_input": {
            "file_path": "a.md", "content": FIXTURES["ai"][0]}})
        human = run_hook({"hook_event_name": "PreToolUse", "tool_input": {
            "file_path": "a.md", "content": FIXTURES["human"][1]}})
        self.assertEqual(ai.returncode, 2)
        self.assertEqual(human.returncode, 0)

    def test_hook_context_mentions_french_incise_rule(self):
        out = run_hook({"hook_event_name": "SessionStart", "session_id": "fr-test"})
        self.assertEqual(out.returncode, 0)
        self.assertIn("incise", json.loads(out.stdout)["hookSpecificOutput"]["additionalContext"])


class PackageIsolation(unittest.TestCase):
    """Claude Code hooks must not reach the ChatGPT package, and nothing else may drift."""

    def test_mirrors_are_identical(self):
        self.assertEqual((ROOT / "SKILL.md").read_bytes(), (ROOT / "skills/humanizer-fr/SKILL.md").read_bytes())
        self.assertEqual((ROOT / "references/exemples-fr.md").read_bytes(),
                         (ROOT / "skills/humanizer-fr/references/exemples-fr.md").read_bytes())

    def test_chatgpt_section_and_no_hooks_claim_preserved(self):
        text = (ROOT / "skills/humanizer-fr/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("## ChatGPT pre-delivery review (when this skill is active)", text)
        self.assertIn("Do not simulate Claude Code hooks", text)
        self.assertNotIn("humanizer-hook.py", text)

    def test_french_rules_and_categories_unchanged(self):
        text = (ROOT / "skills/humanizer-fr/SKILL.md").read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r"^### FR\d+\.", text, re.M)), 18)
        generic = text.split("## Generic English patterns from upstream Humanizer", 1)[1].split("## What not to change", 1)[0]
        self.assertEqual(len(re.findall(r"^\d+\.", generic, re.M)), 26)

    def test_no_invention_rule_survives(self):
        text = (ROOT / "skills/humanizer-fr/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("deliberately not adopted", text)

    def test_versions_are_aligned(self):
        versions = {json.loads((ROOT / f).read_text(encoding="utf-8"))["version"]
                    for f in ("plugin.json", ".codex-plugin/plugin.json", ".claude-plugin/plugin.json")}
        self.assertEqual(len(versions), 1, versions)

    def test_chatgpt_manifests_have_no_hooks(self):
        for f in ("plugin.json", ".codex-plugin/plugin.json"):
            self.assertNotIn("hooks", (ROOT / f).read_text(encoding="utf-8").lower().replace("no native chatgpt hooks", "").replace("claude code hooks ship separately", ""))

    def test_release_archives_exclude_claude_code_files(self):
        subprocess.run([sys.executable, str(ROOT / "scripts" / "build_release.py")], check=True, capture_output=True)
        for archive in (ROOT / "dist").glob("humanizer-fr-*.zip"):
            names = zipfile.ZipFile(archive).namelist()
            self.assertFalse([n for n in names if n.startswith(("hooks/", "scripts/", ".claude-plugin/")) or n.endswith(".py")], archive.name)

    def test_chatgpt_test_cases_present(self):
        self.assertTrue((ROOT / "tests" / "chatgpt-pre-delivery-review.md").exists())
        ids = [json.loads(l)["id"] for l in (ROOT / "tests" / "test-cases.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
        self.assertTrue({"FR-05", "SEC-01", "INF-01", "FR-07"} <= set(ids))


if __name__ == "__main__":
    unittest.main()
