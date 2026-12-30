# Character state

Read the latest local **Melvor Idle 2 Steam/Windows** autosave without opening windows or controlling the UI. The reader accepts save versions v31, v32, v33, and v34 (tested with save v32 on Steam build 26886380 and verified against live v33 and v34 saves); versions below v31 are rejected. Newer saves are read tentatively with a warning. Extraction stops on component decoding errors, missing bank inventory or skills, or a skill total that differs from the header. Passing these checks cannot rule out silent layout changes.

## Setup

Create a Python environment from the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r tools\character_state\requirements.txt
```

Then refresh by command:

```powershell
.\extract-character.ps1
```

The script finds the game in Steam libraries and reads the most recent `.sav` in `%APPDATA%\Games By Malcs\Melvor Idle 2`. With multiple characters, select the file explicitly:

```powershell
.\extract-character.ps1 -Save 'C:\path\character_save.sav'
```

It also accepts `-Exe 'F:\SteamLibrary\steamapps\common\Melvor Idle 2\Melvor2.exe'` and `-Output 'F:\Melvor-idle-2\data\character'`. An absolute `.ps1` path works from another working directory. The script does not install mods or write to saves, the game directory, or AppData. After setup, it runs without network access.

Outputs in `data/character/`:

- `report.html`: levels, XP, general skill bonuses, and source details.
- `state.json`: consolidated state for queries and route calculations (schema v2).
- `agents.json`: compact skill/component/type/stat index, with deduplicated sources and an explicit distinction between subtotals and final values (schema v2).
- `bonus.json`: modifiers by source and Bonfire/rare event state.
- `decoded_state.json`: intermediate data including toolbelts, purchases, pets, Astrology, masteries, equipment, and inventory.

These files are local and ignored by Git, as are `.cache/` (proprietary game data) and `.venv/`. The script does not upload saves. It is not a continuous monitor: run it again to refresh. The save timestamp and SHA-256 identify the snapshot. Concurrent writes are retried, and decoding uses a temporary copy. On failure, the last successful output remains; always check its timestamp.

## Personalized money-making

Run `.\update-guides.ps1 -Open` from the project root. Select a character with `-Save` or add `-Watch` to regenerate when that save changes. The money-making page and its audit JSON are stored in `data/character/guides/`. The estimate uses the selected save's levels, active supported modifiers, available cash for modeled shop inputs, and unlocked bank stacks. GP/h for repeatable artisan methods includes gathering and processing. Banked-material jobs show added value over selling the inputs. Combat uses base loot values and your measured session totals. Thieving estimates include stuns and common loot. Use the session calculator to include food and the time spent replacing picks.

## Agent queries

```powershell
.\query-character.ps1 -Skill Smithing -Stat SkipStepChance
```

Queries refresh the snapshot by default and return the requested JSON with units, sources, timestamps, character identity, and coverage. Without `-Stat`, they return all identified modifiers for the skill. `-Cache` uses an existing snapshot and marks that no refresh occurred. Failures never fall back to cache automatically. See the [v2 contract and examples](AGENT-FORMAT.md); agent usage rules are in the root [AGENTS.md](../../AGENTS.md).

## Combat comparison

After [setting up the Python environment](#setup), run `.\compare-combat.ps1 -Open` in PowerShell from the repository root. With the server running, **Combat simulator** below the offline guide library introduction and **Combat comparison** in `data/character/report.html` open the same page. Keep PowerShell open while using it and press `Ctrl+C` to close the server. The dashboard links use the default loopback port 8772. If you pass `-Port` to choose another port or `-Port 0` to use an available port, open the address printed in PowerShell.

Use **Back to dashboard** in the comparison header to return to the dashboard. When you open the comparison directly, the link opens the local route library. Refresh an older character report with `.\extract-character.ps1` to update its comparison link.

Choose a training skill, loadout, stance and session length. Open the additional options to target an encounter or area or change the prayer and sample settings. Run a simulation to refresh the save, then sort the results by XP, GP or kills per hour. For dungeons, kills per hour counts enemies defeated and the encounter details show dungeon clears per hour. The leading encounter shows XP/h for each skill it trains. Enable **XP by skill** to see the same breakdown throughout the ranking, or expand any encounter for all skill rates, estimated XP for a session that fits, resource use and measured combat history. The page opens the last report for the current character when available.

Enter an enemy or area name or ID in **Encounter or area** to simulate encounters available at the quest step recorded in the save. The projected hourly rates assume the encounter stays available as the quest progresses.

The ranking identifies the settings and autosave used for the simulation, and warns when the settings, save, or game data have changed. Encounter rows show why a fight falls outside the requested session. Select **Pin as reference** on the leader or in an expanded row to compare it with the ranking leader after changing the sort or running another simulation. The reference stays in the open tab for that character.

Terminal examples:

```powershell
.\compare-combat.ps1
.\compare-combat.ps1 -Skill Attack -Loadout Current -Hours 2
.\compare-combat.ps1 -Skill Ranged -Target 'Crescent Lake' -SavedStance -Samples 600
.\compare-combat.ps1 -Loadout Current -Stance Slash
```

The command rereads your latest autosave and the installed game's data. It compares unlocked enemies and dungeons using each usable saved loadout, all of the weapon's stances, and variants with and without saved prayers. Use `-Save` for a specific character, `-Stance` for a named stance, `-SavedStance` for the exact saved stance, and `-NoPrayer` to compare unbuffed prayer variants only. The default `Combat` score combines Attack, Strength, Defence, Ranged and Magic XP. Use `-Skill` to rank one skill, including Hitpoints, Prayer or the remaining saved Slayer tasks. `-Target` matches an enemy, area or dungeon by name or ID. `-Samples` sets the maximum simulated kills per enemy and stance, and `-Hours` sets the stock screening window.

Open `data/character/combat/combat.csv` for the ranking or `combat.json` in the same directory for the full data. The command prints the top rows that pass the requested session's supply and survival checks. The files retain all simulated rows, including ones that require restocking. GP includes the direct reward and expected NPC sale value of collected drops as received. Net GP subtracts food, runes and ammunition at NPC sale value. Prayer Points are counted in points and have no assigned GP price. Ammunition endurance uses the equipped stack, since the game consumes ammunition from that slot. Resources include the expected hourly use and how long the saved stock lasts.

The simulation includes indexed combat passives, reflect, supported attack effects, stuns, periodic damage, and auto-eat. Enemy samples include respawn time. Flags identify detected unsupported effects and modifiers. The dungeon estimates approximate wave composition and HP carry-over. The JSON includes the game's measured loot history separately, with XP and GP realized over recorded time. Historical rows can combine several stances or loadouts and provide a check on the estimates. Reports are ignored by Git at the default location and the command reads the save locally.

## Interpreting bonuses

`skills.<name>.general_bonuses` sums only confirmed modifiers without context. Each contribution is listed in `sources`. `value` retains the game unit: `0.03` with `unit: percentage` is displayed as `+3%`; `-100` with `unit: ms` means `-100 ms`. The report does not calculate final chances or apply action floors, caps, or multipliers. The compact agent interface names the fractional percentage unit `percentage_fraction`.

`contextual_bonuses` preserves recipe/category/item, conditions, and scaling. For example, the Flax basket modifies only the Flax Bush recipe. Do not apply these modifiers to the whole skill. `uncertain_bonuses` includes masteries whose rank the reader cannot determine; these are excluded from confirmed totals. Other components and global groups remain in `other_and_global_bonuses`, without automatic expansion into each skill.

Coverage includes toolbelts and equipped potions, active equipment, sets meeting their piece thresholds, purchases, pets, permanent Astrology nodes, masteries, Hunting Journal, Fishing bait, enabled Bonfire with time remaining, and active RareEvents.

Limitations: Ranching animals/enclosures, internal Astrology events, Thieving distractions/heists, Agility techniques, environmental conditions, and combat effects/passives/stances/prayers are not yet totaled. The snapshot does not advance offline progress. **An empty list does not mean the character has no bonuses from these sources.** Partial coverage is declared in JSON and in the report.

## Verification

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tools\character_state -p 'test_*.py' -v
```

Synthetic tests cover v32–v34 bank tab icons, v31 compatibility, version guard checks (accepting compatible newer layouts with a warning and rejecting older or incompatible saves), XP boundaries, invalid regions, two-handed equipment, contextual/uncertain/global separation, set piece thresholds, Bonfire activation/duration, and query failures without an implicit cache fallback. Real-save extraction was checked against the header's total level; it was not visually verified inside the game.

The reader is adapted from the MIT project [melvor2sim](https://github.com/jtwilli/melvor2sim). See [provenance and modifications](vendor/melvor2sim/PROVENANCE.md).

## Migrating older outputs

Run `extract-character.ps1` to generate English v2 snapshots at the new default location before using cached queries. The v1 Portuguese contract is incompatible and is rejected rather than guessed. Old personal outputs remain ignored; the migration does not modify saves or translate player-created names.
