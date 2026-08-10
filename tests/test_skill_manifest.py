from __future__ import annotations

import unittest
from pathlib import Path


class SkillManifestTests(unittest.TestCase):
    def test_skill_has_minimal_valid_frontmatter_and_ui_metadata(self):
        root = Path(__file__).resolve().parents[1]
        frontmatter = (root / "SKILL.md").read_text(encoding="utf-8").split("---", 2)[1]
        self.assertIn("name: nvidia-api-lifecycle-guard", frontmatter)
        self.assertIn("description:", frontmatter)
        ui = (root / "agents" / "openai.yaml").read_text(encoding="utf-8")
        self.assertIn('display_name: "NVIDIA API Lifecycle Guard"', ui)
        self.assertIn("$nvidia-api-lifecycle-guard", ui)


if __name__ == "__main__":
    unittest.main()
