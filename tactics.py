"""Tactical combat resources, expanded actions and stateful combos.

This module is pure rules: no Rich, Questionary or terminal imports.
It extends the original five actions without changing their resolution.
"""

from movesets import get_moveset

STAMINA_MAX = 100
POSTURE_MAX = 100
STAMINA_REGEN = 20
POSTURE_REGEN = 7
ENEMY_STAMINA_REGEN = 16
ENEMY_POSTURE_REGEN = 6
EXHAUSTED_DAMAGE_PENALTY = 2
POSTURE_BREAK_BONUS = 2
POSTURE_RESET_AFTER_BREAK = 42

TACTICAL_ACTIONS = (
    "Light Attack",
    "Heavy Attack",
    "Thrust",
    "Sweep",
    "Guard Break",
    "Guard",
    "Dodge",
    "Sidestep",
    "Retreat",
    "Pressure",
    "Recover",
    "Weapon Art",
)

ORIGINAL_ACTIONS = (
    "Parry High",
    "Parry Low",
    "Dash Slash",
    "Feint",
    "Iaido Strike",
)

OFFENSIVE_ACTIONS = set(TACTICAL_ACTIONS[:5]) | {
    "Dash Slash",
    "Iaido Strike",
    "Weapon Art",
}

STAMINA_COSTS = {
    "Parry High": 16,
    "Parry Low": 16,
    "Dash Slash": 22,
    "Feint": 12,
    "Iaido Strike": 32,
    "Light Attack": 14,
    "Heavy Attack": 28,
    "Thrust": 18,
    "Sweep": 20,
    "Guard Break": 26,
    "Guard": 8,
    "Dodge": 16,
    "Sidestep": 14,
    "Retreat": 10,
    "Pressure": 12,
    "Recover": 0,
    "Weapon Art": 34,
    "Shift Stance": 12,
}

STAMINA_GAINS = {
    "Retreat": 10,
    "Recover": 28,
    "Guard": 4,
}

# Existing techniques cost a little stamina too.
TECHNIQUE_COST = 24
CONSUMABLE_COST = 0

ENEMY_ATTACK_COSTS = {
    "high": 14,
    "low": 16,
    "heavy": 28,
    "feint": 10,
}

# Each weapon owns only part of the tactical move pool. The original five
# actions stay available to everyone, so existing play is never weakened.
WEAPON_TACTICAL_ACTIONS = {
    "kage": (
        "Light Attack", "Heavy Attack", "Thrust", "Guard Break",
        "Sidestep", "Pressure", "Weapon Art",
    ),
    "ash_gate_katana": (
        "Light Attack", "Thrust", "Sweep", "Sidestep", "Pressure",
        "Weapon Art",
    ),
    "tidebound_tachi": (
        "Heavy Attack", "Thrust", "Sweep", "Guard Break", "Retreat",
        "Weapon Art",
    ),
    "dual_blades": (
        "Light Attack", "Thrust", "Pressure", "Sidestep", "Weapon Art",
    ),
    "nodachi": (
        "Heavy Attack", "Thrust", "Sweep", "Guard Break", "Weapon Art",
    ),
    "kusarigama": (
        "Light Attack", "Thrust", "Sweep", "Guard Break", "Pressure",
        "Weapon Art",
    ),
}

COMMON_TACTICAL_ACTIONS = (
    "Guard", "Dodge", "Retreat", "Recover", "Shift Stance",
)

ACTION_GROUPS = (
    ("ATTACK", (
        "Light Attack", "Heavy Attack", "Thrust", "Sweep",
        "Guard Break", "Iaido Strike", "Weapon Art",
    )),
    ("DEFENCE", (
        "Parry High", "Parry Low", "Guard", "Dodge", "Sidestep",
    )),
    ("MOVEMENT", ("Dash Slash", "Retreat")),
    ("TEMPO", ("Feint", "Pressure", "Recover")),
    ("STANCE", ("Shift Stance",)),
)

