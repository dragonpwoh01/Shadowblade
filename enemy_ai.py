"""Adaptive enemy personalities and in-fight observation.

Pure rules, no terminal imports. The AI only reads actions that have
already happened. It never receives the player's pending choice and it
never changes health, damage or accuracy directly; it only reweights the
next attack from the existing high/low/heavy/feint pool.

Memory is passed in as a plain summary dict. Loading and saving that
summary belongs to enemy_memory.py, which keeps this module testable.
"""

from tactics import OFFENSIVE_ACTIONS, TACTICAL_ACTIONS, ORIGINAL_ACTIONS

ATTACK_KEYS = ("high", "low", "heavy", "feint")

PERSONALITIES = {
    "Berserker": {
        "name": "Berserker",
        "style": "Relentless forward pressure",
        "description": (
            "He gives ground only to take it back harder. Heavy charges and "
            "high cuts come early and often, and he rarely doubts himself."
        ),
        "bias": {"high": 1.15, "low": 0.90, "heavy": 1.30, "feint": 0.80},
        "adapt_strength": 0.40,
        "mistake_chance": 0.10,
    },
    "Master": {
        "name": "Master",
        "style": "Measured, complete technique",
        "description": (
            "He watches without hurrying, changes line only when it matters, "
            "and remembers what your last three answers were."
        ),
        "bias": {"high": 1.00, "low": 1.00, "heavy": 1.00, "feint": 1.00},
        "adapt_strength": 0.55,
        "mistake_chance": 0.05,
    },
    "Assassin": {
        "name": "Assassin",
        "style": "Broken rhythm and hidden lines",
        "description": (
            "He shows you a shape that is not there, then punishes the answer "
            "you were proud of. Low cuts and feints are his trade."
        ),
        "bias": {"high": 0.95, "low": 1.15, "heavy": 0.90, "feint": 1.35},
        "adapt_strength": 0.50,
        "mistake_chance": 0.12,
    },
    "Guardian": {
        "name": "Guardian",
        "style": "Rooted denial and patient weight",
        "description": (
            "He refuses the easy exchange, smothers your best line, and waits "
            "for the one commitment you cannot take back."
        ),
        "bias": {"high": 0.90, "low": 1.10, "heavy": 1.10, "feint": 0.90},
        "adapt_strength": 0.30,
        "mistake_chance": 0.08,
    },
}

PERSONALITY_BY_FIGHTER = {
    "aggressor": "Berserker",
    "balanced": "Master",
    "distance": "Guardian",
    "trickster": "Assassin",
    "counterfighter": "Guardian",
    "ash_gate": "Master",
    "mist_walker": "Assassin",
    "reed_stalker": "Assassin",
    "drowned_spear": "Guardian",
    "tide_champion": "Berserker",
    "pale_heron": "Master",
    "bell_widow": "Assassin",
    "bell_duelist": "Master",
    "lantern_keeper": "Guardian",
    "moon_warden": "Master",
}

FAMILY_LABELS = {
    "parry_high": "high parry",
    "parry_low": "low parry",
    "block": "closed guard",
    "dodge": "dodge",
    "sidestep": "sidestep",
    "retreat": "retreat",
    "feint": "feint",
    "iaido": "iaido draw",
    "dash": "dash slash",
    "attack": "forward attack",
    "technique": "technique",
    "other": "other action",
}


def personality_for(enemy):
    """Resolve the tactical personality for one enemy profile."""
    explicit = (enemy or {}).get("personality")
    if explicit in PERSONALITIES:
        return explicit
    if (enemy or {}).get("kind") == "boss":
        return "Master"
    return PERSONALITY_BY_FIGHTER.get((enemy or {}).get("fighter"), "Master")


def personality_data(name):
    return PERSONALITIES.get(name, PERSONALITIES["Master"])


def action_family(action):
    """Map a player action to the habit the enemy can actually observe."""
    if action == "Parry High":
        return "parry_high"
    if action == "Parry Low":
        return "parry_low"
    if action in ("Guard",):
        return "block"
    if action in ("Dodge",):
        return "dodge"
    if action in ("Sidestep",):
        return "sidestep"
    if action in ("Retreat",):
        return "retreat"
    if action == "Feint":
        return "feint"
    if action == "Iaido Strike":
        return "iaido"
    if action == "Dash Slash":
        return "dash"
    if action in OFFENSIVE_ACTIONS:
        return "attack"
    if action not in TACTICAL_ACTIONS and action not in ORIGINAL_ACTIONS:
        return "technique"
    return "other"


def confidence_from_samples(samples, full_at=24):
    """Confidence grows with evidence. Small samples barely move weights."""
    if samples <= 0:
        return 0.0
    return min(1.0, samples / float(full_at))


