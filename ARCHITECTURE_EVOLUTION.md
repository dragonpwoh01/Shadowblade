# SHADOW BLADE — Architecture and Evolution Plan

Last updated: 2026-11-30

This document records the architecture inspection for the tactical-RPG
milestone. It is the integration plan for adaptive enemies, persistent
memory, stamina/posture, stateful combos and the expanded RPG interface.

## 1. Current architecture

```
content.py / late_content.py      static stages, enemies, items, techniques
             |
             v
        run_state.py              one run: stage, health, items, weapons
             |
             v
         combat.py                headless duel rules + terminal duel loop
             |
             v
           main.py                menus, run flow, reward screens
```

Supporting modules:

| Module | Responsibility |
|---|---|
| `movesets.py` | Pure data for all 27 compatible weapon/stance styles |
| `synergies.py` | Weapon compatibility matrix and synergy data |
| `animation.py` | Presentation-only cinematic helpers |
| `settings.py` | Presentation preferences, separate from save data |
| `progress.py` / `progress.json` | Permanent stance unlocks — protected |

### Important current behaviour

- `combat.resolve_turn()` is the headless rules core. It returns damage,
  messages and flags, and performs no I/O.
- `combat.play_fight()` owns the terminal duel loop and the enemy turn
  sequence. It currently draws from pre-built weighted attack lists.
- Enemy clues are generated after the attack is chosen. The clue system
  must remain fair: enemies never know the player's unsubmitted action.
- `run_state.py` stores only one run. Permanent unlocks stay in
  `progress.json`. Enemy learning must not touch either save.
- All 27 compatible pairs already have distinct movesets and traits.

## 2. Design constraints

1. Preserve the five original actions and their damage values.
2. Preserve all content, weapons, stances, rewards and saves.
3. Keep combat, memory and AI headless and testable.
4. No external APIs, databases or new dependencies.
5. AI must learn gradually, never read the player's pending action, and
   never alter its own damage or health to fake intelligence.
6. Every new system must work with animations disabled or instant.

## 3. New modules

| Module | Responsibility |
|---|---|
| `tactics.py` | Stamina/posture constants, tactical action data, action resolution for the new attack/defence/movement options, stateful combo tracker |
| `enemy_memory.py` | Versioned `enemy_memory.json`, atomic writes, backup, corruption recovery, bounded records, decay and family/faction inheritance |
| `enemy_ai.py` | Personalities, fight observation, behaviour analysis and adaptive attack-weight selection |
| `rpg_screens.py` | Character profile, equipment/weapon mastery, bestiary, intelligence records and combat history |

Each module is pure Python and free of terminal I/O except
`rpg_screens.py`, which is the presentation layer.

## 4. Combat resource model

### Stamina

- Player and enemy start each duel at 100.
- Actions have stamina costs; heavy and flashy options cost more.
- Stamina regenerates a little each turn.
- An action can still be attempted while exhausted, but it loses damage
  and leaves the fighter open. This preserves player agency while making
  endless powerful actions a bad strategy.
- Long-range and fast movesets adjust tactical costs.

### Posture

- Player and enemy start each duel at 100.
- Blocking, heavy impacts, failed reads and posture-focused moves reduce
  posture.
- Posture regenerates slowly.
- A posture break resets posture to a partial value, grants a temporary
  opening and adds a small damage bonus. It is never an automatic kill.
- Posture is informational in the combat panels and mechanically applied
  after the existing turn resolution.

## 5. Adaptive AI data flow

```
player action
     |
     v
FightObserver  ------>  current-fight behaviour
     |
     +------------->  enemy_memory (after the duel)
                              |
                       enemy / family / faction
                              |
                              v
                    BehaviourSummary
                              |
                              v
   base attack weights --> adaptive_weights() --> choose_next_attack()
                              |
                              v
                     fair clue generated after the attack
```

The AI never receives the player's pending choice. It uses only actions
that have already happened, plus the live combat situation.

