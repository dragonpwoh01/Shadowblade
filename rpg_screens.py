"""RPG codex screens for Shadow Blade.

Presentation only. These screens read run state and persistent enemy
memory, but they never change combat, rewards or progression. A future
frontend can reuse the builder functions, which return plain text lines.
"""

from rich.panel import Panel
import questionary

import enemy_ai
from animation import menu_style
from combat_ui import select_menu
from content import (
    FIGHTER_TYPES,
    ITEMS,
    MINIBOSSES,
    STAGES,
    TECHNIQUES,
)
from enemy_memory import EnemyMemory
from synergies import (
    WEAPONS,
    WEAPON_ORDER,
    WEAPON_STANCE_COMPATIBILITY,
    compatibility_indicator,
    get_synergy,
)

CODEX_TITLE = "THE STEEL CODEX"
STANCE_LABELS = {
    "Chudan": "CHŪDAN — Balanced",
    "Jodan": "JŌDAN — Aggressive",
    "Gedan": "GEDAN — Defensive",
    "Hasso": "HASSO — Counterattack",
    "Gogan": "GŌGAN — Iron Mountain",
    "Kagero": "KAGERŌ — Shadow Flicker",
    "Mizukage": "MIZUKAGE — Water Shadow",
    "Kagebushi": "KAGEBUSHI — Shadow Warrior",
}


def _memory_or_none(memory):
    if memory is not None:
        return memory
    try:
        return EnemyMemory()
    except Exception:
        return None


def _region_name(stage):
    return "Ashen Province" if stage <= 10 else "Mistveil Lowlands"


def _enemy_profile(name):
    for stage in STAGES:
        if stage.get("name") == name:
            return dict(stage)
    for key, enemy in MINIBOSSES.items():
        if enemy.get("name") == name:
            profile = dict(enemy)
            profile.setdefault("stage", 5 if key in ("brute", "fang") else 15)
            return profile
    return {"name": name, "fighter": "unknown", "stage": 0}


def profile_lines(state):
    """Current run profile. Returns [] when no run is active."""
    if state is None:
        return []
    weapon = WEAPONS.get(state.equipped_weapon, {})
    stance = STANCE_LABELS.get(state.stance, state.stance)
    lines = [
        f"[bold cyan]Stance[/bold cyan]  {stance}",
        f"[bold cyan]Stage[/bold cyan]   {state.stage}/20 — {_region_name(state.stage)}",
        f"[bold cyan]Health[/bold cyan]  "
        f"{state.health}/{getattr(state, 'max_health', 15)}",
        f"[bold cyan]Weapon[/bold cyan]  {weapon.get('name', state.equipped_weapon)}",
        f"[bold cyan]Sharpened Edge[/bold cyan]  {state.sharpened_edge}",
        f"[bold cyan]Weapons carried[/bold cyan]  {len(state.weapons)}/6",
    ]
    if state.techniques:
        known = [
            f"{TECHNIQUES[key]['name']} {charges}/"
            f"{TECHNIQUES[key]['max_charges']}"
            for key, charges in state.techniques.items()
        ]
        lines.append("[bold cyan]Techniques[/bold cyan]  " + ", ".join(known))
    else:
        lines.append("[bold cyan]Techniques[/bold cyan]  none learned")
    carried = [
        f"{ITEMS[key]['name']} x{count}"
        for key, count in state.items.items()
        if count > 0
    ]
    lines.append(
        "[bold cyan]Pack[/bold cyan]  " + (", ".join(carried) if carried else "empty")
    )
    return lines


def armory_lines(state=None):
    """Weapon knowledge, compatibility and the current loadout."""
    collected = set(state.weapons) if state is not None else set()
    lines = []
    if state is None:
        lines.append("[dim]No active run. Showing the full weapon record.[/dim]")
    else:
        lines.append(
            f"[dim]Carried: {len(collected)}/6 — "
            f"equipped: {WEAPONS[state.equipped_weapon]['name']}[/dim]"
        )
    for weapon_key in WEAPON_ORDER:
        weapon = WEAPONS[weapon_key]
        marker = ""
        if state is not None:
            if state.equipped_weapon == weapon_key:
                marker = " [green](equipped)[/green]"
            elif weapon_key not in collected:
                marker = " [dim](not found)[/dim]"
        lines.append("")
        lines.append(
            f"[bold yellow]{weapon['name']}[/bold yellow]{marker}  "
            f"[dim]{weapon['speed']} speed · {weapon['range']} range[/dim]"
        )
        for stance in sorted(WEAPON_STANCE_COMPATIBILITY[weapon_key]):
            indicator = compatibility_indicator(weapon_key, stance)
            synergy = get_synergy(weapon_key, stance)
            lines.append(
                f"  {indicator} {stance:<9} "
                f"[cyan]{synergy['name']}[/cyan] — {synergy['description']}"
            )
    return lines


