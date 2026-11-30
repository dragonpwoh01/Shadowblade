# SHADOW BLADE — PROJECT STATUS

Last updated: 2026-11-30
Backup remote: `https://github.com/dragonpwoh01/Shadowblade.git`

## Current build

- Terminal game: `py main.py`
- Tests: `py -m unittest discover -s tests -t .`
- Regions implemented: Ashen Province (Stages 1–10) and Mistveil Lowlands
  (Stages 11–20). Obsidian Court and Awakenings are intentionally not
  implemented yet.
- Save files: `progress.json` (permanent stance unlocks only) and
  `enemy_memory.json` (versioned adaptive enemy memory, generated at
  runtime and ignored by Git). Run progression remains in `RunState`
  and is never written to either file.

## Completed before this milestone (commit 31a73bb)

- Six weapon definitions and eight stances.
- Weapon–stance compatibility matrix with 🟢 / 🔴 indicators.
- Synergy data for compatible pairs, with bonus fields.
- In-run weapon collection list, equip/switch menu, and boss weapons.
- Full Stage 1–20 combat, techniques, mini-bosses and rewards.

## Milestone 1 — Unique weapon–stance movesets (this milestone)

New module `movesets.py` is pure data + helpers with no terminal imports.
Every one of the 27 compatible pairs owns a distinct style:

- basic attack name, speed tier, range tier and strike pattern
- three-step combo chain
- special attack and follow-up attack
- recovery and defensive character
- technique affinity
- presentation hooks (animation/effect IDs only, no drawing)

### Mechanical style traits

These change *how* a style fights, not just its damage number:

| Trait | Effect |
| --- | --- |
| `deflect` | Removes damage from a wrong parry read |
| `dash_evades_heavy` | Dash Slash slips a Heavy Charge with no damage |
| `extra_safe_feint` | Adds safe Feint openings per duel |
| `draw_guard` | Reduces the self-damage of an unopened Iaido |
| `follow_up_damage` | Adds a named follow-up strike after a parry |
| `technique_bonus` | Changes Iron Reversal / Still Water damage |

Incompatible pairs get **no** moveset and **no** traits, so they can never
silently receive a style bonus.

### Weapon collection and switching

- Dual Blades, Nodachi and Kusarigama can now be claimed as victory
  rewards and are added to the run's collected weapons.
- Claiming a weapon does not auto-equip it.
- Switching weapons between duels changes only `equipped_weapon`:
  health, stage, enemy phase, technique charges, items, Sharpened Edge
  and progression are untouched.
- Boss blades (Ash Gate Katana, Tidebound Tachi) keep their scripted
  rewards.

### Compatibility matrix

| Weapon | Compatible stances |
| --- | --- |
| KAGE | Chudan, Jodan, Gedan, Hasso, Gogan, Kagero, Mizukage, Kagebushi |
| Ash Gate Katana | Chudan, Jodan, Hasso, Gogan |
| Tidebound Tachi | Chudan, Hasso, Mizukage, Kagero |
| Dual Blades | Hasso, Kagero, Mizukage, Kagebushi |
| Nodachi | Jodan, Gogan, Hasso |
| Kusarigama | Gedan, Kagero, Mizukage, Kagebushi |

### Example identities

- **Chudan + KAGE — Balanced Shadow**: steady center-line cuts, small
  deflection, reliable counters.
- **Jodan + Nodachi — Heaven-Splitting Cleave**: slow, very long reach,
  heavy follow-up, long recovery, no deflection.
- **Hasso + Dual Blades — Twin-Fang Counter**: very fast, short reach,
  double follow-up, Dash Slash evades Heavy Charges.
- **Gedan + Kusarigama — Chain Entangle**: low sweeps, extra safe Feints,
  deflection and a stronger Still Water.

## Milestone 2 — Cinematic terminal UI and animation system

New modules:

- `animation.py` — reusable `Animator` with typewriter text, timed beats,
  animated separators, skippable introductions, short combat flourishes,
  a loading reveal and a shared arrow-key menu style.
- `settings.py` — presentation preferences in `settings.json` (ignored by
  Git). Unlocks still live only in `progress.json`; no save change.

### Presentation options

The main menu now offers **Presentation settings**:

- Speed: Cinematic, Normal, Fast or Instant.
- Animations: On/Off.
- Reduced motion: On/Off (prints everything, no delays).

Any key skips the rest of a stage introduction. Combat messages use a
faster reveal rate than atmosphere text, and the action menu never waits
on an animation.

### Screen flow

- Title and instructions reveal in sequence.
- Each encounter is staged: region/stage atmosphere → enemy reveal →
  fighter identity → scout intelligence → preparation menu.
- Region, boss reward, mini-boss spoils, permanent stance unlock,
  inventory, completion and death screens use separators and staged
  reveals instead of instant dumps.
- Combat adds short `PARRY`, `HIT`, `DASH`, `IAIDO`, `COUNTER`,
  `HEAVY CHARGE` and `READ` beats, plus an animated victory/defeat close.
- Weapon and reward menus keep the 🟢 / 🔴 indicators and use the shared
  menu styling.

### Windows and performance

- `sys.stdout`/`sys.stderr` are switched to UTF-8 with replacement on
  startup; unencodable separator/emoji characters fall back to ASCII.
- No new third-party dependencies. No full-screen redraw loop.
- Combat, rewards and progression logic were not changed.

### Milestone 2 refinement — cinematic presentation pass

The animation layer was extended without touching combat balance:

- `reveal_block()` stages panel content line by line with a left rule, so
  inventory, rewards, stance descriptions and weapon details appear in
  sequence instead of being dumped at once.
- `transition()` gives each screen a consistent animated divider.
- `flash_line()` animates combat and reward events in place on a real
  terminal and collapses to one clean line when output is redirected.
