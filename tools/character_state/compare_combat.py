"""Rank Melvor Idle 2 encounters from a fresh local save."""

import argparse
from collections.abc import Iterable
import csv
from datetime import datetime
import io
import math
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from extract import ROOT, atomic_text, collect_bonuses, dump, paths, read_character
from combat import COMBAT_LEVELS, NS, Combat, loadout_ids, setup_from_state, short

HOUR_MS = 3_600_000
GOLD = NS + "GoldPieces"
PRAYER_POINTS = NS + "PrayerPoints"
PRIMARY_SKILLS = ("Attack", "Strength", "Defence", "Ranged", "Magic")
DEFAULT_OUTPUT = ROOT / "data" / "character" / "combat"
LIMITATIONS = [
    "Model estimates from the saved levels, equipment, and installed game data. Levels stay fixed during each simulation.",
    "Hourly rates assume enough supplies and include respawn time. Stock hours and simulated deaths screen the requested session length.",
    "Gross GP includes direct GP and expected NPC sale value of collected drops as received, including unopened chests. Net GP subtracts consumables at NPC sale value. Prayer points are listed in units and have no GP price in this report.",
    "Dungeon waves use their expected mix, with HP simulated independently per enemy. Dungeon survival estimates are less precise.",
    "Stacking, charging and some conditional or reactive effects, imbuements, and equipment or toolbelt charge use may be incomplete. Flags identify detected gaps. Sampling error excludes model error.",
    "Targeted simulations can include active quest encounters. Hourly rates assume the encounter stays available as the quest progresses. Quest completion rewards and other temporary encounters are excluded.",
    "Slayer rates cover remaining recorded task kills, averaged over the requested hours. New or rerolled tasks are excluded.",
    "Loot history is measured by the game from enemy spawn start to kill. It combines previous gear, stances, and fights, and can be used as a cross-check.",
]


def display(record, fallback):
    name = record.get("DisplayName")
    return (name.get("Singular") if isinstance(name, dict) else name) or short(fallback)


class Requirements:
    def __init__(self, state, setup, quest_definitions=None):
        self.state, self.setup = state, setup
        self.quest_definitions = quest_definitions or {}

    def quest_step_active(self, info):
        quest_id = info["Quest"]
        progress = self.state["quests"].get(quest_id, {})
        if progress.get("status") != 1:
            return False
        # The game data uses positions for requirements and the save records progress by ID.
        steps = self.quest_definitions.get(quest_id, {}).get("Steps", [])
        step_index = info["Step"]
        if not 0 <= step_index < len(steps):
            return None
        step = steps[step_index]
        saved_step = next((entry for entry in progress["steps"] if entry["id"] == step["Id"]), None)
        if not saved_step or saved_step["status"] != 1:
            return False
        task_index = info.get("Task")
        if task_index is None:
            return True
        tasks = step.get("TasksInOrder") or []
        if not 0 <= task_index < len(tasks):
            return None
        task_id = tasks[task_index]["Id"]
        return any(task["id"] == task_id and task["status"] == 1 for task in saved_step["tasks"])

    def check_raw(self, requirement, style=None):
        kind, info = short(requirement["Type"]), requirement.get("Data") or {}
        entity = short((info.get("Component") or {}).get("Entity"))
        state = self.state
        if kind == "Level":
            return state["skills"].get(entity, {}).get("level", 0) >= info["Level"], kind
        if kind == "AgilityTechniqueLevel":
            return state["agility_techniques"].get(info["Technique"], {}).get("level", 0) >= info["Level"], kind
        if kind == "ShopPurchase":
            return state["shop_purchases"].get(info["ShopPurchase"], 0) >= info.get("Amount", 1), kind
        if kind in ("ToolbeltItemEquipped", "EquipmentItemEquipped"):
            slots = (state["toolbelts"].get(entity, {}) if kind == "ToolbeltItemEquipped" else self.setup["equipment"])
            return any(x["item"] == info["Item"] and x["qty"] >= info.get("Quantity", 1) for x in slots.values()), kind
        if kind == "CharacterUsingCombatStyle":
            return (style == info["Style"] if style else None), kind
        if kind == "QuestComplete":
            return state["quests"].get(info["Quest"], {}).get("status") == 3, kind
        if kind == "QuestStepActive":
            return self.quest_step_active(info), kind
        if kind == "DemoLocked":
            return not state["header"]["is_demo"], kind
        if kind.endswith("Statistic"):
            keys = ("Enemy", "Dungeon", "Master", "Event")
            key = next((info[key] for key in keys if key in info), None)
            if key and "object_statistics" in state:
                have = state["object_statistics"].get(info["Statistic"], {}).get(key, 0)
                return have >= info.get("Value", 1), kind
        return None, kind

    def met(self, requirements, style=None):
        # An IsOr requirement extends the preceding group. Separate groups must all pass.
        groups = []
        for requirement in requirements or []:
            if not groups or not (requirement.get("Data") or {}).get("IsOr"):
                groups.append([])
            groups[-1].append(self.check_raw(requirement, style)[0])
        required = [True if True in group else None if None in group else False for group in groups]
        return False if False in required else None if None in required else True


