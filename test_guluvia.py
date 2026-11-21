import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame

from character import Character
from dialog import CLOSE_BUTTON as DIALOG_CLOSE
from guluvia import Guluvia
from pause_menu import LOAD_BUTTON, MAIN_BUTTON, NO_BUTTON, RESULT_MENU, SAVE_BUTTON, YES_BUTTON
from savegame import load_game, save_game
from save_slots import SLOT_BUTTONS
from store import EXIT_BUTTON as SHOP_EXIT_BUTTON
from tavern import BOARD, EXIT_BUTTON, QUESTS, Tavern


def click(pos):
    return pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos)


def escape():
    return pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, unicode="")


class GuluviaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.window = pygame.display.set_mode((1536, 1024))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def setUp(self):
        self.game = Tavern(self.window, Character("Herói"))

    def test_hotspots_and_future_locations(self):
        city = self.game.city
        for location, pos in (
            ("tavern", (200, 300)),
            ("shop", (1360, 600)),
            ("pelor", (1100, 500)),
            ("statue", (850, 650)),
            ("castle", (920, 120)),
        ):
            with self.subTest(location=location):
                self.assertEqual(city.location_at(pos), location)
                if location not in ("tavern", "shop", "statue", "pelor"):
                    self.assertFalse(city.handle_click(pos))
                    self.assertIn("disponível futuramente", city.message)
        self.assertIsNone(city.location_at((700, 950)))
        self.assertEqual(city.location_at((1230, 600)), "pelor")
        self.assertTrue(city.handle_click((200, 300)))
        self.assertEqual(city.message, "")

    def test_hotspots_scale_with_window(self):
        city = Guluvia(pygame.Surface((768, 512)))
        self.assertEqual(city.location_at((425, 325)), "statue")
        self.assertEqual(city.location_at((100, 150)), "tavern")

    def test_plaza_market_county_and_return_navigation(self):
        game = self.game
        game.accepted_quests.add(QUESTS[0])
        game.handle_event(click(EXIT_BUTTON.center))
        game.handle_event(click((850, 650)))
        self.assertEqual(game.city.screen, "plaza")
        game.draw()

        game.handle_event(click((140, 600)))
        self.assertEqual(game.city.screen, "plaza")
        self.assertIn("disponível futuramente", game.city.message)
        game.handle_event(click((850, 650)))
        self.assertEqual(game.city.screen, "edrick")
        game.draw()
        game.handle_event(click(DIALOG_CLOSE.center))
        self.assertEqual(game.city.screen, "plaza")

        game.handle_event(click((1315, 550)))
        self.assertEqual(game.city.screen, "county")
        game.draw()
        image_rect = game.city.image_rect()
        self.assertIsNone(game.city.location_at((image_rect.left - 1, image_rect.centery)))
        city_pos = (image_rect.left + 475 * image_rect.width // 1024,
                    image_rect.top + 700 * image_rect.height // 1536)
        label_pos = (image_rect.left + 570 * image_rect.width // 1024,
                     image_rect.top + 700 * image_rect.height // 1536)
        self.assertEqual(game.city.location_at(city_pos), "plaza")
        self.assertEqual(game.city.location_at(label_pos), "plaza")
        game.handle_event(click(city_pos))
        self.assertEqual(game.city.screen, "plaza")
        game.handle_event(click(game.city.back_button_rect().center))
        self.assertEqual(game.city.screen, "outside")
        game.handle_event(click((200, 300)))
        self.assertFalse(game.outside)

    def test_new_screens_hotspots_scale_with_window(self):
        city = Guluvia(pygame.Surface((768, 512)))
        city.handle_click((425, 325))
        self.assertEqual(city.screen, "plaza")
        self.assertEqual(city.location_at((425, 325)), "edrick")
        self.assertEqual(city.location_at((70, 300)), "market")
        self.assertEqual(city.location_at((657, 275)), "county")
        city.handle_click((657, 275))
        image_rect = city.image_rect()
        self.assertEqual(city.location_at((image_rect.left + 160, 230)), "plaza")
        self.assertIsNone(city.location_at((0, 230)))

    def test_pelor_dialogue_and_shop_navigation(self):
        game = self.game
        game.accepted_quests.add(QUESTS[0])
        game.handle_event(click(EXIT_BUTTON.center))
        game.handle_event(click((850, 650)))
        self.assertEqual(game.city.screen, "plaza")

        game.handle_event(click((770, 300)))
        self.assertEqual(game.city.screen, "pelor")
        self.assertTrue(game.pelor_dialog.open)
        game.draw()
        shop_choice = game.pelor_dialog._choice_rects[1][0]
        game.handle_event(click(shop_choice.center))
        self.assertIsNotNone(game.pelor_shop)
        self.assertFalse(game.pelor_shop.allow_sell)

        game.handle_event(click(SHOP_EXIT_BUTTON.center))
        self.assertIsNone(game.pelor_shop)
        self.assertEqual(game.city.screen, "plaza")

    def test_new_screens_save_load_and_pause(self):
        game = self.game
        game.accepted_quests.add(QUESTS[0])
        game.handle_event(click(EXIT_BUTTON.center))
        game.handle_event(click((850, 650)))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            for screen, pos in (("plaza", None), ("pelor", (850, 300)),
                                ("edrick", (850, 650)),
                                ("county", (1315, 550))):
                with self.subTest(screen=screen):
                    if screen == "county":
                        game.handle_event(click(DIALOG_CLOSE.center))
                    if screen == "edrick":
                        game.handle_event(click(DIALOG_CLOSE.center))
                    if pos is not None:
                        game.handle_event(click(pos))
                    self.assertEqual(game.city.screen, screen)
                    game.handle_event(escape())
                    self.assertIsNotNone(game.pause)
                    game.draw()
                    game.handle_event(escape())
                    save_game(game.game_state(), path)
                    state = load_game(path)
                    self.assertEqual(state.location, screen)
                    game.city.set_screen("outside")
                    game.apply_state(state)
                    self.assertTrue(game.outside)
                    self.assertEqual(game.city.screen, screen)
                    game.draw()

    def test_quest_unlocks_city_and_tavern_return_preserves_party(self):
        game = self.game
        companion = game.recruits[0][0]
        game.hero.charisma = 18
        game.party.add_member(companion)
        game.handle_event(click(EXIT_BUTTON.center))
        self.assertFalse(game.outside)
        game.accepted_quests.add(QUESTS[0])
        game.handle_event(click(EXIT_BUTTON.center))
        self.assertTrue(game.outside)
        game.draw()
        game.handle_event(click((200, 300)))
        self.assertFalse(game.outside)
        self.assertIn(companion, game.party.members)
        self.assertIn(QUESTS[0], game.accepted_quests)

    def test_pause_and_save_load_in_city_and_tavern(self):
        game = self.game
        game.accepted_quests.add(QUESTS[0])
        game.handle_event(click(EXIT_BUTTON.center))
        game.handle_event(escape())
        self.assertIsNotNone(game.pause)
        with tempfile.TemporaryDirectory() as directory:
            game.save_directory = Path(directory)
            game.handle_event(click(SAVE_BUTTON.center))
            game.handle_event(click(SLOT_BUTTONS[0].center))
            self.assertEqual(load_game(Path(directory) / "savegame.json").location, "outside")
            game.handle_event(escape())
            game.handle_event(click((200, 300)))
            self.assertFalse(game.outside)
            game.handle_event(click(BOARD.center))
            game.handle_event(escape())
            self.assertIsNotNone(game.pause)
            game.handle_event(click(LOAD_BUTTON.center))
            game.handle_event(click(SLOT_BUTTONS[0].center))
            game.handle_event(click(YES_BUTTON.center))
            self.assertTrue(game.outside)
            self.assertIsNone(game.pause)
            self.assertIsNone(game.panel)
            self.assertIn(QUESTS[0], game.accepted_quests)
            game.handle_event(escape())
            game.handle_event(click(MAIN_BUTTON.center))
            game.handle_event(click(NO_BUTTON.center))
            self.assertEqual(game.result, RESULT_MENU)

    def test_pause_on_recruit_details(self):
        game = self.game
        game.examined = game.recruits[0]
        game.handle_event(escape())
        self.assertIsNotNone(game.pause)
        game.draw()
        game.handle_event(escape())
        self.assertIsNone(game.pause)
        self.assertIsNotNone(game.examined)

    def test_faelan_initial_equipment_survives_recruitment_and_save(self):
        game = self.game
        game.hero.charisma = 12
        faelan = next(recruit for recruit, _ in game.recruits if recruit.name == "Faelan")
        self.assertEqual(faelan.equipped_weapon.name, "Dagger")
        self.assertEqual(faelan.equipped_armor.name, "Leather Armor")
        self.assertIn(faelan.equipped_weapon, faelan.inventory)
        self.assertIn(faelan.equipped_armor, faelan.inventory)
        self.assertEqual(faelan.get_armor_class(), 13)
        self.assertIn("Arma: Dagger", " ".join(game.recruit_detail_lines(faelan)))
        self.assertIn("Armadura: Leather Armor", " ".join(game.recruit_detail_lines(faelan)))
        self.assertTrue(game.party.add_member(faelan))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            save_game(game.game_state(), path)
            state = load_game(path)
        loaded = next(recruit for recruit, _ in state.recruits if recruit.name == "Faelan")
        self.assertIs(loaded, state.party.members[1])
        self.assertEqual(loaded.equipped_weapon.name, "Dagger")
        self.assertEqual(loaded.equipped_armor.name, "Leather Armor")
        self.assertIn(loaded.equipped_weapon, loaded.inventory)
        self.assertIn(loaded.equipped_armor, loaded.inventory)


if __name__ == "__main__":
    unittest.main()
