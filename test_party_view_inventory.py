import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame

from character import Character
from equipment import HealingPotion, RationPack, Scroll, dagger, ring_of_protection
from party import Party
from spell import MagicMissile, Shield, SPELL_LIBRARY
from tavern import (
    BACKPACK_LIST, DETAILS_BACK, DETAILS_LINE_HEIGHT, DETAILS_LIST, LEVEL_UP_BUTTON,
    PARTY_ACTION, PARTY_EQUIPMENT, PARTY_TRANSFER, TARGET_CONFIRM, TARGET_NEXT,
    PartyViewScreen, RecruitDetailsScreen,
)


class PartyViewInventoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.window = pygame.display.set_mode((1536, 1024))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def setUp(self):
        self.hero = Character("Herói")
        self.ally = Character("Aliado")
        self.party = Party(self.hero)
        self.party.members.append(self.ally)
        self.context = SimpleNamespace(
            party=self.party,
            tavern_background=pygame.Surface(self.window.get_size()),
        )
        self.screen = PartyViewScreen(self.context, "equipment")

    def select_item(self, item):
        index = next(
            index for index, (candidate, _) in enumerate(self.screen.backpack_rows())
            if candidate is item
        )
        position = (
            BACKPACK_LIST.x + 20,
            BACKPACK_LIST.y + 8 + index * DETAILS_LINE_HEIGHT + 5,
        )
        self.screen._handle_backpack_click(position)
        self.assertIs(self.screen.selected_item, item)

    def test_potion_can_be_used_on_self_or_another_member(self):
        potion = HealingPotion()
        self.hero.add_item(potion)
        self.hero.current_hp = 1
        self.ally.current_hp = 1
        self.select_item(potion)
        self.screen._handle_backpack_click(PARTY_ACTION.center)
        self.assertEqual(self.screen.target_index, 0)
        self.screen._handle_backpack_click(TARGET_NEXT.center)
        self.assertEqual(self.screen.target_index, 1)

        with patch("equipment.dice.d4", return_value=4):
            self.screen._handle_backpack_click(TARGET_CONFIRM.center)

        self.assertEqual(self.hero.current_hp, 1)
        self.assertEqual(self.ally.current_hp, min(5, self.ally.max_hp))
        self.assertTrue(potion.used)
        self.assertNotIn(potion, self.hero.inventory)

    def test_duplicates_are_grouped_and_using_one_updates_count(self):
        first, second = HealingPotion(), HealingPotion()
        self.hero.add_item(first)
        self.hero.add_item(second)
        self.hero.add_item("Corda")
        self.assertEqual(self.screen.party_lines(), ["Potion of Healing (2)", "Corda"])
        self.assertEqual(len(self.hero.inventory), 3)

        self.hero.current_hp = 1
        self.select_item(first)
        self.screen._handle_backpack_click(PARTY_ACTION.center)
        with patch("equipment.dice.d4", return_value=4):
            self.screen._handle_backpack_click(TARGET_CONFIRM.center)

        self.assertEqual(self.screen.party_lines(), ["Potion of Healing", "Corda"])
        self.assertIn(second, self.hero.inventory)
        self.assertNotIn(first, self.hero.inventory)
        self.select_item(second)
        self.screen._handle_backpack_click(PARTY_TRANSFER.center)
        self.screen._handle_backpack_click(TARGET_CONFIRM.center)
        self.assertIn(second, self.ally.inventory)
        self.assertEqual(self.screen.party_lines(), ["Corda"])

    def test_equipped_items_are_excluded_from_duplicate_count(self):
        equipped, first, second = dagger(), dagger(), dagger()
        for item in (equipped, first, second):
            self.hero.add_item(item)
        self.hero.equip(equipped)
        self.assertEqual(self.screen.party_lines(), ["Dagger (2)"])
        self.select_item(first)
        self.screen._handle_backpack_click(PARTY_ACTION.center)
        self.assertIs(self.hero.equipped_weapon, first)
        self.assertEqual(self.screen.party_lines(), ["Dagger (2)"])

    def test_items_with_different_state_or_content_remain_selectable(self):
        full = RationPack()
        partial = RationPack()
        partial.quantity = 3
        one = Scroll("Pergaminho", 5, 0, [MagicMissile()])
        two = Scroll("Pergaminho", 5, 0, [Shield()])
        for item in (full, partial, one, two):
            self.hero.add_item(item)
        rows = self.screen.backpack_rows()
        self.assertEqual([label for _, label in rows],
                         ["Rations (10) (10 rações)", "Rations (10) (3 rações)",
                          "Pergaminho", "Pergaminho"])
        self.select_item(two)
        self.screen._handle_backpack_click(PARTY_TRANSFER.center)
        self.screen._handle_backpack_click(TARGET_CONFIRM.center)
        self.assertIn(one, self.hero.inventory)
        self.assertIn(two, self.ally.inventory)

    def test_consuming_one_grouped_ration_pack_separates_its_state(self):
        first, second = RationPack(), RationPack()
        self.hero.add_item(first)
        self.hero.add_item(second)
        self.assertEqual(self.screen.party_lines(), ["Rations (10) (10 rações) (2)"])
        self.select_item(first)
        self.screen._handle_backpack_click(PARTY_ACTION.center)
        self.screen._handle_backpack_click(TARGET_CONFIRM.center)
        self.assertEqual(self.screen.party_lines(),
                         ["Rations (10) (9 rações)", "Rations (10) (10 rações)"])
        self.select_item(second)

    def test_wrapped_group_can_be_selected_on_any_line(self):
        name = "Um item de nome muito longo " * 3
        self.hero.add_item(name)
        self.hero.add_item(name)
        rows = self.screen.backpack_rows()
        self.assertGreater(len(rows), 1)
        self.assertTrue(rows[-1][1].endswith("(2)"))
        position = (BACKPACK_LIST.x + 20,
                    BACKPACK_LIST.y + 8 + DETAILS_LINE_HEIGHT + 5)
        self.screen._handle_backpack_click(position)
        self.assertIs(self.screen.selected_item, name)

    def test_recruit_and_character_sheet_group_duplicate_items(self):
        self.hero.add_item("Corda")
        self.hero.add_item("Corda")
        details = RecruitDetailsScreen(self.context, (self.hero, "Aventureiro"))
        self.assertEqual(details.detail_lines().count("  Corda (2)"), 1)
        sheet = self.hero.get_character_sheet()
        self.assertIn("  - Corda (2)\n", sheet)
        self.assertEqual(sheet.count("  - Corda"), 1)

    def test_potion_can_be_used_on_self_without_changing_target(self):
        potion = HealingPotion()
        self.hero.add_item(potion)
        self.hero.current_hp = 1
        self.select_item(potion)
        self.screen._handle_backpack_click(PARTY_ACTION.center)
        self.assertEqual(self.screen.target_index, 0)

        with patch("equipment.dice.d4", return_value=4):
            self.screen._handle_backpack_click(TARGET_CONFIRM.center)

        self.assertEqual(self.hero.current_hp, min(5, self.hero.max_hp))
        self.assertTrue(potion.used)
        self.assertNotIn(potion, self.hero.inventory)

    def test_transfer_moves_item_to_selected_party_member(self):
        item = dagger()
        self.hero.add_item(item)
        self.select_item(item)
        self.screen._handle_backpack_click(PARTY_TRANSFER.center)
        self.assertEqual(self.screen.target_index, 1)

        self.screen._handle_backpack_click(TARGET_CONFIRM.center)

        self.assertNotIn(item, self.hero.inventory)
        self.assertIs(self.ally.inventory[0], item)
        self.assertIn(self.ally.name, self.screen.message)
        self.assertIsNone(self.screen.selected_item)

    def test_transfer_ring_to_another_party_member(self):
        item = ring_of_protection()
        self.hero.add_item(item)
        self.select_item(item)
        self.screen._handle_backpack_click(PARTY_TRANSFER.center)
        self.screen._handle_backpack_click(TARGET_CONFIRM.center)

        self.assertNotIn(item, self.hero.inventory)
        self.assertIs(self.ally.inventory[0], item)

    def test_transfer_reports_when_there_is_no_other_party_member(self):
        self.party.members.pop()
        item = dagger()
        self.hero.add_item(item)
        self.select_item(item)

        self.screen._handle_backpack_click(PARTY_TRANSFER.center)

        self.assertIn("Não há outro personagem", self.screen.message)
        self.assertIn(item, self.hero.inventory)

    def test_level_up_button_requires_xp_and_advances_one_level(self):
        self.screen.mode = "character"
        self.hero.gain_experience(299)

        self.screen._handle_click(LEVEL_UP_BUTTON.center)
        self.assertEqual(self.hero.level, 1)

        self.hero.gain_experience(1)
        self.screen._handle_click(LEVEL_UP_BUTTON.center)

        self.assertEqual(self.hero.level, 2)
        self.assertEqual(self.hero.proficiency_bonus, 2)
        self.assertIn("Nível aumentado para 2", self.screen.message)

    def test_spellcaster_learns_level_up_choices_before_preparing_them(self):
        hero = Character("Maga", "Wizard")
        hero.gain_experience(300)
        party = Party(hero)
        context = SimpleNamespace(
            party=party,
            tavern_background=pygame.Surface(self.window.get_size()),
        )
        screen = PartyViewScreen(context)

        screen._handle_click(LEVEL_UP_BUTTON.center)

        self.assertEqual(hero.level, 1)
        self.assertEqual(screen.mode, "level_up_spells")
        self.assertEqual(hero.level_up_spell_choice_limit, 5)
        spell = SPELL_LIBRARY["magic_missile"]
        candidates = screen.spell_candidates()
        index = candidates.index(spell)
        screen.scroll = min(index, screen.max_scroll())
        visible_index = index - screen.scroll
        screen._handle_click((
            DETAILS_LIST.x + 20,
            DETAILS_LIST.y + 8 + visible_index * DETAILS_LINE_HEIGHT + 5,
        ))
        self.assertEqual(screen.spell_selection, [spell])

        screen._handle_click(PARTY_EQUIPMENT.center)

        self.assertEqual(hero.level, 2)
        self.assertIn(spell, hero.known_spells)
        self.assertNotIn(spell, hero.prepared_spells)
        hero.prepare_spells([spell])
        self.assertIn(spell, hero.prepared_spells)

    def test_level_up_spell_choices_respect_limit_and_can_be_cancelled(self):
        hero = Character("Maga", "Wizard")
        hero.gain_experience(300)
        context = SimpleNamespace(
            party=Party(hero),
            tavern_background=pygame.Surface(self.window.get_size()),
        )
        screen = PartyViewScreen(context)
        screen._handle_click(LEVEL_UP_BUTTON.center)
        candidates = screen.spell_candidates()
        limit = hero.level_up_spell_choice_limit

        for spell in candidates[:limit + 1]:
            index = candidates.index(spell)
            screen.scroll = min(index, screen.max_scroll())
            visible_index = index - screen.scroll
            screen._handle_click((
                DETAILS_LIST.x + 20,
                DETAILS_LIST.y + 8 + visible_index * DETAILS_LINE_HEIGHT + 5,
            ))

        self.assertEqual(len(screen.spell_selection), limit)
        self.assertIn("no máximo", screen.message)
        screen._handle_click(DETAILS_BACK.center)
        self.assertEqual(hero.level, 1)
        self.assertEqual(screen.mode, "character")
        self.assertFalse(hero.known_spells)


if __name__ == "__main__":
    unittest.main()
