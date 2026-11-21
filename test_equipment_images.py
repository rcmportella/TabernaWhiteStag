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
from equipment import Equipment, HealingPotion, RationPack, Shield, greataxe, longsword
from equipment_shop import EquipmentShop
from party import Party
from savegame import GameState, SaveError, load_game, save_game


class EquipmentImageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.window = pygame.display.set_mode((1536, 1024))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)
        self.items_patch = patch("equipment.ITEMS_DIR", self.directory)
        self.items_patch.start()
        self.addCleanup(self.items_patch.stop)

    def create_image(self, name):
        path = self.directory / name
        pygame.image.save(pygame.Surface((2, 2)), str(path))
        return path

    def test_exact_and_compact_names_and_missing_image(self):
        exact = self.create_image("Kite Shield.png")
        compact = self.create_image("KiteShield.png")
        shield = Shield("Kite Shield", 10, 6, 2)
        self.assertEqual(shield.image, exact)
        exact.unlink()
        self.assertEqual(shield.image, compact)
        self.assertIsNone(greataxe().image)

    def test_existing_special_image_names(self):
        potion = self.create_image("HealingPotion.png")
        rations = self.create_image("Ration.png")
        self.assertEqual(HealingPotion().image, potion)
        self.assertEqual(RationPack().image, rations)

    def test_legacy_potion_and_rations_keep_their_images(self):
        self.create_image("HealingPotion.png")
        self.create_image("Ration.png")
        hero = Character("Hero")
        hero.add_item(HealingPotion())
        hero.add_item(RationPack())
        save_path = self.directory / "save.json"
        save_game(GameState(hero, Party(hero), [], set(), "tavern"), save_path)
        data = json.loads(save_path.read_text(encoding="utf-8"))
        for item in data["characters"][0]["inventory"]:
            del item["image_name"]
        save_path.write_text(json.dumps(data), encoding="utf-8")
        restored = load_game(save_path).hero.inventory
        self.assertEqual(restored[0].image.name, "HealingPotion.png")
        self.assertEqual(restored[1].image.name, "Ration.png")

    def test_missing_image_draws_placeholder_and_invalid_image_errors(self):
        hero = Character("Hero")
        weapon = greataxe()
        hero.add_item(weapon)
        hero.equip(weapon)
        shop = EquipmentShop(self.window, hero)
        with patch.object(shop, "text", wraps=shop.text) as render:
            shop.draw()
        self.assertIn("Sem", [call.args[0] for call in render.call_args_list])
        self.assertIn("imagem", [call.args[0] for call in render.call_args_list])
        (self.directory / "Greataxe.png").write_text("not an image", encoding="utf-8")
        with self.assertRaises(pygame.error):
            shop.draw_item_image(weapon, pygame.Rect(0, 0, 88, 88))

    def test_custom_image_and_old_save_roundtrip(self):
        image = self.create_image("Custom.png")
        hero = Character("Hero")
        weapon = longsword()
        weapon.image_name = "Custom.png"
        hero.add_item(weapon)
        hero.equip(weapon)
        state = GameState(hero, Party(hero), [], set(), "tavern")
        save_path = self.directory / "save.json"
        save_game(state, save_path)
        loaded = load_game(save_path).hero.equipped_weapon
        self.assertEqual(loaded.image, image)
        data = json.loads(save_path.read_text(encoding="utf-8"))
        item = data["characters"][0]["inventory"][0]
        del item["image_name"]
        save_path.write_text(json.dumps(data), encoding="utf-8")
        self.assertIsNone(load_game(save_path).hero.equipped_weapon.image)
        item["image_name"] = "../outside.png"
        save_path.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(SaveError):
            load_game(save_path)

    def test_existing_images_display_from_equipped_items(self):
        expected = self.create_image("Longsword.png")
        hero = Character("Hero")
        weapon = longsword()
        hero.add_item(weapon)
        hero.equip(weapon)
        shop = EquipmentShop(self.window, hero)
        shop.draw()
        self.assertIn(expected, shop.images)


if __name__ == "__main__":
    unittest.main()
