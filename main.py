"""Shadow Blade: Samurai Duelist — Ashen Province and Mistveil Lowlands.

A run through twenty stages across two regions. Start the game with:  py main.py
"""

from rich.console import Console
from rich.panel import Panel
import questionary

from combat import (
    ACTION_HELP,
    MINIBOSS_STANCE_UNLOCKS,
    SECRET_STANCE_ORDER,
    STANCES,
    STANCE_ORDER,
    play_fight,
)
from content import (
    BONUSES,
    DEVELOPER_CODE,
    FIGHTER_TYPES,
    ITEMS,
    ITEM_ORDER,
    MINIBOSSES,
    REGIONS,
    REGION_MINIBOSSES,
    TECHNIQUES,
    TOTAL_STAGES,
    region_for_stage,
)
from progress import load_unlocked_stances, unlock_stance
from run_state import RunState

console = Console()

# Testing-only shortcut. It never changes combat or rewards.
STAGE_TELEPORT_WORD = "aarav"


def reward_data(key):
    """Return item or bonus data for any reward key."""
    if key in ITEMS:
        return ITEMS[key]
    return BONUSES[key]


def show_title():
    """Draw the starting screen."""
    console.clear()
    console.print(Panel.fit(
        "[bold red]SHADOW BLADE[/bold red]\n"
        "[bold white]SAMURAI DUELIST[/bold white]\n\n"
        "[dim]Ashen Province & Mistveil Lowlands — Twenty Stages[/dim]",
        border_style="red",
        padding=(1, 6),
    ))


def show_instructions():
    """Explain the combat rules in a short, readable panel."""
    console.print()
    console.print("[bold cyan]How to duel[/bold cyan]")
    console.print("Each turn his behaviour hints at his next cut. Read the tell, then choose.")
    console.print("Three clean parries will cut most foes down. Three mistakes will kill you.")
    console.print(
        "A blade that flickers forward and withdraws is a feint: do not parry it — "
        "cut into it.\n"
    )

    for name, description in ACTION_HELP:
        console.print(f"  [bold white]{name}[/bold white] — [dim]{description}[/dim]")

    region_lines = "   ".join(
        f"[bold red]{region['name']}[/bold red] "
        f"[dim]({region['start']}-{region['end']})[/dim]"
        for region in REGIONS
    )
    console.print(f"\nRegions: {region_lines}")
    console.print("[dim]Unlocked techniques appear in your combat menu while charges remain.[/dim]")


def choose_stance(unlocked=None):
    """Show the base stances plus any permanent secret unlocks."""
    if unlocked is None:
        unlocked = load_unlocked_stances()

    stance_keys = list(STANCE_ORDER)
    for key in SECRET_STANCE_ORDER:
        if key in unlocked:
            stance_keys.append(key)

    console.print()
    console.print("[bold cyan]Choose your stance[/bold cyan]")
    console.print("Your stance lasts the whole run. It cannot be changed between stages.\n")

    for stance_key in stance_keys:
        stance = STANCES[stance_key]
        if stance.get("secret"):
            secret_note = "\n[bold yellow](permanent secret stance)[/bold yellow]"
        else:
            secret_note = ""
        console.print(Panel(
            f"[dim]{stance['summary']}[/dim]\n[white]{stance['passive']}[/white]"
            f"{secret_note}",
            title=f"[bold white]{stance['label']}[/bold white]",
            border_style="yellow" if stance.get("secret") else "grey37",
            padding=(0, 2),
        ))

    labels = [STANCES[key]["label"] for key in stance_keys]
    choice = questionary.select(
        "Take your stance:",
        choices=labels,
        pointer=">",
    ).ask()

    if choice is None:
        return None
    for stance_key in stance_keys:
        if STANCES[stance_key]["label"] == choice:
            return stance_key
    return None


def show_stage_banner(state, enemy):
    """Show the current region, stage number and enemy."""
    kind = enemy.get("kind", "regular")
    if kind == "boss":
        kind_text = "[bold red]MAJOR BOSS[/bold red]"
    elif kind == "miniboss":
        kind_text = "[bold yellow]MINI-BOSS[/bold yellow]"
    else:
        kind_text = "[white]ENEMY[/white]"

    region = state.current_region()
    console.print()
    console.print(Panel(
        f"[bold red]{region['name']}[/bold red] — Stage {state.stage} of {TOTAL_STAGES}\n"
        f"{kind_text}: [bold white]{enemy['name']}[/bold white]\n"
        f"[dim]Enemy HP {enemy['hp']}   |   Your HP {state.health}/{state.max_health}[/dim]",
        border_style="red",
        padding=(0, 2),
    ))


