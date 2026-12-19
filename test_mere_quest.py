import os
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame

import MereHaunted
import castle
from adapters import DialogScreen
from character import Character
from dialog import CONTINUE_RECT
from game_context import GameContext
from guluvia import CountyScreen, MereScreen
from quests import MERE_PLAZA_CLEARED_STAGE, MERE_QUEST_ID
from screens import ScreenManager


def click(rect):
    return pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=rect.center)


class MereQuestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.window = pygame.display.set_mode((1536, 1024))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def setUp(self):
        hero = Character("Herói")
        hero.level = 2
        self.ctx = GameContext(
            self.window, hero, self.window,
            {"BaronesaDHmiss": None, "malachar_vane": None},
        )
        self.ctx.accept_quest(MERE_QUEST_ID)
        self.ctx.quests.advance(MERE_QUEST_ID, "investigate_mere")
        self.ctx.county_location = "mere"
        self.manager = ScreenManager(self.window, self.ctx)
        music = patch("screens.pygame.mixer.music")
        music.start()
        self.addCleanup(music.stop)

    def choose(self, label):
        adapter = self.manager.top
        dialog = adapter.dialog
        dialog.draw(self.window)
        rect = next(rect for rect, choice in dialog._choice_rects if choice.label == label)
        self.manager._apply(adapter.handle_event(click(rect)))

    def clear_plaza(self):
        self.manager.push(MereScreen(self.ctx))
        for _ in range(3):
            self.manager.top.dialog.draw(self.window)
            self.manager._apply(self.manager.top.handle_event(click(CONTINUE_RECT)))
        with patch.object(MereHaunted.TileMap, "load"), \
                patch.object(MereHaunted, "Combat") as combat:
            combat.return_value.run.return_value = "victory"
            self.choose("Derrote os zumbis")
        self.assertEqual(self.manager.top.dialog.current.id, "plazacleared")

    def test_rest_and_reenter_mere_reopen_cleared_plaza(self):
        self.clear_plaza()
        self.choose("Descansar em Guluvia")

        self.assertIsInstance(self.manager.top, CountyScreen)
        self.assertEqual(self.ctx.county_location, "mere")
        transition = self.manager.top._county_click(self.ctx, "mere")
        self.assertEqual(transition.kind, "replace")
        self.manager._apply(transition)

        self.assertIsInstance(self.manager.top, DialogScreen)
        self.assertEqual(self.manager.top.dialog.current.id, "plazacleared")
        self.assertEqual(self.ctx.quests.progress(MERE_QUEST_ID).stage, MERE_PLAZA_CLEARED_STAGE)

    def test_cleared_plaza_remains_accessible_from_guluvia(self):
        self.clear_plaza()
        self.choose("Descansar em Guluvia")
        self.ctx.county_location = "guluvia"

        county = self.manager.top
        transition = county._county_click(self.ctx, "mere")
        self.assertEqual(transition.kind, "push")
        self.manager._apply(transition)
        self.choose("Sim")

        self.assertEqual(self.ctx.county_location, "mere")
        self.assertEqual(self.manager.top.dialog.current.id, "plazacleared")

    def test_baroness_unfinished_dialog_preserves_cleared_plaza(self):
        self.clear_plaza()
        self.choose("Descansar em Guluvia")
        self.manager.push(DialogScreen(self.ctx, castle.build_castle_dialog(self.ctx)))
        self.assertEqual(self.manager.top.dialog.current.id, "MereUnfinished")
        for _ in range(2):
            self.manager.top.dialog.draw(self.window)
            self.manager._apply(self.manager.top.handle_event(click(CONTINUE_RECT)))
        self.choose("Até logo")

        self.assertEqual(self.ctx.quests.progress(MERE_QUEST_ID).stage, MERE_PLAZA_CLEARED_STAGE)
        self.manager._apply(self.manager.top._county_click(self.ctx, "mere"))
        self.assertEqual(self.manager.top.dialog.current.id, "plazacleared")

    def test_baroness_sets_initial_stage_only_when_it_is_empty(self):
        self.ctx.quests.progress(MERE_QUEST_ID).stage = ""
        dialog = castle.build_castle_dialog(self.ctx)
        self.assertEqual(dialog.start, "Mere01")
        dialog.start_dialog()
        dialog._choose(dialog.current.choices[0])
        for _ in range(4):
            dialog.draw(self.window)
            dialog.handle_event(click(CONTINUE_RECT))
        dialog._choose(dialog.current.choices[0])

        self.assertEqual(self.ctx.quests.progress(MERE_QUEST_ID).stage, "investigate_mere")

    def test_completed_quest_does_not_reopen_the_plaza_dialog(self):
        self.clear_plaza()
        self.ctx.complete_quest(MERE_QUEST_ID)
        self.choose("Descansar em Guluvia")
        self.manager._apply(self.manager.top._county_click(self.ctx, "mere"))

        self.assertIsInstance(self.manager.top, MereScreen)


if __name__ == "__main__":
    unittest.main()
