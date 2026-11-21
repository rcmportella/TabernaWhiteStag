import inspect
import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame

import equipment
from blacksmith import (
    ARMORS, ARMORS_BUTTON, EXIT_BUTTON, MEMBER_NEXT, SCROLL_DOWN, SELL_BUTTON,
    WEAPONS, Blacksmith,
)
from character import Character
from equipment import Armor, Shield, Weapon, dagger, dart
from savegame import SaveError, load_game, save_game
from tavern import DETAILS_BACK, PARTY_EQUIPMENT, Tavern


def click(pos):
    return pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos)


def escape():
    return pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, unicode="")


class BlacksmithTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.window = pygame.display.set_mode((1536, 1024))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def setUp(self):
        self.hero = Character("Herói")
        self.hero.charisma = 15
        self.game = Tavern(self.window, self.hero)
        self.recruit = next(member for member, _ in self.game.recruits if member.name == "Faelan")
        self.assertTrue(self.game.party.add_member(self.recruit))
        self.game.outside = True
        self.game.handle_event(click((1360, 600)))
        self.shop = self.game.blacksmith
        self.assertIsNotNone(self.shop)

    def test_catalog_includes_all_defined_weapons_and_armors(self):
        defined = {function for _, function in inspect.getmembers(equipment, inspect.isfunction)
                   if function.__module__ == equipment.__name__
                   and function.__annotations__.get("return") in (Weapon, Armor, Shield)}
        self.assertEqual(set(WEAPONS + ARMORS), defined)
        self.assertTrue(all(isinstance(factory(), Weapon) for factory in WEAPONS))
        self.assertTrue(all(isinstance(factory(), (Armor, Shield)) for factory in ARMORS))
        self.assertIsInstance(equipment.small_shield(), Shield)
        self.assertIsInstance(equipment.large_shield(), Shield)

    def test_click_purchase_uses_shared_gold_and_selected_inventory(self):
        self.hero.gold = 1
        self.recruit.gold = 4
        old_weapon = self.recruit.equipped_weapon
        self.game.handle_event(click(MEMBER_NEXT.center))
        self.game.handle_event(click(self.shop.row_rect(0).center))
        self.assertEqual(self.hero.gold, 0)
        self.assertEqual(self.recruit.gold, 3)
        self.assertEqual(self.recruit.count_item("Dagger"), 2)
        self.assertIs(self.recruit.equipped_weapon, old_weapon)
        self.assertNotIn(self.recruit.inventory[-1], self.hero.inventory)
        self.game.handle_event(click(ARMORS_BUTTON.center))
        self.game.draw()
        self.assertEqual(self.shop.mode, "armor")

    def test_fractional_price_insufficient_gold_and_sale(self):
        self.hero.gold, self.recruit.gold = 0.0625, 0.125
        self.shop.member_index = 1
        self.shop.buy(dart())
        self.assertIn("insuficiente", self.shop.message)
        self.assertEqual((self.hero.gold, self.recruit.gold), (0.0625, 0.125))
        self.recruit.gold = 0.1875
        item = dart()
        self.shop.buy(item)
        self.assertEqual((self.hero.gold, self.recruit.gold), (0, 0))
        self.shop.sell(item)
        self.assertEqual(self.hero.gold, 0.1875)
        self.assertEqual(self.recruit.gold, 0)
        self.assertIn("0.1875 po", self.shop.message)

    def test_duplicate_purchase_does_not_charge_gold(self):
        self.hero.gold = 10
        item = dagger()
        self.shop.buy(item)
        with self.assertRaises(ValueError):
            self.shop.buy(item)
        self.assertEqual(self.hero.gold, 8)
        self.assertEqual(self.hero.inventory.count(item), 1)

    def test_sell_exact_equipped_object_and_preserve_other_items(self):
        self.game.handle_event(click(MEMBER_NEXT.center))
        spare = dagger()
        self.recruit.add_item(spare)
        self.recruit.inventory.insert(0, self.recruit.inventory.pop())
        equipped = self.recruit.equipped_weapon
        self.game.handle_event(click(SELL_BUTTON.center))
        self.assertIs(self.shop.items()[1], equipped)
        self.hero.gold = 10
        self.game.handle_event(click(self.shop.row_rect(1).center))
        self.assertIsNone(self.recruit.equipped_weapon)
        self.assertIn(spare, self.recruit.inventory)
        self.assertEqual(self.hero.gold, 11.5)
        self.assertEqual(self.recruit.count_item("Dagger"), 1)

    def test_scroll_pause_portrait_and_leave(self):
        self.game.draw()
        self.game.handle_event(click(SCROLL_DOWN.center))
        self.assertEqual(self.shop.scroll, 1)
        self.game.handle_event(escape())
        self.assertIsNotNone(self.game.pause)
        self.game.handle_event(escape())
        self.assertIs(self.game.blacksmith, self.shop)
        self.game.handle_event(click(self.game.hero_portrait_rect().center))
        self.game.handle_event(click(PARTY_EQUIPMENT.center))
        self.game.draw()
        self.game.handle_event(click(DETAILS_BACK.center))
        self.game.handle_event(click(DETAILS_BACK.center))
        self.assertIs(self.game.blacksmith, self.shop)
        self.game.handle_event(click(EXIT_BUTTON.center))
        self.assertIsNone(self.game.blacksmith)
        self.assertTrue(self.game.outside)
        self.game.handle_event(click((200, 300)))
        self.assertFalse(self.game.outside)

    def test_save_inside_shop_preserves_purchase_and_weapon_properties(self):
        self.hero.gold, self.recruit.gold = 10, 0
        self.shop.member_index = 1
        self.shop.buy(dagger())
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            save_game(self.game.game_state(), path)
            state = load_game(path)
            self.game.apply_state(state)
            self.assertEqual(state.location, "blacksmith")
            self.assertIsInstance(self.game.blacksmith, Blacksmith)
            self.assertEqual(self.game.hero.gold, 8)
            weapon = self.game.party.members[1].inventory[-1]
            self.assertTrue(weapon.thrown)
            self.assertTrue(weapon.light)
            self.assertTrue(weapon.finesse)

            data = json.loads(path.read_text(encoding="utf-8"))
            saved_weapon = data["characters"][1]["inventory"][-1]
            for flag in ("thrown", "light", "versatile", "martial", "heavy", "reach"):
                del saved_weapon[flag]
            path.write_text(json.dumps(data), encoding="utf-8")
            self.assertFalse(load_game(path).party.members[1].inventory[-1].thrown)
            saved_weapon["thrown"] = "yes"
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(SaveError):
                load_game(path)


if __name__ == "__main__":
    unittest.main()