def show_region_introduction(region):
    """Introduce a new region without revealing any future fights."""
    console.print()
    console.print(Panel(
        f"[bold white]{region['name']}[/bold white]\n"
        f"[dim]{region.get('tagline', '')}[/dim]\n\n"
        f"[cyan]Stages {region['start']} to {region['end']}[/cyan]\n"
        f"[white]Your stance, health, items and techniques carry over. "
        "Only the land changes.[/white]\n\n"
        f"[dim]Read each new fighter's tells as if you had never seen a blade before.[/dim]",
        title="[bold cyan]A NEW REGION[/bold cyan]",
        border_style="cyan",
        padding=(1, 2),
    ))


def show_enemy_introduction(enemy):
    """Introduce the fighter before the duel, without revealing his next cut."""
    fighter_key = enemy.get("fighter")
    if not fighter_key or fighter_key not in FIGHTER_TYPES:
        return
    fighter = FIGHTER_TYPES[fighter_key]
    kind = enemy.get("kind", "regular")

    if kind == "boss":
        border = "red"
    elif kind == "miniboss":
        border = "yellow"
    else:
        border = "cyan"

    intel = enemy.get("intel", "No reliable intelligence on this fighter.")
    console.print()
    console.print(Panel(
        f"[bold white]{enemy['name']}[/bold white]\n"
        f"[bold red]{fighter['name']}[/bold red] — [dim]{fighter['style']}[/dim]\n\n"
        f"[cyan]Tendencies:[/cyan] {fighter['tendencies']}\n\n"
        f"[white]{fighter['description']}[/white]\n\n"
        f"[yellow]Intel:[/yellow] [italic]{intel}[/italic]\n\n"
        f"[dim]This describes the kind of fighter, not his next attack. "
        "Read each clue in the moment.[/dim]",
        title="Before the duel",
        border_style=border,
        padding=(1, 2),
    ))


def show_inventory(state):
    """Show health, techniques and carried items."""
    lines = [
        f"[bold cyan]Health:[/bold cyan] {state.health}/{state.max_health}",
        f"[bold cyan]Stance:[/bold cyan] {STANCES[state.stance]['label']}",
        "",
    ]

    if state.techniques:
        lines.append("[bold cyan]Techniques[/bold cyan]")
        for key, charges in state.techniques.items():
            data = TECHNIQUES[key]
            lines.append(
                f"  [white]{data['name']}[/white] {charges}/{data['max_charges']} "
                f"[dim]— {data['description']}[/dim]"
            )
    else:
        lines.append("[dim]Techniques: none unlocked.[/dim]")

    lines.append("")
    if state.items:
        lines.append("[bold cyan]Items[/bold cyan]")
        for key in ITEM_ORDER:
            count = state.item_count(key)
            if count > 0:
                data = ITEMS[key]
                lines.append(f"  [white]{data['name']} x{count}[/white] [dim]— {data['description']}[/dim]")
    else:
        lines.append("[dim]Items: none carried.[/dim]")

    if state.sharpened_edge > 0:
        lines.append("")
        lines.append("[bold cyan]Combat bonuses[/bold cyan]")
        lines.append(
            f"  [white]Sharpened Edge: {state.sharpened_edge} bank(s)[/white] "
            f"[dim]— {BONUSES['sharpened_edge']['description']}[/dim]"
        )

    console.print(Panel("\n".join(lines), title="Inventory", border_style="cyan", padding=(1, 2)))


def show_fight_result(outcome, enemy):
    """Show the ending message for one duel."""
    console.print()
    if outcome == "victory":
        console.print(Panel.fit(
            f"[bold green]VICTORY[/bold green]\n\n"
            f"{enemy['name']} falls.\n"
            "[dim]You clean your blade and look to the road ahead.[/dim]",
            border_style="green",
        ))
    elif outcome == "defeat":
        console.print(Panel.fit(
            "[bold red]DEFEAT[/bold red]\n\n"
            "Your blade falls to the dust.\n"
            "[dim]The Ashen Province claims another wanderer.[/dim]",
            border_style="red",
        ))
    else:
        console.print("[dim]You leave the duel.[/dim]")


def conduct_fight(state, enemy):
    """Run one real duel and store its result in the run state."""
    player_state = state.player_combat_state()
    result = play_fight(enemy, state.stance, player_state)
    state.apply_combat_result(result)
    return result["outcome"]


