# ⚔️ SHADOW BLADE: SAMURAI DUELIST

### Every strike has a consequence. Every duel tests your discipline.

**SHADOW BLADE: SAMURAI DUELIST** is a high-lethality samurai roguelike built around precision, timing, tactical decisions and mastery of the blade.

Enter a dangerous world of rival warriors, deadly duels, secret fighting styles and powerful bosses. Read your opponent's intentions, choose your response carefully, and survive one encounter at a time.

Your weapon is your identity. Your stance is your philosophy. Your decisions determine whether you survive.

---

## 🥷 The Game

Shadow Blade is a terminal-based samurai combat game developed in Python.

Unlike conventional combat games that rely primarily on attacking repeatedly, Shadow Blade focuses on reading opponents and making deliberate decisions.

Enemies communicate their intentions through combat clues. Players must interpret those clues and choose between parrying, dodging, feinting, attacking or using special techniques.

Combat is dangerous, and careless decisions can quickly turn a duel against you.

The game combines:

- Tactical, high-lethality duels.
- Multiple weapons and fighting stances.
- Unique weapon–stance combinations.
- Enemy fighters with distinct personalities and attack tendencies.
- Mini-bosses and major boss encounters.
- Techniques, relics, consumables and rewards.
- Roguelike progression and permanent unlocks.

## ⚔️ Combat System

Every duel is a test of observation, timing and decision-making.

### Your combat actions

| Action | Purpose |
|---|---|
| Parry High | Defend against high attacks and create counterattack opportunities. |
| Parry Low | Defend against low attacks and punish the opponent. |
| Dash Slash | Evade certain attacks while striking back. |
| Feint | Mislead your opponent and create openings. |
| Iaido Strike | Deliver a powerful sword-draw attack, especially when an opening is available. |
| Light / Heavy / Thrust / Sweep | Expanded attacks with different risk, reach and posture pressure. |
| Guard Break / Pressure | Break balance and force a reaction rather than chase raw damage. |
| Guard / Dodge / Sidestep / Retreat | Defensive answers with distinct strengths and weaknesses. |
| Recover | Restore stamina and posture at the cost of giving up the exchange. |
| Weapon Art | The equipped weapon–stance style's named special attack. |
| Special Techniques | Use learned abilities with limited charges. |
| Consumables | Recover or gain an advantage during a duel. |

Not every weapon owns every move. Each weapon unlocks a distinct tactical
pool while keeping the five original actions available.

Enemies have different fighting tendencies. Some favour aggressive pressure, others use deception, defensive tactics or powerful committed attacks.

**Important:** An enemy's introduction describes its fighting style, not necessarily its next move. You must read each combat clue individually.

### Stamina and posture

Every fighter starts a duel with 100 stamina and 100 posture.

- Actions spend stamina. Running dry never blocks a choice, but the
  action loses force and leaves you open.
- Heavy impacts, guard breaks and failed reads damage posture. A posture
  break resets balance, creates an opening and adds a small damage bonus.
- Defensive actions and Recover restore posture; Guard and Recover also
  help stamina.

### Combos and adaptation

Offensive actions build a three-beat chain. The second beat adds damage,
the third is a finisher, and repeating the same cut is predictable.
Finishers force a recovery beat, defensive actions end the chain, and a
heavy hit can interrupt it.

Enemies observe your completed actions and gradually adjust their attack
mix. High parries invite low cuts and feints. Constant blocking invites
heavy pressure. Repeated feints and iaido openings invite punishment.
Learning is confidence-weighted and bounded, never a hidden stat bonus.

### Persistent enemy memory

Enemy memory is stored separately in `enemy_memory.json`.

- Individual, family and faction records remember prior encounters.
- Old memories decay, but are never erased just for being old.
- Recurring enemies and both bosses remember earlier duels.
- The save is versioned, written atomically, backed up, and recovers from
  corruption. A future schema version is never overwritten.
- Set `SHADOWBLADE_MEMORY_FILE` to use a different path. Memory failure
  never prevents play.

### The Steel Codex

Open the Steel Codex from the title menu or the preparation menu to view:

- your character profile and current run;
- the full armory, compatibility and mastery record;
- the bestiary with personalities and familiarity;
- enemy intelligence records and learned habits;
- career combat history.

## 🗡️ Weapons

Shadow Blade features six weapon definitions, each designed to provide a different fighting identity.

| Weapon | Combat identity |
|---|---|
| KAGE — The Shadow Blade | Balanced and adaptable swordplay. |
| Ash Gate Katana | Aggressive swordplay and pressure. |
| Tidebound Tachi | Controlled attacks and opening-based combat. |
| Dual Blades | Rapid attacks and follow-ups. |
| Nodachi | Heavy, committed attacks with extended reach. |
| Kusarigama | Sweeping attacks, deception and control. |

Weapons can be collected through progression and victory rewards. Collected weapons can be switched between encounters.

## 🥋 Fighting Stances

Your stance changes how you approach combat.

Shadow Blade features eight stances:

| Stance | Identity |
|---|---|
| Chūdan | Balanced — reliable and adaptable swordplay. |
| Jōdan | Aggressive — powerful overhead attacks. |
| Gedan | Defensive — low attacks and defensive control. |
| Hassō | Counter-focused — rapid counterattacks and follow-ups. |
| Gōgan — Iron Mountain | Strength and defensive resilience. |
| Kagerō — Shadow Flicker | Evasion, deception and misdirection. |
| Mizukage — Flowing Shadow | Fluid defensive movement and openings. |
| Kagebushi — Phantom Deceiver | Feints and deceptive combat techniques. |

