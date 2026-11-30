"""Persistent, versioned enemy memory for Shadow Blade.

This file is deliberately separate from progress.json. It stores what
enemies have observed across duels: individual, family and faction
records. It never stores run progression.

Safety rules:
    - atomic writes through a temporary file and os.replace;
    - one .bak backup of the last known-good file;
    - corrupt main file recovers from the backup;
    - a future schema version is never overwritten;
    - any read or write failure leaves the game playable.
"""

import json
import os
import shutil
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

import enemy_ai

MEMORY_VERSION = 1
DEFAULT_FILENAME = "enemy_memory.json"
ENV_VAR = "SHADOWBLADE_MEMORY_FILE"

LEVEL_WEIGHTS = {
    "individual": 1.00,
    "family": 0.35,
    "faction": 0.15,
}

HALF_LIFE_DAYS = 30.0
DECAY_FLOOR = 0.05
MAX_EVIDENCE = 240
MAX_HISTORY = 8
MAX_CAREER_HISTORY = 20
MAX_PATTERNS = 24
MAX_RECORDS = 200


def default_path():
    """Memory file location, overridable for tests and portable runs."""
    override = os.environ.get(ENV_VAR)
    if override:
        return Path(override)
    return Path(__file__).resolve().with_name(DEFAULT_FILENAME)


def backup_path(path):
    path = Path(path)
    return path.with_name(path.name + ".bak")


def temp_path(path):
    path = Path(path)
    return path.with_name(path.name + ".tmp")


def _utc_now(clock=None):
    if clock is not None:
        return clock()
    return datetime.now(timezone.utc)


def _iso(moment):
    return moment.astimezone(timezone.utc).isoformat()


def _parse_time(value):
    try:
        return datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def empty_store():
    return {
        "version": MEMORY_VERSION,
        "records": {},
        "career": {
            "encounters": 0,
            "wins": 0,
            "losses": 0,
            "history": [],
        },
    }


def empty_record(level, key, name, now_iso):
    return {
        "level": level,
        "key": key,
        "name": name,
        "encounters": 0,
        "wins": 0,
        "losses": 0,
        "samples": 0,
        "families": {},
        "intents": {},
        "outcomes": {},
        "patterns": {},
        "recent_actions": [],
        "history": [],
        "first_seen": now_iso,
        "last_seen": now_iso,
        "last_result": "",
    }


def faction_for(enemy):
    explicit = (enemy or {}).get("faction")
    if explicit:
        return str(explicit)
    stage = int((enemy or {}).get("stage", 0) or 0)
    return "ashen" if stage <= 10 else "mistveil"


def individual_key(enemy):
    return "individual:" + str((enemy or {}).get("name", "Unknown"))


def family_key(enemy):
    return "family:" + str((enemy or {}).get("fighter", "unknown"))


def faction_key(enemy):
    return "faction:" + faction_for(enemy)


def _read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle), None
    except FileNotFoundError:
        return None, "missing"
    except (OSError, ValueError, TypeError) as error:
        return None, str(error)


def _count_dict(value):
    result = {}
    if not isinstance(value, dict):
        return result
    for key, amount in list(value.items())[:max(MAX_RECORDS, 64)]:
        try:
            result[str(key)] = int(amount)
        except (TypeError, ValueError):
            continue
    return result


def _sanitize_record(raw, now_iso):
    if not isinstance(raw, dict):
        return None
    record = empty_record(
        str(raw.get("level", "individual")),
        str(raw.get("key", "")),
        str(raw.get("name", "Unknown")),
        str(raw.get("first_seen", now_iso)),
    )
    for field in ("encounters", "wins", "losses", "samples"):
        try:
            record[field] = max(0, int(raw.get(field, 0)))
        except (TypeError, ValueError):
            record[field] = 0
    for table in ("families", "intents", "outcomes", "patterns"):
        record[table] = _count_dict(raw.get(table))
    record["recent_actions"] = [
        str(action) for action in raw.get("recent_actions", [])[-12:]
        if isinstance(action, str)
    ]
    history = raw.get("history", [])
    record["history"] = [
        entry for entry in history[-MAX_HISTORY:] if isinstance(entry, dict)
    ]
    record["first_seen"] = str(raw.get("first_seen", now_iso))
    record["last_seen"] = str(raw.get("last_seen", now_iso))
    record["last_result"] = str(raw.get("last_result", ""))
    return record


def _sanitize_store(raw, now_iso):
    """Return a safe store or None when the schema is unusable."""
    if not isinstance(raw, dict):
        return None
    version = raw.get("version", MEMORY_VERSION)
    if version != MEMORY_VERSION:
        return None
    store = empty_store()
    records = raw.get("records", {})
    if not isinstance(records, dict):
        records = {}
    for key, record in list(records.items())[:MAX_RECORDS]:
        clean = _sanitize_record(record, now_iso)
        if clean is not None:
            clean["key"] = str(key)
            store["records"][str(key)] = clean
    career = raw.get("career", {})
    if isinstance(career, dict):
        for field in ("encounters", "wins", "losses"):
            try:
                store["career"][field] = max(0, int(career.get(field, 0)))
            except (TypeError, ValueError):
                pass
        history = career.get("history", [])
        store["career"]["history"] = [
            entry for entry in history[-MAX_CAREER_HISTORY:]
            if isinstance(entry, dict)
        ]
    return store


