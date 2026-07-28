from __future__ import annotations

import unittest
from pathlib import Path
from subprocess import run

ROOT = Path(__file__).resolve().parents[1]


class PackageStructureTest(unittest.TestCase):
    def test_hacs_and_home_assistant_files_exist(self) -> None:
        self.assertTrue((ROOT / "LICENSE").is_file())
        self.assertTrue((ROOT / "hacs.json").is_file())
        self.assertTrue(
            (ROOT / "custom_components/fleetpulse/brand/icon.png").is_file()
        )
        self.assertTrue((ROOT / "custom_components/fleetpulse/manifest.json").is_file())
        self.assertTrue(
            (ROOT / "custom_components/fleetpulse/translations/en.json").is_file()
        )

    def test_no_fixture_tokens_are_committed(self) -> None:
        suffix = "-token"
        forbidden = {
            f"super-secret{suffix}",
            f"real{suffix}",
            f"fleetpulse{suffix}",
        }
        for path in ROOT.rglob("*"):
            if path.is_file() and ".git" not in path.parts:
                text = path.read_text(errors="ignore")
                self.assertTrue(forbidden.isdisjoint(text.split()), path)

    def test_secret_scan_does_not_match_guardrails(self) -> None:
        pattern = "|".join(
            [
                "super-secret" + "-token",
                "real" + "-token",
                "fleetpulse" + "-token",
                "[.]storage",
                "secrets[.]yaml",
                "home-assistant_v2[.]db",
            ]
        )

        result = run(
            ["git", "grep", "-nE", pattern],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(result.returncode, 1, result.stdout)