Some stances are discovered through special encounters and permanent unlocks.

## 🔥 Weapon–Stance Synergy System

One of Shadow Blade's central features is its weapon–stance combination system.

Different weapons are compatible with different stances.

A compatible combination activates its dedicated synergy moveset.

The system includes:

- Unique basic attacks.
- Distinct attack patterns.
- Different speed and range characteristics.
- Three-step combo chains.
- Special attacks.
- Follow-up strikes.
- Recovery characteristics.
- Defensive properties.
- Technique affinities.

There are **27 compatible weapon–stance combinations**, each with its own defined moveset.

### Compatibility indicators

- 🟢 Green indicates a compatible combination that activates its synergy.
- 🔴 Red indicates an incompatible combination without its synergy bonus.

The objective is to make weapon and stance selection meaningful: choosing a different combination should change how you approach a duel.

## 👹 Enemies, Mini-Bosses and Bosses

Enemies are not simply targets with different health values.

Different fighter types have distinct attack tendencies, combat behaviour and clues.

Mini-bosses introduce additional challenges and can reward players with special techniques, relics and permanent fighting styles.

Some known encounters include:

- Ashen Brute
- Silent Fang
- The Pale Heron
- The Bell Widow
- Ronin of the Ash Gate
- Warden of the Drowned Gate

Major bosses provide important progression rewards, including special weapons.

## 🌏 Regions and Progression

The game is designed around a journey through increasingly dangerous regions.

### Region 1 — Ashen Province

**Stages 1–10**

A harsh opening region where players learn the fundamentals of samurai combat and face increasingly challenging opponents.

The region culminates in the Ronin of the Ash Gate.

### Region 2 — Mistveil Lowlands

**Stages 11–20**

A mysterious region of drowned paths, mist-covered shrines and dangerous warriors.

New enemies, mini-bosses, techniques, relics and the Warden of the Drowned Gate await.

### Region 3 — Obsidian Court

**Stages 21–30**

A planned future region featuring a black-glass citadel, mirror halls and powerful opponents.

### Future — Awakenings

An additional progression system planned beyond Stage 30.

*Planned content is not necessarily available in the current playable version.*

## 🏆 Rewards and Progression

Surviving encounters can provide:

- New weapons.
- Special techniques.
- Relics.
- Consumables.
- Permanent stance unlocks.
- Other run-based rewards.

Some rewards remain available permanently, while others are tied to the current run.

Understanding the difference between permanent progression and temporary rewards is important to long-term survival.

## 🎮 Installation and Setup

Shadow Blade currently runs as a Python terminal game on Windows.

### Requirements

- Windows
- Python 3
- pip
- A terminal that supports the game's interactive interface

### Download the game

1. Open the GitHub repository.
2. Select **Code**.
3. Select **Download ZIP**.
4. Extract the downloaded folder.

**GitHub Repository:**

https://github.com/dragonpwoh01/Shadowblade

### Install dependencies

Open Command Prompt inside the extracted ShadowBlade folder.

Run:

```bash
py -m pip install -r requirements.txt
```

### Launch the game

```bash
py main.py
```

Follow the on-screen menus and use the arrow keys to navigate interactive selections.

### Presentation settings

Open **Presentation settings** from the main menu to choose Cinematic, Normal, Fast or Instant animation speed, turn animations off, or enable reduced motion. During a stage introduction, press any key to skip the remaining scenes. Combat messages remain readable and the action menu never waits for an animation.

## 🛠️ Development

Shadow Blade is built using:

- **Python 3** — Core game implementation.
- **Rich** — Terminal presentation and visual interface.
- **Questionary** — Interactive menus and player selections.
- **pytest / unittest** — Testing and regression verification, as used by the project.

The project is being developed with a modular architecture, keeping combat systems, game data, progression and presentation as separate as practical.

### Long-term vision

The current terminal game is the foundation of a much larger project.

The long-term ambition is to evolve Shadow Blade into a polished 2D pixel-art action roguelite.

The intended visual direction draws inspiration from the pixel-art aesthetics of *Samurai Bringer* and *Otherworld Legends*, while maintaining its own world, combat identity and characters.

A future Godot-based presentation layer is being considered.

## 🚧 Development Status

Shadow Blade is an actively evolving project.

The latest reported development milestone includes:

- Six weapon definitions.
- Eight fighting stances.
- Twenty-seven compatible weapon–stance movesets.
- Weapon collection and switching.
- Combo-chain definitions.
- Special attacks and follow-up data.
- Compatibility indicators.
- Permanent stance progression.
- Ashen Province and Mistveil Lowlands content.
- Cinematic terminal presentation: staged encounter introductions,
  progressive panel reveals, animated combat beats, skippable scenes and
  configurable animation speed, reduced motion and animations-off modes.
- Stamina, posture and expanded weapon-specific tactical actions.
- Stateful three-beat combos with recovery and interruption.
- Adaptive enemy personalities with bounded, confidence-weighted learning.
- Persistent individual, family and faction memory in a separate save.
- Tactical boss phases for both major bosses.
- Steel Codex screens for profile, armory, bestiary, intelligence and
  combat history.

Further development includes future regions, additional weapon
acquisition events and the Awakening system.

Features and availability may change as development continues.

## ❤️ Credits

**SHADOW BLADE: SAMURAI DUELIST**

An independently developed samurai roguelike project.

GitHub: https://github.com/dragonpwoh01/Shadowblade

Thank you for checking out Shadow Blade.

**Read your opponent. Master your stance. Trust your blade.**

*The duel begins when you are ready.* ⚔️