TACTICAL_ACTION_HELP = (
    ("Light Attack", "A quick cut that punishes a feint and grazes through a read."),
    ("Heavy Attack", "Committed damage. Strong into a feint, risky into a charge."),
    ("Thrust", "Long-range pressure. Safer against low lines, weak into a charge."),
    ("Sweep", "Low damage, heavy posture pressure. Sets up a stagger."),
    ("Guard Break", "Breaks posture, but a committed charge punishes it."),
    ("Guard", "Reduces damage and restores posture. A heavy charge still hurts."),
    ("Dodge", "Evades high, low and feint lines; a heavy charge tracks you."),
    ("Sidestep", "Slips a heavy charge; high and low cuts still graze."),
    ("Retreat", "Gives ground, softens damage and recovers stamina."),
    ("Pressure", "Small damage and strong posture pressure; punishes a feint."),
    ("Recover", "Restores stamina and posture, but leaves you open."),
    ("Weapon Art", "The equipped style's named special. Costs heavy stamina."),
)


def is_offensive(action):
    return action in OFFENSIVE_ACTIONS


def technique_action(action):
    """True for a learned technique selected by its menu label."""
    return action in ("Iron Reversal", "Phantom Step", "Still Water", "Mist Step")


def stamina_cost(action, moveset=None):
    """Stamina cost for one action, adjusted by weapon speed."""
    if action.startswith("Consumable") or action.startswith("Use a consumable"):
        return CONSUMABLE_COST
    if technique_action(action):
        cost = TECHNIQUE_COST
    else:
        cost = STAMINA_COSTS.get(action, 10)

    if moveset:
        speed = moveset["basic"]["speed"]
        if speed == "Very Fast":
            cost -= 4
        elif speed == "Fast":
            cost -= 2
        elif speed == "Slow":
            cost += 4
    return max(0, cost)


def stamina_gain(action):
    return STAMINA_GAINS.get(action, 0)


def actions_for_weapon(weapon_key):
    """Tactical actions unlocked by one weapon, in menu order."""
    weapon_actions = WEAPON_TACTICAL_ACTIONS.get(weapon_key, ())
    ordered = [action for action in TACTICAL_ACTIONS if action in weapon_actions]
    ordered.extend(
        action for action in COMMON_TACTICAL_ACTIONS if action not in ordered
    )
    return tuple(ordered)


def spend_stamina(current, cost):
    """Spend stamina and report whether the fighter is now exhausted.

    Exhaustion never blocks an action; it only removes damage, so the
    player is never stuck without a legal choice.
    """
    remaining = max(0, current - max(0, cost))
    return remaining, remaining <= 0


def regenerate_stamina(current, amount=STAMINA_REGEN, maximum=STAMINA_MAX):
    return min(maximum, current + max(0, amount))


def apply_posture_damage(current, damage, maximum=POSTURE_MAX):
    """Return (new_posture, broke). A break resets to a partial guard."""
    remaining = max(0, current - max(0, damage))
    broke = remaining <= 0
    if broke:
        remaining = POSTURE_RESET_AFTER_BREAK
    return remaining, broke


def regenerate_posture(current, amount=POSTURE_REGEN, maximum=POSTURE_MAX):
    return min(maximum, current + max(0, amount))


def enemy_attack_cost(intent):
    return ENEMY_ATTACK_COSTS.get(intent, 14)


def _result():
    return {
        "player_damage": 0,
        "enemy_damage": 0,
        "messages": [],
        "parry_success": False,
        "defensive_failure": False,
        "opening_granted": False,
        "opening_used": False,
        "feint_failed": False,
        "counter_success": False,
        "technique_used": None,
        "baited": False,
        "tactical_action": None,
    }


def _range_bonus(moveset):
    if not moveset:
        return 0
    reach = moveset["basic"]["range"]
    return {"Long": 1, "Very Long": 2}.get(reach, 0)


def _art_damage(moveset):
    if not moveset:
        return 0
    traits = moveset["traits"]
    damage = 9 + traits.get("follow_up_damage", 0)
    if traits.get("technique_bonus"):
        damage += 1
    return damage


