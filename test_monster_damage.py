import os
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame

from character import Character
from combat import Combat
from effects import Condition, apply_damage
from equipment import longsword, mace
from monster import (MONSTERS_DIR, Monster, MonsterAbility, MonsterAttack, Quasit, Skeleton,
                     Skeleton_Archer, Skeleton_Knight, create_monster)
from party import Party
from spell import DragonsBreath, Fireball, RayOfSickness
from tilemap import TileMap


class MonsterDamageTests(unittest.TestCase):
    def setUp(self):
        pygame.init()
        self.window = pygame.display.set_mode((800, 600))

    def tearDown(self):
        pygame.quit()

    def test_skeleton_variants_are_registered_and_have_working_equipment_and_images(self):
        for key, cls, weapon, image in (
            ("skeleton", Skeleton, "shortsword", "Skeleton.png"),
            ("skeleton_archer", Skeleton_Archer, "shortbow", "Skeleton_Archer.png"),
            ("skeleton_knight", Skeleton_Knight, "longsword", "Skeleton_Knight.png"),
        ):
            with self.subTest(key=key):
                monster = create_monster(key)
                self.assertIsInstance(monster, cls)
                self.assertEqual(monster.weapon, weapon)
                self.assertEqual(monster.image_name, image)
                self.assertTrue((MONSTERS_DIR / image).is_file())
                self.assertIsNotNone(monster.image)
                self.assertEqual(monster.damage_immunities, {"poison"})
                self.assertEqual(monster.damage_vulnerabilities, {"bludgeoning"})
        archer = Skeleton_Archer()
        self.assertTrue(archer.select_attack(80).ranged)
        self.assertIsNone(archer.select_attack(85))
        knight = Skeleton_Knight()
        self.assertEqual(knight.get_armor_class(), 16)
        self.assertEqual(knight.select_attack(5).damage_type, "slashing")
        tilemap = TileMap(cols=8, rows=8)
        tilemap.add_monster_position(3, 3, "skeleton_archer")
        tilemap.add_monster_position(4, 3, "skeleton_knight")
        with patch.object(Combat, "_roll_initiative"):
            battle = Combat(self.window, Party(Character("Hero")), tilemap, [])
        self.assertEqual(
            {(type(c.entity), c.x, c.y) for c in battle.combatants if not c.is_player},
            {(Skeleton_Archer, 3, 3), (Skeleton_Knight, 4, 3)},
        )

    def test_player_and_opportunity_attacks_use_actual_weapon_damage_type(self):
        hero = Character("Hero")
        skeleton = Skeleton()
        skeleton.current_hp = skeleton.max_hp = 100
        tilemap = TileMap(cols=8, rows=8)
        with patch.object(Combat, "_roll_initiative"):
            combat = Combat(self.window, Party(hero), tilemap, [skeleton])
        player, enemy = combat.combatants
        combat.turn_index = 0
        with patch.object(hero, "attack_roll", return_value=(True, 5, 20)):
            hero.equipped_weapon = mace()
            combat._player_attack(enemy)
            self.assertEqual(skeleton.current_hp, 90)
            self.assertIn("Dano: 10", combat.log[-1])
            player.has_reacted = False
            combat._opportunity_attack(player, enemy)
            self.assertEqual(skeleton.current_hp, 80)
            hero.equipped_weapon = longsword()
            combat._player_attack(enemy)
            self.assertEqual(skeleton.current_hp, 75)
            hero.equipped_weapon = None
            combat._player_attack(enemy)
            self.assertEqual(skeleton.current_hp, 65)

    def test_poison_damage_and_conditions_blocked_in_spells_and_effects(self):
        skeleton = Skeleton()
        skeleton.temporary_hp = 4
        before = skeleton.current_hp
        caster = Character("Caster")
        with patch.object(skeleton, "saving_throw_against_magic", return_value=1), \
                patch("spell.dice.d8", return_value=5):
            message = RayOfSickness().cast(caster, skeleton)
        self.assertIn("0 poison damage", message)
        self.assertEqual((skeleton.current_hp, skeleton.temporary_hp), (before, 4))
        for condition in (Condition.POISONED, Condition.CHARMED, Condition.FRIGHTENED):
            self.assertFalse(skeleton.add_condition(condition, duration_rounds=1))
        skeleton.add_temporary_effect(
            "mixed", 1, conditions=(Condition.POISONED, Condition.BLINDED))
        self.assertTrue(skeleton.conditions & Condition.BLINDED)
        self.assertFalse(skeleton.conditions & (Condition.POISONED | Condition.CHARMED | Condition.FRIGHTENED))

        quasit = Quasit()
        self.assertEqual(apply_damage(quasit, 8, "poison"), 0)
        self.assertFalse(quasit.add_condition(Condition.POISONED))
        with patch.object(skeleton, "saving_throw", return_value=1):
            used, message = quasit.scare(skeleton)
        self.assertTrue(used)
        self.assertIn("immune", message)
        self.assertFalse(skeleton.conditions & Condition.FRIGHTENED)

    def test_affinities_apply_after_saves_and_report_actual_damage(self):
        hero = Character("Caster")
        target = Monster("Target", damage_vulnerabilities=("FIRE",),
                         damage_immunities=("poison",))
        target.current_hp = target.max_hp = 100
        with patch.object(target, "saving_throw_against_magic", return_value=20), \
                patch("spell.dice.d6", return_value=9):
            message = Fireball().cast(hero, [target])
        self.assertIn("takes 8 fire damage", message)
        self.assertEqual(target.current_hp, 92)

        hero.add_temporary_effect("dragons_breath", 1)
        hero.active_effects["dragons_breath"].update(damage_type="poison", save_dc=13)
        with patch.object(target, "saving_throw_against_magic", return_value=1), \
                patch("spell.dice.d6", return_value=9):
            message = DragonsBreath().exhale(hero, [target])
        self.assertIn("takes 0 poison damage", message)
        self.assertEqual(target.current_hp, 92)

    def test_monster_abilities_and_attacks_apply_damage_types(self):
        attacker = Quasit()
        skeleton = Skeleton()
        skeleton.current_hp = skeleton.max_hp = 100
        with patch("monster.dice.d20", return_value=20), \
                patch("monster.dice.roll", return_value=4):
            hit, _, damage, _ = attacker.attack(skeleton)
        self.assertTrue(hit)
        self.assertEqual(skeleton.current_hp, 100 - damage)
        self.assertFalse(skeleton.conditions & Condition.POISONED)

        ability = MonsterAbility("Ray", "ray_of_sickness", range_ft=60)
        with patch.object(skeleton, "saving_throw_against_magic", return_value=1), \
                patch("monster.dice.d8", return_value=5):
            used, message = attacker.use_ability(ability, skeleton, 5)
        self.assertTrue(used)
        self.assertIn("0 dano de veneno", message)
        self.assertEqual(skeleton.current_hp, 100 - damage)

    def test_typed_monster_attack_and_immunity_precedence(self):
        attacker = Skeleton()
        target = Monster("Target", damage_vulnerabilities=("bludgeoning", "poison"),
                         damage_immunities=("poison",))
        target.current_hp = target.max_hp = 100
        attack = MonsterAttack("Club", "1d4", "bludgeoning")
        with patch("monster.dice.d20", return_value=20), \
                patch("monster.dice.roll", return_value=4):
            _, _, damage, message = attacker.attack(target, attack)
        self.assertEqual(damage, 8)
        self.assertIn("for 8 bludgeoning damage", message)
        self.assertEqual(target.current_hp, 92)
        self.assertEqual(apply_damage(target, 5, "Poison"), 0)
        self.assertEqual(target.current_hp, 92)


if __name__ == "__main__":
    unittest.main()
