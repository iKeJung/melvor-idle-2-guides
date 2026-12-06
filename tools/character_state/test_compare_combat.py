"""Regression tests for combat ranking, supplies, and attack timing."""

import unittest
from types import SimpleNamespace

from compare_combat import GOLD, NS, Requirements, loot_history_rates, summarize, targets, xp_multipliers
from combat import Fight


class CombatComparisonTests(unittest.TestCase):
    def test_requirement_alternatives_extend_the_preceding_group(self):
        state = {"skills": {"Attack": {"level": 35}}, "quests": {}}
        requirements = Requirements(state, {})
        level = {"Type": NS + "Level", "Data": {"Component": {"Entity": NS + "Attack"}, "Level": 30}}
        quest = {"Type": NS + "QuestComplete", "Data": {"Quest": NS + "Quest", "IsOr": True}}
        unknown = {"Type": NS + "Unknown"}
        self.assertIs(requirements.met([level, quest]), True)
        self.assertIs(requirements.met([level, quest, unknown]), None)
        quest["Data"]["IsOr"] = False
        self.assertIs(requirements.met([level, quest]), False)

    def test_targeted_quest_search_uses_saved_step_and_keeps_normal_unlocks(self):
        quest, enemy, stance = NS + "Quest", NS + "Enemy", NS + "Stance"
        quest_area, normal_area = NS + "QuestArea", NS + "NormalArea"
        active = {"Type": NS + "QuestStepActive", "Data": {"Quest": quest, "Step": 1}}
        complete = {"Type": NS + "QuestComplete", "Data": {"Quest": quest}}
        definitions = {quest: {"Steps": [{"Id": "intro"}, {"Id": "fight"}]}}
        progress = {"status": 1, "steps": [{"id": "fight", "status": 1}]}
        requirements = Requirements({"quests": {quest: progress}}, {}, definitions)
        engine = SimpleNamespace(
            areas={
                quest_area: {"DisplayName": "Quest Area", "Category": NS + "Quests", "Enemies": [enemy],
                             "DisplayRequirements": [active]},
                normal_area: {"DisplayName": "Normal Area", "Category": NS + "CombatAreas", "Enemies": [enemy],
                              "UnlockRequirements": [complete]},
            },
            dungeons={}, enemies={enemy: {"DisplayName": "Enemy Name"}},
            stances={stance: {"CombatStyle": NS + "Melee"}},
        )
        for query in ("enemy name", "quest area", quest_area.casefold()):
            with self.subTest(query=query):
                self.assertEqual(list(targets(engine, requirements, [stance], query, {})),
                                 [(False, quest_area, enemy, stance)])
        self.assertEqual(list(targets(engine, requirements, [stance], "", {})), [])

        progress["steps"][0]["status"] = 2
        self.assertEqual(list(targets(engine, requirements, [stance], "enemy name", {})), [])
        progress["status"] = 3
        self.assertEqual(list(targets(engine, requirements, [stance], "enemy name", {})),
                         [(False, normal_area, enemy, stance)])

    def test_quest_step_requirement_can_check_an_active_task(self):
        quest = NS + "Quest"
        task = {"id": "fight", "status": 1}
        saved_step = {"id": "first", "status": 1, "tasks": [task]}
        state = {"quests": {quest: {"status": 1, "steps": [saved_step]}}}
        definitions = {quest: {"Steps": [{"Id": "first", "TasksInOrder": [{"Id": "fight"}]}]}}
        requirements = Requirements(state, {}, definitions)
        active = {"Type": NS + "QuestStepActive", "Data": {"Quest": quest, "Step": 0, "Task": 0}}
        self.assertIs(requirements.met([active]), True)
        task["status"] = 2
        self.assertIs(requirements.met([active]), False)

    def test_quest_dungeons_require_a_target_and_a_visible_step(self):
        quest, dungeon, stance = NS + "Quest", NS + "Dungeon", NS + "Stance"
        active = {"Type": NS + "QuestStepActive", "Data": {"Quest": quest, "Step": 0}}
        step = {"id": "fight", "status": 1}
        state = {"quests": {quest: {"status": 1, "steps": [step]}}}
        requirements = Requirements(state, {}, {quest: {"Steps": [{"Id": "fight"}]}})
        engine = SimpleNamespace(areas={}, dungeons={dungeon: {
            "DisplayName": "Quest Dungeon", "Category": NS + "Quests", "DisplayRequirements": [active],
        }})
        self.assertEqual(list(targets(engine, requirements, [stance], "", {})), [])
        self.assertEqual(list(targets(engine, requirements, [stance], "quest dungeon", {})),
                         [(True, dungeon, dungeon, stance)])
        step["status"] = 2
        self.assertEqual(list(targets(engine, requirements, [stance], "quest dungeon", {})), [])

    def test_xp_uses_skill_and_global_sources_once(self):
        base = {"entity": "Attack", "component": "Experience", "stat": "PercentXPGained", "value": 0.1}
        global_bonus = {"entity": None, "component": None, "stat": "GlobalPercentXpGained", "value": 0.05}
        modifiers, notes = xp_multipliers([base, global_bonus, dict(base, condition={"type": "Test"})])
        self.assertAlmostEqual(modifiers["Attack"], 1.15)
        self.assertAlmostEqual(modifiers["Defence"], 1.05)
        self.assertTrue(notes)

    def test_rates_charge_equipped_ammo_and_keep_prayer_points_out_of_gp(self):
        javelin, loot = NS + "Javelin", NS + "Loot"
        engine = SimpleNamespace(ammo=javelin, setup={"equipment": {"Weapon": {"item": javelin, "qty": 90}},
                                                     "name": "Ranged", "loadout": "Loadout1"}, weapon=javelin)
        items = {javelin: {"SellsFor": {"Currency": GOLD, "Quantity": 10}},
                 loot: {"SellsFor": {"Currency": GOLD, "Quantity": 20}}}
        state = {"bank": {javelin: 10_000}, "currencies": {"PrayerPoints": 120}}
        details = dict(prayer_points=2, prayers=["Prayer"], survival={"verdict": "safe", "deaths_per_hr": 0},
                       area_id=NS + "Area", stance_id=NS + "Accurate", your_stance=True, ci={})
        details["unsimulated"] = []
        result = dict(ms=60_000, xp_split={"Ranged": 100, "Hitpoints": 30, "Prayer": 10}, inputs={javelin: 3},
                      outputs={loot: 2}, currency={GOLD: 5}, combat=details, enemy="Enemy", enemy_id=NS + "Enemy",
                      area="Area", stance="Accurate")
        row = summarize(result, engine, items, state, 1, [])
        self.assertEqual(row["combat_xp_per_hour"], 6000)
        self.assertEqual(row["gross_gp_per_hour"], 2700)
        self.assertEqual(row["net_gp_per_hour"], 900)
        self.assertEqual([supply["per_hour"] for supply in row["resources"]], [180, 120])
        self.assertEqual(row["stock_hours"], 0.5)
        self.assertFalse(row["survives_session"])
        self.assertEqual(row["session_blockers"], ["supplies"])

    def test_historical_rate_uses_game_recorded_time(self):
        history = dict(kills=20, seconds=600, xp={"Attack": 500, "Strength": 300, "Prayer": 100}, items={},
                       currencies={"GoldPieces": 5000})
        row = loot_history_rates(history, {})
        self.assertEqual(row["combat_xp_per_hour"], 4800)
        self.assertEqual(row["gross_gp_per_hour"], 30_000)

    def test_multihit_can_be_interrupted_between_hits(self):
        attacks = [({"Hits": [{"Interval": 300, "Count": 2}]}, 1)]
        attack_side = SimpleNamespace(is_player=True, pending_attack=None, stun=0, attacks=attacks, effects={},
                                      snap=lambda: {"interval": 2000}, avoid=lambda _: 0)
        foe = SimpleNamespace(hp=100)
        rng = SimpleNamespace(random=lambda: 0.5)
        fight = Fight(SimpleNamespace(stun_effects={}), attack_side, foe, rng)
        hit_times = []

        def record_hit(_src, _target, _attack, _group, time, _index, _hit_count):
            hit_times.append(time)
            return True

        fight.hit = record_hit
        fight.turn(attack_side, foe, 1000)
        self.assertEqual(hit_times, [1000])
        self.assertEqual(attack_side.next, 1300)
        fight.apply({"Type": NS + "Stun", "Data": {"Effect": NS + "Stun"}}, foe, attack_side, "Target", 1100)
        self.assertIsNone(attack_side.pending_attack)
        self.assertEqual(attack_side.next, 3100)
        self.assertEqual(hit_times, [1000])
        self.assertEqual(fight.casts, 1)


if __name__ == "__main__":
    unittest.main()