class FightObserver:
    """Count what the player actually did during one duel.

    It records families, intents faced, outcomes and short attack patterns.
    Every list is bounded so a long fight cannot grow without limit.
    """

    def __init__(self, max_recent=12, max_patterns=24):
        self.turns = 0
        self.families = {}
        self.intents = {}
        self.outcomes = {
            "parry_successes": 0,
            "parry_attempts": 0,
            "damage_dealt": 0,
            "damage_taken": 0,
            "openings_taken": 0,
            "won_exchanges": 0,
            "lost_exchanges": 0,
        }
        self.recent = []
        self.patterns = {}
        self.offensive_run = []
        self.max_recent = max_recent
        self.max_patterns = max_patterns

    def _count(self, table, key, amount=1):
        table[key] = table.get(key, 0) + amount

    def record(self, action, intent=None, result=None):
        result = result or {}
        self.turns += 1
        family = action_family(action)
        self._count(self.families, family)
        if intent:
            self._count(self.intents, intent)

        if family in ("parry_high", "parry_low"):
            self._count(self.outcomes, "parry_attempts")
        if result.get("parry_success"):
            self._count(self.outcomes, "parry_successes")
        if result.get("opening_used"):
            self._count(self.outcomes, "openings_taken")

        dealt = int(result.get("enemy_damage", 0) or 0)
        taken = int(result.get("player_damage", 0) or 0)
        self._count(self.outcomes, "damage_dealt", dealt)
        self._count(self.outcomes, "damage_taken", taken)
        if dealt > taken:
            self._count(self.outcomes, "won_exchanges")
        elif taken > dealt:
            self._count(self.outcomes, "lost_exchanges")

        self.recent.append({
            "action": action,
            "intent": intent,
            "family": family,
        })
        self.recent = self.recent[-self.max_recent:]

        if action in OFFENSIVE_ACTIONS:
            self.offensive_run.append(action)
            self.offensive_run = self.offensive_run[-4:]
            if len(self.offensive_run) >= 2:
                pattern = " > ".join(self.offensive_run[-3:])
                self._count(self.patterns, pattern)
                if len(self.patterns) > self.max_patterns:
                    oldest = list(self.patterns)[0]
                    self.patterns.pop(oldest, None)
        else:
            self.offensive_run = []

    def summary(self):
        return {
            "turns": self.turns,
            "samples": self.turns,
            "families": dict(self.families),
            "intents": dict(self.intents),
            "outcomes": dict(self.outcomes),
            "patterns": dict(self.patterns),
            "recent_actions": [entry["action"] for entry in self.recent],
        }

    def payload(self):
        """Compact counters suitable for persistent memory."""
        return {
            "samples": self.turns,
            "families": dict(self.families),
            "intents": dict(self.intents),
            "outcomes": dict(self.outcomes),
            "patterns": dict(self.patterns),
        }


def empty_summary():
    return {
        "turns": 0,
        "samples": 0,
        "families": {},
        "intents": {},
        "outcomes": {},
        "patterns": {},
        "recent_actions": [],
    }


def merge_summaries(*summaries):
    """Add several summaries together without mutating any input."""
    merged = empty_summary()
    for summary in summaries:
        if not summary:
            continue
        merged["turns"] += int(summary.get("turns", summary.get("samples", 0)))
        merged["samples"] += int(summary.get("samples", 0))
        for table_name in ("families", "intents", "outcomes", "patterns"):
            table = merged[table_name]
            for key, value in summary.get(table_name, {}).items():
                table[key] = table.get(key, 0) + int(value)
        recent = summary.get("recent_actions", [])
        merged["recent_actions"].extend(recent)
        merged["recent_actions"] = merged["recent_actions"][-12:]
    return merged


def summary_from_record(record, max_samples=240):
    """Convert one persistent memory record into an observation summary.

    Old records are capped so a hundred encounters cannot overwhelm the
    current fight. The cap is applied to the evidence count, not to the
    underlying career totals.
    """
    if not record:
        return empty_summary()
    summary = {
        "turns": min(max_samples, int(record.get("samples", 0))),
        "samples": min(max_samples, int(record.get("samples", 0))),
        "families": dict(record.get("families", {})),
        "intents": dict(record.get("intents", {})),
        "outcomes": dict(record.get("outcomes", {})),
        "patterns": dict(record.get("patterns", {})),
        "recent_actions": list(record.get("recent_actions", []))[-12:],
    }
    return summary


def _rate(summary, table, key):
    turns = max(1, int(summary.get("turns", 0)))
    return summary.get(table, {}).get(key, 0) / float(turns)


