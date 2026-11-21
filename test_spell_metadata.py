import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame

from character import Character
from party import Party
from savegame import GameState, load_game, save_game
from spell import DetectMagic, SPELL_LIBRARY, Spell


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


if __name__ == "__main__":
    unittest.main()
