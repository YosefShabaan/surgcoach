"""Unit tests for scripts/verify_reproducibility.py (stdlib unittest + pytest compatible)."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from scripts.verify_reproducibility import (
    EXPECTED_SPLITS_V1_SHA256,
    TRUSTED_DIGESTS_PATH,
    sha256_file,
    verify_public_manifests,
    verify_restricted_digests,
    verify_synthetic_determinism,
)

ROOT = Path(__file__).resolve().parents[1]
VERIFIER_SCRIPT = ROOT / "scripts" / "verify_reproducibility.py"


def trust(inputs: list, outputs: list) -> dict[str, dict[str, str]]:
    return {"pinned_inputs": {r["name"]: r["sha256"] for r in inputs},
            "release_outputs": {r["name"]: r["sha256"] for r in outputs}}


class VerifyReproducibilityTests(unittest.TestCase):
    def test_public_manifests_pass_on_repo(self) -> None:
        result = verify_public_manifests(ROOT)
        self.assertEqual("PASS", result["status"], result["errors"])
        self.assertEqual(EXPECTED_SPLITS_V1_SHA256, result["splits_v1_sha256"])
        self.assertEqual("PASS", result["checks"]["splits_v1"]["status"])
        self.assertEqual("PASS", result["checks"]["v1_summary"]["status"])
        self.assertEqual("PASS", result["checks"]["v2_summary"]["status"])
        self.assertEqual(
            "NOT_PRESENT_IN_PUBLIC_GIT",
            result["checks"]["v1_summary"]["manifest_csv_status"],
        )
        self.assertEqual(
            "NOT_PRESENT_IN_PUBLIC_GIT",
            result["checks"]["v2_summary"]["manifest_csv_status"],
        )
        self.assertEqual(572, result["checks"]["v1_summary"]["cvs_audit_total"])
        self.assertEqual(252389, result["checks"]["v2_summary"]["total_rows"])
        self.assertEqual(115, result["checks"]["v2_summary"]["total_surgeries"])

    def test_public_manifests_detects_tampered_split_or_counts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_root = Path(tmp)
            shutil.copytree(ROOT / "manifests", fake_root / "manifests")

            # Tamper splits_v1.json (swap one video between train and val)
            splits_path = fake_root / "manifests" / "v1.0" / "splits_v1.json"
            splits_data = json.loads(splits_path.read_text(encoding="utf-8"))
            v_train = splits_data["train"].pop()
            v_val = splits_data["val"].pop()
            splits_data["train"].append(v_val)
            splits_data["val"].append(v_train)
            splits_path.write_text(json.dumps(splits_data, indent=2), encoding="utf-8")

            # Tamper summary_v2.json total_rows
            v2_summary_path = fake_root / "manifests" / "v2.0" / "summary_v2.json"
            v2_data = json.loads(v2_summary_path.read_text(encoding="utf-8"))
            v2_data["total_rows"] = 999999
            v2_summary_path.write_text(json.dumps(v2_data, indent=2), encoding="utf-8")

            result = verify_public_manifests(fake_root)
            self.assertEqual("FAIL", result["status"])
            self.assertIn("splits_v1.json:sha256", result["errors"])
            self.assertIn("summary.json:sha256.splits_v1.json", result["errors"])
            self.assertIn("summary_v2.json:v1_splits_sha256", result["errors"])
            self.assertIn("summary_v2.json:total_rows", result["errors"])

    def test_synthetic_determinism_v1_and_v2_bit_identical(self) -> None:
        result = verify_synthetic_determinism(seed=42, repo_root=ROOT)
        self.assertEqual("PASS", result["status"], result["errors"])
        self.assertTrue(result["raw_root_unchanged"])
        self.assertTrue(result["v1_bit_identical"])
        self.assertTrue(result["v2_bit_identical"])
        self.assertEqual(
            {"video15": 1, "video37": 1},
            result["v1_summary_checks"]["trimmed_trailing_phase_rows"],
        )
        self.assertEqual(1, result["v2_summary_checks"]["cholect50_vid56_quarantine_keys"])
        self.assertEqual(2, result["v2_summary_checks"]["cross_choleact_internal_gap_seconds"])

    def test_restricted_digests_not_run_vs_required(self) -> None:
        optional_res = verify_restricted_digests(None, require_restricted=False)
        self.assertEqual("NOT_RUN", optional_res["status"])
        self.assertEqual([], optional_res["errors"])

        required_res = verify_restricted_digests(None, require_restricted=True)
        self.assertEqual("FAIL", required_res["status"])
        self.assertIn("restricted_digest_spec_required", required_res["errors"])

    def test_restricted_digests_verifies_5_inputs_and_outputs_without_path_leak(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            inputs_dir = base / "secret_mount" / "raw_inputs"
            outputs_dir = base / "secret_mount" / "release_outputs"
            inputs_dir.mkdir(parents=True)
            outputs_dir.mkdir(parents=True)

            input_specs = []
            for idx in range(1, 6):
                p = inputs_dir / f"private_input_{idx}.bin"
                p.write_bytes(f"synthetic-input-payload-{idx}".encode("utf-8"))
                input_specs.append(
                    {
                        "name": f"pinned_input_{idx}",
                        "path": str(p),
                        "sha256": sha256_file(p),
                    }
                )

            output_names = (
                "v1_1_manifest_csv",
                "v1_1_summary_json",
                "v2_1_manifest_csv",
                "v2_1_summary_json",
            )
            output_specs = []
            output_paths: list[Path] = []
            for name in output_names:
                p = outputs_dir / f"{name}.dat"
                p.write_bytes(f"synthetic-output-{name}".encode("utf-8"))
                output_paths.append(p)
                output_specs.append(
                    {
                        "name": name,
                        "relpath": str(p.relative_to(base)),
                        "sha256": sha256_file(p),
                    }
                )

            spec_path = base / "digest_spec.json"
            spec_path.write_text(
                json.dumps(
                    {
                        "pinned_inputs": input_specs,
                        "release_outputs": output_specs,
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )

            trusted = trust(input_specs, output_specs)

            # 1. Exact match passes with zero raw path leakage
            pass_res = verify_restricted_digests(spec_path, require_restricted=True, trusted=trusted)
            self.assertEqual("PASS", pass_res["status"], pass_res["errors"])
            self.assertTrue(all(x["status"] == "MATCH" for x in pass_res["pinned_inputs"]))
            self.assertTrue(all(x["status"] == "MATCH" for x in pass_res["release_outputs"]))
            serialized_pass = json.dumps(pass_res)
            self.assertNotIn(str(base), serialized_pass)
            self.assertNotIn("secret_mount", serialized_pass)
            self.assertNotIn("private_input_1.bin", serialized_pass)

            # 2. 1-byte tamper detected cleanly without leaking paths
            target_tamper = Path(input_specs[0]["path"])
            target_tamper.write_bytes(b"X" + target_tamper.read_bytes()[1:])
            tamper_res = verify_restricted_digests(spec_path, require_restricted=True, trusted=trusted)
            self.assertEqual("FAIL", tamper_res["status"])
            self.assertEqual("MISMATCH", tamper_res["pinned_inputs"][0]["status"])
            self.assertNotIn(str(base), json.dumps(tamper_res))
            self.assertNotIn("secret_mount", json.dumps(tamper_res))

            # 3. Missing file detected cleanly without leaking paths
            output_paths[-1].unlink()
            missing_res = verify_restricted_digests(spec_path, require_restricted=True, trusted=trusted)
            self.assertEqual("FAIL", missing_res["status"])
            self.assertEqual("MISSING", missing_res["release_outputs"][-1]["status"])
            self.assertNotIn(str(base), json.dumps(missing_res))
            self.assertNotIn("secret_mount", json.dumps(missing_res))

    def test_incomplete_or_repeated_items_are_partial(self) -> None:
        outputs = ("v1_1_manifest_csv", "v1_1_summary_json", "v2_1_manifest_csv", "v2_1_summary_json")
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            rows = []
            for name in (*(f"input_{i}" for i in range(5)), *outputs):
                (base / name).write_bytes(name.encode())
                rows.append({"name": name, "relpath": name, "sha256": sha256_file(base / name)})
            (base / "copy").write_bytes(b"input_0")
            spec = base / "spec.json"

            def check(inputs: list, results: list) -> dict:
                spec.write_text(json.dumps({"pinned_inputs": inputs, "release_outputs": results}), encoding="utf-8")
                return verify_restricted_digests(spec, require_restricted=True, trusted=trust(rows[:5], rows[5:]))

            self.assertEqual("PASS", check(rows[:5], rows[5:])["status"])
            same_file = {**rows[0], "name": "input_4"}
            same_content = {**same_file, "relpath": "copy"}
            same_name = {**rows[4], "name": "input_0"}
            wrong_output = {**rows[8], "name": "another_output"}
            for inputs, results in (
                (rows[:1], []), (rows[:4], rows[5:]), (rows[:5], rows[5:8]), (rows[:5], [*rows[5:8], wrong_output]),
                ([*rows[:4], same_file], rows[5:]), ([*rows[:4], same_content], rows[5:]),
                ([*rows[:4], same_name], rows[5:]),
            ):
                result = check(inputs, results)
                self.assertEqual("PARTIAL", result["status"])
                self.assertTrue(result["completion_gaps"])
                self.assertEqual([], result["errors"])

    def test_only_the_trusted_files_complete_s51(self) -> None:
        names = json.loads(TRUSTED_DIGESTS_PATH.read_text(encoding="utf-8"))
        self.assertEqual((5, 4), (len(names["pinned_inputs"]), len(names["release_outputs"])))
        self.assertEqual(EXPECTED_SPLITS_V1_SHA256, names["pinned_inputs"]["splits_v1"])
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            sections: dict[str, list] = {}
            for section in ("pinned_inputs", "release_outputs"):
                sections[section] = []
                for name in names[section]:
                    (base / name).write_bytes(name.encode())
                    sections[section].append({"name": name, "relpath": name, "sha256": sha256_file(base / name)})
            spec = base / "spec.json"

            def check(trusted=None) -> dict:
                spec.write_text(json.dumps(sections), encoding="utf-8")
                return verify_restricted_digests(spec, require_restricted=True, trusted=trusted)

            # Right count and names, but the caller hashed other files.
            result = check()
            self.assertEqual("PARTIAL", result["status"])
            self.assertIn("pinned_inputs:not_the_trusted_file", result["completion_gaps"])
            own = trust(sections["pinned_inputs"], sections["release_outputs"])
            self.assertEqual("PASS", check(own)["status"])
            # A digest from storage metadata is recorded, but it does not complete S51.
            row = sections["pinned_inputs"][-1]
            sections["pinned_inputs"][-1] = {"name": row["name"], "metadata_sha256": row["sha256"]}
            result = check(own)
            self.assertEqual("PARTIAL", result["status"])
            self.assertEqual("METADATA_MATCH", result["pinned_inputs"][-1]["status"])
            sections["pinned_inputs"][-1]["metadata_sha256"] = "0" * 64
            self.assertEqual("FAIL", check(own)["status"])

    def test_cli_public_mode_honest_flags(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_json = Path(tmp) / "report.json"
            proc = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(VERIFIER_SCRIPT),
                    "--repo-root",
                    str(ROOT),
                    "--json-out",
                    str(out_json),
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(0, proc.returncode, proc.stdout + proc.stderr)
            report = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual("public_automated", report["verification_tier"])
            self.assertIs(report["external_operator_verified"], False)
            self.assertEqual("NOT_RUN", report["restricted_digests"]["status"])
            self.assertEqual("PASS", report["public_manifests"]["status"])
            self.assertEqual("PASS", report["synthetic_determinism"]["status"])
            self.assertEqual("PASS", report["project_setup"]["status"])

    def test_cli_blocks_overwriting_frozen_manifests(self) -> None:
        frozen_target = ROOT / "manifests" / "v1.0" / "summary.json"
        before_bytes = frozen_target.read_bytes()
        proc = subprocess.run(
            [
                sys.executable,
                "-B",
                str(VERIFIER_SCRIPT),
                "--repo-root",
                str(ROOT),
                "--json-out",
                str(frozen_target),
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(2, proc.returncode)
        self.assertEqual(before_bytes, frozen_target.read_bytes())


if __name__ == "__main__":
    unittest.main()
