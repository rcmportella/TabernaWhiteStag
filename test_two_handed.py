import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame

from character import Character
from equipment import Shield, greataxe, longsword, shortbow
from equipment_shop import EquipmentShop, ShopItem
from party import Party
from savegame import GameState, SaveError, load_game, save_game


class TwoHandedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.window = pygame.display.set_mode((1536, 1024))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def setUp(self):
        self.hero = Character("Hero")
        self.shield = Shield("Shield", 10, 6, 2)
        self.hero.add_item(self.shield)

    def test_equipping_in_both_orders_keeps_items_in_inventory(self):
        for factory in (greataxe, shortbow):
            with self.subTest(weapon=factory.__name__):
                weapon = factory()
                self.hero.add_item(weapon)
                self.hero.equip(self.shield)
                self.hero.equip(weapon)
                self.assertIs(self.hero.equipped_weapon, weapon)
                self.assertIsNone(self.hero.equipped_shield)
                self.assertIn(self.shield, self.hero.inventory)
                self.hero.equip(self.shield)
                self.assertIs(self.hero.equipped_shield, self.shield)
                self.assertIsNone(self.hero.equipped_weapon)
                self.assertIn(weapon, self.hero.inventory)

    def test_one_handed_weapon_still_works_with_shield(self):
        weapon = longsword()
        self.hero.add_item(weapon)
        self.hero.equip(self.shield)
        self.hero.equip(weapon)
        self.assertIs(self.hero.equipped_weapon, weapon)
        self.assertIs(self.hero.equipped_shield, self.shield)

    def test_greataxe_is_two_handed_and_retains_damage_after_save(self):
        weapon = greataxe()
        self.hero.add_item(weapon)
        self.hero.equip(weapon)
        state = GameState(self.hero, Party(self.hero), [], set(), "tavern")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            save_game(state, path)
            loaded = load_game(path).hero
        self.assertTrue(loaded.equipped_weapon.two_handed)
        self.assertEqual(loaded.get_weapon_damage(), "1d12")

    def test_legacy_one_handed_weapon_keeps_shield(self):
        weapon = longsword()
        self.hero.add_item(weapon)
        self.hero.equip(weapon)
        self.hero.equip(self.shield)
        state = GameState(self.hero, Party(self.hero), [], set(), "tavern")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            save_game(state, path)
            saved = json.loads(path.read_text(encoding="utf-8"))
            del saved["characters"][0]["inventory"][1]["two_handed"]
            path.write_text(json.dumps(saved), encoding="utf-8")
            loaded = load_game(path).hero
        self.assertFalse(loaded.equipped_weapon.two_handed)
        self.assertIsNotNone(loaded.equipped_shield)

    def test_two_handed_weapon_roundtrip_and_legacy_bow(self):
        weapon = shortbow()
        self.hero.add_item(weapon)
        self.hero.equip(weapon)
        state = GameState(self.hero, Party(self.hero), [], set(), "tavern")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            save_game(state, path)
            saved = json.loads(path.read_text(encoding="utf-8"))
            loaded = load_game(path).hero
            self.assertTrue(loaded.equipped_weapon.two_handed)
            self.assertIsNone(loaded.equipped_shield)

            old = saved["characters"][0]
            old["equipped"]["shield"] = 0
            del old["inventory"][1]["two_handed"]
            path.write_text(json.dumps(saved), encoding="utf-8")
            loaded = load_game(path).hero
            self.assertEqual(loaded.equipped_weapon.name, "Shortbow")
            self.assertTrue(loaded.equipped_weapon.two_handed)
            self.assertIsNone(loaded.equipped_shield)
            self.assertEqual(loaded.inventory[0].name, "Shield")

            old["equipped"]["shield"] = None
            old["inventory"][1]["two_handed"] = "yes"
            path.write_text(json.dumps(saved), encoding="utf-8")
            with self.assertRaises(SaveError):
                load_game(path)

            old["equipped"]["shield"] = 0
            old["inventory"][1]["two_handed"] = True
            path.write_text(json.dumps(saved), encoding="utf-8")
            with self.assertRaises(SaveError):
                load_game(path)

    def test_conflicting_save_is_rejected_without_overwriting(self):
        weapon = greataxe()
        self.hero.add_item(weapon)
        self.hero.equip(weapon)
        self.hero.equipped_shield = self.shield
        state = GameState(self.hero, Party(self.hero), [], set(), "tavern")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            path.write_text("unchanged", encoding="utf-8")
            with self.assertRaises(SaveError):
                save_game(state, path)
            self.assertEqual(path.read_text(encoding="utf-8"), "unchanged")

    def test_shop_reports_automatic_unequipping(self):
        self.hero.gold = 100
        weapon = greataxe()
        self.hero.add_item(weapon)
        self.hero.equip(weapon)
        shop = EquipmentShop(self.window, self.hero)
        shop.buy(ShopItem("Escudo",
                          lambda: Shield("Shield", 10, 6, 2), "shield"))
        self.assertIsNone(self.hero.equipped_weapon)
        self.assertIsNotNone(self.hero.equipped_shield)
        self.assertIn("Arma desequipada", shop.message)
        shop.buy(ShopItem("Machado", greataxe, "weapon"))
        self.assertIsNone(self.hero.equipped_shield)
        self.assertEqual(self.hero.equipped_weapon.name, "Greataxe")
        self.assertIn("Escudo desequipado", shop.message)


if __name__ == "__main__":
    unittest.main()
