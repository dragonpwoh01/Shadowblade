# SHADOW BLADE — PROJECT STATUS

Last updated: 2026-11-29
Backup remote: `https://github.com/dragonpwoh01/Shadowblade.git`

## Current build

- Terminal game: `py main.py`
- Tests: `py -m unittest discover -s tests -t .`
- Regions implemented: Ashen Province (Stages 1–10) and Mistveil Lowlands
  (Stages 11–20). Obsidian Court and Awakenings are intentionally not
  implemented yet.
- Save file: `progress.json` (permanent stance unlocks only). No save
  format changes were made in this milestone.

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

## Tests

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

Result at commit time: **20 tests passed**.

## Deliberately deferred

- Stateful combo-step tracking (combo chains are authored and displayed,
  but the turn engine does not yet count action sequences).
- Boss-specific special-attack reactions beyond the data hooks.
- Pixel-art / Godot frontend. `presentation_keys()` returns IDs such as
  `nodachi_jodan/attack_1`; no terminal animation is faked.
- Obsidian Court (Stages 21–30) and the Awakening system.

## Next milestones

1. Wire combo chains into turn state (action-sequence tracking and
   finisher effects) with regression tests.
2. Add weapon-specific enemy reactions and weapon acquisition events.
3. Build a presentation adapter that maps `presentation_keys()` to a 2D
   engine without changing combat rules.
