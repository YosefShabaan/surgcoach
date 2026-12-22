"""Check the public planning files and workspace skills without dataset access."""

import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
SKILLS = ROOT / ".agents" / "skills"
TASKS = {f"{group}{n}" for group in ("S5", "R1", "K0", "M0", "X0") for n in range(1, 6)}


def read(path):
    return path.read_text(encoding="utf-8")


def documents():
    yield from (ROOT / name for name in ("AGENTS.md", "README.md", "CONTRIBUTING.md"))
    yield from DOCS.glob("*.md")
    yield from SKILLS.glob("*/SKILL.md")
    yield ROOT / ".github" / "pull_request_template.md"


class ProjectSetupTests(unittest.TestCase):
    def test_issue_register(self):
        rows = [row.split("|") for row in read(DOCS / "DATA_PLAN.md").splitlines()
                if re.match(r"^\| \[[SRKMX]\d\d #", row)]
        seen, issues = set(), set()
        for row in rows:
            match = re.fullmatch(
                r"\[([SRKMX]\d\d) #(\d+)\]\(https://github\.com/YosefShabaan/surgcoach/issues/(\d+)\)",
                row[1].strip(),
            )
            self.assertIsNotNone(match, row)
            task, number, target = match.groups()
            self.assertEqual(number, target)
            self.assertNotIn(number, issues)
            self.assertNotIn(task, seen)
            dependencies = row[4].strip()
            if dependencies != "None":
                self.assertTrue(set(dependencies.split(", ")) <= seen, task)
            seen.add(task)
            issues.add(number)
        self.assertEqual(TASKS, seen)

    def test_skill_discovery(self):
        required = set("surgcoach-context data-audit leakage-check causality-check "
                       "dataset-validation experiment-review pr-review update-status session-handoff".split())
        for name in required:
            path = SKILLS / name / "SKILL.md"
            header, fields, body = read(path).split("---", 2)
            self.assertFalse(header.strip())
            metadata = dict(line.split(": ", 1) for line in fields.strip().splitlines())
            self.assertEqual(name, metadata["name"])
            self.assertGreater(len(json.loads(metadata["description"])), 20)
            self.assertIn(f"/{name}/SKILL.md", read(DOCS / "ANTIGRAVITY.md"))
            self.assertTrue(body.strip())

    def test_relative_document_links(self):
        for path in documents():
            for dest in re.findall(r"\]\(([^)\s]+)\)", read(path)):
                target = dest.split("#", 1)[0]
                if not target or "://" in target:
                    continue
                resolved = (path.parent / target).resolve()
                self.assertTrue(resolved.is_relative_to(ROOT.resolve()) and resolved.exists(), (path, dest))

    def test_public_document_boundary(self):
        private = re.compile(
            r"drive\.google\.com|docs\.google\.com|colab\.research\.google\.com|"
            r"chatgpt\.com/library|libfile_|/workspace/scratch/|/mnt/data/|"
            r"github_pat_[A-Za-z0-9_]{20,}|ghp_[A-Za-z0-9]{30,}", re.I
        )
        for path in documents():
            self.assertIsNone(private.search(read(path)), str(path.relative_to(ROOT)))

    def test_parent_task_map(self):
        rows = re.findall(r"^\| (G[0-4]) \| ([A-Z]\d\d[a-z]?) \|",
                          read(DOCS / "MASTER_PLAN.md"), re.M)
        self.assertEqual(36, len({task for _, task in rows}))
        self.assertEqual([13, 5, 10, 6, 2],
                         [sum(gate == f"G{i}" for gate, _ in rows) for i in range(5)])


if __name__ == "__main__":
    unittest.main()