def bestiary_lines(memory=None):
    """Every stage fighter, tagged with personality and familiarity."""
    memory = _memory_or_none(memory)
    lines = [
        "[dim]Personalities describe temperament, never the next attack.[/dim]",
    ]
    current_region = None
    for enemy in STAGES:
        region = _region_name(enemy.get("stage", 1))
        if region != current_region:
            current_region = region
            lines.append("")
            lines.append(f"[bold red]{region.upper()}[/bold red]")
        personality = enemy_ai.personality_for(enemy)
        familiar = "Unknown"
        if memory is not None:
            familiar = memory.familiarity(enemy)["label"]
        kind = enemy.get("kind", "regular")
        tag = "" if kind == "regular" else f" [magenta]{kind}[/magenta]"
        lines.append(
            f"[bold]{enemy['stage']:>2}. {enemy['name']}[/bold]{tag} — "
            f"[cyan]{personality}[/cyan] · [dim]{familiar}[/dim]"
        )
    lines.append("")
    lines.append("[bold red]MINI-BOSSES[/bold red]")
    for key in ("brute", "fang", "heron", "widow"):
        enemy = MINIBOSSES.get(key)
        if not enemy:
            continue
        personality = enemy_ai.personality_for(enemy)
        familiar = "Unknown"
        if memory is not None:
            familiar = memory.familiarity(enemy)["label"]
        lines.append(
            f"[bold]{enemy['name']}[/bold] — [cyan]{personality}[/cyan] "
            f"· [dim]{familiar}[/dim]"
        )
    return lines


def encountered_enemies(memory):
    """Unique individual names already stored in memory."""
    names = []
    for key, record in memory.all_records().items():
        if not key.startswith("individual:"):
            continue
        name = record.get("name", "")
        if name and name not in names:
            names.append(name)
    return names


def intelligence_lines(memory, enemy):
    """Detailed learned record for one enemy."""
    memory = _memory_or_none(memory)
    if memory is None:
        return ["[yellow]Enemy memory is unavailable.[/yellow]"]
    info = memory.familiarity(enemy)
    personality = enemy_ai.personality_for(enemy)
    family = FIGHTER_TYPES.get(enemy.get("fighter"), {})
    lines = [
        f"[bold red]{enemy.get('name', 'Unknown')}[/bold red]",
        f"[cyan]Temperament[/cyan]  {personality} — "
        f"{enemy_ai.personality_data(personality)['style']}",
        f"[cyan]Fighter type[/cyan]  "
        f"{family.get('name', enemy.get('fighter', 'unknown'))}",
        f"[cyan]Stage[/cyan]  {enemy.get('stage', '?')}",
        "",
        f"[bold]Encounters[/bold]  {info['encounters']}   "
        f"[green]Wins {info['wins']}[/green]   "
        f"[red]Losses {info['losses']}[/red]",
        f"[bold]Familiarity[/bold]  {info['label']} "
        f"({int(info['confidence'] * 100)}% confidence)",
    ]
    notes = memory.notes_for(enemy)
    if notes:
        lines.append("")
        lines.append("[yellow]What he has learned about you:[/yellow]")
        for note in notes:
            lines.append("  • " + note)
    else:
        lines.append("")
        lines.append("[dim]He has not formed a clear habit yet.[/dim]")

    record = memory.individual_record(enemy)
    if record and record.get("history"):
        lines.append("")
        lines.append("[bold]Recent duels[/bold]")
        for entry in record["history"][-5:]:
            result = entry.get("result", "?")
            colour = "green" if result == "win" else "red"
            lines.append(
                f"  [{colour}]{result.upper()}[/{colour}] "
                f"Stage {entry.get('stage', '?')} — {entry.get('at', '')[:10]}"
            )
    return lines


