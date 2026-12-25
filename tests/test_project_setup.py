"""The public pages and agent checklists stay consistent. Needs no data."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
SKILLS = ROOT / ".agents" / "skills"
TASKS = {f"{group}{n}" for group, last in {"S5": 5, "R1": 5, "K0": 5, "M0": 8, "X0": 9}.items() for n in range(1, last + 1)}
ISSUE = r"\[([SRKMX]\d\d) #(\d+)\]\(https://github\.com/YosefShabaan/surgcoach/issues/(\d+)\)"
PAGES = sorted([*ROOT.glob("*.md"), *DOCS.rglob("*.md"), *SKILLS.glob("*/SKILL.md"), *ROOT.glob("manifests/**/*.md"), *ROOT.glob(".github/*.md")])
LIVE = [p for p in PAGES if DOCS / "archive" not in p.parents]
GUIDES = ("01_Cholec80 02_CholecT50 03_CVS 04_CrossCholeAct 05_CholeCANE 06_Cholec80_VQA 07_SSG_VQA "
          "08_CholecInstanceSeg 09_SLAM 10_SurgViVQA DATA_INTEGRATION").split()


def read(path):
    return path.read_text(encoding="utf-8")


def register():
    """Task, issue number and dependencies, in the order of the page."""
    rows = [line.split("|") for line in read(DOCS / "DATA_PLAN.md").splitlines() if re.match(r"^\| \[[SRKMX]\d\d #", line)]
    result = []
    for row in rows:
        task, number, target = re.fullmatch(ISSUE, row[1].strip()).groups()
        assert number == target and row[5].strip(), row  # Every task has a state.
        result.append((task, number, set(row[4].strip().split(", ")) - {"None"}))
    return result


def anchors(path):
    """GitHub's link names for the headings of a page."""
    names = set()
    for title in re.findall(r"^#{1,6} (.+)$", read(path), re.M):
        title = re.sub(r"\]\([^)]*\)", "]", title)
        names.add(re.sub(r"[^\w\- ]", "", title.strip().lower()).replace(" ", "-"))
    return names


def test_register_is_complete_and_in_order():
    seen, issues = set(), set()
    for task, number, needs in register():
        assert task not in seen and number not in issues and needs <= seen, task
        seen.add(task)
        issues.add(number)
    assert seen == TASKS


def test_v1_never_waits_for_v2_or_v3():
    needs = {task: depends for task, _, depends in register()}
    v1 = {t for t in TASKS if t[0] in "SRK"}
    assert len(v1) == 15 and all(needs[t] <= v1 for t in v1)
    assert "M07" in needs["M05"] and "X06" in needs["X03"]


def test_source_guides_cover_every_task():
    plan, listed, covered = read(DOCS / "DATA_PLAN.md"), {(t, n) for t, n, _ in register()}, set()
    for stem in GUIDES:
        assert f"](datasets/{stem}.md)" in plan
        guide = read(DOCS / "datasets" / f"{stem}.md")
        for section in ("Inputs and evidence", "Completed checks", "Cleaning decisions and open risks",
                        "Remaining work and dependencies", "Validation and definition of done"):
            assert "## " + section in guide, stem
        assert "**Release decision**" in guide and "**Next action**" in guide, stem
        links = {(t, n) for t, n, target in re.findall(ISSUE, guide) if n == target}
        assert links and links <= listed, stem
        covered |= {t for t, _ in links}
    assert covered == TASKS


def test_inventory_totals_agree():
    for file, terms in (("01_Cholec80.md", ["80/80", "4,612,530"]), ("07_SSG_VQA.md", ["1,004,907", "2,780", f"{1004907 - 2780:,}"])):
        for term in terms:
            assert term in read(DOCS / "datasets" / file) and term in read(DOCS / "DATA_PLAN.md")


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.relative_to(ROOT).as_posix())
def test_links_work_and_nothing_private_is_public(page):
    text = read(page)
    for dest in re.findall(r"\]\(([^)\s]+)\)", text):
        if "://" in dest:
            continue
        name, _, anchor = dest.partition("#")
        target = (page.parent / name).resolve() if name else page
        assert target.is_relative_to(ROOT) and target.exists(), dest
        if anchor and target.suffix == ".md" and page in LIVE:
            assert anchor in anchors(target), dest
    assert not re.search(r"drive\.google\.com|docs\.google\.com|colab\.research\.google\.com|chatgpt\.com/library|libfile_|"
                         r"/workspace/scratch/|/mnt/data/|/home/|github_pat_\w{20,}|ghp_\w{30,}", text, re.I)


