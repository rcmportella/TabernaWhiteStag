import os
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame

from character import Character
from combat import Combat, Combatant
from effects import Condition
from equipment import ScrollOfMagicMissile
from monster import GiantRat
from party import Party
from spell import SPELL_LIBRARY
from tilemap import TileMap


class CombatInvisibilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.window = pygame.display.set_mode((1536, 1024))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def setUp(self):
        self.hero = Character("Hero", char_class="Wizard")
        self.rat = GiantRat()
        tilemap = TileMap(tile_size=96, cols=8, rows=8, tile_count=1)
        self.combat = Combat(self.window, Party(self.hero), tilemap, [])
        self.player = self.combat.combatants[0]
        self.enemy = Combatant(self.rat, False, tile_size=96)
        self.combat.combatants.append(self.enemy)
        self.player.x, self.player.y = 1, 1
        self.enemy.x, self.enemy.y = 5, 3
        self.combat.turn_index = 0
        self.combat.state = "player_turn"

    def make_invisible(self, entity):
        entity.add_temporary_effect(
            "invisibility", 10, conditions=(Condition.INVISIBLE,))

    def test_invisible_creature_is_hidden_until_condition_expires(self):
        self.enemy.sprite = pygame.Surface((76, 76))
        color = (123, 45, 210)
        self.enemy.sprite.fill(color)
        position = (
            self.combat.offset_x + self.enemy.x * 96 + 48,
            self.combat.offset_y + self.enemy.y * 96 + 48,
        )
        self.make_invisible(self.rat)
        self.combat.draw()
        self.assertNotEqual(self.window.get_at(position)[:3], color)
        self.rat.advance_temporary_effects(10)
        self.combat.draw()
        self.assertEqual(self.window.get_at(position)[:3], color)

    def test_invisible_player_attacks_with_advantage(self):
        self.make_invisible(self.hero)
        with patch.object(self.hero, "is_armor_proficient", return_value=True), \
                patch("character.dice.d20", side_effect=(5, 15)) as roll:
            _, _, attack_roll = self.hero.attack_roll(
                100, weapon_damage="1d4")

        self.assertEqual(attack_roll, 15)
        self.assertEqual(roll.call_count, 2)

    def test_attacking_invisible_target_has_disadvantage(self):
        self.make_invisible(self.rat)
        with patch.object(self.hero, "is_armor_proficient", return_value=True), \
                patch("character.dice.d20", side_effect=(15, 5)) as roll:
            self.combat._player_attack(self.enemy)

        self.assertTrue(self.combat.log[-1].endswith("com 5."))
        self.assertEqual(roll.call_count, 2)

    def test_invisible_monster_attacking_visible_target_has_advantage(self):
        self.make_invisible(self.rat)
        with patch("monster.dice.d20", side_effect=(5, 15)) as roll:
            result = self.rat.attack(self.hero)

        self.assertEqual(result[1], 15)
        self.assertEqual(roll.call_count, 2)

    def test_monster_attacking_invisible_target_has_disadvantage(self):
        self.make_invisible(self.hero)
        with patch("monster.dice.d20", side_effect=(15, 5)) as roll:
            result = self.rat.attack(self.hero)

        self.assertEqual(result[1], 5)
        self.assertEqual(roll.call_count, 2)

    def test_player_attack_and_opportunity_attack_remove_invisibility_on_miss(self):
        for opportunity in (False, True):
            with self.subTest(opportunity=opportunity):
                self.make_invisible(self.hero)
                self.hero.add_temporary_effect(
                    "other", 5, modifiers={"armor_class": 2})
                with patch.object(self.hero, "attack_roll", return_value=(False, 0, 3)):
                    if opportunity:
                        self.combat._opportunity_attack(self.player, self.enemy)
                    else:
                        self.combat._player_attack(self.enemy)
                self.assertFalse(self.hero.conditions & Condition.INVISIBLE)
                self.assertFalse(self.hero.has_temporary_effect("invisibility"))
                self.assertTrue(self.hero.has_temporary_effect("other"))

    def test_enemy_attack_and_opportunity_attack_remove_invisibility(self):
        self.enemy.x, self.enemy.y = 2, 1
        self.combat.turn_index = 1
        self.make_invisible(self.rat)
        with patch.object(self.rat, "choose_ability", return_value=None), \
                patch.object(self.rat, "attack_action", return_value=(False, 1, 0, "miss")), \
                patch.object(self.combat, "_next_turn"), patch("pygame.time.wait"):
            self.combat._enemy_action()
        self.assertFalse(self.rat.conditions & Condition.INVISIBLE)
        self.make_invisible(self.rat)
        with patch.object(self.rat, "attack", return_value=(False, 1, 0, "miss")):
            self.combat._opportunity_attack(self.enemy, self.player)
        self.assertFalse(self.rat.conditions & Condition.INVISIBLE)

    def test_successful_spell_breaks_invisibility_but_failure_does_not(self):
        spell = SPELL_LIBRARY["magic_missile"]
        self.make_invisible(self.hero)
        with patch.object(self.hero, "can_cast_spell", return_value=True), \
                patch.object(self.hero, "cast_spell", return_value=(False, "failed")):
            self.combat._cast_spell_on_target(spell, self.enemy)
        self.assertTrue(self.hero.conditions & Condition.INVISIBLE)
        with patch.object(self.hero, "can_cast_spell", return_value=True), \
                patch.object(self.hero, "cast_spell", return_value=(True, "cast")):
            self.combat._cast_spell_on_target(spell, self.enemy)
        self.assertFalse(self.hero.conditions & Condition.INVISIBLE)

    def test_scroll_spell_breaks_invisibility(self):
        scroll = ScrollOfMagicMissile()
        self.hero.add_item(scroll)
        self.make_invisible(self.hero)
        self.combat._cast_spell_on_target(SPELL_LIBRARY["magic_missile"], self.enemy)
        self.assertNotIn(scroll, self.hero.inventory)
        self.assertFalse(self.hero.conditions & Condition.INVISIBLE)

    def test_area_spell_breaks_invisibility_without_removing_other_conditions(self):
        self.hero.add_temporary_effect(
            "combined", 10, modifiers={"armor_class": 2},
            conditions=(Condition.INVISIBLE, Condition.FRIGHTENED))
        with patch.object(self.combat, "_can_cast_selected_spell", return_value=True), \
                patch.object(self.hero, "cast_spell", return_value=(True, "cast")):
            self.combat._cast_spell_in_area(SPELL_LIBRARY["fireball"], 5, 3)
        self.assertFalse(self.hero.conditions & Condition.INVISIBLE)
        self.assertTrue(self.hero.conditions & Condition.FRIGHTENED)
        self.assertEqual(self.hero.get_effect_modifier("armor_class"), 2)


if __name__ == "__main__":
    unittest.main()
