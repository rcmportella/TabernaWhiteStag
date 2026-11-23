import os
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame

from character_creation import (
    CLASSES, RESULT_CANCEL, RESULT_NEXT, SPELL_LIST_RECT, SPELL_ROW_HEIGHT,
    SPELL_VISIBLE_ROWS, CharacterCreation,
)
from equipment import HolySymbol
from party import Party
from savegame import GameState, SaveError, load_game, save_game
from spell import SPELL_LIBRARY, SPELL_LISTS


def click(pos):
    return pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos)


class CharacterCreationSpellTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.window = pygame.display.set_mode((1536, 1024))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def setUp(self):
        self.creation = CharacterCreation(self.window, pygame.Surface(self.window.get_size()))
        self.creation.name = "Hero"

    def set_class(self, char_class):
        self.creation.draw()
        dropdown = self.creation.dropdowns["class"]
        self.creation.handle_event(click(dropdown.rect.center))
        index = next(i for i, (_, value) in enumerate(CLASSES) if value == char_class)
        area = dropdown.list_rect()
        self.creation.handle_event(click((area.x + 10, area.y + index * dropdown.ROW_HEIGHT + 10)))
        self.creation.draw()

    def select_spell(self, key):
        index = self.creation.spell_options().index(key)
        self.creation.spell_scroll = min(index, max(
            0, len(self.creation.spell_options()) - SPELL_VISIBLE_ROWS))
        self.creation.draw()
        y = SPELL_LIST_RECT.y + (index - self.creation.spell_scroll) * SPELL_ROW_HEIGHT + 10
        self.creation.handle_event(click((SPELL_LIST_RECT.x + 20, y)))

    def test_only_class_level_one_spells_are_available(self):
        self.assertEqual(self.creation.spell_options(), [])
        for char_class in ("Wizard", "Cleric", "Paladin"):
            with self.subTest(char_class=char_class):
                self.set_class(char_class)
                expected = {key for key in SPELL_LISTS[char_class]
                            if SPELL_LIBRARY[key].level == 1}
                self.assertEqual(set(self.creation.spell_options()), expected)
                self.assertNotIn("fireball", self.creation.spell_options())
                self.assertTrue(all(SPELL_LIBRARY[key].level == 1
                                    for key in self.creation.spell_options()))
        with self.assertRaises(ValueError):
            self.creation.toggle_spell("magic_missile")

    def test_paladin_build_uses_required_alignment(self):
        self.set_class("Paladin")

        hero = self.creation.build_character()

        self.assertEqual(hero.alignment, "Lawful Good")
        self.assertTrue(self.creation.dropdowns["alignment"].locked)

    def test_selection_limit_deselection_and_class_switch(self):
        self.set_class("Wizard")
        options = self.creation.spell_options()
        for key in options[:5]:
            self.select_spell(key)
        self.assertEqual(self.creation.selected_spell_ids, set(options[:4]))
        self.assertIn("Limite", self.creation.spell_message)
        self.select_spell(options[0])
        self.select_spell(options[4])
        self.assertEqual(self.creation.selected_spell_ids, set(options[1:5]))
        self.set_class("Paladin")
        self.assertEqual(self.creation.selected_spell_ids, set())
        self.assertEqual(self.creation.spell_scroll, 0)
        for key in self.creation.spell_options()[:3]:
            self.select_spell(key)
        self.assertEqual(len(self.creation.selected_spell_ids), 2)
        self.set_class("Fighter")
        self.assertEqual(self.creation.selected_spell_ids, set())
        self.assertTrue(self.creation.can_proceed())

    def test_selected_spells_are_prepared_castable_and_saved(self):
        self.set_class("Wizard")
        for key in ("detect_magic", "mage_armor"):
            self.select_spell(key)
        hero = self.creation.build_character()
        self.assertEqual(set(hero.known_spells),
                         {SPELL_LIBRARY["detect_magic"], SPELL_LIBRARY["mage_armor"]})
        self.assertEqual(set(hero.prepared_spells), set(hero.known_spells))
        self.assertTrue(hero.can_cast_spell(SPELL_LIBRARY["detect_magic"]))
        self.assertFalse(hero.can_cast_spell(SPELL_LIBRARY["shield"]))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            save_game(GameState(hero, Party(hero), [], set(), "tavern"), path)
            restored = load_game(path).hero
        self.assertEqual(set(restored.prepared_spells), set(hero.prepared_spells))

    def test_lay_on_hands_is_not_a_prepared_spell_choice(self):
        self.set_class("Paladin")
        self.assertEqual(SPELL_LIBRARY["lay_on_hands"].level, 0)
        self.assertNotIn("lay_on_hands", self.creation.spell_options())
        self.select_spell("heroism")
        hero = self.creation.build_character()
        self.assertEqual(hero.prepared_spells, [SPELL_LIBRARY["heroism"]])
        self.assertIn(SPELL_LIBRARY["lay_on_hands"], hero.known_spells)
        self.assertTrue(hero.can_cast_spell(SPELL_LIBRARY["lay_on_hands"]))

    def test_holy_symbol_starts_in_inventory_and_survives_saves(self):
        for char_class in ("Paladin", "Cleric"):
            with self.subTest(char_class=char_class):
                self.set_class(char_class)
                self.select_spell("bless")
                hero = self.creation.build_character()
                symbols = [item for item in hero.inventory if isinstance(item, HolySymbol)]
                self.assertEqual(len(symbols), 1)
                self.assertEqual((symbols[0].name, symbols[0].cost, symbols[0].weight),
                                 ("Holy Symbol", 5, 1))
                self.assertTrue(hero.can_cast_spell(SPELL_LIBRARY["bless"]))
                hero.long_rest()
                hero.set_abilities(10, 10, 10, 10, 10, 10)
                self.assertEqual(sum(isinstance(item, HolySymbol) for item in hero.inventory), 1)
                with tempfile.TemporaryDirectory() as directory:
                    path = Path(directory) / "save.json"
                    save_game(GameState(hero, Party(hero), [], set(), "tavern"), path)
                    restored = load_game(path).hero
                    symbol = next(item for item in restored.inventory
                                  if isinstance(item, HolySymbol))
                    self.assertTrue(restored.can_cast_spell(SPELL_LIBRARY["bless"]))
                    restored.remove_item(symbol)
                    restored.long_rest()
                    self.assertFalse(restored.has_holy_symbol())
                    self.assertFalse(restored.can_cast_spell(SPELL_LIBRARY["bless"]))
                    save_game(GameState(restored, Party(restored), [], set(), "tavern"), path)
                    self.assertFalse(load_game(path).hero.has_holy_symbol())

    def test_other_classes_do_not_start_with_holy_symbol(self):
        self.set_class("Fighter")
        self.assertFalse(self.creation.build_character().has_holy_symbol())

    def test_load_legacy_prepared_lay_on_hands_as_known_cantrip(self):
        self.set_class("Paladin")
        self.select_spell("heroism")
        hero = self.creation.build_character()
        hero.learn_spell(SPELL_LIBRARY["lay_on_hands"])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            save_game(GameState(hero, Party(hero), [], set(), "tavern"), path)
            data = json.loads(path.read_text(encoding="utf-8"))
            data["characters"][0]["prepared_spells"].append("lay_on_hands")
            path.write_text(json.dumps(data), encoding="utf-8")
            restored = load_game(path).hero
        self.assertIn(SPELL_LIBRARY["lay_on_hands"], restored.known_spells)
        self.assertNotIn(SPELL_LIBRARY["lay_on_hands"], restored.prepared_spells)
        self.assertEqual(restored.prepared_spells, [SPELL_LIBRARY["heroism"]])

    def test_legacy_always_prepared_ability_and_invalid_duplicate(self):
        self.set_class("Paladin")
        hero = self.creation.build_character()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            save_game(GameState(hero, Party(hero), [], set(), "tavern"), path)
            data = json.loads(path.read_text(encoding="utf-8"))
            data["characters"][0]["always_prepared_spells"] = ["lay_on_hands"]
            path.write_text(json.dumps(data), encoding="utf-8")
            restored = load_game(path).hero
            self.assertIn(SPELL_LIBRARY["lay_on_hands"], restored.known_spells)
            self.assertEqual(restored.always_prepared_spells, [])
            data["characters"][0]["prepared_spells"] = ["lay_on_hands"]
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(SaveError):
                load_game(path)

    def test_saving_new_invalid_prepared_cantrip_is_rejected(self):
        self.set_class("Paladin")
        hero = self.creation.build_character()
        hero.prepared_spells.append(SPELL_LIBRARY["lay_on_hands"])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            with self.assertRaises(SaveError):
                save_game(GameState(hero, Party(hero), [], set(), "tavern"), path)
            self.assertFalse(path.exists())

    def test_paladin_healing_pool_survives_saving_and_long_rest(self):
        self.set_class("Paladin")
        hero = self.creation.build_character()
        spell = SPELL_LIBRARY["lay_on_hands"]
        hero.current_hp = 1
        spell.cast(hero, hero, points_to_spend=2)
        self.assertEqual(hero.layonhands_pool, 3)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            save_game(GameState(hero, Party(hero), [], set(), "tavern"), path)
            restored = load_game(path).hero
            self.assertEqual(restored.layonhands_pool, 3)
            self.assertTrue(restored.cast_spell(spell, restored)[0])
            self.assertEqual(restored.layonhands_pool, 0)
            restored.long_rest()
            self.assertEqual(restored.layonhands_pool, 5)
            data = json.loads(path.read_text(encoding="utf-8"))
            data["characters"][0]["layonhands_pool"] = -1
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(SaveError):
                load_game(path)

    def test_old_paladin_save_receives_ability_and_full_pool(self):
        self.set_class("Paladin")
        hero = self.creation.build_character()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            save_game(GameState(hero, Party(hero), [], set(), "tavern"), path)
            data = json.loads(path.read_text(encoding="utf-8"))
            data["characters"][0]["known_spells"].remove("lay_on_hands")
            del data["characters"][0]["layonhands_pool"]
            path.write_text(json.dumps(data), encoding="utf-8")
            restored = load_game(path).hero
        self.assertIn(SPELL_LIBRARY["lay_on_hands"], restored.known_spells)
        self.assertEqual(restored.layonhands_pool, 5)

    def test_scroll_long_class_list_using_controls_and_wheel(self):
        with patch.dict(SPELL_LISTS, {"Wizard": SPELL_LISTS["Wizard"] | {"bless", "guiding_bolt"}}):
            self.set_class("Wizard")
            options = self.creation.spell_options()
            self.assertGreater(len(options), SPELL_VISIBLE_ROWS)
            self.creation.handle_event(click((935, 800)))
            self.assertEqual(self.creation.spell_scroll, 1)
            with patch.object(pygame.mouse, "get_pos", return_value=SPELL_LIST_RECT.center):
                self.creation.handle_event(pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=-10))
            self.assertEqual(self.creation.spell_scroll, len(options) - SPELL_VISIBLE_ROWS)
            self.creation.draw()
            self.select_spell(options[-1])
            self.assertIn(options[-1], self.creation.selected_spell_ids)

    def test_back_from_equipment_retains_spell_selections(self):
        self.set_class("Cleric")
        self.select_spell("bless")
        next_click = click((1340, 925))
        with patch("pygame.event.get", side_effect=[[next_click], [next_click]]), \
                patch("equipment_shop.EquipmentShop.run", side_effect=[RESULT_CANCEL, RESULT_NEXT]):
            result, hero = self.creation.run()
        self.assertEqual(result, RESULT_NEXT)
        self.assertEqual(hero.prepared_spells, [SPELL_LIBRARY["bless"]])


if __name__ == "__main__":
    unittest.main()
