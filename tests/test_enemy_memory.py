"""Tests for versioned persistent enemy memory.

Run with:  py -m unittest discover -s tests -t .
"""

import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import enemy_ai
import enemy_memory
from enemy_memory import EnemyMemory

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)


def profile(name="Ashen Ronin", fighter="aggressor", stage=1, kind="regular"):
    return {"name": name, "fighter": fighter, "stage": stage, "kind": kind}


def sample_summary(turns=8):
    observer = enemy_ai.FightObserver()
    for index in range(turns):
        observer.record(
            "Parry High" if index % 2 == 0 else "Thrust",
            "low",
            {"parry_success": index % 2 == 0, "enemy_damage": 4},
        )
    return observer.summary()


class MemoryFileTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / "enemy_memory.json"
        self.memory = EnemyMemory(self.path, clock=lambda: NOW)

    def tearDown(self):
        self.directory.cleanup()

    def test_fresh_memory_is_empty(self):
        self.assertEqual(self.memory.data["version"], enemy_memory.MEMORY_VERSION)
        self.assertEqual(self.memory.data["records"], {})
        self.assertFalse(self.path.exists())
        self.assertFalse(self.memory.read_only)

    def test_record_encounter_writes_all_three_levels(self):
        enemy = profile()
        self.memory.record_encounter(enemy, sample_summary(), "win")
        self.assertTrue(self.path.exists())
        self.assertFalse(enemy_memory.temp_path(self.path).exists())

        keys = self.memory.data["records"].keys()
        self.assertIn("individual:Ashen Ronin", keys)
        self.assertIn("family:aggressor", keys)
        self.assertIn("faction:ashen", keys)

        individual = self.memory.individual_record(enemy)
        self.assertEqual(individual["encounters"], 1)
        self.assertEqual(individual["wins"], 1)
        self.assertEqual(individual["samples"], 8)
        self.assertEqual(individual["history"][0]["result"], "win")

        career = self.memory.career()
        self.assertEqual(career["encounters"], 1)
        self.assertEqual(career["wins"], 1)

    def test_saved_file_is_valid_json(self):
        self.memory.record_encounter(profile(), sample_summary(), "loss")
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(data["version"], enemy_memory.MEMORY_VERSION)
        self.assertIn("individual:Ashen Ronin", data["records"])

    def test_second_save_creates_backup(self):
        self.memory.record_encounter(profile(), sample_summary(), "win")
        self.memory.record_encounter(profile(), sample_summary(), "loss")
        self.assertTrue(enemy_memory.backup_path(self.path).exists())

    def test_corrupt_main_recovers_from_backup(self):
        self.memory.record_encounter(profile(), sample_summary(), "win")
        self.memory.record_encounter(profile(), sample_summary(), "win")
        self.path.write_text("{ this is not json", encoding="utf-8")

        recovered = EnemyMemory(self.path, clock=lambda: NOW)
        self.assertTrue(recovered.recovered_from_backup)
        self.assertIn("individual:Ashen Ronin", recovered.data["records"])
        self.assertEqual(
            recovered.individual_record(profile())["encounters"], 1
        )

    def test_both_files_corrupt_starts_empty_without_crashing(self):
        self.path.write_text("broken", encoding="utf-8")
        enemy_memory.backup_path(self.path).write_text("also broken",
                                                      encoding="utf-8")
        memory = EnemyMemory(self.path, clock=lambda: NOW)
        self.assertEqual(memory.data["records"], {})
        self.assertTrue(memory.last_error)

    def test_future_version_is_untouched_and_read_only(self):
        payload = {
            "version": enemy_memory.MEMORY_VERSION + 99,
            "records": {"individual:Future": {"samples": 999}},
            "career": {},
        }
        self.path.write_text(json.dumps(payload), encoding="utf-8")
        before = self.path.read_text(encoding="utf-8")

        memory = EnemyMemory(self.path, clock=lambda: NOW)
        self.assertTrue(memory.read_only)
        self.assertEqual(memory.data["records"], {})
        self.assertFalse(memory.save())
        self.assertEqual(self.path.read_text(encoding="utf-8"), before)

    def test_malformed_records_are_ignored(self):
        payload = {
            "version": enemy_memory.MEMORY_VERSION,
            "records": {
                "individual:Good": {"samples": 3, "families": {"block": 2}},
                "individual:Bad": "not a record",
            },
            "career": {"encounters": 2},
        }
        self.path.write_text(json.dumps(payload), encoding="utf-8")
        memory = EnemyMemory(self.path, clock=lambda: NOW)
        self.assertIn("individual:Good", memory.data["records"])
        self.assertNotIn("individual:Bad", memory.data["records"])
        self.assertEqual(memory.data["career"]["encounters"], 2)

    def test_write_failure_is_safe(self):
        blocker = Path(self.directory.name) / "blocker"
        blocker.write_text("not a directory", encoding="utf-8")
        memory = EnemyMemory(blocker / "memory.json", clock=lambda: NOW)
        self.assertFalse(memory.save())
        self.assertTrue(memory.last_error)


class MemoryWeightTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / "enemy_memory.json"
        self.memory = EnemyMemory(self.path, clock=lambda: NOW)

    def tearDown(self):
        self.directory.cleanup()

    def test_decay_reduces_old_evidence(self):
        fresh = {"samples": 100, "last_seen": NOW.isoformat()}
        old = {
            "samples": 100,
            "last_seen": (NOW - timedelta(days=90)).isoformat(),
        }
        fresh_summary = enemy_memory.scaled_summary(
            fresh, "individual", NOW
        )
        old_summary = enemy_memory.scaled_summary(old, "individual", NOW)
        self.assertGreater(fresh_summary["samples"], old_summary["samples"])

    def test_decay_never_reaches_zero(self):
        factor = enemy_memory.decay_factor(
            (NOW - timedelta(days=5000)).isoformat(), NOW
        )
        self.assertEqual(factor, enemy_memory.DECAY_FLOOR)

    def test_level_weights_order_individual_family_faction(self):
        self.assertGreater(
            enemy_memory.LEVEL_WEIGHTS["individual"],
            enemy_memory.LEVEL_WEIGHTS["family"],
        )
        self.assertGreater(
            enemy_memory.LEVEL_WEIGHTS["family"],
            enemy_memory.LEVEL_WEIGHTS["faction"],
        )

    def test_summary_combines_individual_family_and_faction(self):
        self.memory.record_encounter(profile(), sample_summary(24), "win")
        summary = self.memory.summary_for(profile())
        expected = (
            24 * enemy_memory.LEVEL_WEIGHTS["individual"]
            + 24 * enemy_memory.LEVEL_WEIGHTS["family"]
            + 24 * enemy_memory.LEVEL_WEIGHTS["faction"]
        )
        self.assertAlmostEqual(summary["samples"], expected, places=1)

    def test_family_memory_reaches_a_different_individual(self):
        self.memory.record_encounter(profile(), sample_summary(12), "win")
        relative = profile(name="Other Aggressor", stage=6)
        summary = self.memory.summary_for(relative)
        self.assertGreater(summary["samples"], 0)
        self.assertEqual(
            self.memory.familiarity(relative)["label"], "Unknown"
        )

    def test_recurring_enemy_keeps_individual_history(self):
        enemy = profile(name="Wandering Swordsman", fighter="balanced", stage=3)
        self.memory.record_encounter(enemy, sample_summary(6), "loss")
        enemy["stage"] = 5
        self.memory.record_encounter(enemy, sample_summary(6), "win")
        familiar = self.memory.familiarity(enemy)
        self.assertEqual(familiar["encounters"], 2)
        self.assertEqual(familiar["label"], "Familiar")
        self.assertEqual(familiar["losses"], 1)
        self.assertEqual(familiar["wins"], 1)

    def test_boss_memory_is_kept(self):
        boss = profile(name="Ronin of the Ash Gate", fighter="ash_gate",
                       stage=10, kind="boss")
        self.memory.record_encounter(boss, sample_summary(10), "win")
        self.assertEqual(self.memory.familiarity(boss)["encounters"], 1)
        self.assertIn("individual:Ronin of the Ash Gate",
                      self.memory.data["records"])

    def test_history_is_bounded(self):
        enemy = profile()
        for index in range(12):
            self.memory.record_encounter(
                enemy, sample_summary(2), "win" if index % 2 else "loss"
            )
        record = self.memory.individual_record(enemy)
        self.assertLessEqual(
            len(record["history"]), enemy_memory.MAX_HISTORY
        )
        self.assertLessEqual(
            len(self.memory.career()["history"]),
            enemy_memory.MAX_CAREER_HISTORY,
        )

    def test_notes_come_from_learned_habits(self):
        enemy = profile()
        for _ in range(4):
            self.memory.record_encounter(enemy, sample_summary(10), "win")
        notes = self.memory.notes_for(enemy)
        self.assertTrue(notes)


class MemoryPathTests(unittest.TestCase):
    def test_environment_override(self):
        with mock.patch.dict(
            os.environ, {enemy_memory.ENV_VAR: "custom_memory.json"}
        ):
            self.assertEqual(
                enemy_memory.default_path(), Path("custom_memory.json")
            )

    def test_default_path_is_next_to_module(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop(enemy_memory.ENV_VAR, None)
            self.assertEqual(
                enemy_memory.default_path().name,
                enemy_memory.DEFAULT_FILENAME,
            )


if __name__ == "__main__":
    unittest.main()