def item_bonuses(objects, setup):
    worn = {item["item"] for item in setup["equipment"].values()}
    seen_items = [x for x in objects["Item"] if NS + x["Id"] in worn]
    rows = [x for x in collect_bonuses({"Item": seen_items}) if x["path"].startswith("Capabilities.Equipment")]
    for bonus_set in objects["EquipmentSetBonus"]:
        count = len(worn.intersection(bonus_set["Items"]))
        for tier in bonus_set["Bonuses"]:
            if count >= tier["ItemCount"]:
                rows.extend(collect_bonuses({"EquipmentSetBonus": [{"Id": bonus_set["Id"], "Modifiers": tier["Modifiers"]}]}))
    return rows


def xp_multipliers(rows):
    # Combat awards XP to the individual Experience component. Skill-wide bonuses and
    # the global percentage apply once. Fight-context modifiers need separate handling.
    skill_values = dict.fromkeys(COMBAT_LEVELS, 0.0)
    global_value = 0.0
    unsupported = []
    for row in rows:
        entity, stat = row["entity"], row["stat"]
        skill_xp = entity in skill_values and row["component"] == "Experience" and stat == "PercentXPGained"
        global_xp = entity is None and stat == "GlobalPercentXpGained"
        if not (skill_xp or global_xp):
            if entity in skill_values and row["component"] == "Experience" and stat == "FlatXPGained":
                unsupported.append(f"flat XP modifier for {entity}")
            continue
        if row.get("context") or row.get("condition") or row.get("scaling") or row.get("from_context"):
            unsupported.append(f"contextual XP modifier for {entity or 'all skills'}")
            continue
        value = row.get("effective_value", row["value"])
        if skill_xp:
            skill_values[entity] += value
        else:
            global_value += value
    return {name: 1 + value + global_value for name, value in skill_values.items()}, unsupported


def loadout_setups(state, selection, no_prayer):
    for loadout_id in loadout_ids(state):
        setup = setup_from_state(state, loadout_id)
        if selection and selection.casefold() not in (
            str(loadout_id).casefold(), setup["name"].casefold(), "current" if setup["worn"] else "",
        ):
            continue
        if not setup["equipment"].get("Weapon"):
            continue
        if setup["prayers"] and not no_prayer:
            yield setup
        yield dict(setup, prayers=[])


def sell_price(item):
    price = item.get("SellsFor") or {}
    return price["Quantity"] if price.get("Currency") == GOLD else 0


