import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame

from character import Character
from combat import Combat, Combatant
from equipment import Scroll, ScrollOfMagicMissile
from monster import GiantRat
from party import Party
from savegame import GameState, load_game, save_game
from spell import DetectMagic, MagicMissile, Shield_of_Faith, SPELL_LIBRARY, Spell
from tilemap import TileMap


class SpellMetadataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((1, 1))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def test_srd_components_and_rituals_for_library(self):
        expected = {
            "ray_of_frost": ("V", "S"),
            "acid_splash": ("V", "S"),
            "chill_touch": ("V", "S"),
            "fire_bolt": ("V", "S"),
            "light": ("V", "M"),
            "mage_hand": ("V", "S"),
            "detect_magic": ("V", "S"),
            "magic_missile": ("V", "S"),
            "cure_light_wounds": ("V", "S"),
            "shield": ("V", "S"),
            "burning_hands": ("V", "S"),
            "bless": ("V", "S", "M"),
            "mage_armor": ("V", "S", "M"),
            "sleep": ("V", "S", "M"),
            "feather_fall": ("V", "M"),
            "thunderwave": ("V", "S"),
            "fireball": ("V", "S", "M"),
            "lightning_bolt": ("V", "S", "M"),
        }
        materials = {
            "light": "a firefly or phosphorescent moss",
            "bless": "a holy symbol worth at least 5 gp",
            "mage_armor": "a piece of cured leather",
            "sleep": "a pinch of sand or rose petals",
            "feather_fall": "a small feather or a piece of down",
            "fireball": "a ball of bat guano and sulfur",
            "lightning_bolt": "a bit of fur and a crystal rod",
        }
        self.assertEqual(set(SPELL_LIBRARY), set(expected))
        for key, components in expected.items():
            with self.subTest(spell=key):
                spell = SPELL_LIBRARY[key]
                self.assertEqual(spell.components, components)
                self.assertIs(spell.ritual, key == "detect_magic")
                self.assertEqual(spell.material_component, materials.get(key))

    def test_existing_constructor_and_cast_behavior(self):
        spell = Spell("Custom", 1, "Divination", "1 action", 30, "Instantaneous", "Test")
        self.assertFalse(spell.ritual)
        self.assertEqual(spell.components, ())
        self.assertIsNone(spell.material_component)
        hero = Character("Hero")
        ritual_spell = DetectMagic()
        hero.learn_spell(ritual_spell)
        hero.spell_slots[1] = 1
        success, _ = hero.cast_spell(ritual_spell)
        self.assertTrue(success)
        self.assertEqual(hero.spell_slots[1], 0)

    def test_known_spell_save_and_load(self):
        hero = Character("Hero")
        hero.learn_spell(DetectMagic())
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            save_game(GameState(hero, Party(hero), [], set(), "tavern"), path)
            restored = load_game(path).hero
        self.assertEqual(len(restored.known_spells), 1)
        spell = restored.known_spells[0]
        self.assertEqual(spell.name, "Detect Magic")
        self.assertTrue(spell.ritual)
        self.assertEqual(spell.components, ("V", "S"))

    def test_scroll_class_restrictions_for_each_contained_spell(self):
        for char_class in ("Wizard", "Sorcerer", "Cleric", "Paladin", "Fighter"):
            for spell_class in (MagicMissile, Shield_of_Faith):
                with self.subTest(char_class=char_class, spell=spell_class.__name__):
                    hero = Character("Hero", char_class=char_class)
                    scroll = Scroll("Mixed Scroll", 25, 0,
                                    [MagicMissile(), Shield_of_Faith()])
                    hero.add_item(scroll)
                    selected = next(s for s in scroll.spells if type(s) is spell_class)
                    target = GiantRat() if spell_class is MagicMissile else hero
                    allowed = (
                        char_class in ("Wizard", "Sorcerer")
                        if spell_class is MagicMissile
                        else char_class in ("Cleric", "Paladin")
                    )
                    if allowed:
                        hero.use_inventory_item(scroll, target, selected)
                        self.assertTrue(scroll.used)
                        self.assertNotIn(scroll, hero.inventory)
                    else:
                        with self.assertRaisesRegex(ValueError, "cannot use"):
                            hero.use_inventory_item(scroll, target, selected)
                        self.assertFalse(scroll.used)
                        self.assertIn(scroll, hero.inventory)

    def test_combat_filters_scroll_spells_by_class(self):
        hero = Character("Hero", char_class="Cleric")
        scroll = ScrollOfMagicMissile()
        hero.add_item(scroll)
        tilemap = TileMap(tile_size=96, cols=8, rows=8, tile_count=1)
        combat = Combat(pygame.display.get_surface(), Party(hero), tilemap, [])
        hero_combatant = next(c for c in combat.combatants if c.entity is hero)
        enemy = Combatant(GiantRat(), False, tile_size=96)
        combat.combatants = [hero_combatant, enemy]
        combat.turn_index = 0
        hero_combatant.x, hero_combatant.y = 1, 1
        enemy.x, enemy.y = 5, 1
        spell = SPELL_LIBRARY["magic_missile"]

        self.assertNotIn(spell, combat._get_castable_spells())
        combat._cast_spell_on_target(spell, enemy)
        self.assertIn(scroll, hero.inventory)
        self.assertFalse(hero_combatant.has_acted)

        hero.char_class = "Sorcerer"
        self.assertIn(spell, combat._get_castable_spells())
        combat._cast_spell_on_target(spell, enemy)
        self.assertNotIn(scroll, hero.inventory)
        self.assertTrue(hero_combatant.has_acted)


if __name__ == "__main__":
    unittest.main()
