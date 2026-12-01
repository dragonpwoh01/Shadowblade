"""Pure combat action catalogue shared by the rules and the combat UI.

Everything here is data and small pure functions: no Rich, no
Questionary, no terminal input. The UI asks this module what is legal
right now; ``combat.play_fight`` stays responsible for executing the
chosen action. Keeping selection data separate from execution is what
allows a future real-time or hybrid front end to reuse the same rules.
"""

from dataclasses import dataclass, field

from content import ITEMS, TECHNIQUES
from movesets import get_moveset
from stance_data import SECRET_STANCE_ORDER, STANCE_ORDER, STANCES
from synergies import WEAPON_STANCE_COMPATIBILITY
import tactics

# Primary contextual buttons shown at the bottom of the duel screen.
# Each entry is (category id, label).
MAIN_BUTTONS = (
    ("attack", "ATTACK"),
    ("defend", "DEFEND"),
    ("movement", "DODGE / MOVE"),
    ("techniques", "TECHNIQUES"),
    ("weapon_art", "WEAPON ART"),
    ("stance", "STANCE"),
    ("inventory", "INVENTORY"),
)

CATEGORY_TITLES = {
    "attack": "ATTACK — choose a strike",
    "defend": "DEFEND — read the line and answer",
    "movement": "DODGE / MOVE — change the distance",
    "techniques": "TECHNIQUES — limited charges",
    "weapon_art": "WEAPON ART — the style's signature cut",
    "stance": "STANCE — shift your guard",
    "inventory": "INVENTORY — one consumable per duel",
    "consumable_tech": "RESTORE WHICH TECHNIQUE?",
    "leave_confirm": "LEAVE THE DUEL?",
}

CATEGORY_HINTS = {
    "attack": "Every strike here is legal for your equipped weapon.",
    "defend": "A parry reads the line; a guard absorbs the weight.",
    "movement": "Movement changes distance and can slip a committed cut.",
    "techniques": "Charges are spent for the rest of the run.",
    "weapon_art": "Weapon Arts cost heavy stamina but hit hard.",
    "stance": "Only unlocked, compatible stances are listed.",
    "inventory": "Using an item does not pass the turn.",
}


@dataclass(frozen=True)
class MenuOption:
    """One clickable choice in the contextual panel."""

    label: str
    kind: str = "action"       # action | category | stance | consumable | back | leave | notice
    value: str = ""
    enabled: bool = True
    detail: str = ""
    reason: str = ""
    extra: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Selection:
    """What the engine should execute after the player chooses."""

    kind: str = "abandon"      # action | consumable | stance | abandon
    action: str = ""
    key: str = ""
    stance: str = ""
    technique_key: str = ""


# Original actions and their readable help. Tactical help comes from
# tactics.TACTICAL_ACTION_HELP so both menus stay in sync.
_ORIGINAL_HELP = {
    "Parry High": "Stops a high slash, counters hard, and opens a safe Iaido.",
    "Parry Low": "Stops a low sweep, counters hard, and opens a safe Iaido.",
    "Dash Slash": "Dependable light damage. Slips high and low, but not heavy.",
    "Feint": "Evades any line and can open one safe Iaido. Do not repeat it.",
    "Iaido Strike": "A heavy draw-cut. Safe only from an opening.",
    "Weapon Art": "The equipped style's named special. Costs heavy stamina.",
    "Dodge": "Evades high, low and feint lines; a heavy charge tracks you.",
    "Sidestep": "Slips a heavy charge; high and low cuts still graze.",
    "Retreat": "Gives ground, softens damage and recovers stamina.",
    "Recover": "Restores stamina and posture, but leaves you open.",
    "Guard": "Reduces damage and restores posture. A heavy charge still hurts.",
}

ACTION_DETAILS = dict(_ORIGINAL_HELP)
ACTION_DETAILS.update(dict(tactics.TACTICAL_ACTION_HELP))

