import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame

import edrick
import grick
import marten
import MereHaunted
import meretemple
from adapters import DialogScreen, PauseMenuScreen
from character import Character
from character_creation import RESULT_NEXT
from combat import Combat
from dialog import Dialog
from game_context import GameContext
from guluvia import HOMECOMING_MUSIC, OutsideScreen, PlazaScreen, _to
from main import GameOverScreen, TitleScreen
from monster import GiantRat
from party import Party
from quests import (
    MERE_PLAZA_CLEARED_STAGE, MERE_QUEST_ID, QuestJournal, QuestStatus,
)
from savegame import GameState, SaveError, load_game, save_game, slot_path
from save_slots import SLOT_BUTTONS, SLOT_CANCEL
from screen_registry import DIALOG_FACTORIES, LOCATION_FACTORIES, _factory
from screens import Screen, ScreenManager, Transition
from tavern import BoardScreen, RecruitDetailsScreen, TavernScreen
from tilemap import TileMap


def click(rect):
    return pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=rect.center)


class NewTestLocation(Screen):
    tag = "test_location"


class ScreenMusicTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.window = pygame.display.set_mode((100, 100))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def setUp(self):
        self.ctx = SimpleNamespace(window=self.window, map_message="")
        self.manager = ScreenManager(self.window, self.ctx)

    def test_music_follows_top_screen_without_restarting_between_maps(self):
        with patch("screens.pygame.mixer.music") as music:
            self.manager.push(OutsideScreen(self.ctx))
            music.load.assert_called_once_with(str(HOMECOMING_MUSIC))
            music.play.assert_called_once_with(loops=-1)

            self.manager.replace(PlazaScreen(self.ctx))
            self.manager.replace(OutsideScreen(self.ctx))
            music.load.assert_called_once()
            music.play.assert_called_once()
            music.stop.assert_not_called()

            self.manager.push(Screen(self.ctx))
            music.stop.assert_called_once()
            self.manager.pop()
            self.assertEqual(music.load.call_count, 2)
            self.assertEqual(music.play.call_count, 2)
            music.play.assert_called_with(loops=-1)

            self.manager.replace(Screen(self.ctx))
            self.assertEqual(music.stop.call_count, 2)

    def test_music_starts_on_root_and_stops_when_run_ends(self):
        quit_event = pygame.event.Event(pygame.QUIT)
        with patch("screens.pygame.mixer.music") as music, \
                patch("pygame.event.get", return_value=[quit_event]), \
                patch("pygame.display.flip"):
            self.manager.run(PlazaScreen(self.ctx))

        music.load.assert_called_once_with(str(HOMECOMING_MUSIC))
        music.play.assert_called_once_with(loops=-1)
        music.stop.assert_called_once()

    def test_tavern_music_continues_across_requested_screens_and_dialogs(self):
        tavern_music = Path(__file__).resolve().parent / "Resources" / "Music" / "177_Tavern_Music.mp3"
        with patch("screens.pygame.mixer.music") as music:
            self.manager.push(TitleScreen(self.ctx))
            music.load.assert_called_once_with(str(tavern_music))
            music.play.assert_called_once_with(loops=-1)

            tavern_screen = TavernScreen(self.ctx)
            self.manager.replace(tavern_screen)
            self.manager.push(BoardScreen(self.ctx))
            self.manager.push(RecruitDetailsScreen(self.ctx, (object(), "recruit")))
            self.manager.pop()
            self.manager.pop()
            for name in ("theron", "aveline"):
                dialog = Mock(open=True)
                with patch.dict(DIALOG_FACTORIES, {name: Mock(return_value=dialog)}):
                    self.manager._apply(tavern_screen._open_dialog(name))
                self.manager.pop()

            music.load.assert_called_once()
            music.play.assert_called_once()
            music.stop.assert_not_called()

            self.manager.replace(OutsideScreen(self.ctx))
            music.load.assert_called_with(str(HOMECOMING_MUSIC))
            self.assertEqual(music.play.call_count, 2)
            self.manager.replace(GameOverScreen(self.ctx))
            music.stop.assert_called_once()

    def test_other_dialogs_do_not_play_tavern_music(self):
        with patch("screens.pygame.mixer.music") as music:
            self.manager.push(TavernScreen(self.ctx))
            self.manager.push(DialogScreen(self.ctx, Mock(open=True), tag="edrick"))
            music.stop.assert_called_once()
            self.manager.pop()
            self.assertEqual(music.play.call_count, 2)


class GameOverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.window = pygame.display.set_mode((1536, 1024))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def setUp(self):
        self.ctx = Mock()
        self.ctx.window = self.window
        self.ctx.hero = Character("Herói")
        self.ctx.party = Party(self.ctx.hero)
        self.ctx.game_over = False
        self.manager = ScreenManager(self.window, self.ctx)
        self.manager.push(Screen(self.ctx))
        self.manager.push(Screen(self.ctx))

    def test_mere_zombies_are_intermediate_stage_before_temple_completion(self):
        quests = QuestJournal()
        hero = Character("Herói")
        host = SimpleNamespace(
            window=self.window,
            hero=hero,
            party=Party(hero),
            quests=quests,
            npc_portraits={"malachar_vane": None},
            accept_quest=quests.accept,
            quest_ready=quests.is_ready,
            quest_completed=quests.is_completed,
            complete_quest=quests.complete,
        )

        village = MereHaunted.build_mere_haunted_dialog(host)
        host.accept_quest(MERE_QUEST_ID)
        zombies_battle = village.nodes["intro3"].choices[0].target
        dialog = Mock()
        with patch.object(MereHaunted.TileMap, "load"), \
                patch.object(MereHaunted, "Combat") as combat:
            combat.return_value.run.return_value = "victory"
            self.assertEqual(zombies_battle(dialog), "plazacleared")

        progress = quests.progress(MERE_QUEST_ID)
        self.assertEqual(progress.stage, MERE_PLAZA_CLEARED_STAGE)
        self.assertIs(progress.status, QuestStatus.ACTIVE)
        self.assertFalse(quests.is_ready(MERE_QUEST_ID))

        temple = meretemple.build_meretemple_dialog(host)
        self.assertEqual(temple.start, "temple0")
        necromancer_battle = temple.nodes["temple1"].choices[0].target
        dialog = Mock()
        dialog.host = host
        with patch.object(meretemple.TileMap, "load"), \
                patch.object(meretemple, "Combat") as combat:
            combat.return_value.run.return_value = "victory"
            self.assertEqual(necromancer_battle(dialog), "temple_return")

        self.assertIs(quests.status(MERE_QUEST_ID), QuestStatus.COMPLETED)

    def test_defeat_routes_every_battle_to_game_over_and_quit_still_quits(self):
        mere = MereHaunted.build_mere_haunted_dialog(self.ctx)
        battles = (
            (edrick, edrick._enter_basement),
            (marten, marten._enter_basement),
            (grick, grick._enter_combat),
            (grick, grick._relax),
            (MereHaunted, mere.nodes["intro3"].choices[0].target),
        )
        for module, battle in battles:
            for result, kind in (("defeat", "reset"), ("quit", "quit")):
                with self.subTest(battle=battle.__qualname__, result=result):
                    dialog = Mock()
                    dialog.host = self.ctx
                    running_combat = Combat.__new__(Combat)
                    running_combat.result = "defeat" if result == "defeat" else None
                    running_combat.draw = Mock()
                    with patch.object(module.TileMap, "load"), \
                            patch.object(module, "Combat") as combat, \
                            patch("pygame.event.get", return_value=[
                                pygame.event.Event(pygame.QUIT)]), \
                            patch("pygame.display.flip"), \
                            patch("pygame.key.set_repeat"):
                        combat.return_value.run.side_effect = running_combat.run
                        battle(dialog)
                    combat.return_value.run.assert_called_once_with(self.ctx)
                    transition = self.manager._take_pending_transition()
                    self.assertEqual(transition.kind, kind)
                    if result == "defeat":
                        self.assertIsInstance(transition.screen, GameOverScreen)
                        self.manager._apply(transition)
                        self.assertEqual(self.manager.depth, 1)
                        self.assertIs(self.manager.top, transition.screen)
                    self.assertFalse(self.ctx.game_over)

    def test_game_over_draws_background_and_same_menu_without_title(self):
        screen = GameOverScreen(self.ctx)
        title = TitleScreen(self.ctx)
        self.assertEqual(screen.buttons, title.buttons)
        self.assertIsNone(screen.title)
        self.window.fill((0, 0, 0))
        screen.draw(self.window)
        self.assertEqual(self.window.get_at((10, 10)), screen.background.get_at((10, 10)))
        self.assertEqual(
            self.window.get_at(screen.buttons["exit"].center),
            screen.menu.get_at((
                screen.buttons["exit"].centerx - screen.menu_rect.x,
                screen.buttons["exit"].centery - screen.menu_rect.y,
            )),
        )
        self.assertEqual(screen.handle_event(click(screen.buttons["exit"])).kind, "quit")

    def test_defeat_propagates_through_dialog_adapter(self):
        dialog = Mock()
        dialog.host = self.ctx
        dialog.open = True
        dialog.pending_transition = None

        def finish(_event):
            edrick._enter_basement(dialog)
            return "closed"

        dialog.handle_event.side_effect = finish
        adapter = DialogScreen(self.ctx, dialog)
        manager = ScreenManager(self.window, self.ctx)
        running_combat = Combat.__new__(Combat)
        running_combat.result = "defeat"
        with patch.object(edrick.TileMap, "load"), \
                patch.object(edrick, "Combat") as combat, \
                patch("pygame.key.set_repeat"), \
                patch("pygame.display.flip"), \
                patch("pygame.event.get", side_effect=[
                    [click(pygame.Rect(0, 0, 10, 10))],
                    [pygame.event.Event(pygame.QUIT)],
                ]), \
                patch.object(GameOverScreen, "on_enter") as entered:
            combat.return_value.run.side_effect = running_combat.run
            manager.run(adapter)
        entered.assert_called_once()

    def test_continue_and_load_restore_saved_game(self):
        hero = Character("Salvo")
        state = GameState(hero, Party(hero), [], QuestJournal(), "tavern")
        with tempfile.TemporaryDirectory() as directory:
            path = slot_path(2, Path(directory))
            save_game(state, path)
            with patch("main.SAVE_PATH", slot_path(1, Path(directory))), \
                    patch("tavern.TavernScreen") as tavern:
                screen = GameOverScreen(self.ctx)
                self.manager._apply(Transition.reset(screen))
                self.ctx.game_over = True
                transition = screen.handle_event(click(screen.buttons["continue"]))
                self.assertEqual(transition.kind, "replace")
                self.assertIs(transition.screen, tavern.return_value)
                self.assertEqual(self.ctx.apply_game_state.call_args.args[0].hero.name, "Salvo")
                self.assertEqual(self.ctx.save_slot, 2)
                self.assertFalse(self.ctx.game_over)

                screen.handle_event(click(screen.buttons["load_game"]))
                self.assertIsNotNone(screen.slot_selector)
                screen.handle_event(click(SLOT_CANCEL))
                self.assertIsNone(screen.slot_selector)
                screen.handle_event(click(screen.buttons["load_game"]))
                transition = screen.handle_event(click(SLOT_BUTTONS[1]))
                self.assertEqual(transition.kind, "replace")
                self.assertEqual(self.ctx.save_slot, 2)

    def test_registered_location_is_saved_and_restored_from_both_menus(self):
        hero = Character("Salvo")
        with patch.dict(LOCATION_FACTORIES, {
            "test_location": _factory("test_game_over", "NewTestLocation"),
        }), tempfile.TemporaryDirectory() as directory:
            navigation = _to("test_location")(self.ctx)
            self.assertEqual(navigation.kind, "replace")
            location = navigation.screen
            self.assertIsInstance(location, NewTestLocation)
            modal = Screen(self.ctx)
            modal.tag = "temporary_dialog"
            self.manager.stack = [location, modal]
            tag = GameContext.snapshot_location(self.ctx)
            state = GameState(hero, Party(hero), [], QuestJournal(), tag)
            path = slot_path(1, Path(directory))
            save_game(state, path)
            restored = load_game(path)
            self.assertEqual(restored.location, "test_location")

            with patch("main.SAVE_PATH", path):
                transition = TitleScreen(self.ctx)._load_slot(1)
            self.assertEqual(transition.kind, "replace")
            self.assertIsInstance(transition.screen, NewTestLocation)

            pause = PauseMenuScreen(self.ctx)
            pause.apply_state(restored)
            self.assertEqual(pause._pending_load.kind, "reset")
            self.assertIsInstance(pause._pending_load.screen, NewTestLocation)

            with patch.dict(LOCATION_FACTORIES, {}, clear=True):
                with self.assertRaises(SaveError):
                    load_game(path)

    def test_registered_location_factories_match_screen_tags(self):
        for tag, factory in LOCATION_FACTORIES.items():
            with self.subTest(tag=tag):
                self.assertEqual(factory(self.ctx).tag, tag)

    def test_registered_dialog_factories_build_dialogs(self):
        portraits = dict.fromkeys((
            "Theron", "Aveline", "Edrick", "Alarico", "BaronesaDHmiss",
            "Grick", "Marten", "malachar_vane",
        ))
        ctx = GameContext(self.window, Character("Herói"), self.window, portraits)
        for tag, factory in DIALOG_FACTORIES.items():
            with self.subTest(tag=tag):
                self.assertIsInstance(factory(ctx), Dialog)

    def test_saving_without_a_registered_location_fails(self):
        with self.assertRaises(SaveError):
            GameContext.snapshot_location(self.ctx)

    def test_continue_without_saves_and_empty_slot_leave_menu_open(self):
        with tempfile.TemporaryDirectory() as directory, \
                patch("main.SAVE_PATH", slot_path(1, Path(directory))):
            screen = GameOverScreen(self.ctx)
            self.manager._apply(Transition.reset(screen))
            transition = screen.handle_event(click(screen.buttons["continue"]))
            self.assertEqual(transition.kind, "none")
            self.assertIn("Nenhum jogo salvo", screen.message)
            screen.handle_event(click(screen.buttons["load_game"]))
            transition = screen.handle_event(click(SLOT_BUTTONS[0]))
            self.assertEqual(transition.kind, "none")
            self.assertIn("vazio", screen.message)
            self.assertIs(self.manager.top, screen)

    def test_new_game_resets_defeat_and_starts_normal_flow(self):
        screen = GameOverScreen(self.ctx)
        hero = Character("Novo")
        self.ctx.game_over = True
        with patch("main.run_character_creation", return_value=(RESULT_NEXT, hero)), \
                patch("tavern.TavernScreen"), \
                patch.dict(DIALOG_FACTORIES, {"theron": Mock()}):
            transitions = screen.handle_event(click(screen.buttons["new_game"]))
        self.assertEqual([transition.kind for transition in transitions], ["replace", "push"])
        self.assertIs(self.ctx.hero, hero)
        self.assertIs(self.ctx.party.members[0], hero)
        self.assertFalse(self.ctx.game_over)

    def test_combat_returns_defeat_without_waiting_for_click(self):
        self.ctx.hero._die()
        combat = Combat(
            self.window, self.ctx.party,
            TileMap(tile_size=96, cols=8, rows=8, tile_count=1), [GiantRat()])
        with patch("pygame.key.set_repeat") as repeat, \
                patch("pygame.event.get") as events, \
                patch.object(combat, "draw") as draw:
            self.assertEqual(combat.run(self.ctx), "defeat")
        draw.assert_not_called()
        events.assert_not_called()
        repeat.assert_called_with(0)
        transition = self.manager._take_pending_transition()
        self.assertIsInstance(transition.screen, GameOverScreen)
        self.assertEqual(transition.kind, "reset")

    def test_combat_stops_processing_events_when_defeated(self):
        combat = Combat.__new__(Combat)
        combat.result = None
        combat.draw = Mock()
        attack = click(pygame.Rect(0, 0, 10, 10))
        quit_event = pygame.event.Event(pygame.QUIT)

        def defeat(_event):
            combat.result = "defeat"
            return None

        combat.handle_event = Mock(side_effect=defeat)
        with patch("pygame.key.set_repeat") as repeat, \
                patch("pygame.event.get", return_value=[attack, quit_event]), \
                patch("pygame.display.flip"):
            self.assertEqual(combat.run(self.ctx), "defeat")
        combat.handle_event.assert_called_once_with(attack)
        repeat.assert_called_with(0)
        transition = self.manager._take_pending_transition()
        self.assertIsInstance(transition.screen, GameOverScreen)

    def test_combat_victory_does_not_close_or_replace_dialog(self):
        combat = Combat.__new__(Combat)
        combat.result = "victory"
        combat.draw = Mock()
        combat.handle_event = Mock(return_value="exit")
        with patch("pygame.key.set_repeat"), \
                patch("pygame.event.get", return_value=[click(pygame.Rect(0, 0, 10, 10))]), \
                patch("pygame.display.flip"):
            self.assertEqual(combat.run(self.ctx), "victory")
        self.assertIsNone(self.manager._take_pending_transition())

    def test_combat_from_screen_update_routes_without_dialog(self):
        combat = Combat.__new__(Combat)
        combat.result = "defeat"

        class BattleScreen(Screen):
            def update(self, dt):
                combat.run(self.ctx)

        manager = ScreenManager(self.window, self.ctx)
        with patch("pygame.key.set_repeat"), \
                patch("pygame.display.flip"), \
                patch("pygame.event.get", side_effect=[
                    [], [pygame.event.Event(pygame.QUIT)],
                ]), \
                patch.object(GameOverScreen, "on_enter") as entered:
            manager.run(BattleScreen(self.ctx))
        entered.assert_called_once()


if __name__ == "__main__":
    unittest.main()
