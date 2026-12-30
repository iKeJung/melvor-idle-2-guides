---
name: gear-compare
description: "Compare Melvor Idle 2 equipment, upgrades, and armor sets using installed game data and the player's live local save. Use when deciding which item to craft, upgrade, or equip."
---

# Gear Compare

Compare equipment, `(u)` upgrades, and armor sets for **Melvor Idle 2** using the installed game package and the player's live autosave. Write all repository content in English, preserving official English game item names. Follow the root [AGENTS.md](../../../AGENTS.md) rules.

## Workflow

### 1. Load installed game data

Do not rely on wikis that may mix in Melvor Idle 1 data or lag behind the current Steam build. Load `MelvorBase.json` directly from the installed executable via `tools/character_state/extract.py`:

```python
import sys
sys.path.insert(0, "tools/character_state")
import extract

exe = extract.paths.find_exe()
data, origin = extract.game_data(exe)
objs = data["Objects"]
```

Inspect these collections for every item under comparison:

- `Objects["Item"]` — display name, sell value, and `Capabilities["MelvorBase:Equipment"]` (`Type`, `OccupiesSlots`, `Requirements`, `Stats.Stats`, `Stats.PowerRatings`, `Stats.ProtectionRatings`, `Bonuses`).
- `Objects["EquipmentSetBonus"]` — set membership (`Items`) and piece-count thresholds (`Bonuses[].ItemCount` and `Modifiers`).
- `Objects["ArtisanRecipe"]` — crafting level, unlock requirements (such as Astrology major nodes or quests), ingredients, steps, and base XP.
- `Objects["ItemUpgrade"]` — upgrade targets (for example `(u)` variants), `RootItems`, and full item/currency `Costs`.

Record `origin["sha256"]` (and the Steam `buildid` if available) as the data provenance.

### 2. Refresh and inspect the live character save

Run from the repository root before making a personalized recommendation:

```powershell
.\extract-character.ps1
```

(Or use `.\query-character.ps1` for focused skill/stat lookups.) Never silently fall back to a stale cached snapshot after an error; report the failure and any limitation explicitly.

Inspect `data/character/decoded_state.json` for:

- `equipment` and `equipment_loadouts` — currently worn pieces (especially pieces belonging to an `EquipmentSetBonus` set) and alternate combat loadouts.
- `bank` and `currencies` — owned base items, upgrade/crafting materials, and GP.
- `skills` — relevant combat and artisan levels (`Defence`, `Attack`, `Ranged`, `Magic`, `Smithing`, etc.).
- `astrology`, `quests`, and `shop_purchases` — unlocks required by recipes or upgrades.

Note the snapshot's save version, save timestamp, and `warnings` (from `data/character/state.json` or script output).

### 3. Compare across all four dimensions

1. **Standalone stats and upgrades**: Compare `ProtectionRatings`, `PowerRatings`, offensive/defensive `Stats`, negative style penalties, `Bonuses`, `Requirements`, and whether either item has an `ItemUpgrade` `(u)` variant.
2. **Set bonus thresholds**: Check whether equipping or removing a piece crosses an `EquipmentSetBonus` threshold (for example, gaining or losing a 3-of-4 piece bonus).
   - If the candidate piece is the piece that activates the set bonus, value the set bonus alongside its standalone stats.
   - If enough other set pieces are already worn to keep the threshold active, evaluate the slot strictly on standalone stats.
3. **Combat stat mechanics**: When comparing different stat types (such as flat `Armour` vs. `ProtectionRatings`), verify how they interact in `tools/character_state/vendor/melvor2sim/combat.py` rather than guessing from Melvor Idle 1 rules. For example, `Armour` subtracts flat damage per incoming hit while not armour-broken, whereas `ProtectionRatings` scales mitigation differently.
4. **Cost vs. stock and longevity**: Compare `ArtisanRecipe` / `ItemUpgrade` material and GP costs against the player's banked stock and how close they are to the next equipment tier. Distinguish items that are cheap to craft from upgrades that consume large stacks of bars or GP.

### 4. Escalate to combat simulation when needed

When the trade-off depends on full DPS, kill rate, auto-eat thresholds, or consumable endurance against specific monsters or dungeons, run (or recommend) the local combat comparator from the repository root:

```powershell
.\compare-combat.ps1
```

See [tools/character_state/README.md](../../../tools/character_state/README.md#combat-comparison) for `-Skill`, `-Loadout`, `-Target`, `-Stance`, and `-Hours` options.

## Output checklist

- Present a concise side-by-side stat and requirement table from `MelvorBase.json`.
- Highlight any set bonus threshold impact and explain the relevant mechanic (`Armour` vs. `ProtectionRatings`, etc.).
- Summarize crafting/upgrade costs against the player's actual banked stock and current loadouts when the live save was read.
- Cite provenance: save version, save timestamp, and `MelvorBase.json` SHA-256 (or Steam build).
