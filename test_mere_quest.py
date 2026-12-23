import os
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame

import MereHaunted
import castle
import meretemple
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
        transition = adapter.handle_event(click(rect))
        for item in transition if isinstance(transition, list) else [transition]:
            self.manager._apply(item)

    def assert_background(self, surface, path):
        expected = pygame.transform.smoothscale(
            pygame.image.load(str(path)).convert(), self.window.get_size()
        )
        self.assertEqual(pygame.image.tobytes(surface, "RGB"), pygame.image.tobytes(expected, "RGB"))

    def clear_plaza(self, enter=True):
        if enter:
            self.manager.push(MereScreen(self.ctx))
        village = self.manager.stack[-2]
        self.assert_background(village.background, MereHaunted.BACKGROUND)
        self.assert_background(self.manager.top.dialog.background, MereHaunted.BACKGROUND)
        for _ in range(3):
            self.manager.top.dialog.draw(self.window)
            self.manager._apply(self.manager.top.handle_event(click(CONTINUE_RECT)))
        with patch.object(MereHaunted.TileMap, "load"), \
                patch.object(MereHaunted, "Combat") as combat:
            combat.return_value.run.return_value = "victory"
            self.choose("Derrote os zumbis")
        self.assertEqual(self.manager.top.dialog.current.id, "plazacleared")
        self.assert_background(self.manager.top.dialog.background, MereHaunted.DESTROYED_BACKGROUND)
        self.assert_background(village.background, MereHaunted.DESTROYED_BACKGROUND)

    def test_rest_and_reenter_mere_reopen_cleared_plaza(self):
        self.clear_plaza()
        self.choose("Voltar ao mapa do condado")

        self.assertIsInstance(self.manager.top, CountyScreen)
        self.assertEqual(self.manager.depth, 1)
        self.assertEqual(self.ctx.county_location, "mere")
        transition = self.manager.top._county_click(self.ctx, "mere")
        self.assertEqual(transition.kind, "replace")
        self.manager._apply(transition)

        self.assertIsInstance(self.manager.top, DialogScreen)
        self.assertEqual(self.manager.top.dialog.current.id, "plazacleared")
        self.assertEqual(self.ctx.quests.progress(MERE_QUEST_ID).stage, MERE_PLAZA_CLEARED_STAGE)
        self.assert_background(self.manager.top.dialog.background, MereHaunted.DESTROYED_BACKGROUND)
        self.assert_background(self.manager.stack[0].background, MereHaunted.DESTROYED_BACKGROUND)

    def test_cleared_plaza_remains_accessible_from_guluvia(self):
        self.clear_plaza()
        self.choose("Voltar ao mapa do condado")
        self.ctx.county_location = "guluvia"

        county = self.manager.top
        transition = county._county_click(self.ctx, "mere")
        self.assertEqual(transition.kind, "push")
        self.manager._apply(transition)
        self.choose("Sim")

        self.assertEqual(self.ctx.county_location, "mere")
        self.assertEqual(self.manager.top.dialog.current.id, "plazacleared")

    def test_investigate_temple_opens_it_and_returns_to_destroyed_village(self):
        self.clear_plaza()
        self.choose("Investigar o templo")

        self.assertEqual(self.manager.depth, 2)
        self.assertIsInstance(self.manager.stack[0], MereScreen)
        self.assertEqual(self.manager.top.tag, "meretemple")
        self.assertEqual(self.manager.top.dialog.current.id, "temple0")
        self.assert_background(self.manager.stack[0].background, MereHaunted.DESTROYED_BACKGROUND)
        self.manager._apply(self.manager.top.handle_event(
            pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE)
        ))
        self.assertIsInstance(self.manager.top, MereScreen)

        hotspot = next(hotspot for hotspot in self.manager.top.HOTSPOTS
                       if hotspot.label == "Estrada para o condado")
        self.manager._apply(hotspot.click(self.ctx))
        self.assertIsInstance(self.manager.top, CountyScreen)

    def test_failed_battle_does_not_destroy_the_village(self):
        self.manager.push(MereScreen(self.ctx))
        for _ in range(3):
            self.manager.top.dialog.draw(self.window)
            self.manager._apply(self.manager.top.handle_event(click(CONTINUE_RECT)))
        with patch.object(MereHaunted.TileMap, "load"), \
                patch.object(MereHaunted, "Combat") as combat:
            combat.return_value.run.return_value = "defeat"
            self.choose("Derrote os zumbis")

        self.assertEqual(self.manager.top.dialog.current.id, "intro3")
        self.assertEqual(self.ctx.quests.progress(MERE_QUEST_ID).stage, "investigate_mere")
        self.assert_background(self.manager.top.dialog.background, MereHaunted.BACKGROUND)
        self.assert_background(self.manager.stack[0].background, MereHaunted.BACKGROUND)

    def test_defeating_malachar_returns_to_dialog_with_an_exit(self):
        self.ctx.county_location = "guluvia"
        self.manager.push(CountyScreen(self.ctx))
        self.manager._apply(self.manager.top._county_click(self.ctx, "mere"))
        self.choose("Sim")
        self.clear_plaza(enter=False)
        self.choose("Investigar o templo")
        self.manager.top.dialog.draw(self.window)
        self.manager._apply(self.manager.top.handle_event(click(CONTINUE_RECT)))
        with patch.object(meretemple.TileMap, "load"), \
                patch.object(meretemple, "Combat") as combat:
            combat.return_value.run.return_value = "victory"
            self.choose("Mate o necromante")

        self.assertTrue(self.ctx.quest_completed(MERE_QUEST_ID))
        self.assertEqual(self.manager.top.dialog.current.id, "temple_return")
        self.choose("Voltar")

        self.assertEqual(self.manager.depth, 3)
        self.assertIsInstance(self.manager.stack[1], MereScreen)
        self.assertEqual(self.manager.top.tag, "mere_haunted")
        self.assertEqual(self.manager.top.dialog.current.id, "questcompleted")
        self.assert_background(self.manager.top.dialog.background, MereHaunted.DESTROYED_BACKGROUND)
        self.choose("Voltar ao mapa do condado")
        self.assertIsInstance(self.manager.top, CountyScreen)
        self.assertEqual(self.manager.depth, 1)

        self.manager._apply(self.manager.top._county_click(self.ctx, "mere"))
        self.assertEqual(self.manager.top.dialog.current.id, "questcompleted")
        self.choose("Explorar Mere")
        self.assertIsInstance(self.manager.top, MereScreen)
        hotspot = next(hotspot for hotspot in self.manager.top.HOTSPOTS
                       if hotspot.label == "Estrada para o condado")
        self.manager._apply(hotspot.click(self.ctx))
        self.assertIsInstance(self.manager.top, CountyScreen)
        self.assertEqual(self.manager.depth, 1)

    def test_baroness_unfinished_dialog_preserves_cleared_plaza(self):
        self.clear_plaza()
        self.choose("Voltar ao mapa do condado")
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

    def test_completed_quest_reopens_the_exit_dialog(self):
        self.clear_plaza()
        self.ctx.complete_quest(MERE_QUEST_ID)
        self.choose("Voltar ao mapa do condado")
        self.manager._apply(self.manager.top._county_click(self.ctx, "mere"))

        self.assertIsInstance(self.manager.stack[0], MereScreen)
        self.assertEqual(self.manager.top.dialog.current.id, "questcompleted")
        self.assert_background(self.manager.stack[0].background, MereHaunted.DESTROYED_BACKGROUND)


if __name__ == "__main__":
    unittest.main()