def test_live_pages_name_only_files_that_exist():
    missing = []
    for page in LIVE:
        assert not re.search(r"@\w+@", read(page)), page.name  # A value that nobody filled in.
        for name in re.findall(r"`((?:src|scripts|notebooks|configs|tests|manifests|docs)/[\w./-]+\.\w+)`", read(page)):
            private = name.startswith("manifests/") and name.endswith(".csv")
            if not private and not (ROOT / name).exists():
                missing.append((page.name, name))
        for module in re.findall(r"`surgcoach\.([\w.]+?)`", read(page)):
            parts = module.split(".")
            assert any((ROOT / "src/surgcoach" / "/".join(parts[:n])).with_suffix(".py").exists() for n in range(1, len(parts) + 1)), module
    assert missing == []


def test_there_is_one_status_page():
    names = {p.name for p in LIVE}
    assert "PROJECT_STATUS.md" in names
    assert not {n for n in names if re.search(r"STATE|STATUS|HANDOFF|CURRENT|SPRINT|BLOCKER|READINESS", n)} - {"PROJECT_STATUS.md"}
    assert re.findall(r"^@(\S+)$", read(ROOT / "CLAUDE.md"), re.M) == ["AGENTS.md", "docs/PROJECT_STATUS.md"]
    for page in ("AGENTS.md", "README.md"):
        assert "](docs/PROJECT_STATUS.md)" in read(ROOT / page)


def test_the_rules_keep_every_safeguard():
    rules = read(ROOT / "AGENTS.md")
    for term in ("read-only", "splits_v1.json", "video15, video37", "VID56", "EXPOSURE_LOG.md", "OD-02", "masked", "Never flip images left to right",
                 "Only the project lead activates labels or starts training", "This repository is public", "Merge, close or delete"):
        assert term in rules, term
    decisions = read(DOCS / "DECISIONS.md")
    assert [n for n in range(1, 15) if f"D{n:02d}" not in decisions] == []


def test_agent_checklists_are_valid():
    found = {p.parent.name for p in SKILLS.glob("*/SKILL.md")}
    assert found == {"surgcoach-context", "session-handoff", "leakage-check", "dataset-validation", "pr-review"}
    for name in found:
        header, fields, body = read(SKILLS / name / "SKILL.md").split("---", 2)
        meta = dict(line.split(": ", 1) for line in fields.strip().splitlines())
        assert not header.strip() and meta["name"] == name and len(json.loads(meta["description"])) > 20 and body.strip()


def test_notebooks_are_clean_and_public():
    books = sorted((ROOT / "notebooks").glob("*.ipynb"))
    assert [b.stem for b in books] == ["colab_build_v1_release", "colab_v2_task_check", "use_data_release"]
    for book in books:
        cells = json.loads(read(book))["cells"]
        assert not any(c.get("outputs") for c in cells), book.name
        source = "\n".join("".join(c["source"]) for c in cells)
        assert "drive.google.com" not in source
        assert "rmtree" not in source and "rm -rf" not in source, book.name  # A notebook never deletes someone's work.
        for name in re.findall(r"scripts/[\w/]+\.py", source):
            assert (ROOT / name).exists(), (book.name, name)


def revisions():
    found = {b.name: re.findall(r"CODE_REV = '([^']*)'", "".join("".join(c["source"]) for c in json.loads(read(b))["cells"]))
             for b in (ROOT / "notebooks").glob("*.ipynb")}
    found["README.md"] = re.findall(r"git fetch -q origin (\S+)", read(ROOT / "README.md"))
    found["DECISIONS.md"] = re.findall(r"\| Code \| Revision `([^`]*)`", read(DOCS / "DECISIONS.md"))
    return found


def test_every_entry_point_uses_one_fixed_revision():
    found = revisions()
    assert len(found) == 5 and all(len(v) == 1 for v in found.values()), found
    (revision,) = {v[0] for v in found.values()}
    assert re.fullmatch(r"[0-9a-f]{40}", revision), "Not a branch or a short name"


def test_the_notebook_keeps_changes_and_runs_again(tmp_path):
    if subprocess.run(["git", "rev-parse", "--git-dir"], cwd=ROOT, capture_output=True).returncode:
        pytest.skip("Needs a Git checkout")
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    for book in sorted((ROOT / "notebooks").glob("*.ipynb")):
        (cell,) = ["".join(c["source"]) for c in json.loads(read(book))["cells"] if "CODE_REV = " in "".join(c["source"])]
        start, stop = cell.index("CODE = f'"), cell.index("then run this cell again.'") + len("then run this cell again.'")
        base = tmp_path / book.stem
        base.mkdir()
        text = cell[start:stop].replace("/content", base.as_posix()).replace("https://github.com/YosefShabaan/surgcoach", ROOT.as_posix())

        def run():
            exec(text, {"CODE_REV": head, "os": os, "subprocess": subprocess, "tempfile": tempfile})
        run()
        run()
        assert [p.name for p in base.iterdir()] == [f"surgcoach-{head[:7]}"]
        mine = base / f"surgcoach-{head[:7]}" / "README.md"
        mine.write_text("my work")
        with pytest.raises(AssertionError, match="Move it away"):
            run()
        assert mine.read_text() == "my work"
