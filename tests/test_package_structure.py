from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class PackageStructureTest(unittest.TestCase):
    def test_hacs_and_home_assistant_files_exist(self) -> None:
        self.assertTrue((ROOT / "hacs.json").is_file())
        self.assertTrue((ROOT / "custom_components/fleetpulse/manifest.json").is_file())
        self.assertTrue(
            (ROOT / "custom_components/fleetpulse/translations/en.json").is_file()
        )

    def test_no_fixture_tokens_are_committed(self) -> None:
        forbidden = {"super-secret-token", "real-token", "fleetpulse-token"}
        for path in ROOT.rglob("*"):
            if path.is_file() and ".git" not in path.parts:
                text = path.read_text(errors="ignore")
                self.assertTrue(forbidden.isdisjoint(text.split()), path)