def _scaled_int(value, factor):
    return int(round(max(0, value) * factor))


def _scale_counts(counts, factor):
    scaled = {}
    for key, value in counts.items():
        amount = _scaled_int(value, factor)
        # A single observed action at family or faction weight must not
        # vanish because of rounding. Confidence still keeps it small.
        if amount == 0 and value > 0 and factor > 0:
            amount = 1
        if amount > 0:
            scaled[key] = amount
    return scaled


def decay_factor(last_seen, now, half_life_days=HALF_LIFE_DAYS):
    """Older memories fade but are never erased from the save."""
    seen = _parse_time(last_seen)
    if seen is None:
        return 1.0
    if seen.tzinfo is None:
        seen = seen.replace(tzinfo=timezone.utc)
    days = max(0.0, (now - seen).total_seconds() / 86400.0)
    if half_life_days <= 0:
        return 1.0
    return max(DECAY_FLOOR, 0.5 ** (days / half_life_days))


def scaled_summary(record, level="individual", now=None):
    """Turn one memory record into an enemy_ai summary."""
    now = now or _utc_now()
    weight = LEVEL_WEIGHTS.get(level, 0.0)
    factor = weight * decay_factor(record.get("last_seen"), now)
    samples = min(
        MAX_EVIDENCE, _scaled_int(record.get("samples", 0), factor)
    )
    if samples == 0 and record.get("samples", 0) > 0 and factor > 0:
        samples = 1
    if samples <= 0:
        return enemy_ai.empty_summary()
    summary = enemy_ai.summary_from_record(record, max_samples=MAX_EVIDENCE)
    summary["samples"] = samples
    summary["turns"] = samples
    for table in ("families", "intents", "outcomes", "patterns"):
        summary[table] = _scale_counts(record.get(table, {}), factor)
    return summary