- Combat now has distinct PARRY, READ, COUNTER, IAIDO, DASH, HEAVY
  CHARGE, FEINT/OPENING, CUT and HIT beats. The result dictionary is
  never mutated.
- Weapon selection lists compact compatibility labels, then reveals the
  selected weapon's speed, range, synergy and moveset before equipping.
- The title, encounter intro, boss rewards, mini-boss spoils, secret
  stance unlock, inventory, preparation, completion and death screens
  use staged reveals and dramatic pauses.
- Introductions remain skippable with any key, and all new helpers obey
  animations off, reduced motion and instant speed.

## Milestone 3 — Tactical RPG evolution (this milestone)

New headless modules, all pure Python with no terminal imports:

- `tactics.py` — stamina/posture constants and helpers, weapon-specific
  tactical action pools, expanded action resolution, posture damage and a
  bounded stateful `ComboTracker`.
- `enemy_ai.py` — Berserker, Master, Assassin and Guardian personalities,
  in-fight `FightObserver`, confidence weighting, adaptive attack weights
  and tendency notes.
- `enemy_memory.py` — versioned `enemy_memory.json` with individual, family
  and faction records, decay, atomic writes, one backup, corruption
  recovery, future-schema protection and safe failure.
- `rpg_screens.py` — Steel Codex profile, armory mastery, bestiary, enemy
  intelligence and combat history screens.

Combat integration:

- `combat.play_fight()` now tracks stamina and posture per turn, applies
  exhaustion, posture breaks and combo bonuses, and offers grouped
  weapon-specific action menus while preserving the five original actions.
- Enemy attacks are selected live through `enemy_ai.choose_attack()` using
  only completed player actions plus prior memory. Clues are still drawn
  after the attack, so no clue can leak a pending choice.
- Bosses without authored phase data receive three tactical measures built
  from their existing weight cycle. Authored boss phases continue to win.
- A completed duel is recorded at individual, family and faction level.
  Memory write failure is swallowed and never blocks play.
- The title and preparation menus can open the Steel Codex.


`tests/test_movesets.py` covers:

- coverage: every compatible pair has a moveset; incompatible pairs do not
- required fields and unique presentation keys
- 🟢 / 🔴 indicators updating with weapon and stance
- deflect, heavy-charge evasion, follow-up, guarded draw and technique
  affinity actually changing `resolve_turn` results
- weapon claiming, duplicate prevention, and switching preserving health,
  stage, techniques and Sharpened Edge
- consumables still work after the weapon context change (regression fix
  for a pre-existing `NameError` in `apply_consumable`)

`tests/test_animation.py` covers:

- instant, reduced-motion and animations-off modes never sleep
- normal speed animates and still prints the complete text
- any key skips the rest of an introduction
- separator width, terminal-safe fallbacks and non-mutating combat beats
- settings defaults, round trip, invalid values and env override

`tests/test_ui_smoke.py` covers:

- title, instructions, region introduction and encounter intro screens
- inventory, armory/weapon detail, reward, mini-boss and boss screens
- completion, defeat and duel-result screens
- stance, preparation and presentation-settings screens
- skipped introductions printing their full content without delays
- every staged temporary file is written to a temporary directory, not
  the project folder

`tests/test_tactics.py` covers:

- every weapon's tactical pool, including distinct pools and the five
  original actions
- stamina costs, exhaustion, regeneration, posture breaks and recovery
- tactical attack/defence outcomes, weapon arts and combo tracking

`tests/test_enemy_ai.py` covers:

- personality mapping for every fighter, boss defaults and explicit tags
- bounded observation, intent/outcome counters and combo patterns
- confidence-scaled adaptation, positive bounded weights and anti-repeat
- tendency notes and mistake-path legality

`tests/test_enemy_memory.py` covers:

- three memory levels, weighting and decay
- atomic writes, backups and corrupt-main recovery
- future-schema read-only protection, malformed records and write failure
- recurring enemies, bosses, bounded history and family inheritance

`tests/test_combat_integration.py` covers:

- grouped menus, original actions and weapon-specific moves
- live special telegraphs, clues and memory hints
- tactical turns, persisted victories and memory-failure safety

`tests/test_rpg_screens.py` covers:

- profile, armory, bestiary, intelligence and history content
- familiarity and learned habits
- codex navigation before and during a run

`tests/test_regression_contract.py` covers:

- all 20 stage names, HP and kinds
- six weapons, eight stances and 27 compatible pairs
- every pair resolving every unlocked tactical action
- separate progress and memory saves, including process restart
- all 20 stages reaching victory in a scripted duel
- both bosses exposing three tactical phases

Result at commit time: **140 tests passed**.

Additional manual smoke checks (fast mode, StringIO console): a full
29-turn duel using scripted parries completed in 0.62 s and printed the
combat markers, confirming the action menu and animation paths remain
responsive. Arrow-key navigation still uses the existing Questionary
prompts; real keypress navigation was not automated in this environment.

## Deliberately deferred

- Pixel-art / Godot frontend. `presentation_keys()` returns IDs such as
  `nodachi_jodan/attack_1`; no terminal animation is faked.
- Obsidian Court (Stages 21–30) and the Awakening system.
- Mid-fight stance switching and weapon acquisition events between duels.
- True colour fades: terminals limit this, so transitions use reveals,
  separators and beats instead of flicker-prone redraw loops.

## Next milestones

1. Add weapon-specific enemy reactions and weapon acquisition events.
2. Build a presentation adapter that maps `presentation_keys()` to a 2D
   engine without changing combat rules.
3. Expand the codex with per-weapon usage mastery once weapon-use tracking
   is added to run history.
