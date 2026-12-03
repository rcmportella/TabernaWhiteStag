import os
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame

from character import Character
from combat import Combat, Combatant
from effects import Condition
from equipment import Scroll, ScrollOfMagicMissile
from items import SpellComponent
from monster import GiantRat
from party import Party
from spell import Blur, SPELL_LIBRARY, SPELL_LISTS, get_spell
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

    def test_combat_log_wraps_long_messages_and_words_within_panel(self):
        message = "Uma mensagem longa de combate " + "W" * 100
        log_rect = pygame.Rect(self.combat.log_x, 70, 280, 200)
        self.combat.log = [message]
        self.combat.small_font = Mock(wraps=self.combat.small_font)

        self.combat._draw_combat_log(log_rect)

        lines = [call.args[0]
                 for call in self.combat.small_font.render.call_args_list]
        self.assertGreater(len(lines), 1)
        self.assertEqual("".join("".join(lines).split()), "".join(message.split()))
        for line in lines:
            self.assertLessEqual(
                self.combat.small_font.size(line)[0], log_rect.width - 20)

    def test_combat_log_preserves_newlines_without_extra_lines(self):
        font = self.combat.small_font
        width = font.size("WWWWW")[0]
        lines = self.combat._wrap_log_message("WWWWWWWWWW\nfim", width)

        self.assertEqual(lines, ["WWWWW", "WWWWW", "fim"])

    def test_combat_log_keeps_most_recent_lines_when_panel_fills(self):
        log_rect = pygame.Rect(self.combat.log_x, 70, 280, 64)
        self.combat.log = ["Antiga", "Mensagem mais recente que precisa ser quebrada"]
        font = self.combat.small_font
        expected = self.combat._wrap_log_message(
            self.combat.log[-1], log_rect.width - 20)[-2:]
        self.combat.small_font = Mock(wraps=font)

        self.combat._draw_combat_log(log_rect)

        lines = [call.args[0]
                 for call in self.combat.small_font.render.call_args_list]
        self.assertEqual(lines, expected)

    def test_dragons_breath_cast_and_exhale_through_combat_ui(self):
        wizard = Character("Mago", "Wizard", 3)
        spell = SPELL_LIBRARY["dragons_breath"]
        wizard.learn_spell(spell)
        wizard.prepare_spells([spell])
        wizard.add_item(SpellComponent("hot_pepper"))
        self.player.entity = wizard
        ally = Character("Aliado")
        ally_combatant = Combatant(ally, True, tile_size=96)
        ally_combatant.x, ally_combatant.y = 2, 1
        self.combat.combatants.append(ally_combatant)
        self.enemy.x, self.enemy.y = 3, 1
        self.rat.current_hp = self.rat.max_hp = 30
        inside = Character("Aliado no cone")
        inside.current_hp = inside.max_hp = 30
        inside_combatant = Combatant(inside, True, tile_size=96)
        inside_combatant.x, inside_combatant.y = 4, 2
        self.combat.combatants.append(inside_combatant)
        outside = GiantRat()
        outside.current_hp = outside.max_hp = 30
        outside_combatant = Combatant(outside, False, tile_size=96)
        outside_combatant.x, outside_combatant.y = 6, 1
        self.combat.combatants.append(outside_combatant)

        self.combat._start_spell_selection()
        spell_button = next(rect for candidate, rect in self.combat.spell_buttons
                            if candidate is spell)
        self.combat.handle_event(pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=1, pos=spell_button.center))
        fire_button = next(rect for kind, rect in self.combat.breath_type_buttons
                           if kind == "fire")
        self.combat.handle_event(pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=1, pos=fire_button.center))
        self.combat.handle_event(pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=1,
            pos=(self.combat.offset_x + 2 * 96 + 48,
                 self.combat.offset_y + 96 + 48)))

        self.assertEqual(wizard.spell_slots[2], 1)
        self.assertTrue(self.player.has_acted)
        self.assertEqual(ally.active_effects["dragons_breath"]["damage_type"], "fire")
        self.combat.turn_index = self.combat.combatants.index(ally_combatant)
        self.combat.draw()
        self.combat.handle_event(pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=1,
            pos=self.combat.breath_action_button.center))
        with patch("spell.dice.d6", return_value=15) as roll, \
                patch.object(self.rat, "saving_throw_against_magic", return_value=1), \
                patch.object(inside, "saving_throw_against_magic", return_value=99):
            self.combat.handle_event(pygame.event.Event(
                pygame.MOUSEBUTTONDOWN, button=1,
                pos=(self.combat.offset_x + 3 * 96 + 48,
                     self.combat.offset_y + 96 + 48)))
        roll.assert_called_once_with(3)
        self.assertEqual(self.rat.current_hp, 15)
        self.assertEqual(inside.current_hp, 23)
        self.assertEqual(outside.current_hp, 30)
        self.assertTrue(ally_combatant.has_acted)
        self.assertFalse(ally.has_temporary_effect("dragons_breath"))
        self.assertIsNone(wizard.dragon_breath_target)
        self.assertEqual(wizard.spell_slots[2], 1)

    def test_dragons_breath_saving_throw_and_damage_types(self):
        spell = SPELL_LIBRARY["dragons_breath"]
        caster = Character("Mago", "Wizard", 3)
        target = GiantRat()
        for damage_type in spell.DAMAGE_TYPES:
            with self.subTest(damage_type=damage_type):
                target.max_hp = target.current_hp = 30
                spell.cast(caster, caster, damage_type=damage_type)
                with patch("spell.dice.d6", return_value=15), \
                        patch.object(target, "saving_throw_against_magic",
                                     return_value=99):
                    result = spell.exhale(caster, [target])
                self.assertEqual(target.current_hp, 23)
                self.assertIn(damage_type, result)
        self.assertEqual(spell.material_component, "a hot pepper")
        self.assertTrue(spell.concentration)
        for char_class in ("Wizard", "Sorcerer"):
            self.assertIn("dragons_breath", SPELL_LISTS[char_class])
        self.assertNotIn("dragons_breath", SPELL_LISTS["Cleric"])
        self.assertIs(get_spell("Dragon's Breath"), spell)

    def test_dragons_breath_concentration_and_duration(self):
        spell = SPELL_LIBRARY["dragons_breath"]
        caster = Character("Mago", "Wizard", 3)
        ally = Character("Aliado")
        spell.cast(caster, ally, damage_type="cold")
        with patch.object(caster, "saving_throw", return_value=9):
            caster.take_damage(2)
        self.assertFalse(ally.has_temporary_effect("dragons_breath"))
        spell.cast(caster, ally, damage_type="cold")
        with patch.object(caster, "saving_throw", return_value=10):
            caster.take_damage(2)
        self.assertTrue(ally.has_temporary_effect("dragons_breath"))
        ally.advance_temporary_effects(10)
        self.assertFalse(ally.has_temporary_effect("dragons_breath"))
        self.assertIsNone(caster.dragon_breath_target)
        spell.cast(caster, ally, damage_type="poison")
        caster.add_condition(Condition.INCAPACITATED | Condition.UNCONSCIOUS)
        self.assertFalse(ally.has_temporary_effect("dragons_breath"))

    def test_dragons_breath_invalid_cast_keeps_concentration_and_slot(self):
        spell = SPELL_LIBRARY["dragons_breath"]
        caster = Character("Mago", "Wizard", 3)
        ally = Character("Aliado")
        caster.learn_spell(spell)
        caster.prepare_spells([spell])
        caster.add_item(SpellComponent("hot_pepper"))
        spell.cast(caster, ally, damage_type="cold")

        with self.assertRaises(ValueError):
            caster.cast_spell(spell, caster, damage_type="thunder")
        self.assertTrue(ally.has_temporary_effect("dragons_breath"))
        self.assertIs(caster.dragon_breath_target, ally)
        self.assertEqual(caster.spell_slots[2], 2)

        scroll = Scroll("Dragon's Breath", 0, 0, [spell])
        with self.assertRaises(ValueError):
            scroll.use(caster, caster, spell, damage_type="thunder")
        self.assertFalse(scroll.used)
        self.assertTrue(ally.has_temporary_effect("dragons_breath"))

    def test_dragons_breath_target_validation_and_failed_action(self):
        spell = SPELL_LIBRARY["dragons_breath"]
        caster = Character("Mago", "Wizard", 3)
        caster.learn_spell(spell)
        caster.prepare_spells([spell])
        caster.add_item(SpellComponent("hot_pepper"))
        self.player.entity = caster
        self.combat.breath_damage_type = "acid"
        ally = Combatant(Character("Aliado"), True, tile_size=96)
        ally.x, ally.y = 4, 1
        self.combat.combatants.append(ally)

        self.combat._cast_spell_on_target(spell, ally)
        self.combat._cast_spell_on_target(spell, self.enemy)
        self.assertEqual(caster.spell_slots[2], 2)
        self.assertFalse(self.player.has_acted)
        self.assertFalse(ally.entity.has_temporary_effect("dragons_breath"))
        self.assertFalse(self.rat.has_temporary_effect("dragons_breath"))

        spell.cast(caster, caster, damage_type="cold")
        with patch.object(caster, "cast_spell", return_value=(False, "failure")):
            self.combat._cast_spell_on_target(spell, self.player)
        self.assertTrue(caster.has_temporary_effect("dragons_breath"))
        self.assertFalse(self.player.has_acted)

    def test_dragons_breath_is_lost_on_a_different_successful_action(self):
        spell = SPELL_LIBRARY["dragons_breath"]
        spell.cast(self.hero, self.hero, damage_type="fire")
        with patch.object(self.hero, "attack_roll", return_value=(False, 0, 1)):
            self.combat._player_attack(self.enemy)
        self.assertTrue(self.player.has_acted)
        self.assertFalse(self.hero.has_temporary_effect("dragons_breath"))

    def test_dragons_breath_ends_when_another_concentration_spell_is_cast(self):
        spell = SPELL_LIBRARY["dragons_breath"]
        caster = Character("Mago", "Wizard", 3)
        ally = Character("Aliado")
        blur = SPELL_LIBRARY["blur"]
        caster.learn_spell(blur)
        caster.prepare_spells([blur])
        spell.cast(caster, ally, damage_type="lightning")

        success, _ = caster.cast_spell(blur, caster)

        self.assertTrue(success)
        self.assertFalse(ally.has_temporary_effect("dragons_breath"))
        self.assertIsNone(caster.dragon_breath_target)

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

    def test_blur_gives_attacks_against_caster_disadvantage(self):
        Blur().cast(self.hero)
        self.enemy.x, self.enemy.y = 2, 1
        with patch("monster.dice.d20", side_effect=(15, 5)) as roll:
            result = self.rat.attack(self.hero)

        self.assertEqual(result[1], 5)
        self.assertEqual(roll.call_count, 2)
        self.assertTrue(Blur().concentration)
        self.assertEqual(
            self.hero.active_effects["blur"]["rounds_remaining"], 10
        )

    def test_blur_only_affects_its_caster(self):
        result = Blur().cast(self.hero, self.rat)

        self.assertIn("only", result)
        self.assertFalse(self.hero.has_temporary_effect("blur"))
        self.assertFalse(self.rat.has_temporary_effect("blur"))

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