class EnemyMemory:
    """Load, update and save the persistent enemy record store."""

    def __init__(self, path=None, clock=None):
        self.path = Path(path) if path else default_path()
        self.clock = clock
        self.data = empty_store()
        self.read_only = False
        self.recovered_from_backup = False
        self.last_error = ""
        self.load()

    def _now(self):
        return _utc_now(self.clock)

    def load(self):
        """Load main file, falling back to the backup if needed."""
        now_iso = _iso(self._now())
        raw, error = _read_json(self.path)
        if raw is not None:
            version = raw.get("version", MEMORY_VERSION)
            if isinstance(version, int) and version > MEMORY_VERSION:
                self.data = empty_store()
                self.read_only = True
                self.last_error = "future memory schema is read-only"
                return self.data

            clean = _sanitize_store(raw, now_iso)
            if clean is not None:
                self.data = clean
                self.read_only = False
                self.last_error = ""
                return self.data
            self.last_error = "memory file was malformed"

        backup, backup_error = _read_json(backup_path(self.path))
        if backup is not None:
            version = backup.get("version", MEMORY_VERSION)
            if isinstance(version, int) and version > MEMORY_VERSION:
                self.data = empty_store()
                self.read_only = True
                self.last_error = "future memory schema is read-only"
                return self.data
            clean = _sanitize_store(backup, now_iso)
            if clean is not None:
                self.data = clean
                self.read_only = False
                self.recovered_from_backup = True
                self.last_error = "recovered from backup"
                return self.data

        self.data = empty_store()
        self.read_only = False
        if error and error != "missing":
            self.last_error = "memory unreadable: " + error
        elif backup_error and backup_error != "missing":
            self.last_error = "backup unreadable: " + backup_error
        return self.data

    def save(self):
        """Write atomically. Returns True on success, never raises."""
        if self.read_only:
            self.last_error = "refusing to overwrite a future schema"
            return False
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._prune()
            self.data["version"] = MEMORY_VERSION
            temporary = temp_path(self.path)
            with open(temporary, "w", encoding="utf-8") as handle:
                json.dump(self.data, handle, ensure_ascii=False, indent=2)
                handle.flush()
                os.fsync(handle.fileno())

            if self.path.exists():
                existing, error = _read_json(self.path)
                if existing is not None:
                    shutil.copy2(self.path, backup_path(self.path))
                elif error == "missing":
                    pass

            os.replace(temporary, self.path)
            self.last_error = ""
            return True
        except (OSError, ValueError, TypeError) as error:
            self.last_error = str(error)
            try:
                if temp_path(self.path).exists():
                    temp_path(self.path).unlink()
            except OSError:
                pass
            return False

    def _prune(self):
        records = self.data.get("records", {})
        if len(records) > MAX_RECORDS:
            keep = sorted(
                records.items(),
                key=lambda item: item[1].get("last_seen", ""),
                reverse=True,
            )[:MAX_RECORDS]
            self.data["records"] = dict(keep)
        for record in self.data["records"].values():
            if len(record.get("patterns", {})) > MAX_PATTERNS:
                top = sorted(
                    record["patterns"].items(),
                    key=lambda item: item[1],
                    reverse=True,
                )[:MAX_PATTERNS]
                record["patterns"] = dict(top)
            record["history"] = record.get("history", [])[-MAX_HISTORY:]
        history = self.data.get("career", {}).get("history", [])
        self.data["career"]["history"] = history[-MAX_CAREER_HISTORY:]

    def _record_for(self, level, key, name, now_iso):
        record = self.data["records"].get(key)
        if record is None:
            record = empty_record(level, key, name, now_iso)
            self.data["records"][key] = record
        return record

    def _add_evidence(self, record, summary):
        if not summary:
            return
        record["samples"] = min(
            MAX_EVIDENCE * 8,
            record.get("samples", 0) + int(summary.get("turns", 0)),
        )
        for table in ("families", "intents", "outcomes", "patterns"):
            current = record.setdefault(table, {})
            for key, value in summary.get(table, {}).items():
                current[key] = current.get(key, 0) + int(value)
        recent = summary.get("recent_actions", [])
        record["recent_actions"] = (
            record.get("recent_actions", []) + list(recent)
        )[-12:]

    def record_encounter(self, enemy, summary, result, stage=None):
        """Store one completed duel at all three memory levels."""
        now = self._now()
        now_iso = _iso(now)
        enemy = dict(enemy or {})
        if stage is not None:
            enemy["stage"] = stage
        name = str(enemy.get("name", "Unknown"))
        family = str(enemy.get("fighter", "unknown"))
        faction = faction_for(enemy)
        levels = (
            ("individual", individual_key(enemy), name),
            ("family", family_key(enemy), family),
            ("faction", faction_key(enemy), faction),
        )

        result = "win" if result == "win" else "loss"
        individual = None
        for level, key, label in levels:
            record = self._record_for(level, key, label, now_iso)
            record["encounters"] += 1
            if result == "win":
                record["wins"] += 1
            else:
                record["losses"] += 1
            record["last_seen"] = now_iso
            record["last_result"] = result
            self._add_evidence(record, summary)
            record["history"].append({
                "result": result,
                "stage": int(enemy.get("stage", 0) or 0),
                "at": now_iso,
            })
            record["history"] = record["history"][-MAX_HISTORY:]
            if level == "individual":
                individual = record

        career = self.data.setdefault("career", empty_store()["career"])
        career["encounters"] = career.get("encounters", 0) + 1
        if result == "win":
            career["wins"] = career.get("wins", 0) + 1
        else:
            career["losses"] = career.get("losses", 0) + 1
        career["history"].append({
            "enemy": name,
            "result": result,
            "stage": int(enemy.get("stage", 0) or 0),
            "at": now_iso,
        })
        career["history"] = career["history"][-MAX_CAREER_HISTORY:]

        self.save()
        return individual

    def records_for(self, enemy):
        keys = (individual_key(enemy), family_key(enemy), faction_key(enemy))
        return [
            self.data["records"][key]
            for key in keys
            if key in self.data["records"]
        ]

    def summary_for(self, enemy):
        """Merged observation summary weighted by memory level and age."""
        now = self._now()
        summaries = []
        for key, level in (
            (individual_key(enemy), "individual"),
            (family_key(enemy), "family"),
            (faction_key(enemy), "faction"),
        ):
            record = self.data["records"].get(key)
            if record:
                summaries.append(scaled_summary(record, level, now))
        return enemy_ai.merge_summaries(*summaries)

    def individual_record(self, enemy):
        return self.data["records"].get(individual_key(enemy))

    def familiarity(self, enemy):
        """Player-facing familiarity label and confidence."""
        record = self.individual_record(enemy)
        if not record or record.get("encounters", 0) <= 0:
            return {
                "label": "Unknown",
                "encounters": 0,
                "wins": 0,
                "losses": 0,
                "confidence": 0.0,
                "last_seen": "",
            }
        encounters = int(record.get("encounters", 0))
        if encounters == 1:
            label = "Glimpsed"
        elif encounters <= 3:
            label = "Familiar"
        elif encounters <= 6:
            label = "Studied"
        else:
            label = "Known"
        return {
            "label": label,
            "encounters": encounters,
            "wins": int(record.get("wins", 0)),
            "losses": int(record.get("losses", 0)),
            "confidence": min(1.0, encounters / 6.0),
            "last_seen": record.get("last_seen", ""),
        }

    def notes_for(self, enemy):
        return enemy_ai.tendency_notes(self.summary_for(enemy))

    def career(self):
        return deepcopy(self.data.get("career", empty_store()["career"]))

    def all_records(self):
        return deepcopy(self.data.get("records", {}))
