import os
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame

from character import Character
from pause_menu import (
    CANCEL_BUTTON, LOAD_BUTTON, MAIN_BUTTON, NO_BUTTON, RESULT_MENU,
    SAVE_BUTTON, YES_BUTTON, PauseMenu,
)
from savegame import SLOT_COUNT, SaveError, last_saved_slot, load_game, save_game, slot_path
from save_slots import SLOT_BUTTONS, SLOT_CANCEL, SlotSelector
from tavern import Tavern


def click(pos):
    return pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos)


class SaveSlotTests(unittest.TestCase):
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
        self.game = Tavern(self.window, Character("Primeira"))
        self.game.save_directory = self.directory
        self.game.pause = PauseMenu(self.game)

    def choose(self, button, slot):
        self.game.handle_event(click(button.center))
        self.game.handle_event(click(SLOT_BUTTONS[slot - 1].center))

    def test_four_independent_slots_and_load(self):
        for slot in range(1, SLOT_COUNT + 1):
            self.game.hero.name = f"Herói {slot}"
            self.choose(SAVE_BUTTON, slot)
            self.assertEqual(self.game.save_slot, slot)
            self.assertEqual(load_game(slot_path(slot, self.directory)).hero.name,
                             f"Herói {slot}")
        self.assertEqual(slot_path(1, self.directory).name, "savegame.json")
        for slot in range(1, SLOT_COUNT + 1):
            self.choose(LOAD_BUTTON, slot)
            self.game.handle_event(click(YES_BUTTON.center))
            self.assertEqual(self.game.hero.name, f"Herói {slot}")
            self.assertEqual(self.game.save_slot, slot)
            self.game.pause = PauseMenu(self.game)

    def test_confirm_overwrite_and_cancel_preserves_original(self):
        self.choose(SAVE_BUTTON, 1)
        self.game.hero.name = "Segunda"
        self.choose(SAVE_BUTTON, 1)
        self.assertEqual(self.game.pause.mode, "overwrite")
        self.game.handle_event(click(NO_BUTTON.center))
        self.assertEqual(load_game(slot_path(1, self.directory)).hero.name, "Primeira")
        self.game.handle_event(click(SLOT_BUTTONS[1].center))
        self.assertEqual(load_game(slot_path(2, self.directory)).hero.name, "Segunda")
        self.choose(SAVE_BUTTON, 1)
        self.game.handle_event(click(YES_BUTTON.center))
        self.assertEqual(load_game(slot_path(1, self.directory)).hero.name, "Segunda")

    def test_empty_corrupt_cancel_and_labels(self):
        save_game(self.game.game_state(), slot_path(1, self.directory))
        slot_path(3, self.directory).write_text("{", encoding="utf-8")
        selector = SlotSelector(self.window, self.directory, "carregar", 1)
        self.assertIn("Primeira", selector.descriptions[0])
        self.assertEqual(selector.descriptions[1], "vazio")
        self.assertIn("inválido", selector.descriptions[2])
        selector.draw()
        self.choose(LOAD_BUTTON, 2)
        self.assertEqual(self.game.pause.mode, "load_slots")
        self.assertIn("vazio", self.game.pause.selector.message)
        self.game.handle_event(click(SLOT_BUTTONS[2].center))
        self.game.handle_event(click(YES_BUTTON.center))
        self.assertIn("Erro ao carregar", self.game.pause.message)
        self.assertEqual(self.game.hero.name, "Primeira")
        self.game.handle_event(click(LOAD_BUTTON.center))
        self.game.handle_event(click(SLOT_CANCEL.center))
        self.assertEqual(self.game.pause.mode, "menu")

    def test_mere_location_round_trips(self):
        state = self.game.game_state()
        state.location = "mere"
        path = slot_path(1, self.directory)

        save_game(state, path)

        self.assertEqual(load_game(path).location, "mere")

    def test_save_before_main_menu_uses_chosen_slot(self):
        self.game.handle_event(click(MAIN_BUTTON.center))
        self.game.handle_event(click(YES_BUTTON.center))
        self.game.handle_event(click(SLOT_BUTTONS[3].center))
        self.assertEqual(self.game.result, RESULT_MENU)
        self.assertEqual(load_game(slot_path(4, self.directory)).hero.name, "Primeira")

    def test_save_before_exit_confirms_overwrite(self):
        save_game(self.game.game_state(), slot_path(4, self.directory))
        self.game.hero.name = "Alterada"
        self.game.handle_event(click(MAIN_BUTTON.center))
        self.game.handle_event(click(YES_BUTTON.center))
        self.game.handle_event(click(SLOT_BUTTONS[3].center))
        self.assertEqual(self.game.pause.mode, "main_overwrite")
        self.game.handle_event(click(NO_BUTTON.center))
        self.assertIsNone(self.game.result)
        self.assertEqual(load_game(slot_path(4, self.directory)).hero.name, "Primeira")
        self.game.handle_event(click(SLOT_BUTTONS[3].center))
        self.game.handle_event(click(YES_BUTTON.center))
        self.assertEqual(self.game.result, RESULT_MENU)
        self.assertEqual(load_game(slot_path(4, self.directory)).hero.name, "Alterada")

    def test_slot_access_errors_are_visible(self):
        self.game.handle_event(click(SAVE_BUTTON.center))
        with patch("pause_menu.slot_exists", side_effect=PermissionError("sem acesso")):
            self.game.handle_event(click(SLOT_BUTTONS[0].center))
        self.assertIn("sem acesso", self.game.pause.selector.message)
        self.assertFalse(slot_path(1, self.directory).exists())
        with self.assertRaises(ValueError):
            slot_path(5, self.directory)

    def test_cancel_load_confirmation_keeps_game(self):
        save_game(self.game.game_state(), slot_path(1, self.directory))
        self.game.hero.name = "Não salvo"
        self.choose(LOAD_BUTTON, 1)
        self.game.handle_event(click(CANCEL_BUTTON.center))
        self.assertEqual(self.game.pause.mode, "load_slots")
        self.assertEqual(self.game.hero.name, "Não salvo")

    def test_main_menu_loads_selected_slot(self):
        import main
        import savegame
        import tavern

        self.game.hero.name = "Slot dois"
        save_game(self.game.game_state(), slot_path(2, self.directory))
        background = pygame.image.load("Resources/Background/TavernaWhiteStag.png")
        menu = pygame.image.load("Resources/Background/Menu.png")
        menu_x = background.get_width() - round(menu.get_width() * 0.5)
        menu_y = background.get_height() - round(menu.get_height() * 0.5)
        load_pos = (menu_x + 100, menu_y + 300)
        events = [[], [click(load_pos)], [click(SLOT_BUTTONS[2].center)],
                  [click(SLOT_BUTTONS[1].center)]]
        with patch.object(savegame, "SAVE_PATH", slot_path(1, self.directory)), \
                patch.object(pygame.event, "get", side_effect=events), \
                patch.object(pygame.time, "get_ticks", side_effect=[0, 2000]), \
                patch.object(pygame, "quit"), \
                patch.object(tavern, "Tavern") as game_class:
            game_class.return_value.run.return_value = "quit"
            main.main()
        self.assertEqual(game_class.call_args.args[1].name, "Slot dois")
        self.assertEqual(game_class.return_value.save_slot, 2)
        game_class.return_value.apply_state.assert_called_once()

    def test_latest_save_order_survives_clock_changes_and_failed_saves(self):
        self.assertIsNone(last_saved_slot(self.directory))
        self.choose(SAVE_BUTTON, 3)
        self.choose(SAVE_BUTTON, 1)
        self.assertEqual(last_saved_slot(self.directory), 1)
        os.utime(slot_path(3, self.directory), ns=(9_000_000_000, 9_000_000_000))
        os.utime(slot_path(1, self.directory), ns=(1_000_000_000, 1_000_000_000))
        self.assertEqual(last_saved_slot(self.directory), 1)
        self.choose(LOAD_BUTTON, 3)
        self.game.handle_event(click(YES_BUTTON.center))
        self.assertEqual(last_saved_slot(self.directory), 1)
        self.game.pause = PauseMenu(self.game)
        with patch("savegame.os.replace", side_effect=OSError("falha")):
            self.choose(SAVE_BUTTON, 2)
        self.assertIn("Erro ao salvar", self.game.pause.message)
        self.assertEqual(last_saved_slot(self.directory), 1)
        self.choose(SAVE_BUTTON, 3)
        self.game.handle_event(click(YES_BUTTON.center))
        self.assertEqual(last_saved_slot(self.directory), 3)

    def test_legacy_and_invalid_slot_order(self):
        for slot in (1, 2):
            path = slot_path(slot, self.directory)
            save_game(self.game.game_state(), path)
            data = json.loads(path.read_text(encoding="utf-8"))
            del data["save_order"]
            path.write_text(json.dumps(data), encoding="utf-8")
            os.utime(path, ns=(slot * 1_000_000_000, slot * 1_000_000_000))
        self.assertEqual(last_saved_slot(self.directory), 2)
        save_game(self.game.game_state(), slot_path(1, self.directory))
        self.assertEqual(last_saved_slot(self.directory), 1)
        slot_path(2, self.directory).write_text("{", encoding="utf-8")
        with self.assertRaisesRegex(SaveError, "slot 2"):
            last_saved_slot(self.directory)

    def test_continue_loads_latest_slot_from_main_menu(self):
        import main
        import savegame
        import tavern

        self.game.hero.name = "Último"
        save_game(self.game.game_state(), slot_path(3, self.directory))
        self.game.hero.name = "Outro"
        save_game(self.game.game_state(), slot_path(1, self.directory))
        self.game.hero.name = "Último"
        save_game(self.game.game_state(), slot_path(3, self.directory))
        background = pygame.image.load("Resources/Background/TavernaWhiteStag.png")
        menu = pygame.image.load("Resources/Background/Menu.png")
        menu_x = background.get_width() - round(menu.get_width() * 0.5)
        menu_y = background.get_height() - round(menu.get_height() * 0.5)
        continue_pos = (menu_x + 100, menu_y + 170)
        events = [[], [click(continue_pos)]]
        with patch.object(savegame, "SAVE_PATH", slot_path(1, self.directory)), \
                patch.object(pygame.event, "get", side_effect=events), \
                patch.object(pygame.time, "get_ticks", side_effect=[0, 2000]), \
                patch.object(pygame, "quit"), \
                patch.object(tavern, "Tavern") as game_class:
            game_class.return_value.run.return_value = "quit"
            main.main()
        self.assertEqual(game_class.call_args.args[1].name, "Último")
        self.assertEqual(game_class.return_value.save_slot, 3)
        game_class.return_value.open_theron_dialogue.assert_not_called()

    def test_continue_confirms_before_discarding_in_memory_game(self):
        import main
        import savegame
        import tavern
        import character_creation

        save_game(self.game.game_state(), slot_path(2, self.directory))
        background = pygame.image.load("Resources/Background/TavernaWhiteStag.png")
        menu = pygame.image.load("Resources/Background/Menu.png")
        menu_x = background.get_width() - round(menu.get_width() * 0.5)
        menu_y = background.get_height() - round(menu.get_height() * 0.5)
        new_pos = (menu_x + 100, menu_y + 75)
        continue_pos = (menu_x + 100, menu_y + 170)
        events = [[], [click(new_pos)], [click(continue_pos)],
                  [click(NO_BUTTON.center)], [click(continue_pos)], [click(YES_BUTTON.center)]]
        with patch.object(savegame, "SAVE_PATH", slot_path(1, self.directory)), \
                patch.object(pygame.event, "get", side_effect=events), \
                patch.object(pygame.time, "get_ticks", side_effect=[0, 2000]), \
                patch.object(pygame, "quit"), \
                patch.object(character_creation, "run_character_creation",
                             return_value=("next", Character("Em memória"))), \
                patch.object(tavern, "Tavern") as game_class:
            game_class.return_value.run.side_effect = ["menu", "quit"]
            main.main()
        self.assertEqual(game_class.call_count, 2)
        self.assertEqual(game_class.call_args.args[1].name, "Primeira")
        game_class.return_value.apply_state.assert_called_once()

    def test_continue_reports_missing_or_invalid_saves(self):
        import main
        import savegame
        import tavern

        background = pygame.image.load("Resources/Background/TavernaWhiteStag.png")
        menu = pygame.image.load("Resources/Background/Menu.png")
        menu_x = background.get_width() - round(menu.get_width() * 0.5)
        menu_y = background.get_height() - round(menu.get_height() * 0.5)
        continue_pos = (menu_x + 100, menu_y + 170)
        for invalid in (False, True):
            with self.subTest(invalid=invalid):
                if invalid:
                    slot_path(2, self.directory).write_text("{", encoding="utf-8")
                font = Mock(wraps=pygame.font.Font(None, 28))
                events = [[], [click(continue_pos)], [pygame.event.Event(pygame.QUIT)]]
                with patch.object(savegame, "SAVE_PATH", slot_path(1, self.directory)), \
                        patch.object(pygame.event, "get", side_effect=events), \
                        patch.object(pygame.time, "get_ticks", side_effect=[0, 2000]), \
                        patch.object(pygame.font, "Font", return_value=font), \
                        patch.object(pygame, "quit"), \
                        patch.object(tavern, "Tavern") as game_class:
                    main.main()
                game_class.assert_not_called()
                messages = [call.args[0] for call in font.render.call_args_list]
                expected = "Erro ao identificar" if invalid else "Nenhum jogo salvo"
                self.assertTrue(any(expected in message for message in messages))


if __name__ == "__main__":
    unittest.main()