def loot_history_rates(history, items):
    if not history or not history["kills"] or history["seconds"] <= 0:
        return None
    scale = 3600 / history["seconds"]
    xp = {skill: amount * scale for skill, amount in history["xp"].items()}
    direct_gold = history["currencies"].get("GoldPieces", 0) * scale
    loot_gold = sum(sell_price(items.get(item, {})) * amount * scale for item, amount in history["items"].items())
    return dict(kills=history["kills"], seconds=history["seconds"], kills_per_hour=history["kills"] * scale,
                xp_per_hour=xp, combat_xp_per_hour=sum(xp.get(skill, 0) for skill in PRIMARY_SKILLS),
                direct_gp_per_hour=direct_gold, gross_gp_per_hour=direct_gold + loot_gold)


def summarize(result, engine, items, state, horizon, setup_notes):
    combat = result["combat"]
    cycles = HOUR_MS / result["ms"]
    xp = {skill: value * cycles for skill, value in result["xp_split"].items()}
    direct_gold = result["currency"].get(GOLD, 0) * cycles
    loot_gold = sum(sell_price(items.get(item, {})) * amount * cycles for item, amount in result["outputs"].items())
    supplies = []
    bank = state["bank"]
    for item, amount in result["inputs"].items():
        used = amount * cycles
        if used <= 0:
            continue
        # Ammunition is consumed from its equipped stack. The bank can replenish it manually.
        if item == engine.ammo:
            stock = sum(e["qty"] for e in engine.setup["equipment"].values() if e["item"] == item)
        else:
            stock = bank.get(item, 0)
        supplies.append(dict(id=item, name=display(items.get(item, {}), item), per_hour=used,
                             stock=stock, stock_hours=stock / used, value_gp_per_hour=sell_price(items.get(item, {})) * used))
    prayer = cycles * combat["prayer_points"]
    if prayer > 0:
        balance = state["currencies"].get("PrayerPoints", 0)
        supplies.append(dict(id=PRAYER_POINTS, name="Prayer Points", per_hour=prayer, stock=balance,
                             stock_hours=balance / prayer, value_gp_per_hour=0))
    stock_hours = min((item["stock_hours"] for item in supplies), default=None)
    survival = combat["survival"]
    flags = list(setup_notes) + list(combat["unsimulated"])
    session_blockers = []
    if combat.get("conditional_modifiers"):
        flags.append(f"{combat['conditional_modifiers']} conditional combat stat modifier(s) excluded")
    if survival["verdict"] == "death":
        flags.append("Death predicted")
        session_blockers.append("death")
    if stock_hours is not None and stock_hours < horizon:
        flags.append("Saved supplies run out within the requested session")
        session_blockers.append("supplies")
    if "Manual resume required when this enemy spawns" in flags:
        session_blockers.append("manual_resume")
    dungeon = combat.get("dungeon", False)
    tasks = [task["length"] - task["progress"] for task in state.get("slayer", {}).get("masters", {}).values()
             if not dungeon and task.get("task") == result["enemy_id"] and task["length"] > task["progress"]]
    if tasks:
        task_rate = (combat["base_hp"] / 8 + 4) * engine.xp_mult("Slayer")
        xp["Slayer"] = task_rate * sum(min(cycles, remaining / horizon) for remaining in tasks)
        flags.append(f"Slayer XP ends after {max(tasks)} saved task kills")
    return dict(target=result["enemy"], target_id=result["enemy_id"], area=result["area"], area_id=combat["area_id"], dungeon=dungeon,
                loadout=engine.setup["name"], loadout_id=engine.setup["loadout"], stance=result["stance"], stance_id=combat["stance_id"],
                saved_stance=combat["your_stance"], weapon=display(items[engine.weapon], engine.weapon), spell=combat.get("spell"),
                prayers=combat["prayers"], cycles_per_hour=cycles, kills_per_hour=cycles * combat.get("enemies_per_run", 1),
                xp_per_hour=xp, combat_xp_per_hour=sum(xp.get(skill, 0) for skill in PRIMARY_SKILLS),
                direct_gp_per_hour=direct_gold, loot_gp_per_hour=loot_gold, gross_gp_per_hour=direct_gold + loot_gold,
                net_gp_per_hour=direct_gold + loot_gold - sum(x["value_gp_per_hour"] for x in supplies), resources=supplies,
                stock_hours=stock_hours, deaths_per_hour=survival["deaths_per_hr"],
                survives_session=not session_blockers, session_blockers=session_blockers,
                sampling_error=combat["ci"], samples=combat.get("samples"), flags=sorted(set(flags)), slayer_task_kills=tasks)