# Action pools. Original actions stay available to every weapon; the
# tactical moves are filtered against the weapon's real pool.
ATTACK_POOL = (
    "Light Attack", "Heavy Attack", "Thrust", "Sweep", "Guard Break",
    "Dash Slash", "Iaido Strike", "Feint", "Pressure",
)
DEFEND_POOL = ("Parry High", "Parry Low", "Guard", "Recover")
MOVEMENT_POOL = ("Dodge", "Sidestep", "Retreat", "Dash Slash")

CONSUMABLE_KEYS = ("healing_elixir", "spirit_elixir", "mist_tonic")


def display_name(action):
    """A short uppercase label for a button."""
    return action.upper()


def action_detail(action, moveset=None):
    detail = ACTION_DETAILS.get(action, "")
    if moveset and action == "Weapon Art":
        special = moveset.get("special")
        if special:
            detail = special
    return detail


def actions_for_weapon(weapon_key):
    return set(tactics.actions_for_weapon(weapon_key or "kage"))


def attack_options(weapon_key):
    """Legal offensive choices for this weapon, in a stable menu order."""
    pool = actions_for_weapon(weapon_key)
    options = []
    for action in ATTACK_POOL:
        if action in ("Feint", "Iaido Strike", "Dash Slash") or action in pool:
            options.append(MenuOption(
                label=display_name(action),
                kind="action",
                value=action,
                detail=action_detail(action),
            ))
    return options


def defend_options(weapon_key):
    options = []
    for action in DEFEND_POOL:
        options.append(MenuOption(
            label=display_name(action),
            kind="action",
            value=action,
            detail=action_detail(action),
        ))
    return options


def movement_options(weapon_key):
    options = []
    for action in MOVEMENT_POOL:
        options.append(MenuOption(
            label=display_name(action),
            kind="action",
            value=action,
            detail=action_detail(action),
        ))
    return options


def technique_options(techniques, moveset=None):
    """Unlocked techniques with charges and stamina costs shown."""
    options = []
    for key, data in TECHNIQUES.items():
        if key not in techniques:
            continue
        charges = int(techniques.get(key, 0))
        maximum = data["max_charges"]
        cost = tactics.stamina_cost(data["action"], moveset)
        label = f"{data['name'].upper()}  {charges}/{maximum}"
        options.append(MenuOption(
            label=label,
            kind="action",
            value=data["action"],
            enabled=charges > 0,
            detail=f"{data['description']}  Cost: {cost} stamina.",
            reason="No charges remaining.",
            extra={"charges": charges, "cost": cost},
        ))
    if not options:
        options.append(MenuOption(
            label="NO TECHNIQUES LEARNED",
            kind="notice",
            enabled=False,
            detail="Mini-boss victories teach techniques.",
        ))
    return options


def weapon_art_option(weapon_key, stance):
    moveset = get_moveset(weapon_key, stance)
    special = moveset.get("special") if moveset else ""
    cost = tactics.stamina_cost("Weapon Art", moveset)
    label = "USE WEAPON ART"
    if special:
        name = special.split("—")[0].strip()
        label = f"USE {name.upper()}"
    return MenuOption(
        label=label,
        kind="action",
        value="Weapon Art",
        detail=f"{special or 'A signature cut.'}  Cost: {cost} stamina.",
        extra={"cost": cost},
    )


