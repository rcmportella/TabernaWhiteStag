import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame

from character import Character
from equipment import Weapon
from equipment_shop import BACK_BUTTON, CATALOG, LIST_RECT, SLOTS, EquipmentShop, ShopItem
from party import Party
from savegame import GameState, load_game, save_game


def click(pos):
    return pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos)


class EquipmentShopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.window = pygame.display.set_mode((1536, 1024))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def setUp(self):
        self.hero = Character("Hero")
        self.hero.gold = 1000
        self.shop = EquipmentShop(self.window, self.hero)

    def select_slot(self, name):
        self.shop.handle_event(click(SLOTS[name][1].center))

    def buy_row(self, index):
        self.shop.handle_event(click(self.shop.row_rect(index).center))

    def test_sword_then_shield_via_clicks(self):
        self.select_slot("weapon")
        self.buy_row(0)
        self.assertEqual(self.hero.equipped_weapon.name, "Longsword")
        self.select_slot("shield")
        self.assertEqual(self.shop.open_slot, "shield")
        self.buy_row(0)
        self.assertEqual(self.hero.equipped_shield.name, "Kite Shield")
        self.assertEqual(self.hero.equipped_weapon.name, "Longsword")
        self.assertEqual(self.hero.gold, 885)
        with patch.object(self.shop, "draw_item_image", wraps=self.shop.draw_item_image) as draw:
            self.shop.open_slot = None
            self.shop.draw()
        images = [call.args[0].name for call in draw.call_args_list]
        self.assertEqual(images, ["Longsword", "Kite Shield"])

    def test_backpack_purchases_display_inside_backpack(self):
        self.select_slot("backpack")
        for index in (0, 0, 1, 1):
            self.buy_row(index)
        self.assertEqual(self.hero.count_item("Potion of Healing"), 2)
        self.assertEqual(self.hero.count_item("Rations (10)"), 2)
        self.assertEqual(self.hero.gold, 898)
        self.shop.open_slot = None
        with patch.object(self.shop, "draw_item_image", wraps=self.shop.draw_item_image) as draw:
            self.shop.draw()
        self.assertEqual([call.args[0].name for call in draw.call_args_list],
                         ["Potion of Healing", "Rations (10)"])
        for call in draw.call_args_list:
            self.assertTrue(SLOTS["backpack"][1].contains(call.args[1]))

    def test_rope_purchase_and_save(self):
        self.select_slot("backpack")
        self.buy_row(2)
        self.buy_row(2)
        self.assertEqual(self.hero.gold, 998)
        self.assertEqual(self.hero.count_item("Rope"), 2)
        self.assertTrue(all(item.weight == 5 and item.cost == 1
                            for item in self.hero.inventory))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            save_game(GameState(self.hero, Party(self.hero), [], set(), "tavern"), path)
            restored = load_game(path).hero
        self.assertEqual(restored.count_item("Rope"), 2)
        self.assertTrue(all(item.weight == 5 and item.cost == 1
                            for item in restored.inventory))
        self.shop.open_slot = None
        with patch.object(self.shop, "draw_item_image", wraps=self.shop.draw_item_image) as draw:
            self.shop.draw()
        self.assertIn("Rope", [call.args[0].name for call in draw.call_args_list])

    def test_fourth_weapon_is_selectable_and_two_handed(self):
        self.select_slot("weapon")
        self.assertTrue(LIST_RECT.contains(self.shop.row_rect(3)))
        self.buy_row(3)
        self.assertEqual(self.hero.equipped_weapon.name, "Greataxe")
        self.assertTrue(self.hero.equipped_weapon.two_handed)
        self.select_slot("shield")
        self.buy_row(0)
        self.assertIsNone(self.hero.equipped_weapon)
        self.assertEqual(self.hero.equipped_shield.name, "Kite Shield")

    def test_switch_from_weapon_to_armor_then_backpack(self):
        self.select_slot("weapon")
        self.select_slot("armor")
        self.assertEqual(self.shop.open_slot, "armor")
        self.buy_row(1)
        self.assertEqual(self.hero.equipped_armor.name, "Leather Armor")
        self.select_slot("backpack")
        self.assertEqual(self.shop.open_slot, "backpack")
        self.buy_row(0)
        self.assertEqual(self.hero.count_item("Potion of Healing"), 1)

    def test_back_rolls_back_all_purchases(self):
        self.select_slot("weapon")
        self.buy_row(0)
        self.select_slot("shield")
        self.buy_row(1)
        self.select_slot("backpack")
        self.buy_row(0)
        self.shop.handle_event(click(BACK_BUTTON.center))
        self.assertEqual(self.shop.result, "cancel")
        self.assertEqual(self.hero.gold, 1000)
        self.assertEqual(self.hero.inventory, [])
        self.assertIsNone(self.hero.equipped_weapon)
        self.assertIsNone(self.hero.equipped_shield)

    def test_more_options_can_be_scrolled_and_purchased(self):
        extra = ShopItem("Arma extra",
                         lambda: Weapon("Extra", 1, 1, "1d4", "piercing"), "weapon")
        with patch("equipment_shop.CATALOG", CATALOG + (extra,)):
            self.select_slot("weapon")
            self.shop.handle_event(pygame.event.Event(pygame.MOUSEWHEEL, y=-1, x=0))
            self.buy_row(3)
        self.assertEqual(self.hero.equipped_weapon.name, "Extra")


if __name__ == "__main__":
    unittest.main()