def targets(engine, requirements, stances, target_filter, skips):
    area_rows = ((False, aid, area) for aid, area in engine.areas.items())
    dungeon_rows = ((True, did, dungeon) for did, dungeon in engine.dungeons.items())
    for dungeon, aid, area in (*area_rows, *dungeon_rows):
        quest_encounter = short(area.get("Category")) == "Quests"
        if quest_encounter and not target_filter:
            continue
        area_access = (requirements.met(area.get("UnlockRequirements")),)
        if quest_encounter:
            area_access += (requirements.met(area.get("DisplayRequirements")),)
        encounters = [(aid, area)] if dungeon else [(eid, engine.enemies[eid]) for eid in area["Enemies"] if eid in engine.enemies]
        for eid, enemy in encounters:
            if target_filter and not any(target_filter in str(x).casefold() for x in (eid, aid, enemy["DisplayName"], area["DisplayName"])):
                continue
            for stance in stances:
                access = area_access
                if not dungeon:
                    style = engine.stances[stance]["CombatStyle"]
                    access += (requirements.met(enemy.get("Requirements"), style),)
                    if quest_encounter:
                        access += (requirements.met(enemy.get("DisplayRequirements"), style),)
                if all(check is True for check in access):
                    yield dungeon, aid, eid, stance
                else:
                    reason = "locked" if False in access else "unverified unlock"
                    skips[reason] = skips.get(reason, 0) + 1