def show_miniboss_rewards(rewards, miniboss_key):
    """Show the guaranteed technique and useful reward after a mini-boss."""
    lines = []

    technique = TECHNIQUES[rewards["technique"]]
    lines.append(f"[bold cyan]Secret sword style:[/bold cyan] {technique['name']}")
    if rewards.get("technique_new"):
        lines.append(f"[dim]{technique['description']}[/dim]")
        lines.append("[cyan]Learned for the rest of this run.[/cyan]")
    else:
        lines.append("[dim]Already known — its charges are restored to full.[/dim]")

    lines.append("")
    item = reward_data(rewards["item"])
    lines.append(f"[bold green]Guaranteed reward:[/bold green] {item['name']}")
    lines.append(f"[dim]{item['description']}[/dim]")
    if rewards.get("item_message"):
        lines.append(f"[green]{rewards['item_message']}[/green]")

    console.print()
    console.print(Panel(
        "\n".join(lines),
        title=f"Mini-boss spoils — {MINIBOSSES[miniboss_key]['name']}",
        border_style="green",
        padding=(1, 2),
    ))


def unlock_miniboss_stance(miniboss_key):
    """Permanently unlock the mini-boss stance, once, and announce it."""
    stance_key = MINIBOSS_STANCE_UNLOCKS.get(miniboss_key)
    if not stance_key:
        return

    newly_unlocked, saved = unlock_stance(stance_key)
    if not newly_unlocked:
        return

    stance = STANCES[stance_key]
    miniboss_name = MINIBOSSES[miniboss_key]["name"]
    if saved:
        availability = "Available when you next choose a stance."
    else:
        availability = (
            "The permanent save could not be written, so this unlock may be lost."
        )

    console.print()
    console.print(Panel(
        f"[bold white]{stance['label']}[/bold white]\n"
        f"[dim]{stance['summary']}[/dim]\n\n"
        f"[white]{stance['passive']}[/white]\n\n"
        f"[cyan]{miniboss_name} has taught you a permanent stance.[/cyan]\n"
        f"[dim]{availability}[/dim]",
        title="[bold yellow]PERMANENT SECRET STANCE UNLOCKED[/bold yellow]",
        border_style="yellow",
        padding=(1, 2),
    ))


def choose_reward(state):
    """Offer three distinct usable rewards after a regular enemy."""
    keys = state.reward_choices()
    labels = []
    for key in keys:
        data = reward_data(key)
        labels.append(f"{data['name']} — {data['description']}")

    console.print()
    console.print("[bold cyan]Choose one reward[/bold cyan]")
    choice = questionary.select(
        "Claim:",
        choices=labels,
        pointer=">",
    ).ask()
    if choice is None:
        return
    key = keys[labels.index(choice)]
    result = state.grant_reward(key)
    color = "green" if result["applied"] else "yellow"
    console.print(f"[{color}]{result['message']}[/{color}]")


def developer_panel(state):
    """Offline playtesting panel for the two Stage 5 mini-bosses.

    Fights are real duels: current stance, health, items and techniques.
    They never advance, consume or reroll the normal Stage 5 encounter.
    """
    console.print()
    console.print(Panel(
        "[bold yellow]DEVELOPER MODE — PLAYTESTING[/bold yellow]\n"
        "[dim]Offline developer tool. Not part of normal play.[/dim]",
        border_style="yellow",
        padding=(1, 2),
    ))

    options = [
        "Fight The Ashen Brute",
        "Fight The Silent Fang",
        "Return to Stage 5",
    ]

    while True:
        choice = questionary.select(
            "Developer actions:",
            choices=options,
            pointer=">",
        ).ask()

        if choice is None or choice == "Return to Stage 5":
            return "return"

        key = "brute" if "Brute" in choice else "fang"
        enemy = dict(MINIBOSSES[key])
        enemy["profile_key"] = key

        show_enemy_introduction(enemy)
        outcome = conduct_fight(state, enemy)
        show_fight_result(outcome, enemy)

        if outcome == "abandoned":
            return "return"
        if outcome == "defeat":
            return "defeat"

        rewards = state.grant_miniboss_rewards(key)
        show_miniboss_rewards(rewards, key)
        unlock_miniboss_stance(key)
        healed = state.heal_after_victory()
        if healed:
            console.print(f"[green]Ashen Heart restores {healed} HP.[/green]")