def stance_options(current_stance, weapon_key, unlocked_stances=None):
    """Unlocked stances that are compatible with the equipped weapon."""
    unlocked = set(unlocked_stances or ())
    unlocked.update(STANCE_ORDER)
    if current_stance:
        unlocked.add(current_stance)
    compatible = WEAPON_STANCE_COMPATIBILITY.get(weapon_key or "kage", set())
    available = list(STANCE_ORDER)
    available.extend(
        stance for stance in SECRET_STANCE_ORDER
        if stance in unlocked and stance not in available
    )
    if current_stance and current_stance not in available:
        available.append(current_stance)

    options = []
    for stance in available:
        if stance not in unlocked:
            continue
        if stance not in compatible and stance != current_stance:
            continue
        data = STANCES.get(stance, {})
        is_current = stance == current_stance
        options.append(MenuOption(
            label=stance.upper() + ("  •" if is_current else ""),
            kind="stance",
            value=stance,
            enabled=not is_current,
            detail=f"{data.get('summary', '')} {data.get('passive', '')}".strip(),
            reason="Already in this stance.",
            extra={"current": is_current},
        ))
    if not options and current_stance:
        data = STANCES.get(current_stance, {})
        options.append(MenuOption(
            label=current_stance.upper() + "  •",
            kind="stance",
            value=current_stance,
            enabled=False,
            detail=f"{data.get('summary', '')} {data.get('passive', '')}".strip(),
            reason="Already in this stance.",
            extra={"current": True},
        ))
    return options


def usable_consumables(items, health, max_health, techniques):
    """The same legality rules the duel engine uses."""
    usable = []
    if items.get("healing_elixir", 0) > 0 and health < max_health:
        usable.append("healing_elixir")
    if items.get("mist_tonic", 0) > 0 and health < max_health:
        usable.append("mist_tonic")
    if items.get("spirit_elixir", 0) > 0 and technique_targets(techniques):
        usable.append("spirit_elixir")
    return usable


def technique_targets(techniques):
    return [
        key for key, charges in techniques.items()
        if key in TECHNIQUES and charges < TECHNIQUES[key]["max_charges"]
    ]


def inventory_options(items, health, max_health, techniques, consumable_used):
    usable = set(usable_consumables(items, health, max_health, techniques))
    options = []
    for key in CONSUMABLE_KEYS:
        count = int(items.get(key, 0))
        if count <= 0:
            continue
        data = ITEMS[key]
        enabled = (not consumable_used) and key in usable
        if consumable_used:
            reason = "You already used one consumable this duel."
        elif key == "healing_elixir" and health >= max_health:
            reason = "Health is already full."
        elif key == "mist_tonic" and health >= max_health:
            reason = "Health is already full."
        elif key == "spirit_elixir" and not technique_targets(techniques):
            reason = "Every technique is at full charges."
        else:
            reason = ""
        options.append(MenuOption(
            label=f"{data['name'].upper()}  x{count}",
            kind="consumable",
            value=key,
            enabled=enabled,
            detail=data.get("description", data.get("desc", "")),
            reason=reason,
        ))
    if not options:
        options.append(MenuOption(
            label="NO CONSUMABLES",
            kind="notice",
            enabled=False,
            detail="Rewards and mini-boss spoils can add elixirs to your pack.",
        ))
    return options


def spirit_target_options(techniques):
    options = []
    for key in technique_targets(techniques):
        data = TECHNIQUES[key]
        options.append(MenuOption(
            label=data["name"].upper(),
            kind="consumable",
            value="spirit_elixir",
            detail=f"Restore one charge ({techniques[key]}/{data['max_charges']}).",
            extra={"technique_key": key},
        ))
    return options


def category_options(category, *, weapon_key, stance, techniques, items,
                     health, max_health, consumable_used, current_stance=None,
                     unlocked_stances=None):
    """Build the options for one contextual category."""
    if category == "attack":
        return attack_options(weapon_key)
    if category == "defend":
        return defend_options(weapon_key)
    if category == "movement":
        return movement_options(weapon_key)
    if category == "techniques":
        return technique_options(techniques)
    if category == "weapon_art":
        return [weapon_art_option(weapon_key, stance)]
    if category == "stance":
        return stance_options(
            current_stance or stance, weapon_key, unlocked_stances
        )
    if category == "inventory":
        return inventory_options(
            items, health, max_health, techniques, consumable_used
        )
    if category == "consumable_tech":
        return spirit_target_options(techniques)
    return []
