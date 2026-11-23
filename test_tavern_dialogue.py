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
from equipment import RationPack
from savegame import SaveError, load_game, save_game
from tavern import (
    AVELINE, AVELINE_BACK, AVELINE_INTRO, AVELINE_LEAVE, AVELINE_MORE_RUMORS, AVELINE_NEXT,
    AVELINE_RATIONS, AVELINE_RUMOR, AVELINE_RUMORS, AVELINE_SHOP, BOARD,
    AVELINE_RETURN, CLOSE_BUTTON, DIALOGUE_PORTRAIT, EXIT_BUTTON, NO_MORE_RUMORS, PANEL, THERON,
    THERON_INTRO, THERON_NEXT, THERON_OPTIONS, THERON_RETURN, THERON_RUMORS, Tavern,
)


def click(pos):
    return pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos)


class TheronDialogueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.window = pygame.display.set_mode((1536, 1024))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def setUp(self):
        self.game = Tavern(self.window, Character("Aventureiro"))

    def open_theron(self):
        self.game.handle_event(click(THERON.center))

    def finish_intro(self):
        self.open_theron()
        self.game.handle_event(click(THERON_NEXT.center))
        self.game.handle_event(click(THERON_NEXT.center))

    def test_theron_lodging_runs_callback_and_uses_party_gold(self):
        game = self.game
        companion = Character("Companheiro")
        game.party.members.append(companion)
        game.hero.gold = 0
        companion.gold = 2
        game.hero.current_hp = 1

        dialog = game.build_theron_dialog()
        dialog.start_dialog("lodging")
        choice = next(c for c in dialog.current.choices
                      if c.label == "Alugar quarto")
        dialog._choose(choice)

        self.assertEqual(dialog.current.id, "lodging")
        self.assertEqual(game.party.total_gold(), 0)
        self.assertEqual(game.hero.current_hp, game.hero.max_hp)
        self.assertIn("totalmente recuperados", dialog.current.lines[0][1])

    def test_intro_sequence_and_return_visit(self):
        game = self.game
        self.open_theron()
        self.assertEqual(game.theron_stage, 0)
        game.handle_event(click(THERON_OPTIONS[-1][1].center))
        self.assertEqual(game.panel, "Theron")
        game.handle_event(click(THERON_NEXT.center))
        self.assertEqual(game.theron_stage, 1)
        with patch.object(game, "text", wraps=game.text) as render:
            game.draw()
        rendered = " ".join(call.args[0] for call in render.call_args_list)
        self.assertIn("Meu nome é Aventureiro", rendered)
        game.handle_event(click(THERON_NEXT.center))
        self.assertTrue(game.theron_intro_seen)
        self.assertEqual(game.theron_stage, 2)
        for label, rect in THERON_OPTIONS[:-1]:
            game.handle_event(click(rect.center))
            if label == "Rumores":
                self.assertIn(game.theron_message, THERON_RUMORS)
            else:
                self.assertIn(label, game.theron_message)
            self.assertEqual(game.panel, "Theron")
        game.handle_event(click(THERON_OPTIONS[-1][1].center))
        self.assertIsNone(game.panel)
        self.open_theron()
        self.assertEqual(game.theron_stage, len(THERON_INTRO))
        with patch.object(game, "text", wraps=game.text) as render:
            game.draw()
        self.assertIn(THERON_RETURN, [call.args[0] for call in render.call_args_list])

    def test_dialogue_portrait_follows_speaker(self):
        game = self.game
        game.hero.portrait = pygame.Surface((300, 300))
        game.hero.portrait.fill((110, 30, 80))
        self.open_theron()
        with patch.object(game, "draw_dialogue_portrait",
                          wraps=game.draw_dialogue_portrait) as draw_portrait:
            game.draw()
            draw_portrait.assert_called_with(game.npc_portraits["Theron"])
            game.handle_event(click(THERON_NEXT.center))
            game.draw()
            draw_portrait.assert_called_with(game.hero.portrait)
            scaled = pygame.transform.smoothscale(game.hero.portrait, DIALOGUE_PORTRAIT.size)
            self.assertEqual(game.window.get_at(DIALOGUE_PORTRAIT.center),
                             scaled.get_at((DIALOGUE_PORTRAIT.width // 2,
                                            DIALOGUE_PORTRAIT.height // 2)))
            game.handle_event(click(THERON_NEXT.center))
            game.draw()
            draw_portrait.assert_called_with(game.npc_portraits["Theron"])
            game.handle_event(click(CLOSE_BUTTON.center))
            game.handle_event(click(AVELINE.center))
            game.draw()
            draw_portrait.assert_called_with(game.npc_portraits["Aveline"])
            game.handle_event(click(AVELINE_RUMOR.center))
            game.draw()
            draw_portrait.assert_called_with(game.npc_portraits["Aveline"])

    def test_missing_hero_portrait_shows_placeholder(self):
        self.open_theron()
        self.game.handle_event(click(THERON_NEXT.center))
        with patch.object(self.game, "text", wraps=self.game.text) as render:
            self.game.draw()
        self.assertTrue(any(call.args[0] == "Herói" and call.args[1] == DIALOGUE_PORTRAIT.center
                            for call in render.call_args_list))

    def test_theron_random_rumors_are_not_repeated(self):
        self.finish_intro()
        game = self.game
        rumor_button = THERON_OPTIONS[1][1]
        with patch("tavern.random.choice", side_effect=lambda choices: choices[0]) as choose:
            game.handle_event(click(rumor_button.center))
            first = game.theron_message
            with patch.object(game, "text", wraps=game.text) as render:
                game.draw()
            lines = [call.args[0] for call in render.call_args_list
                     if call.args[1][0] == 370 and 280 <= call.args[1][1] < rumor_button.top]
            self.assertEqual(" ".join(lines), " ".join(first.split()))
            heard = {first}
            for _ in range(len(THERON_RUMORS) - 1):
                game.handle_event(click(rumor_button.center))
                self.assertNotIn(game.theron_message, heard)
                self.assertTrue(heard.isdisjoint(choose.call_args.args[0]))
                heard.add(game.theron_message)
            self.assertEqual(heard, set(THERON_RUMORS))
            game.handle_event(click(rumor_button.center))
            self.assertEqual(game.theron_message, NO_MORE_RUMORS)
            with patch.object(game, "text", wraps=game.text) as render:
                game.draw()
            lines = [call.args[0] for call in render.call_args_list
                     if call.args[1][0] == 370 and 280 <= call.args[1][1] < rumor_button.top]
            self.assertEqual(" ".join(lines), NO_MORE_RUMORS)
            game.handle_event(click(rumor_button.center))
            self.assertEqual(game.theron_message, NO_MORE_RUMORS)
        game.handle_event(click(THERON_OPTIONS[-1][1].center))
        self.open_theron()
        self.assertEqual(game.theron_message, "")
        game.handle_event(click(rumor_button.center))
        self.assertEqual(game.theron_message, NO_MORE_RUMORS)

    def test_interrupted_intro_can_be_completed(self):
        self.open_theron()
        self.game.handle_event(click(THERON_NEXT.center))
        self.game.handle_event(click(CLOSE_BUTTON.center))
        self.assertFalse(self.game.theron_intro_seen)
        self.open_theron()
        self.assertEqual(self.game.theron_stage, 0)

    def test_long_speech_fits_above_buttons(self):
        self.finish_intro()
        with patch.object(self.game, "text", wraps=self.game.text) as render:
            self.game.draw()
        for call in render.call_args_list:
            text, pos = call.args[:2]
            if pos[0] == 370 and 280 <= pos[1] < THERON_OPTIONS[0][1].top:
                self.assertLessEqual(self.game.font.size(text)[0], PANEL.right - 370 - 20)
                self.assertLessEqual(pos[1] + self.game.font.get_height(),
                                     THERON_OPTIONS[0][1].top)

    def test_save_roundtrip_and_legacy_save(self):
        game = self.game
        self.finish_intro()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            save_game(game.game_state(), path)
            game.apply_state(load_game(path))
            self.open_theron()
            self.assertEqual(game.theron_stage, len(THERON_INTRO))

            data = json.loads(path.read_text(encoding="utf-8"))
            del data["theron_intro_seen"]
            path.write_text(json.dumps(data), encoding="utf-8")
            game.apply_state(load_game(path))
            self.open_theron()
            self.assertEqual(game.theron_stage, 0)

            data["theron_intro_seen"] = "false"
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(SaveError):
                load_game(path)

    def test_pause_keeps_dialogue_progress(self):
        self.open_theron()
        self.game.handle_event(click(THERON_NEXT.center))
        esc = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, unicode="")
        self.game.handle_event(esc)
        self.assertIsNotNone(self.game.pause)
        self.game.handle_event(esc)
        self.assertIsNone(self.game.pause)
        self.assertEqual(self.game.theron_stage, 1)

    def test_new_game_opens_dialogue_after_character_creation(self):
        import character_creation
        import main

        background = pygame.image.load("Resources/Background/TavernaWhiteStag.png")
        menu = pygame.image.load("Resources/Background/Menu.png")
        menu_x = background.get_width() - round(menu.get_width() * 0.5)
        menu_y = background.get_height() - round(menu.get_height() * 0.5)
        events = [[], [click((menu_x + 100, menu_y + 75))]]
        started = []

        def capture_game(game):
            started.append((game.panel, game.theron_stage, game.theron_intro_seen))
            return "quit"

        with patch.object(character_creation, "run_character_creation",
                          return_value=("next", Character("Novo"))), \
                patch.object(Tavern, "run", autospec=True, side_effect=capture_game), \
                patch.object(pygame.event, "get", side_effect=events), \
                patch.object(pygame.time, "get_ticks", side_effect=[0, 2000]), \
                patch.object(pygame, "quit"):
            main.main()
        self.assertEqual(started, [("Theron", 0, False)])

    def test_returning_to_tavern_does_not_open_dialogue(self):
        game = self.game
        game.open_theron_dialogue()
        game.handle_event(click(THERON_NEXT.center))
        game.handle_event(click(THERON_NEXT.center))
        game.handle_event(click(THERON_OPTIONS[-1][1].center))
        game.accepted_quests.add("Missão")
        game.handle_event(click(EXIT_BUTTON.center))
        self.assertTrue(game.outside)
        game.handle_event(click((200, 300)))
        self.assertFalse(game.outside)
        self.assertIsNone(game.panel)
        game.handle_event(click(AVELINE.center))
        self.assertEqual(game.panel, "Aveline")
        game.handle_event(click(CLOSE_BUTTON.center))
        game.handle_event(click(BOARD.center))
        self.assertEqual(game.panel, "board")

    def test_aveline_shop_uses_pooled_gold_and_selected_member(self):
        game = self.game
        game.hero.charisma = 15
        recruit = next(member for member, _ in game.recruits if member.name == "Faelan")
        self.assertTrue(game.party.add_member(recruit))
        game.hero.gold, recruit.gold = 0.4, 0.6
        game.handle_event(click(AVELINE.center))
        game.handle_event(click(AVELINE_SHOP.center))
        game.draw()
        game.handle_event(click(AVELINE_NEXT.center))
        game.handle_event(click(AVELINE_RATIONS.center))
        self.assertEqual((game.hero.gold, recruit.gold), (0, 0))
        rations = [item for item in recruit.inventory if isinstance(item, RationPack)]
        self.assertEqual(len(rations), 1)
        self.assertEqual(rations[0].quantity, 10)
        self.assertFalse(any(isinstance(item, RationPack) for item in game.hero.inventory))
        self.assertIn(recruit.name, game.aveline_message)
        game.handle_event(click(AVELINE_RATIONS.center))
        self.assertIn("insuficiente", game.aveline_message)
        self.assertEqual([item for item in recruit.inventory if isinstance(item, RationPack)], rations)
        game.hero.gold = 1
        game.handle_event(click(AVELINE_RATIONS.center))
        packs = [item for item in recruit.inventory if isinstance(item, RationPack)]
        self.assertEqual(len(packs), 2)
        self.assertIsNot(packs[0], packs[1])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            save_game(game.game_state(), path)
            restored = load_game(path)
        restored_packs = [item for item in restored.party.members[1].inventory
                          if isinstance(item, RationPack)]
        self.assertEqual([item.quantity for item in restored_packs], [10, 10])
        self.assertEqual(restored.party.total_gold(), 0)

    def test_aveline_greeting_first_visit_and_return(self):
        game = self.game
        game.handle_event(click(AVELINE.center))
        with patch.object(game, "text", wraps=game.text) as render:
            game.draw()
        lines = [call.args[0] for call in render.call_args_list
                 if call.args[1][0] == 370 and 310 <= call.args[1][1] < AVELINE_SHOP.top]
        self.assertEqual(" ".join(lines), AVELINE_INTRO)
        for call in render.call_args_list:
            text, pos = call.args[:2]
            if pos[0] == 370 and 310 <= pos[1] < AVELINE_SHOP.top:
                self.assertLessEqual(game.font.size(text)[0], PANEL.right - 370 - 20)
                self.assertLessEqual(pos[1] + game.font.get_height(), AVELINE_SHOP.top)
        game.handle_event(click(AVELINE_RUMOR.center))
        game.handle_event(click(AVELINE_BACK.center))
        self.assertEqual(game.aveline_greeting, AVELINE_INTRO)
        game.handle_event(click(CLOSE_BUTTON.center))
        game.handle_event(click(AVELINE.center))
        with patch.object(game, "text", wraps=game.text) as render:
            game.draw()
        lines = [call.args[0] for call in render.call_args_list
                 if call.args[1][0] == 370 and 310 <= call.args[1][1] < AVELINE_SHOP.top]
        self.assertEqual(" ".join(lines), AVELINE_RETURN)

    def test_aveline_greeting_save_and_legacy_save(self):
        game = self.game
        game.handle_event(click(AVELINE.center))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            save_game(game.game_state(), path)
            game.apply_state(load_game(path))
            game.handle_event(click(AVELINE.center))
            self.assertEqual(game.aveline_greeting, AVELINE_RETURN)

            data = json.loads(path.read_text(encoding="utf-8"))
            del data["aveline_intro_seen"]
            path.write_text(json.dumps(data), encoding="utf-8")
            game.apply_state(load_game(path))
            game.handle_event(click(AVELINE.center))
            self.assertEqual(game.aveline_greeting, AVELINE_INTRO)

            data["aveline_intro_seen"] = "false"
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(SaveError):
                load_game(path)

    def test_aveline_rumors_navigation_and_close(self):
        game = self.game
        game.handle_event(click(AVELINE.center))
        game.handle_event(click(AVELINE_RUMOR.center))
        with patch.object(game, "text", wraps=game.text) as render:
            game.draw()
        lines = [call.args[0] for call in render.call_args_list
                 if call.args[1][0] == 370 and 300 <= call.args[1][1] < AVELINE_MORE_RUMORS.top]
        self.assertEqual(" ".join(lines), AVELINE_RUMORS[0])
        game.handle_event(click(AVELINE_MORE_RUMORS.center))
        self.assertEqual(game.aveline_rumor, AVELINE_RUMORS[1])
        game.handle_event(click(AVELINE_BACK.center))
        self.assertEqual(game.aveline_view, "dialogue")
        game.handle_event(click(AVELINE_LEAVE.center))
        self.assertIsNone(game.panel)
        game.handle_event(click(AVELINE.center))
        game.handle_event(click(AVELINE_RUMOR.center))
        self.assertEqual(game.aveline_rumor, AVELINE_RUMORS[2])
        game.handle_event(click(AVELINE_MORE_RUMORS.center))
        self.assertEqual(game.aveline_rumor, NO_MORE_RUMORS)
        game.handle_event(click(AVELINE_MORE_RUMORS.center))
        self.assertEqual(game.aveline_rumor, NO_MORE_RUMORS)
        with patch.object(game, "text", wraps=game.text) as render:
            game.draw()
        lines = [call.args[0] for call in render.call_args_list
                 if call.args[1][0] == 370 and 300 <= call.args[1][1] < AVELINE_MORE_RUMORS.top]
        self.assertEqual(" ".join(lines), NO_MORE_RUMORS)
        game.handle_event(click(CLOSE_BUTTON.center))
        self.assertIsNone(game.panel)

    def test_rumor_progress_save_roundtrip_and_legacy_save(self):
        game = self.game
        self.finish_intro()
        with patch("tavern.random.choice", side_effect=lambda choices: choices[0]):
            game.handle_event(click(THERON_OPTIONS[1][1].center))
        game.handle_event(click(CLOSE_BUTTON.center))
        game.handle_event(click(AVELINE.center))
        game.handle_event(click(AVELINE_RUMOR.center))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            save_game(game.game_state(), path)
            game.apply_state(load_game(path))
            self.assertEqual(game.theron_rumors_heard, {THERON_RUMORS[0]})
            self.assertEqual(game.aveline_rumors_heard, {AVELINE_RUMORS[0]})
            self.open_theron()
            with patch("tavern.random.choice", side_effect=lambda choices: choices[0]):
                game.handle_event(click(THERON_OPTIONS[1][1].center))
            self.assertEqual(game.theron_message, THERON_RUMORS[1])
            game.handle_event(click(CLOSE_BUTTON.center))
            game.handle_event(click(AVELINE.center))
            game.handle_event(click(AVELINE_RUMOR.center))
            self.assertEqual(game.aveline_rumor, AVELINE_RUMORS[1])

            game.theron_rumors_heard.update(THERON_RUMORS)
            game.aveline_rumors_heard.update(AVELINE_RUMORS)
            save_game(game.game_state(), path)
            game.apply_state(load_game(path))
            self.open_theron()
            game.handle_event(click(THERON_OPTIONS[1][1].center))
            self.assertEqual(game.theron_message, NO_MORE_RUMORS)
            game.handle_event(click(CLOSE_BUTTON.center))
            game.handle_event(click(AVELINE.center))
            game.handle_event(click(AVELINE_RUMOR.center))
            self.assertEqual(game.aveline_rumor, NO_MORE_RUMORS)

            data = json.loads(path.read_text(encoding="utf-8"))
            del data["theron_rumors_heard"]
            del data["aveline_rumors_heard"]
            path.write_text(json.dumps(data), encoding="utf-8")
            game.apply_state(load_game(path))
            self.assertFalse(game.theron_rumors_heard)
            self.assertFalse(game.aveline_rumors_heard)

            data["theron_rumors_heard"] = [42]
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(SaveError):
                load_game(path)

    def test_aveline_shop_pause_and_save_purchase(self):
        game = self.game
        game.hero.gold = 1
        game.handle_event(click(AVELINE.center))
        game.handle_event(click(AVELINE_SHOP.center))
        game.handle_event(click(AVELINE_RATIONS.center))
        esc = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, unicode="")
        game.handle_event(esc)
        self.assertIsNotNone(game.pause)
        game.handle_event(esc)
        self.assertEqual(game.aveline_view, "shop")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            save_game(game.game_state(), path)
            game.apply_state(load_game(path))
        self.assertEqual(game.hero.gold, 0)
        self.assertEqual(game.hero.inventory[0].quantity, 10)
        self.assertIsNone(game.panel)


if __name__ == "__main__":
    unittest.main()