def history_lines(memory=None, state=None):
    """Career totals and the last completed duels."""
    memory = _memory_or_none(memory)
    career = memory.career() if memory is not None else {
        "encounters": 0, "wins": 0, "losses": 0, "history": []
    }
    encounters = career.get("encounters", 0)
    wins = career.get("wins", 0)
    losses = career.get("losses", 0)
    rate = int(100 * wins / encounters) if encounters else 0

    lines = [
        "[bold cyan]CAREER[/bold cyan]",
        f"Duels: {encounters}   [green]Victories: {wins}[/green]   "
        f"[red]Defeats: {losses}[/red]   Win rate: {rate}%",
    ]
    if memory is not None:
        individual = [
            key for key in memory.all_records() if key.startswith("individual:")
        ]
        lines.append(
            f"Fighters recorded: {len(individual)}   "
            f"Memory schema: v{memory.data.get('version', '?')}"
        )
    if state is not None:
        lines.append(
            f"Current run: Stage {state.stage}/20, "
            f"{state.health}/{getattr(state, 'max_health', 15)} HP, "
            f"{state.stance} stance."
        )
    lines.append("")
    lines.append("[bold cyan]RECENT DUELS[/bold cyan]")
    history = career.get("history", [])
    if not history:
        lines.append("[dim]No duels recorded yet.[/dim]")
    for entry in reversed(history[-10:]):
        result = entry.get("result", "?")
        colour = "green" if result == "win" else "red"
        lines.append(
            f"  [{colour}]{result.upper():<4}[/{colour}] "
            f"Stage {entry.get('stage', '?'):>2} — "
            f"{entry.get('enemy', 'Unknown')} "
            f"[dim]{entry.get('at', '')[:10]}[/dim]"
        )
    return lines


def display_panel(console, title, lines):
    console.print()
    console.print(Panel(
        "\n".join(lines) if lines else "[dim]Nothing recorded yet.[/dim]",
        title=f"[bold]{CODEX_TITLE} — {title}[/bold]",
        border_style="cyan",
        padding=(1, 2),
    ))


def show_profile(console, state=None):
    lines = profile_lines(state)
    display_panel(
        console,
        "CHARACTER PROFILE",
        lines or ["[dim]No active run. Begin a run to write your profile.[/dim]"],
    )


def show_armory(console, state=None):
    display_panel(console, "ARMORY & MASTERY", armory_lines(state))


def show_bestiary(console, memory=None):
    display_panel(console, "BESTIARY", bestiary_lines(memory))


def show_intelligence(console, memory=None):
    memory = _memory_or_none(memory)
    names = encountered_enemies(memory) if memory is not None else []
    if not names:
        display_panel(
            console,
            "ENEMY INTELLIGENCE",
            ["[dim]No enemy has read you yet. Fight, and they will remember.[/dim]"],
        )
        return
    choice = select_menu(
        "Which fighter's record?",
        choices=names + ["Back"],
        pointer=">",
        style=menu_style(),
    ).ask()
    if choice is None or choice == "Back":
        return
    enemy = _enemy_profile(choice)
    display_panel(console, "ENEMY INTELLIGENCE", intelligence_lines(memory, enemy))


def show_history(console, memory=None, state=None):
    display_panel(console, "COMBAT HISTORY", history_lines(memory, state))


def codex_menu(console, state=None, memory=None):
    """Codex hub. Safe to open before, during or after a run."""
    memory = _memory_or_none(memory)
    while True:
        console.print()
        choice = select_menu(
            f"{CODEX_TITLE} — which record?",
            choices=[
                "Character profile",
                "Armory & mastery",
                "Bestiary",
                "Enemy intelligence",
                "Combat history",
                "Return",
            ],
            pointer=">",
            style=menu_style(),
        ).ask()
        if choice is None or choice == "Return":
            return
        if choice == "Character profile":
            show_profile(console, state)
        elif choice == "Armory & mastery":
            show_armory(console, state)
        elif choice == "Bestiary":
            show_bestiary(console, memory)
        elif choice == "Enemy intelligence":
            show_intelligence(console, memory)
        elif choice == "Combat history":
            show_history(console, memory, state)
