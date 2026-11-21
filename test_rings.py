import json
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
from equipment import Shield, ring_of_protection
from equipment_shop import BACK_BUTTON, SLOTS, EquipmentShop
from party import Party
from savegame import GameState, SaveError, load_game, save_game


def click(pos):
    return pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos)


class RingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.window = pygame.display.set_mode((1536, 1024))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def setUp(self):
        self.hero = Character("Hero")
        self.left = ring_of_protection()
        self.right = ring_of_protection()
        self.hero.add_item(self.left)
        self.hero.add_item(self.right)

    def test_equipment_bonus_and_removal(self):
        shield = Shield("Shield", 10, 6, 2)
        self.hero.add_item(shield)
        self.hero.equip(shield)
        base = self.hero.armor_class
        self.hero.equip(self.left, "ring_left")
        self.assertEqual(self.hero.armor_class, base + 1)
        self.hero.equip(self.right, "ring_right")
        self.assertEqual(self.hero.armor_class, base + 1)
        self.hero.armor_class = 20
        self.assertEqual(self.hero.armor_class, 20)
        self.assertTrue(self.hero.remove_items(self.left.name, 1))
        self.assertIsNone(self.hero.equipped_ring_left)
        self.assertIs(self.hero.equipped_ring_right, self.right)
        self.assertEqual(self.hero.armor_class, 20)
        self.hero.unequip_ring("ring_right")
        self.assertEqual(self.hero.armor_class, 19)

    def test_slots_validate_and_moving_same_ring_does_not_duplicate(self):
        with self.assertRaises(ValueError):
            self.hero.equip(self.left)
        with self.assertRaises(ValueError):
            self.hero.equip(self.left, "weapon")
        with self.assertRaises(ValueError):
            self.hero.equip(ring_of_protection(), "ring_left")
        self.hero.equip(self.left, "ring_left")
        self.hero.equip(self.left, "ring_right")
        self.assertIsNone(self.hero.equipped_ring_left)
        self.assertIs(self.hero.equipped_ring_right, self.left)
        with self.assertRaises(ValueError):
            self.hero.unequip_ring("weapon")

    def test_shop_purchase_both_slots_image_and_rollback(self):
        self.hero.inventory.clear()
        self.hero.gold = 2000
        shop = EquipmentShop(self.window, self.hero)
        for slot in ("ring_left", "ring_right"):
            shop.handle_event(click(SLOTS[slot][1].center))
            self.assertEqual(shop.open_slot, slot)
            shop.handle_event(click(shop.row_rect(0).center))
            self.assertEqual(getattr(self.hero, f"equipped_{slot}").cost, 1000)
        self.assertEqual(self.hero.gold, 0)
        self.assertEqual(self.hero.get_armor_class(), self.hero._base_armor_class() + 1)
        self.assertEqual(self.hero.equipped_ring_left.image.name, "RingofProtection+1.png")
        shop.open_slot = None
        with patch.object(shop, "draw_item_image", wraps=shop.draw_item_image) as draw:
            shop.draw()
        self.assertEqual(len(draw.call_args_list), 2)
        self.assertTrue(SLOTS["ring_left"][1].contains(draw.call_args_list[0].args[1]))
        self.assertTrue(SLOTS["ring_right"][1].contains(draw.call_args_list[1].args[1]))
        shop.handle_event(click(BACK_BUTTON.center))
        self.assertEqual(self.hero.gold, 2000)
        self.assertEqual(self.hero.inventory, [])
        self.assertIsNone(self.hero.equipped_ring_left)
        self.assertIsNone(self.hero.equipped_ring_right)

    def test_rollback_restores_previously_equipped_ring(self):
        self.hero.equip(self.left, "ring_left")
        self.hero.gold = 1000
        shop = EquipmentShop(self.window, self.hero)
        shop.handle_event(click(SLOTS["ring_right"][1].center))
        shop.handle_event(click(shop.row_rect(0).center))
        shop.handle_event(click(BACK_BUTTON.center))
        self.assertIs(self.hero.equipped_ring_left, self.left)
        self.assertIsNone(self.hero.equipped_ring_right)
        self.assertEqual(self.hero.inventory, [self.left, self.right])
        self.assertEqual(self.hero.gold, 1000)

    def test_save_roundtrip_legacy_and_invalid_slots(self):
        self.hero.equip(self.left, "ring_left")
        self.hero.equip(self.right, "ring_right")
        state = GameState(self.hero, Party(self.hero), [], set(), "tavern")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            save_game(state, path)
            original = json.loads(path.read_text(encoding="utf-8"))
            loaded = load_game(path).hero
            self.assertIs(loaded.equipped_ring_left, loaded.inventory[0])
            self.assertIs(loaded.equipped_ring_right, loaded.inventory[1])
            self.assertEqual(loaded.armor_class, self.hero.armor_class)
            self.assertEqual(loaded.equipped_ring_left.image.name, "RingofProtection+1.png")

            data = original["characters"][0]
            data["equipped"]["ring_right"] = data["equipped"]["ring_left"]
            path.write_text(json.dumps(original), encoding="utf-8")
            with self.assertRaises(SaveError):
                load_game(path)
            data["equipped"]["ring_right"] = 100
            path.write_text(json.dumps(original), encoding="utf-8")
            with self.assertRaises(SaveError):
                load_game(path)
            del data["equipped"]["ring_left"]
            del data["equipped"]["ring_right"]
            path.write_text(json.dumps(original), encoding="utf-8")
            loaded = load_game(path).hero
            self.assertIsNone(loaded.equipped_ring_left)
            self.assertIsNone(loaded.equipped_ring_right)
            self.assertEqual(len(loaded.inventory), 2)


if __name__ == "__main__":
    unittest.main()