def miniboss_choice_label(key):
    """Menu label for a regional mini-boss."""
    name = MINIBOSSES[key]["name"]
    if name.startswith("The "):
        name = name[4:]
    return f"{name} mini-boss"


def choose_stage_encounter(state, stage):
    """Choose a stage's fight for the testing teleport.

    Returns True when an encounter was chosen. The manual choice only
    changes this run's regional mini-boss value; ordinary runs keep
    their own roll.
    """
    region = region_for_stage(stage)
    pool = REGION_MINIBOSSES[region["key"]]
    choices = [f"Normal Stage {stage} encounter"]
    choices.extend(miniboss_choice_label(key) for key in pool)

    choice = questionary.select(
        f"Stage {stage} encounter:",
        choices=choices,
        pointer=">",
    ).ask()

    if choice is None:
        return False

    for key in pool:
        if choice == miniboss_choice_label(key):
            state.set_miniboss_encounter(region["key"], key)
            return True

    state.set_miniboss_encounter(region["key"], None)
    return True


def choose_stage_five_encounter(state):
    """Stage 5 helper kept for existing callers and tests."""
    return choose_stage_encounter(state, 5)


def ask_for_test_stage(state):
    """Ask for a stage number and move the current run there.

    Returns "teleport" when the run moved, "defeat" if the developer
    panel ended the run, and None when the player cancels or enters an
    invalid answer.
    """
    prompt = (
        f"Enter a stage number (1-{TOTAL_STAGES}), "
        "or speak the secret word:"
    )
    while True:
        answer = questionary.text(prompt, default="").ask()
        if answer is None:
            return None

        text = answer.strip().lower()
        if not text:
            console.print("[dim]The ashes stay silent.[/dim]")
            return None

        if text == STAGE_TELEPORT_WORD:
            state.stage_teleport_unlocked = True
            console.print("[green]The ashes open the hidden paths.[/green]")
            prompt = f"Enter a stage number (1-{TOTAL_STAGES}):"
            continue

        if text == DEVELOPER_CODE:
            result = developer_panel(state)
            if result == "defeat":
                return "defeat"
            return None

        if not text.isdigit():
            console.print(
                f"[yellow]The ashes need a stage number from 1 to {TOTAL_STAGES}.[/yellow]"
            )
            return None

        stage = int(text)
        if stage < 1 or stage > TOTAL_STAGES:
            console.print(
                f"[yellow]The ashes only know stages 1 to {TOTAL_STAGES}.[/yellow]"
            )
            return None

        if stage in (5, 15) and not choose_stage_encounter(state, stage):
            return None

        state.stage = stage
        console.print(f"[green]The ashes carry you to Stage {stage}.[/green]")
        return "teleport"


def preparation_menu(state, enemy):
    """Between-stage menu: inventory and the testing shortcuts.

    Consumables are deliberately not usable here: they belong to combat,
    where one may be used per duel.
    """
    console.print()
    console.print("[dim]Consumables are used during a duel, one per fight.[/dim]")
    while True:
        choices = [
            "Continue to the duel",
            "View inventory & techniques",
        ]
        if (
            state.stage in (1, 5, 15)
            or getattr(state, "stage_teleport_unlocked", False)
        ):
            choices.append("Speak to the Ashes")
        choices.append("Quit run")

        console.print()
        choice = questionary.select(
            "Prepare for the next fight:",
            choices=choices,
            pointer=">",
        ).ask()

        if choice is None or choice == "Quit run":
            return "quit"
        if choice == "Continue to the duel":
            return "continue"
        if choice == "View inventory & techniques":
            show_inventory(state)
        elif choice == "Speak to the Ashes":
            result = ask_for_test_stage(state)
            if result == "teleport":
                return "teleport"
            if result == "defeat":
                return "defeat"


def show_boss_reward(region, newly_earned):
    """Announce the major-boss blade for a region."""
    blade = ITEMS[region["boss_reward"]]
    note = "" if newly_earned else "\n[dim]Already earned in this run.[/dim]"
    console.print()
    console.print(Panel(
        "[bold yellow]MAJOR VICTORY REWARD[/bold yellow]\n"
        f"[bold white]{blade['name']}[/bold white] — legendary blade\n"
        f"[dim]{blade['description']}[/dim]{note}",
        title=f"{region['name']} — boss reward",
        border_style="yellow",
        padding=(1, 2),
    ))


