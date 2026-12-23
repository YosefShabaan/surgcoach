"""Check the public planning files and workspace skills without dataset access."""

import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
SKILLS = ROOT / ".agents" / "skills"
TASKS = {
    f"{group}{n}"
    for group, last in {"S5": 5, "R1": 5, "K0": 5, "M0": 8, "X0": 9}.items()
    for n in range(1, last + 1)
}


def read(path):
    return path.read_text(encoding="utf-8")


def documents():
    yield from (ROOT / name for name in ("AGENTS.md", "README.md", "CONTRIBUTING.md",
                                  "CLAUDE.md", "CURRENT_TASK.md", "SESSION_HANDOFF.md"))
    yield from DOCS.rglob("*.md")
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

    def test_source_guides(self):
        guides = DOCS / "datasets"
        plan = read(DOCS / "DATA_PLAN.md")
        expected = set(("01_Cholec80 02_CholecT50 03_CVS 04_CrossCholeAct 05_CholeCANE "
                        "06_Cholec80_VQA 07_SSG_VQA 08_CholecInstanceSeg 09_SLAM "
                        "10_SurgViVQA DATA_INTEGRATION").split())
        linked = set(re.findall(r"\]\(datasets/([\w]+)\.md\)", plan))
        self.assertTrue(expected <= linked)
        pattern = r"\[([SRKMX]\d\d) #(\d+)\]\(https://github\.com/YosefShabaan/surgcoach/issues/(\d+)\)"
        register = set(re.findall(pattern, plan))
        covered = set()
        for stem in expected:
            guide = read(guides / (stem + ".md"))
            for section in ("Inputs and evidence", "Completed checks", "Cleaning decisions and open risks",
                            "Remaining work and dependencies", "Validation and definition of done"):
                self.assertIn("## " + section, guide, stem)
            for label in ("**Release decision**", "**Next action**"):
                self.assertIn(label, guide, stem)
            links = set(re.findall(pattern, guide))
            self.assertTrue(links and links <= register, stem)
            covered.update(task for task, _, _ in links)
        self.assertEqual(TASKS, covered)

    def test_dependency_boundaries(self):
        rows = [line.split("|") for line in read(DOCS / "DATA_PLAN.md").splitlines()
                if re.match(r"^\| \[[SRKMX]\d\d #", line)]
        dependencies = {row[1].strip()[1:4]: set(row[4].strip().split(", ")) - {"None"}
                        for row in rows}
        v1 = {key for key in TASKS if key[0] in "SRK"}
        self.assertEqual(15, len(v1))
        for task in v1:
            self.assertTrue(dependencies[task] <= v1, task)
        self.assertIn("M07", dependencies["M05"])
        self.assertIn("X06", dependencies["X03"])

    def test_inventory_denominators(self):
        guides = DOCS / "datasets"
        for file, terms in (("01_Cholec80.md", ["80/80", "4,612,530"]),
                            ("07_SSG_VQA.md", ["1,004,907", "2,780", f"{1004907 - 2780:,}"])):
            for term in terms:
                self.assertIn(term, read(guides / file))
                self.assertIn(term, read(DOCS / "DATA_PLAN.md"))

    def test_session_continuity(self):
        names = ["AGENTS.md", "CURRENT_TASK.md", "SESSION_HANDOFF.md"]
        imports = re.findall(r"^@(\S+)$", read(ROOT / "CLAUDE.md"), re.M)
        self.assertEqual(imports, names)
        rules, task, handoff = (read(ROOT / name) for name in names)
        for name in names[1:]:
            self.assertIn(f"]({name})", rules)
        for name in ("surgcoach-context", "session-handoff", "update-status"):
            guide = read(SKILLS / name / "SKILL.md")
            for path in names[1:]:
                self.assertIn(path, guide)
        active = r"^\*\*Active task\*\* · ([^·\n]+)"
        task_ids = re.findall(active, task, re.M)
        self.assertEqual(len(task_ids), 1)
        self.assertEqual(task_ids, re.findall(active, handoff, re.M))
        key = task_ids[0].strip()
        if key.startswith("["):
            self.assertIn(key, read(DOCS / "DATA_PLAN.md"))
        else:
            self.assertIn(f"| {key} |", read(DOCS / "MASTER_PLAN.md"))
        for heading in ("Next action", "Boundaries"):
            self.assertIn(f"## {heading}\n", task)
        for heading in ("Scope", "Verified results", "Reported only", "Blockers",
                        "Decisions and pending work", "Next command"):
            self.assertIn(f"## {heading}\n", handoff)

    def test_skill_discovery(self):
        required = set("surgcoach-context data-audit leakage-check causality-check "
                       "dataset-validation experiment-review pr-review update-status session-handoff "
                       "autonomous-execution research-first blocker-resolution decision-analysis "
                       "parallel-execution".split())
        for name in required:
            path = SKILLS / name / "SKILL.md"
            header, fields, body = read(path).split("---", 2)
            self.assertFalse(header.strip())
            metadata = dict(line.split(": ", 1) for line in fields.strip().splitlines())
            self.assertEqual(name, metadata["name"])
            self.assertGreater(len(json.loads(metadata["description"])), 20)
            self.assertIn(f"/{name}/SKILL.md", read(DOCS / "ANTIGRAVITY.md"))
            self.assertTrue(body.strip())

        guide = read(DOCS / "ANTIGRAVITY.md")
        prompt = guide.split("## First prompt\n", 1)[1].split("```text\n", 1)[1].split("```", 1)[0]
        self.assertTrue(prompt.startswith("/surgcoach-context "))
        self.assertIn("python -B tests/test_project_setup.py", prompt)
        self.assertIn("python -B -m pytest tests/", prompt)
        for target in re.findall(r"(?:docs/[\w/]+|AGENTS)\.md", prompt):
            self.assertTrue((ROOT / target).is_file(), target)

    def test_policy_and_research_extensions(self):
        decision_policy = read(DOCS / "DECISION_POLICY.md")
        for category in ("Category A", "Category B", "Category C", "Category D"):
            self.assertIn(category, decision_policy)
        self.assertIn("Yosef", decision_policy)

        research_protocol = read(DOCS / "RESEARCH_PROTOCOL.md")
        self.assertIn("10.1038/s41597-023-02073-7", research_protocol)
        self.assertIn("10.6084/m9.figshare.22183885", research_protocol)

        agents = read(ROOT / "AGENTS.md")
        self.assertIn("docs/DECISION_POLICY.md", agents)
        self.assertIn("docs/RESEARCH_PROTOCOL.md", agents)

    def test_execution_policy(self):
        policy = read(DOCS / "AUTONOMOUS_EXECUTION.md")
        register = read(DOCS / "BLOCKER_REGISTER.md")
        states = set(re.findall(r"^\| ([A-Z_]{5,}) \|", policy, re.M))
        self.assertEqual(9, len(states))
        used = set(re.findall(r"\b(?:WAITING_FOR|BLOCKED_BY)_[A-Z_]+|\bRESEARCH_REQUIRED\b", register))
        self.assertTrue(used and used <= states)
        self.assertEqual(TASKS, set(re.findall(r"\b[SRKMX]\d\d\b", register)) & TASKS)
        for name in ("AGENTS.md", "CLAUDE.md", "CURRENT_TASK.md", "CONTRIBUTING.md"):
            self.assertIn("docs/AUTONOMOUS_EXECUTION.md", read(ROOT / name))
        self.assertIn("docs/BLOCKER_REGISTER.md", read(ROOT / "AGENTS.md"))

    def test_continuous_data_work(self):
        policy = read(DOCS / "AUTONOMOUS_EXECUTION.md")
        self.assertIn("RESEARCH_REQUIRED", policy.split("## Task states")[0])
        self.assertIn("BLOCKER_REGISTER.md", policy.split("## Task states")[0])
        for path in (ROOT / "AGENTS.md", ROOT / "CLAUDE.md", ROOT / "README.md",
                     DOCS / "ANTIGRAVITY.md", DOCS / "AUTONOMOUS_EXECUTION.md"):
            with self.subTest(path=path.name):
                self.assertNotRegex(read(path), r"(?i)session limits|three tasks per session|two open unreviewed PRs")

    def test_relative_document_links(self):
        for path in documents():
            for dest in re.findall(r"\]\(([^)\s]+)\)", read(path)):
                target = dest.split("#", 1)[0]
                if not target or "://" in target:
                    continue
                resolved = (path.parent / target).resolve()
                self.assertTrue(resolved.is_relative_to(ROOT.resolve()) and resolved.exists(), (path, dest))
                if resolved == DOCS / "ANTIGRAVITY.md" and "#" in dest:
                    headings = re.findall(r"^#{1,6} ([A-Za-z0-9 ]+)$", read(resolved), re.M)
                    self.assertIn(dest.split("#", 1)[1],
                                  {title.lower().replace(" ", "-") for title in headings}, (path, dest))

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