def compare(summary, state, package, active, args):
    objects = package["Objects"]
    indexed = {kind: {NS + record["Id"]: record for record in records} for kind, records in objects.items()}
    items = indexed["Item"]
    quest_definitions = indexed.get("Quest", {})
    confirmed = [row for row in active if "UNCERTAIN" not in row.get("note", "") and
                 not row["via"].startswith(("equipment:", "set:equipment:"))]
    rows, skips, setups = [], {}, []
    for setup in loadout_setups(state, args.loadout, args.no_prayer):
        requirements = Requirements(state, setup, quest_definitions)
        # Calculate per-loadout XP bonuses from the raw sources once, independently of the combat stat model.
        xp_modifiers, notes = xp_multipliers([*confirmed, *item_bonuses(objects, setup)])
        engine = Combat(indexed, state, requirements, confirmed, xp_modifiers.__getitem__, setup, kills=args.samples)
        if not engine.weapon_type:
            continue
        if engine.weapon_cap.get("RequiredAmmoType") and not engine.ammo:
            skips["loadout missing ammunition"] = skips.get("loadout missing ammunition", 0) + 1
            continue
        stances = engine.stance_options()
        if args.saved_stance:
            if engine.saved_stance not in stances:
                skips["saved stance unidentified"] = skips.get("saved stance unidentified", 0) + 1
                continue
            stances = [engine.saved_stance]
        elif args.stance:
            selection = args.stance.casefold()
            stances = [stance for stance in stances if selection in (
                stance.casefold(), short(stance).casefold(), engine.stances[stance]["DisplayName"].casefold(),
            )]
            if not stances:
                continue
        if args.skill in PRIMARY_SKILLS:
            stances = [stance for stance in stances if any(short(x["Component"]["Entity"]) == args.skill
                       for x in engine.stances[stance]["ExperienceGain"])]
        if args.skill == "Prayer" and not setup["prayers"]:
            continue
        spell_data = state.get("spells", {})
        spell_options = spell_data if setup["worn"] else spell_data.get("loadouts", {}).get(setup["loadout"], {})
        if spell_options.get("imbuement"):
            notes.append(f"Imbuement excluded: {short(spell_options['imbuement'])}")
        for slot in state["toolbelts"].get("Combat", {}).values():
            tool = items.get(slot["item"], {}).get("Capabilities", {}).get(NS + "Toolbelt") or {}
            if tool.get("ConsumesOn"):
                notes.append(f"Charge use excluded: {display(items[slot['item']], slot['item'])}")
        for slot in setup["equipment"].values():
            equipment = items.get(slot["item"], {}).get("Capabilities", {}).get(NS + "Equipment") or {}
            if equipment.get("ConsumesOn"):
                notes.append(f"Charge use excluded: {display(items[slot['item']], slot['item'])}")
        setups.append(dict(loadout=setup["name"], loadout_id=setup["loadout"], prayers=setup["prayers"],
                           equipment=setup["equipment"], xp_multipliers=xp_modifiers, combat_modifiers=engine.base_mods,
                           combat_effect_triggers=engine.triggers_from(engine.player_bonus_sets, "Player"), notes=notes))
        engine.sim_budget_ms = 4 * HOUR_MS
        for dungeon, aid, eid, stance in targets(engine, requirements, stances, (args.target or "").casefold(), skips):
            result = engine.dungeon(eid, stance, survival=True) if dungeon else engine.fight(aid, eid, stance)
            if result is None:
                skips["no usable attack or a kill exceeds 15 minutes"] = skips.get("no usable attack or a kill exceeds 15 minutes", 0) + 1
                continue
            row = summarize(result, engine, items, state, args.hours, notes)
            if ranking_xp(row, args.skill) > 0:
                rows.append(row)
    rows.sort(key=lambda row: (-ranking_xp(row, args.skill), -row["net_gp_per_hour"], row["target"]))
    origin = summary["origin"]
    history = {item: loot_history_rates(entry, items) for item, entry in state.get("loot_history", {}).items()}
    age = datetime.fromisoformat(origin["extracted_at"]) - datetime.fromisoformat(origin["save_modified_local"])
    return dict(schema_version=1, character=summary["character"], character_id=origin["character_id"],
                save_modified_at=origin["save_modified_local"], extracted_at=origin["extracted_at"],
                save_age_seconds=max(0, age.total_seconds()), save_sha256=origin["save_sha256"],
                game_package_sha256=origin["game_package"]["sha256"], game_build=steam_build(origin["game_package"]["signature"]["exe"]),
                skill=args.skill, hours=args.hours, sample_limit=args.samples, top=args.top,
                selection=dict(loadout=args.loadout, stance=args.stance, target=args.target,
                               saved_stance=args.saved_stance, no_prayer=args.no_prayer),
                combat_levels={skill: state["skills"][skill]["level"] for skill in COMBAT_LEVELS}, setups=setups, skipped=skips,
                limitations=LIMITATIONS, encounters=rows, measured_loot_history=history)


def steam_build(exe):
    exe = Path(exe)
    manifest = exe.parent.parent.parent / "appmanifest_3218350.acf"
    if exe.parent.parent.name.casefold() == "common" and manifest.is_file():
        match = re.search(r'"buildid"\s+"(\d+)"', manifest.read_text(encoding="utf-8-sig"))
        if match:
            return int(match[1])
    return None


def ranking_xp(row, skill):
    return row["combat_xp_per_hour"] if skill == "Combat" else row["xp_per_hour"].get(skill, 0)


def format_resources(items: Iterable[dict]):
    return ", ".join(f"{item['name']} {item['per_hour']:,.1f}/h" for item in items) or "None estimated"