def show_completion(state):
    """Show the completion screen for the region just cleared."""
    region = state.current_region()
    reward_key = region["boss_reward"]
    title = region.get("complete_title", f"{region['name'].upper()} COMPLETE")

    if state.has_item(reward_key):
        blade = ITEMS[reward_key]
        reward_text = (
            "[bold yellow]MAJOR VICTORY REWARD[/bold yellow]\n"
            f"[bold white]{blade['name']}[/bold white] — legendary blade\n"
            f"[dim]{blade['description']}[/dim]\n\n"
        )
    else:
        reward_text = (
            "[bold yellow]MAJOR VICTORY REWARD[/bold yellow]\n"
            "The gate opens before you.\n\n"
        )

    if region["key"] == "ashen":
        story = "The Ronin of the Ash Gate falls. The province is quiet at last."
    else:
        story = (
            "The Warden of the Drowned Gate falls. The lowlands are still at last.\n"
            "[dim]The Mistveil Lowlands are complete. The Obsidian Court "
            "awaits a future update.[/dim]"
        )

    console.print()
    console.print(Panel.fit(
        f"[bold green]{title}[/bold green]\n\n"
        f"{story}\n\n"
        f"{reward_text}"
        f"[dim]Final health: {state.health}/{state.max_health} — "
        "the road beyond is not yet written.[/dim]",
        border_style="green",
        padding=(1, 4),
    ))


def show_run_defeat(state):
    """Explain the run reset after a death."""
    console.print()
    console.print(Panel.fit(
        "[bold red]RUN OVER[/bold red]\n\n"
        f"You fell at Stage {state.stage} of {TOTAL_STAGES}.\n"
        "[dim]Stage, health, items and techniques will reset for a new run. "
        "Permanent stance unlocks remain.[/dim]",
        border_style="red",
    ))


def play_run(state):
    """Play every region in order with one persistent run state."""
    while True:
        region = state.current_region()
        if state.stage == region["start"] and state.stage > 1:
            show_region_introduction(region)

        enemy = state.current_enemy()
        show_stage_banner(state, enemy)
        show_enemy_introduction(enemy)

        preparation = preparation_menu(state, enemy)
        if preparation == "quit":
            return "quit"
        if preparation == "defeat":
            return "defeat"
        if preparation == "teleport":
            continue

        outcome = conduct_fight(state, enemy)
        show_fight_result(outcome, enemy)

        if outcome == "abandoned":
            return "quit"
        if outcome == "defeat":
            return "defeat"

        healed = state.heal_after_victory()
        if healed:
            console.print(f"[green]Ashen Heart restores {healed} HP.[/green]")

        kind = enemy.get("kind", "regular")
        if kind == "boss":
            region = state.current_region()
            newly_earned = state.grant_boss_reward(region["key"])
            if state.stage >= TOTAL_STAGES:
                state.completed = True
                return "completed"
            show_boss_reward(region, newly_earned)
            state.advance_stage()
            continue
        if kind == "miniboss":
            rewards = state.grant_miniboss_rewards(enemy["profile_key"])
            show_miniboss_rewards(rewards, enemy["profile_key"])
            unlock_miniboss_stance(enemy["profile_key"])
        else:
            choose_reward(state)

        state.advance_stage()


def main():
    """Show the start screen and keep offering full runs until the player quits."""
    show_title()
    show_instructions()

    choice = questionary.select(
        "\nEnter the Ashen Province?",
        choices=["Begin the run", "Quit"],
        pointer=">",
    ).ask()

    if choice != "Begin the run":
        console.print("[dim]You walk away from the Ashen Province.[/dim]")
        return

    while True:
        stance = choose_stance()
        if stance is None:
            console.print("[dim]You step back from the gate.[/dim]")
            return

        state = RunState(stance)
        console.print()
        console.print(Panel.fit(
            f"You settle into [bold white]{STANCES[stance]['label']}[/bold white].\n"
            f"[dim]{STANCES[stance]['passive']}[/dim]",
            border_style="cyan",
        ))

        outcome = play_run(state)

        if outcome == "completed":
            show_completion(state)
        elif outcome == "defeat":
            show_run_defeat(state)
        else:
            console.print("[dim]You leave the provinces.[/dim]")
            return

        again = questionary.select(
            "\nThe road waits. What now?",
            choices=["Restart Run", "Quit"],
            pointer=">",
        ).ask()

        if again != "Restart Run":
            console.print("[dim]You leave the provinces.[/dim]")
            return

        console.clear()
        show_title()
        show_instructions()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        console.print("\n[dim]The duel is abandoned.[/dim]")