def resolve_tactical_action(action, intent, stance, moveset=None,
                            opening=False, counter_bonus=0):
    """Resolve one of the expanded tactical actions.

    The original five actions still live in combat.resolve_turn. Keeping
    these branches separate makes both systems easier to test.
    """
    result = _result()
    result["tactical_action"] = action
    attack_name = {
        "high": "high slash",
        "low": "low sweep",
        "heavy": "heavy charge",
        "feint": "feint",
    }.get(intent, "cut")
    range_bonus = _range_bonus(moveset)
    traits = moveset["traits"] if moveset else {}

    if action == "Light Attack":
        if intent == "feint":
            result["enemy_damage"] = 6
            result["messages"].append((
                "You cut into his unfinished feint for 6.", "green"
            ))
        elif intent == "heavy":
            result["enemy_damage"] = 3
            result["player_damage"] = 5
            result["messages"].append((
                "Your light cut grazes the charge. He answers for 5.", "red"
            ))
        else:
            result["enemy_damage"] = 4
            result["player_damage"] = 2
            result["messages"].append((
                f"You trade a quick cut for 4 and take 2 from his {attack_name}.",
                "yellow",
            ))

    elif action == "Heavy Attack":
        if intent == "feint":
            result["enemy_damage"] = 9
            result["messages"].append((
                "You step through the empty feint and drop a heavy cut for 9.",
                "green",
            ))
        elif intent == "heavy":
            result["enemy_damage"] = 5
            result["player_damage"] = 4
            result["messages"].append((
                "Steel meets steel. You deal 5 and take 4 from the charge.",
                "yellow",
            ))
        else:
            result["enemy_damage"] = 8
            result["player_damage"] = 2
            result["messages"].append((
                f"Your heavy cut lands for 8. His {attack_name} clips you for 2.",
                "green",
            ))

    elif action == "Thrust":
        damage = 5 + range_bonus
        if intent == "feint":
            result["enemy_damage"] = damage + 1
            result["messages"].append((
                f"You drive the point through his feint for {damage + 1}.",
                "green",
            ))
        elif intent == "low":
            result["enemy_damage"] = damage
            result["player_damage"] = 2
            result["messages"].append((
                f"Your thrust scores {damage}; the low sweep takes your leg for 2.",
                "yellow",
            ))
        elif intent == "heavy":
            result["enemy_damage"] = max(1, damage - 2)
            result["player_damage"] = 6
            result["messages"].append((
                "The charge eats your thrust. You deal little and take 6.",
                "red",
            ))
        else:
            result["enemy_damage"] = damage
            result["player_damage"] = 4
            result["messages"].append((
                f"The thrust lands for {damage}, but his high cut answers for 4.",
                "yellow",
            ))

    elif action == "Sweep":
        if intent == "low":
            result["enemy_damage"] = 5
            result["player_damage"] = 1
            result["messages"].append((
                "Your sweep wins the low line for 5 and takes only 1.", "green"
            ))
        elif intent == "heavy":
            result["enemy_damage"] = 2
            result["player_damage"] = 6
            result["messages"].append((
                "The sweep touches him for 2, but the charge lands for 6.",
                "red",
            ))
        else:
            result["enemy_damage"] = 4
            result["player_damage"] = 2
            result["messages"].append((
                "You sweep through his line for 4 and take 2.", "yellow"
            ))
        result["messages"].append((
            "The low cut steals his balance.", "cyan"
        ))

    elif action == "Guard Break":
        if intent == "feint":
            result["player_damage"] = 3
            result["messages"].append((
                "You commit to a guard break against empty air. He cuts you for 3.",
                "red",
            ))
        elif intent == "heavy":
            result["enemy_damage"] = 2
            result["player_damage"] = 7
            result["messages"].append((
                "Your guard break is too slow. The charge lands for 7.", "red"
            ))
        else:
            result["enemy_damage"] = 4
            result["player_damage"] = 2
            result["messages"].append((
                "You smash through his guard for 4 and 18 posture.", "green"
            ))
        result["messages"].append((
            "Guard breaks are about balance, not blood.", "dim"
        ))

    elif action == "Guard":
        if intent == "feint":
            result["messages"].append((
                "You keep your guard closed. The feint finds nothing.", "cyan"
            ))
        elif intent == "heavy":
            result["player_damage"] = 4
            result["messages"].append((
                "You catch part of the heavy charge. It still costs 4.", "yellow"
            ))
        else:
            result["player_damage"] = 2
            result["messages"].append((
                f"You smother the {attack_name}; only 2 gets through.", "cyan"
            ))
        result["messages"].append((
            "You settle your weight and recover posture.", "green"
        ))

    elif action == "Dodge":
        if intent == "heavy":
            result["player_damage"] = 4
            result["messages"].append((
                "The heavy charge tracks your roll and clips you for 4.", "red"
            ))
        else:
            result["messages"].append((
                f"You slip the {attack_name} cleanly and reset the distance.",
                "green",
            ))

    elif action == "Sidestep":
        if intent == "heavy":
            result["messages"].append((
                "You sidestep the charge at the last instant. It finds only dust.",
                "green",
            ))
        elif intent == "feint":
            result["messages"].append((
                "You refuse the bait and step off the line.", "cyan"
            ))
        else:
            result["player_damage"] = 2
            result["messages"].append((
                f"You sidestep, but his {attack_name} grazes you for 2.", "yellow"
            ))

    elif action == "Retreat":
        raw_damage = 8 if intent == "heavy" else (0 if intent == "feint" else 5)
        result["player_damage"] = max(0, raw_damage - 3)
        if result["player_damage"]:
            result["messages"].append((
                f"You give ground. The {attack_name} still costs "
                f"{result['player_damage']}.", "yellow",
            ))
        else:
            result["messages"].append((
                "You give ground and let the attack die in the air.", "cyan"
            ))
        result["messages"].append((
            "The space lets you recover your breath.", "green"
        ))

    elif action == "Pressure":
        if intent == "feint":
            result["enemy_damage"] = 5
            result["messages"].append((
                "You walk through the feint and pressure him for 5.", "green"
            ))
        elif intent == "heavy":
            result["enemy_damage"] = 2
            result["player_damage"] = 5
            result["messages"].append((
                "Your pressure is too eager. The charge costs you 5.", "red"
            ))
        else:
            result["enemy_damage"] = 2
            result["messages"].append((
                "You crowd his line for 2 and 12 posture.", "cyan"
            ))

    elif action == "Recover":
        if intent == "feint":
            result["messages"].append((
                "You recover while his feint wastes itself. He does not commit.",
                "cyan",
            ))
        else:
            result["player_damage"] = 8 if intent == "heavy" else 5
            result["messages"].append((
                f"You take a breath, and his {attack_name} lands for "
                f"{result['player_damage']}.", "red",
            ))
        result["messages"].append((
            "Stamina and posture return, but the exchange is his.", "yellow"
        ))

    elif action == "Weapon Art":
        if not moveset:
            result["player_damage"] = 3
            result["messages"].append((
                "Your weapon and stance do not share a weapon art. You lose 3 "
                "trying to force one.", "red",
            ))
        else:
            art_name = moveset["special"].split(" — ")[0]
            damage = _art_damage(moveset) + counter_bonus
            if opening:
                damage += 3
                result["opening_used"] = True
            if intent == "feint":
                result["enemy_damage"] = damage
                if traits.get("extra_safe_feint"):
                    result["opening_granted"] = True
                result["messages"].append((
                    f"{art_name} cuts through the feint for {damage}.", "green"
                ))
            elif intent == "heavy":
                if traits.get("dash_evades_heavy"):
                    result["enemy_damage"] = damage
                    result["messages"].append((
                        f"{art_name} slips the charge and lands for {damage}.",
                        "green",
                    ))
                else:
                    self_damage = 3
                    if traits.get("draw_guard"):
                        self_damage = max(1, self_damage - traits["draw_guard"])
                    result["enemy_damage"] = max(1, damage - 3)
                    result["player_damage"] = self_damage
                    result["messages"].append((
                        f"{art_name} catches the charge. You deal "
                        f"{max(1, damage - 3)} and take {self_damage}.", "yellow",
                    ))
            else:
                self_damage = max(0, 1 - traits.get("deflect", 0))
                result["enemy_damage"] = damage
                result["player_damage"] = self_damage
                if self_damage:
                    result["messages"].append((
                        f"{art_name} lands for {damage}; a grazing reply costs "
                        f"{self_damage}.", "green",
                    ))
                else:
                    result["messages"].append((
                        f"{art_name} lands cleanly for {damage}.", "green"
                    ))
            result["messages"].append((
                f"The art strains your stance: {damage} damage, heavy posture.",
                "cyan",
            ))

    else:
        result["messages"].append(("That tactical action is not recognised.", "dim"))

    return result


