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
from combat import Combat, Combatant
from equipment import (
    Shield, Weapon, greataxe, handcrossbow, heavy_crossbow, light_crossbow,
    longbow, longsword, shortbow, sling,
)
from equipment_shop import EquipmentShop, ShopItem
from monster import GiantRat
from party import Party
from savegame import GameState, SaveError, load_game, save_game
from tilemap import TileMap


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
            self.assertEqual((loaded.equipped_weapon.range_ft,
                              loaded.equipped_weapon.long_range_ft), (80, 320))
            self.assertIsNone(loaded.equipped_shield)

            old = saved["characters"][0]
            old["equipped"]["shield"] = 0
            del old["inventory"][1]["two_handed"]
            del old["inventory"][1]["range_ft"]
            del old["inventory"][1]["long_range_ft"]
            path.write_text(json.dumps(saved), encoding="utf-8")
            loaded = load_game(path).hero
            self.assertEqual(loaded.equipped_weapon.name, "Shortbow")
            self.assertTrue(loaded.equipped_weapon.two_handed)
            self.assertEqual((loaded.equipped_weapon.range_ft,
                              loaded.equipped_weapon.long_range_ft), (80, 320))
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

    def test_ranged_weapon_ranges_and_custom_range_save(self):
        for factory, expected in (
            (shortbow, (80, 320)), (light_crossbow, (80, 320)),
            (sling, (30, 120)), (handcrossbow, (30, 120)),
            (heavy_crossbow, (100, 400)), (longbow, (150, 600)),
        ):
            weapon = factory()
            self.assertEqual((weapon.range_ft, weapon.long_range_ft), expected)

        weapon = Weapon("Custom bow", 1, 1, "1d6", "piercing",
                        ranged=True, range_ft=40, long_range_ft=160)
        self.hero.add_item(weapon)
        self.hero.equip(weapon)
        state = GameState(self.hero, Party(self.hero), [], set(), "tavern")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            save_game(state, path)
            loaded = load_game(path).hero.equipped_weapon
            self.assertEqual((loaded.range_ft, loaded.long_range_ft), (40, 160))

            saved = json.loads(path.read_text(encoding="utf-8"))
            saved["characters"][0]["inventory"][1]["long_range_ft"] = 20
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


class RangedCombatTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.window = pygame.display.set_mode((1536, 1024))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def setUp(self):
        hero = Character("Hero")
        tilemap = TileMap(tile_size=96, cols=80, rows=8, tile_count=1)
        self.combat = Combat(self.window, Party(hero), tilemap, monsters=[])
        self.player = self.combat.combatants[0]
        self.enemy = Combatant(GiantRat(), False, tile_size=96)
        self.combat.combatants.append(self.enemy)
        self.player.x, self.player.y = 1, 1
        self.enemy.x, self.enemy.y = 5, 1
        self.combat.turn_index = 0
        self.combat.state = "player_turn"

    def equip(self, weapon):
        self.player.entity.add_item(weapon)
        self.player.entity.equip(weapon)

    def click_enemy(self):
        position = (
            self.combat.offset_x + self.enemy.x * self.combat.tile_size + 1,
            self.combat.offset_y + self.enemy.y * self.combat.tile_size + 1,
        )
        self.combat.handle_event(pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=1, pos=position))

    def test_weapon_attack_click_checks_range_and_action(self):
        self.equip(shortbow())
        with patch.object(self.player.entity, "attack_roll",
                          return_value=(True, 1, 15)) as attack:
            self.click_enemy()
            self.click_enemy()
        attack.assert_called_once()
        self.assertTrue(self.player.has_acted)
        self.assertIsNone(self.combat.pending_divine_smite_target)

    def test_shortbow_attack_uses_dexterity_and_weapon_damage(self):
        self.equip(shortbow())
        self.player.entity.dexterity = 16
        self.enemy.entity.current_hp = 20
        with patch("character.dice.d20", return_value=20) as d20, \
                patch("character.dice.roll", return_value=2) as damage:
            self.click_enemy()
        d20.assert_called_once_with(1, 6)
        damage.assert_called_once_with(6, 1, 0)
        self.assertEqual(self.enemy.entity.current_hp, 15)

    def test_ranged_weapon_distance_boundaries_and_disadvantage(self):
        self.equip(shortbow())
        for tiles, should_attack, disadvantage in (
            (1, True, True), (16, True, False), (17, True, True),
            (64, True, True), (65, False, False),
        ):
            with self.subTest(tiles=tiles):
                self.enemy.x, self.enemy.y = self.player.x + tiles, self.player.y
                self.player.has_acted = False
                with patch.object(self.player.entity, "attack_roll",
                                  return_value=(False, 0, 10)) as attack:
                    self.click_enemy()
                self.assertEqual(attack.called, should_attack)
                self.assertEqual(self.player.has_acted, should_attack)
                if should_attack:
                    self.assertEqual(attack.call_args.kwargs["disadvantage"],
                                     disadvantage)

    def test_ranged_attack_has_disadvantage_with_another_adjacent_enemy(self):
        self.equip(shortbow())
        other = Combatant(GiantRat(), False, tile_size=96)
        other.x, other.y = 2, 1
        self.combat.combatants.append(other)
        with patch.object(self.player.entity, "attack_roll",
                          return_value=(False, 0, 10)) as attack:
            self.click_enemy()
        self.assertTrue(attack.call_args.kwargs["disadvantage"])

    def test_melee_weapon_cannot_attack_distant_target(self):
        self.equip(longsword())
        with patch.object(self.player.entity, "attack_roll") as attack:
            self.click_enemy()
        attack.assert_not_called()
        self.assertFalse(self.player.has_acted)
        self.assertIn("Alvo fora de alcance.", self.combat.log)


if __name__ == "__main__":
    unittest.main()