def csv_report(document):
    stream = io.StringIO(newline="")
    columns = ["target", "area", "loadout", "stance", "weapon", "spell", "prayers", "dungeon", "cycles_per_hour",
               "kills_per_hour", "combat_xp_per_hour", *(f"{skill.lower()}_xp_per_hour" for skill in COMBAT_LEVELS),
               "direct_gp_per_hour", "loot_gp_per_hour", "gross_gp_per_hour", "net_gp_per_hour", "resources",
               "stock_hours", "deaths_per_hour", "survives_session", "measured_kills", "measured_combat_xp_per_hour", "flags"]
    writer = csv.DictWriter(stream, columns)
    writer.writeheader()
    for row in document["encounters"]:
        record = {k: row.get(k) for k in columns}
        for skill in COMBAT_LEVELS:
            record[f"{skill.lower()}_xp_per_hour"] = row["xp_per_hour"].get(skill, 0)
        history = None if row["dungeon"] else document["measured_loot_history"].get(row["target_id"])
        if history:
            record.update(measured_kills=history["kills"], measured_combat_xp_per_hour=history["combat_xp_per_hour"])
        record.update(prayers=", ".join(row["prayers"]), resources=format_resources(row["resources"]), flags=" | ".join(row["flags"]))
        writer.writerow({key: round(value, 3) if isinstance(value, float) else value for key, value in record.items()})
    return stream.getvalue()


def comparison_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skill", choices=["Combat", *COMBAT_LEVELS], default="Combat")
    parser.add_argument("--save")
    parser.add_argument("--exe")
    parser.add_argument("--loadout", help="Loadout ID, name, or 'current'")
    parser.add_argument("--target", help="Match enemy, area, or dungeon by name or ID")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--samples", type=int, default=200)
    parser.add_argument("--top", type=int, default=12)
    parser.add_argument("--hours", type=float, default=1)
    stances = parser.add_mutually_exclusive_group()
    stances.add_argument("--saved-stance", action="store_true")
    stances.add_argument("--stance", help="Compare one stance by name or ID")
    parser.add_argument("--no-prayer", action="store_true")
    return parser


def read_comparison_inputs(args):
    save, exe = paths.find_save(args.save), paths.find_exe(args.exe)
    output = args.output.resolve()
    if output.is_relative_to(save.resolve().parent) or output.is_relative_to(exe.resolve().parent):
        raise ValueError("Output must be outside the save and game directories.")
    summary, state, package, active, _, _ = read_character(save, exe)
    return summary, state, package, active


def write_comparison(document, output):
    csv_text = csv_report(document)
    dump(output / "combat.json", document)
    atomic_text(output / "combat.csv", csv_text)
    return csv_text


def main():
    parser = comparison_parser()
    args = parser.parse_args()
    if args.samples < 20 or args.top < 1 or not math.isfinite(args.hours) or args.hours <= 0:
        parser.error("Use at least 20 samples, a positive top count, and a positive duration in hours.")
    try:
        output = args.output.resolve()
        document = compare(*read_comparison_inputs(args), args)
        if not document["setups"]:
            raise ValueError("No matching usable loadouts were found.")
        write_comparison(document, output)
    except (OSError, EOFError, ValueError, KeyError) as exc:
        parser.exit(1, f"Combat comparison stopped: {exc}\n")
    print(f"{document['character']} | build {document['game_build'] or 'unknown'} | save {document['save_modified_at']}")
    counts = len(document["encounters"])
    print(f"{counts} results ranked by {args.skill} XP/h. Suggested session: {args.hours:g} h.")
    sustainable = [row for row in document["encounters"] if row["survives_session"]]
    shown = sustainable or document["encounters"]
    if shown and not sustainable:
        print("No result passed the session supply and survival checks.")
    for row in shown[:args.top]:
        prayer = f" + {', '.join(row['prayers'])}" if row["prayers"] else ""
        print(f"{ranking_xp(row, args.skill):,.0f} XP/h | {row['gross_gp_per_hour']:,.0f} gross GP/h | "
              f"{row['net_gp_per_hour']:,.0f} net GP/h | {row['target']} ({row['area']}) | "
              f"{row['loadout']} / {row['stance']}{prayer} | {format_resources(row['resources'])}")
    print(f"Report files: {output / 'combat.csv'} and {output / 'combat.json'}")


if __name__ == "__main__":
    main()