def posture_damage(action, intent, result):
    """Return (enemy_posture_damage, player_posture_damage)."""
    enemy_damage = result.get("enemy_damage", 0)
    player_damage = result.get("player_damage", 0)

    enemy_posture = min(24, 4 + enemy_damage) if enemy_damage else 0
    player_posture = min(22, 3 + player_damage) if player_damage else 0

    if action == "Guard Break" and enemy_damage:
        enemy_posture += 8
    if action == "Sweep" and enemy_damage:
        enemy_posture += 6
    if action == "Pressure" and enemy_damage:
        enemy_posture += 5
    if action == "Weapon Art" and enemy_damage:
        enemy_posture += 6
    if action in ("Guard", "Dodge", "Sidestep", "Retreat"):
        player_posture = max(0, player_posture - 3)
    if result.get("parry_success"):
        player_posture = 0
        enemy_posture += 4
    if result.get("opening_granted"):
        enemy_posture += 2
    if intent == "heavy" and player_damage:
        player_posture += 6

    return int(enemy_posture), int(player_posture)


class ComboTracker:
    """A bounded, stateful three-beat combo.

    Offensive actions build a chain. The second beat adds a little damage,
    the third is a finisher, and the next attack suffers recovery. Repeating
    the exact same cut is predictable and loses damage. Defensive actions
    clear the chain. This cannot produce infinite free damage because every
    finisher forces a recovery turn.
    """

    def __init__(self):
        self.step = 0
        self.sequence = []
        self.recovery = 0
        self.last_pattern = ""

    def reset(self):
        self.step = 0
        self.sequence = []
        self.recovery = 0

    def register(self, action, moveset=None):
        if not is_offensive(action):
            self.reset()
            return {
                "bonus": 0,
                "message": "",
                "step": 0,
                "finisher": False,
                "pattern": "",
            }

        previous = self.sequence[-1] if self.sequence else None
        self.sequence.append(action)
        self.sequence = self.sequence[-3:]
        pattern = " > ".join(self.sequence)
        bonus = 0
        message = ""
        finisher = False

        if self.recovery:
            self.recovery -= 1
            bonus = -1
            message = "The last finisher left you extended; this cut lacks weight."
        elif action == previous:
            bonus = -1
            message = "He has seen that exact cut before. Repetition costs you."
        else:
            self.step = min(3, self.step + 1)
            if self.step == 2:
                bonus = 1
                message = "The second beat follows the first."
            elif self.step >= 3:
                bonus = 2
                if moveset and moveset["basic"]["speed"] == "Slow":
                    bonus = 3
                message = "Three-beat finisher! The sequence closes the line."
                finisher = True
                self.step = 0
                self.recovery = 1

        self.last_pattern = pattern
        return {
            "bonus": bonus,
            "message": message,
            "step": self.step,
            "finisher": finisher,
            "pattern": pattern,
        }


def group_actions(actions):
    """Return [(group_name, [actions...]), ...] for the combat menu."""
    remaining = list(actions)
    grouped = []
    for group_name, group_actions_list in ACTION_GROUPS:
        present = [action for action in group_actions_list if action in remaining]
        if present:
            grouped.append((group_name, present))
            remaining = [action for action in remaining if action not in present]
    if remaining:
        grouped.append(("SPECIAL", remaining))
    return grouped


def grouped_actions_for_weapon(weapon_key):
    """Grouped tactical menu for one weapon, plus its original actions."""
    return group_actions(list(ORIGINAL_ACTIONS) + list(actions_for_weapon(weapon_key)))