### Memory levels

| Level | Example key | Weight |
|---|---|---|
| Individual | `enemy:Ashen Ronin` | 1.00 |
| Family | `family:aggressor` | 0.35 |
| Faction | `faction:ashen` | 0.15 |

Memory stores aggregate counters, bounded recent actions and bounded
combo patterns. It does not store every turn forever.

### Learning examples

- Frequent high parries raise low-attack and feint weights.
- Frequent blocking raises heavy/guard-break pressure.
- Frequent dodging raises tracking heavy attacks.
- Repeated opening-Iaido sequences raise interruption pressure.
- Repeated combos raise the enemy's feint/heavy response.
- A confident memory of repeated feints can reduce the player's safe
  Feint openings by one, but never below one.

### Fairness controls

- Base personality and encounter weights remain part of the mix.
- Learning is scaled by confidence and recency.
- Every personality has a mistake chance.
- Anti-repeat rules remain in force.
- No hidden damage, accuracy or health changes are permitted.
- Memory failure never prevents play.

## 6. Stateful combos

`tactics.ComboTracker` tracks offensive sequences:

- consecutive offensive actions build a step counter;
- a three-step sequence earns a finisher bonus;
- repeating the same attack triggers a read penalty;
- defensive/tempo actions reset the chain;
- after a finisher, the next attack has a recovery penalty;
- a combo is capped so it cannot loop for free damage.

The tracker returns messages and bonuses only; it never changes health.
`combat.play_fight()` applies them to the already-resolved turn.

## 7. Persistence

New file: `enemy_memory.json` (ignored by Git), with:

- schema version;
- per-record encounters/wins/actions/combos/recent behaviour;
- career totals and recent duel history;
- atomic temporary write;
- one `.bak` backup;
- corruption recovery from the backup;
- unknown future schema versions left untouched and treated as empty;
- `SHADOWBLADE_MEMORY_FILE` override for tests.

`progress.py` and `progress.json` are not modified.

## 8. UI plan

Combat screen additions:

- player panel: HP, stamina, posture, weapon, stance, opening/combo state;
- enemy panel: HP, stamina, posture, personality and known familiarity;
- grouped action menu: Attack / Defence / Movement / Tempo / Stance /
  Technique / Items, while preserving original action names.

Codex screens:

- Character profile and run status.
- Equipment and weapon mastery.
- Bestiary with encounter counts.
- Enemy intelligence records with learned tendencies.
- Combat history and career totals.

## 9. Milestones

1. Architecture report and baseline tests. **Complete — 43 tests**
2. Tactical actions, stamina/posture and combos. **Complete — 64 tests**
3. Observation and adaptive personalities. **Complete — 83 tests**
4. Versioned persistent memory and corruption tests. **Complete — 103 tests**
5. Combat integration, boss adaptation and memory hints. **Complete — 116 tests**
6. RPG/codex screens. **Complete — 127 tests**
7. Full regression, 27-pair checks, persisted-memory restart test.
   **Complete — 140 tests**
8. Commit and push. **Complete**

## 10. Implemented modules

| Module | Contents |
|---|---|
| `tactics.py` | Resources, weapon action pools, tactical resolution, posture, combos |
| `enemy_ai.py` | Personalities, observer, adaptive weights, tendency notes |
| `enemy_memory.py` | Versioned store, atomic save, backup recovery, decay |
| `rpg_screens.py` | Steel Codex builders and screens |
| `combat.py` | Live integration of resources, AI, memory, boss measures |
| `main.py` | Memory hand-off and Steel Codex entry points |

## 11. Non-negotiable regressions

- 20 stages, all names, HP and rewards unchanged.
- Six weapons, eight stances, 27 compatible pairs.
- Five original actions retain their rules.
- One consumable per duel.
- Mini-boss stance unlocks and boss blades unchanged.
- `progress.json` is not modified by this evolution.
- Existing tests continue to pass.
