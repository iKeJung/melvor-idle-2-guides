# Third-party code

Source: https://github.com/jtwilli/melvor2sim
Commit: `091ae1a0adbc5d886d73d9e517b9054e47e2879e`
License: MIT, preserved in `LICENSE`.

`paths.py` and `unpack_melvor.py` are unchanged upstream copies. `bonus_sources.py` contains `name_of` and `collect_bonuses` from `build_tables.py`, together with their helpers. Local adaptations to `read_save.py`:

- Reject saves older than v31. Attempt versions beyond v34 with additional consistency checks and an unverified format warning.
- Read each bank tab's optional icon in v32+.
- Propagate the version to region readers and validate region boundaries.
- Ignore equipment slots occupied by another slot (two-handed weapons) and items without quantity, preventing duplicate bonuses.

The v32 format and Bonfire, RareEvents, and EquipmentSetBonus rules were checked by locally inspecting `GamesByMalcs.Melvor2.dll`, Steam build 26886380. Save v33 compatibility (`total_level == header_total_level` and the end of the bank tab data, where the bank settings begin) was verified against a live v33 save from Steam build 27079290. Save v34 compatibility (`total_level == header_total_level`, zero warnings) was verified against a live v34 save from Steam build 27559172. No proprietary game files are distributed in this project.

`combat.py` is based on the combat engine from the same upstream commit. This project adapts it for the locally decoded save and installed game data. Local changes include interleaved multi-hit timing, basic gear and prayer effect triggers, reflected attack damage, per-hit ammunition including thrown weapons, and separation of repeatable fight XP from saved Slayer tasks. The corresponding attack, trigger, equipment, combat XP, prayer, and loot behavior was checked against the installed Steam build 27079290. The estimates retain the documented limits on effect coverage and dungeon waves.