def adaptive_weights(base_weights, summary, personality="Master",
                     confidence_scale=1.0):
    """Return adjusted attack weights from past observation.

    Base weights are always preserved. Every attack keeps a positive
    weight, so no option is ever locked out. The adjustment is bounded and
    scaled by confidence, which keeps early fights readable.
    """
    data = personality_data(personality)
    keys = [key for key in ATTACK_KEYS if key in base_weights]
    if not keys:
        keys = list(ATTACK_KEYS)
    weights = {key: max(1.0, float(base_weights.get(key, 1)))
               for key in keys}
    for key in keys:
        weights[key] *= data["bias"].get(key, 1.0)

    if not summary:
        return weights

    confidence = confidence_from_samples(
        int(summary.get("samples", summary.get("turns", 0)))
    ) * max(0.0, min(1.0, confidence_scale))
    strength = data["adapt_strength"] * confidence
    if strength <= 0:
        return weights

    high_parry = _rate(summary, "families", "parry_high")
    low_parry = _rate(summary, "families", "parry_low")
    blocks = _rate(summary, "families", "block")
    evasions = (
        _rate(summary, "families", "dodge")
        + _rate(summary, "families", "sidestep")
        + _rate(summary, "families", "retreat")
    )
    feints = _rate(summary, "families", "feint")
    iaido = _rate(summary, "families", "iaido")
    forward = (
        _rate(summary, "families", "attack")
        + _rate(summary, "families", "dash")
        + _rate(summary, "families", "technique")
    )

    if high_parry >= 0.18:
        _bump(weights, "low", 1.0 + 1.2 * strength)
        _bump(weights, "feint", 1.0 + 1.5 * strength)
        _bump(weights, "high", max(0.65, 1.0 - 0.35 * strength))
    if low_parry >= 0.18:
        _bump(weights, "high", 1.0 + 1.2 * strength)
        _bump(weights, "heavy", 1.0 + 0.7 * strength)
        _bump(weights, "low", max(0.65, 1.0 - 0.35 * strength))
    if blocks >= 0.15:
        _bump(weights, "heavy", 1.0 + 0.9 * strength)
        _bump(weights, "feint", 1.0 + 0.6 * strength)
    if evasions >= 0.18:
        _bump(weights, "heavy", 1.0 + 1.0 * strength)
    if feints >= 0.18:
        _bump(weights, "heavy", 1.0 + 0.8 * strength)
        _bump(weights, "high", 1.0 + 0.5 * strength)
        _bump(weights, "feint", max(0.65, 1.0 - 0.5 * strength))
    if iaido >= 0.15:
        _bump(weights, "feint", 1.0 + 0.6 * strength)
        _bump(weights, "heavy", 1.0 + 0.6 * strength)
    if forward >= 0.45:
        _bump(weights, "high", 1.0 + 0.4 * strength)
        _bump(weights, "low", 1.0 + 0.4 * strength)

    for key in list(weights):
        weights[key] = max(1.0, min(weights[key], 14.0))
    return weights


def _bump(weights, key, factor):
    if key in weights:
        weights[key] *= factor


def _allowed(attack, history):
    if len(history) >= 2 and attack == history[-1] == history[-2]:
        return False
    if history and attack == "heavy" and history[-1] == "heavy":
        return False
    if attack == "feint" and "feint" in history[-2:]:
        return False
    if (
        len(history) >= 3
        and history[-1] == history[-3]
        and attack == history[-2]
    ):
        return False
    return True


def _weighted_pick(weights, rng):
    total = sum(max(0.0, value) for value in weights.values())
    if total <= 0:
        return "low"
    roll = rng.random() * total
    upto = 0.0
    for attack, value in weights.items():
        upto += max(0.0, value)
        if roll <= upto:
            return attack
    return list(weights)[-1]


def choose_attack(base_weights, summary=None, personality="Master", rng=None,
                  history=None, confidence_scale=1.0):
    """Pick the next attack from learned weights, with fair limits."""
    if rng is None:
        import random
        rng = random
    history = list(history or [])
    data = personality_data(personality)

    # A personality is not a machine. Sometimes it falls back on instinct.
    if rng.random() < data["mistake_chance"]:
        weights = adaptive_weights(
            base_weights, None, personality, confidence_scale
        )
    else:
        weights = adaptive_weights(
            base_weights, summary, personality, confidence_scale
        )

    if history:
        last = history[-1]
        if last in weights:
            weights[last] *= 0.35

    allowed = [attack for attack in weights if _allowed(attack, history)]
    if not allowed:
        allowed = list(weights)
    filtered = {attack: weights[attack] for attack in allowed}

    for _ in range(6):
        attack = _weighted_pick(filtered, rng)
        if _allowed(attack, history):
            return attack
    for attack in allowed:
        return attack
    return "low"


def tendency_notes(summary, limit=3):
    """Short human-readable notes for the bestiary and combat hint panel."""
    if not summary:
        return []
    notes = []
    turns = max(1, int(summary.get("turns", 0)))
    families = summary.get("families", {})
    outcomes = summary.get("outcomes", {})

    checks = (
        ("parry_high", 0.22, "leans on high parries"),
        ("parry_low", 0.22, "leans on low parries"),
        ("block", 0.18, "hides behind a closed guard"),
        ("feint", 0.18, "likes to feint before committing"),
        ("iaido", 0.15, "forces iaido openings"),
        ("dodge", 0.18, "dodges instead of reading the line"),
        ("sidestep", 0.18, "sidesteps heavy pressure"),
    )
    for key, threshold, label in checks:
        if families.get(key, 0) / float(turns) >= threshold:
            notes.append(label)

    attempts = outcomes.get("parry_attempts", 0)
    successes = outcomes.get("parry_successes", 0)
    if attempts >= 4 and successes / float(attempts) >= 0.6:
        notes.append("parries reliably")

    patterns = summary.get("patterns", {})
    if patterns:
        pattern, count = max(patterns.items(), key=lambda item: item[1])
        if count >= 2:
            notes.append("repeats the pattern: " + pattern)
    return notes[:limit]
