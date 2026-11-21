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
from equipment import (
    HealingPotion, RationPack, Shield, dagger, greataxe, leather_armor, ring_of_protection,
)
from savegame import load_game, save_game
from tavern import (
    BACKPACK_LIST, DETAILS_BACK, DETAILS_LINE_HEIGHT, PARTY_ACTION, PARTY_EQUIPMENT,
    PARTY_NEXT, PARTY_PREVIOUS, RING_RIGHT_BUTTON, TARGET_CANCEL, TARGET_CONFIRM,
    TARGET_NEXT, Tavern,
)


def click(pos):
    return pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos)


def escape():
    return pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, unicode="")


class PartySheetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.window = pygame.display.set_mode((1536, 1024))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def setUp(self):
        self.hero = Character("Herói")
        self.hero.portrait = pygame.Surface((300, 300))
        self.hero.portrait.fill((110, 30, 80))
        self.game = Tavern(self.window, self.hero)

    def open_sheet(self):
        self.game.handle_event(click(self.game.hero_portrait_rect().center))

    def open_equipment(self):
        self.open_sheet()
        self.game.handle_event(click(PARTY_EQUIPMENT.center))

    def select_item(self, item):
        rows = self.game.backpack_rows()
        index = next(index for index, (candidate, _) in enumerate(rows) if candidate is item)
        if not self.game.party_scroll <= index < self.game.party_scroll + BACKPACK_LIST.height // DETAILS_LINE_HEIGHT:
            self.game.handle_event(pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=-index))
        y = BACKPACK_LIST.y + 8 + (index - self.game.party_scroll) * DETAILS_LINE_HEIGHT + 5
        self.game.handle_event(click((BACKPACK_LIST.x + 20, y)))
        self.assertIs(self.game.party_selected_item, item)

    def test_portrait_opens_sheet_and_closes(self):
        rect = self.game.hero_portrait_rect()
        self.assertEqual(rect, pygame.Rect(10, self.window.get_height() - 110, 100, 100))
        self.game.draw()
        expected = pygame.transform.smoothscale(self.hero.portrait, rect.size)
        self.assertEqual(self.window.get_at(rect.center), expected.get_at((50, 50)))
        self.open_sheet()
        self.assertEqual(self.game.party_view, "character")
        with patch.object(self.game, "text", wraps=self.game.text) as render:
            self.game.draw()
        text = [call.args[0] for call in render.call_args_list]
        self.assertIn("Herói", text)
        self.assertTrue(any("Força:" in line for line in text))
        self.assertTrue(any("Classe de armadura:" in line for line in text))
        self.game.handle_event(click(DETAILS_BACK.center))
        self.assertIsNone(self.game.party_view)

    def test_equipment_separates_equipped_items_and_backpack(self):
        weapon, ring, potion = dagger(), ring_of_protection(), HealingPotion()
        spare = dagger()
        for item in (weapon, ring, potion, spare, "Corda"):
            self.hero.add_item(item)
        self.hero.equip(weapon)
        self.hero.equip(ring, "ring_left")
        self.open_sheet()
        self.game.handle_event(click(PARTY_EQUIPMENT.center))
        self.assertEqual(self.game.party_view, "equipment")
        self.assertEqual(self.game.party_lines(), ["Potion of Healing", "Dagger", "Corda"])
        with patch.object(self.game, "text", wraps=self.game.text) as render:
            self.game.draw()
        text = [call.args[0] for call in render.call_args_list]
        self.assertIn("Arma: Dagger", text)
        self.assertIn("Anel esquerdo: Ring of Protection +1", text)
        self.assertIn("Anel direito: Nenhum", text)
        self.assertEqual(len(self.hero.inventory), 5)
        self.game.handle_event(click(DETAILS_BACK.center))
        self.assertEqual(self.game.party_view, "character")

    def test_cycle_recruited_members_on_both_pages(self):
        self.hero.charisma = 15
        faelan = next(recruit for recruit, _ in self.game.recruits if recruit.name == "Faelan")
        self.assertTrue(self.game.party.add_member(faelan))
        self.open_sheet()
        self.game.handle_event(click(PARTY_PREVIOUS.center))
        self.assertEqual(self.game.party.members[self.game.party_index].name, "Faelan")
        self.game.handle_event(click(PARTY_EQUIPMENT.center))
        with patch.object(self.game, "text", wraps=self.game.text) as render:
            self.game.draw()
        self.assertIn("Armadura: Leather Armor", [call.args[0] for call in render.call_args_list])
        self.game.handle_event(click(PARTY_NEXT.center))
        self.assertIs(self.game.party.members[self.game.party_index], self.hero)
        self.game.handle_event(click(PARTY_NEXT.center))
        self.assertIs(self.game.party.members[self.game.party_index], faelan)
        self.game.handle_event(click(DETAILS_BACK.center))
        self.assertEqual(self.game.party_view, "character")
        self.assertIs(self.game.party.members[self.game.party_index], faelan)
        self.game.handle_event(click(DETAILS_BACK.center))
        self.open_sheet()
        self.assertIs(self.game.party.members[self.game.party_index], self.hero)

    def test_scroll_pause_and_load_reset(self):
        for index in range(40):
            self.hero.add_item(f"Item {index}")
        self.open_sheet()
        self.game.handle_event(click(PARTY_EQUIPMENT.center))
        self.assertGreater(self.game.max_party_scroll(), 0)
        self.game.handle_event(pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=-100))
        self.assertEqual(self.game.party_scroll, self.game.max_party_scroll())
        with patch.object(self.game, "text", wraps=self.game.text) as render:
            self.game.draw()
        self.assertIn("Item 39", [call.args[0] for call in render.call_args_list])
        self.game.handle_event(escape())
        self.assertIsNotNone(self.game.pause)
        self.game.handle_event(escape())
        self.assertEqual(self.game.party_view, "equipment")
        self.assertEqual(self.game.party_scroll, self.game.max_party_scroll())
        self.game.apply_state(self.game.game_state())
        self.assertIsNone(self.game.party_view)
        self.assertEqual(self.game.party_scroll, 0)

    def test_missing_portrait_and_modal_clicks(self):
        self.hero.portrait = None
        self.game.draw()
        self.game.panel = "Aveline"
        self.open_sheet()
        self.assertIsNone(self.game.party_view)
        self.game.panel = None
        self.open_sheet()
        self.game.draw()
        self.assertEqual(self.game.party_view, "character")

    def test_city_portrait_opens_party_views_and_returns_to_city(self):
        self.hero.charisma = 15
        faelan = next(recruit for recruit, _ in self.game.recruits if recruit.name == "Faelan")
        self.assertTrue(self.game.party.add_member(faelan))
        self.game.outside = True
        rect = self.game.hero_portrait_rect()
        with patch.object(pygame.mouse, "get_pos", return_value=(30, 940)), \
                patch.object(self.game.city, "location_at", wraps=self.game.city.location_at) as location:
            self.game.draw()
        location.assert_not_called()
        expected = pygame.transform.smoothscale(self.hero.portrait, rect.size)
        self.assertEqual(self.window.get_at(rect.center), expected.get_at((50, 50)))
        self.game.handle_event(click((30, 940)))
        self.assertEqual(self.game.party_view, "character")
        self.assertTrue(self.game.outside)
        self.game.handle_event(click(PARTY_NEXT.center))
        self.assertIs(self.game.party.members[self.game.party_index], faelan)
        self.game.handle_event(click(PARTY_EQUIPMENT.center))
        self.assertEqual(self.game.party_view, "equipment")
        self.game.handle_event(escape())
        self.assertIsNotNone(self.game.pause)
        self.game.handle_event(escape())
        self.assertEqual(self.game.party_view, "equipment")
        self.game.handle_event(click(DETAILS_BACK.center))
        self.game.handle_event(click(DETAILS_BACK.center))
        self.assertIsNone(self.game.party_view)
        self.assertTrue(self.game.outside)
        self.game.handle_event(click((200, 300)))
        self.assertFalse(self.game.outside)

    def test_equip_backpack_items_and_resolve_conflicts(self):
        sword, shield, axe, armor = dagger(), Shield("Shield", 10, 6, 2), greataxe(), leather_armor()
        left, right = ring_of_protection(), ring_of_protection()
        for item in (sword, shield, axe, armor, left, right):
            self.hero.add_item(item)
        self.hero.equip(sword)
        self.hero.equip(shield)
        self.open_equipment()
        self.select_item(axe)
        self.game.handle_event(click(PARTY_ACTION.center))
        self.assertIs(self.hero.equipped_weapon, axe)
        self.assertIsNone(self.hero.equipped_shield)
        self.assertIn("Escudo desequipado", self.game.party_message)
        self.assertIn(sword, self.hero.inventory)
        self.assertIn(shield, self.hero.inventory)
        self.select_item(armor)
        self.game.handle_event(click(PARTY_ACTION.center))
        self.assertIs(self.hero.equipped_armor, armor)
        self.select_item(right)
        self.game.handle_event(click(RING_RIGHT_BUTTON.center))
        self.select_item(left)
        self.game.handle_event(click(PARTY_ACTION.center))
        self.assertIs(self.hero.equipped_ring_left, left)
        self.assertIs(self.hero.equipped_ring_right, right)
        self.select_item(shield)
        self.game.handle_event(click(PARTY_ACTION.center))
        self.assertIs(self.hero.equipped_shield, shield)
        self.assertIsNone(self.hero.equipped_weapon)
        self.assertIn("Arma desequipada", self.game.party_message)

    def test_use_selected_potion_on_recruit_and_cancel(self):
        self.hero.charisma = 15
        recruit = next(member for member, _ in self.game.recruits if member.name == "Faelan")
        self.assertTrue(self.game.party.add_member(recruit))
        self.hero.current_hp = 1
        recruit.current_hp = 1
        first, selected = HealingPotion(), HealingPotion()
        self.hero.add_item(first)
        self.hero.add_item(selected)
        self.open_equipment()
        self.select_item(selected)
        self.game.handle_event(click(PARTY_ACTION.center))
        self.game.handle_event(click(TARGET_NEXT.center))
        self.game.handle_event(click(TARGET_CANCEL.center))
        self.assertFalse(selected.used)
        self.game.handle_event(click(PARTY_ACTION.center))
        self.game.handle_event(click(TARGET_NEXT.center))
        with patch("equipment.dice.d4", return_value=4):
            self.game.handle_event(click(TARGET_CONFIRM.center))
        self.assertEqual(self.hero.current_hp, 1)
        self.assertEqual(recruit.current_hp, min(5, recruit.max_hp))
        self.assertTrue(selected.used)
        self.assertFalse(first.used)
        self.assertIn(first, self.hero.inventory)
        self.assertNotIn(selected, self.hero.inventory)
        self.assertIn(recruit.name, self.game.party_message)

    def test_rations_consume_one_and_persist_remaining_quantity(self):
        rations = RationPack()
        self.hero.add_item(rations)
        self.open_equipment()
        self.select_item(rations)
        self.game.handle_event(click(PARTY_ACTION.center))
        self.assertEqual(rations.quantity, 9)
        self.assertIn(rations, self.hero.inventory)
        self.assertIn("9 rações", " ".join(self.game.party_lines()))
        self.hero.portrait = None
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            save_game(self.game.game_state(), path)
            self.assertEqual(load_game(path).hero.inventory[0].quantity, 9)
        for _ in range(9):
            self.select_item(rations)
            self.game.handle_event(click(PARTY_ACTION.center))
        self.assertEqual(rations.quantity, 0)
        self.assertNotIn(rations, self.hero.inventory)
        self.assertEqual(self.game.party_lines(), ["Mochila vazia"])

    def test_recruit_actions_and_scroll_selection(self):
        self.hero.charisma = 15
        recruit = next(member for member, _ in self.game.recruits if member.name == "Faelan")
        self.assertTrue(self.game.party.add_member(recruit))
        for index in range(35):
            recruit.add_item(f"Item {index}")
        weapon = greataxe()
        recruit.add_item(weapon)
        self.open_equipment()
        self.game.handle_event(click(PARTY_NEXT.center))
        self.select_item(weapon)
        self.game.handle_event(click(PARTY_ACTION.center))
        self.assertIs(recruit.equipped_weapon, weapon)
        self.assertIsNone(self.hero.equipped_weapon)
        self.assertLessEqual(self.game.party_scroll, self.game.max_party_scroll())
        self.game.handle_event(click(PARTY_PREVIOUS.center))
        self.assertIsNone(self.game.party_selected_item)

    def test_unusable_items_and_empty_rations_report_failure(self):
        empty = RationPack()
        empty.quantity = 0
        self.hero.add_item(empty)
        corda = "Corda"
        self.hero.add_item(corda)
        self.open_equipment()
        self.select_item(corda)
        with patch.object(self.game, "text", wraps=self.game.text) as render:
            self.game.draw()
        self.assertIn("Este item não pode ser equipado ou usado.",
                      [call.args[0] for call in render.call_args_list])
        self.select_item(empty)
        self.game.handle_event(click(PARTY_ACTION.center))
        self.assertIn("Não há rações", self.game.party_message)
        self.assertIn(empty, self.hero.inventory)

    def test_recruit_uses_ration_on_hero(self):
        self.hero.charisma = 15
        recruit = next(member for member, _ in self.game.recruits if member.name == "Faelan")
        self.assertTrue(self.game.party.add_member(recruit))
        rations = RationPack()
        recruit.add_item(rations)
        self.open_equipment()
        self.game.handle_event(click(PARTY_NEXT.center))
        self.select_item(rations)
        self.game.handle_event(click(PARTY_ACTION.center))
        self.game.handle_event(click(TARGET_NEXT.center))
        self.game.handle_event(click(TARGET_CONFIRM.center))
        self.assertEqual(rations.quantity, 9)
        self.assertIn(rations, recruit.inventory)
        self.assertIn(self.hero.name, self.game.party_message)

    def test_shop_purchase_can_be_equipped_and_saved(self):
        self.hero.portrait = None
        self.hero.gold = 30
        self.game.outside = True
        self.game.handle_event(click((1360, 600)))
        self.game.blacksmith.buy(greataxe())
        weapon = self.hero.inventory[-1]
        self.open_equipment()
        self.select_item(weapon)
        self.game.handle_event(click(PARTY_ACTION.center))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            save_game(self.game.game_state(), path)
            restored = load_game(path)
        self.assertEqual(restored.location, "blacksmith")
        self.assertEqual(restored.hero.equipped_weapon.name, "Greataxe")
        self.assertTrue(restored.hero.equipped_weapon.two_handed)


if __name__ == "__main__":
    unittest.main()
