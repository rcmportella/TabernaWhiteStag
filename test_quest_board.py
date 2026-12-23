import os
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame

import MereHaunted
import castle
import edrick
import grick
import marten
from character import Character
from game_context import GameContext
from quests import (
    EDRICK_QUEST_ID, GRICK_QUEST_ID, MARTEN_QUEST_ID, MERE_QUEST_ID,
    PALACE_QUEST_ID, QUEST_CATALOG, QuestStatus,
)
from tavern import BoardScreen, COMPLETED_TAB, QUEST_TAB, RECRUIT_TAB


def click(rect):
    return pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=rect.center)


class QuestBoardTests(unittest.TestCase):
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
            {"BaronesaDHmiss": None, "Edrick": None, "Grick": None, "Marten": None},
        )
        self.board = BoardScreen(self.ctx)

    def quest_row(self, quest_id):
        return self.board.row_rect(
            next(index for index, quest in enumerate(self.board.visible_quests())
                 if quest.id == quest_id)
        )

    def test_board_clicks_only_show_information_and_never_accept_quests(self):
        for quest in QUEST_CATALOG.values():
            with self.subTest(quest=quest.id):
                row = self.quest_row(quest.id)
                self.board.handle_event(click(row))
                self.assertEqual(self.ctx.quests.status(quest.id), QuestStatus.AVAILABLE)
                self.assertEqual(self.board.selected_quest, quest.id)
                with patch("tavern._text", wraps=__import__("tavern")._text) as text:
                    self.board.draw(self.window)
                rendered = [call.args[1] for call in text.call_args_list]
                self.assertIn(f"{quest.title} — Fale com {quest.giver}.", rendered)
                self.assertIn(quest.description, rendered)
                self.assertIn("Disponível", rendered)
                self.assertNotIn("Aceitar", rendered)

    def test_board_shows_all_statuses_without_action_labels(self):
        self.ctx.quests.accept(EDRICK_QUEST_ID)
        self.ctx.quests.accept(MERE_QUEST_ID)
        self.ctx.quests.mark_ready(MERE_QUEST_ID)
        self.ctx.quests.accept(GRICK_QUEST_ID)
        self.ctx.quests.complete(GRICK_QUEST_ID)

        with patch("tavern._text", wraps=__import__("tavern")._text) as text:
            self.board.draw(self.window)
        rendered = [call.args[1] for call in text.call_args_list]
        for label in ("Disponível", "Em andamento", "Pronta para concluir", "Concluída"):
            self.assertIn(label, rendered)
        self.assertNotIn("Aceitar", rendered)
        self.assertNotIn("Concluir", rendered)

        self.board.handle_event(click(self.quest_row(MERE_QUEST_ID)))
        self.assertEqual(self.ctx.quests.status(MERE_QUEST_ID), QuestStatus.READY)
        self.board.handle_event(click(self.quest_row(GRICK_QUEST_ID)))
        self.assertEqual(self.ctx.quests.status(GRICK_QUEST_ID), QuestStatus.COMPLETED)
        self.board.handle_event(click(COMPLETED_TAB))
        self.assertNotIn(GRICK_QUEST_ID, [quest.id for quest in self.board.visible_quests()])
        self.assertIsNone(self.board.selected_quest)
        self.board.handle_event(click(COMPLETED_TAB))
        self.assertIn(GRICK_QUEST_ID, [quest.id for quest in self.board.visible_quests()])

    def test_recruit_tab_still_opens_recruit_details(self):
        self.board.handle_event(click(RECRUIT_TAB))
        transition = self.board.handle_event(click(self.board.row_rect(0)))
        self.assertEqual(transition.kind, "push")
        self.assertEqual(transition.screen.tag, "recruit_details")
        self.board.handle_event(click(QUEST_TAB))
        self.assertEqual(self.board.tab, "quests")

    def test_npc_dialog_choices_accept_their_quests(self):
        edrick_dialog = edrick.build_edrick_dialog(self.ctx)
        edrick_dialog.start_dialog()
        self.assertEqual(self.ctx.quests.status(EDRICK_QUEST_ID), QuestStatus.AVAILABLE)
        edrick_dialog._choose(edrick_dialog.current.choices[0])
        self.assertEqual(self.ctx.quests.status(EDRICK_QUEST_ID), QuestStatus.ACTIVE)

        marten_dialog = marten.build_marten_dialog(self.ctx)
        marten_dialog.start_dialog()
        marten_dialog._choose(marten_dialog.current.choices[0])
        self.assertEqual(self.ctx.quests.status(MARTEN_QUEST_ID), QuestStatus.AVAILABLE)
        marten_dialog._choose(marten_dialog.current.choices[0])
        self.assertEqual(self.ctx.quests.status(MARTEN_QUEST_ID), QuestStatus.ACTIVE)

        castle_dialog = castle.build_castle_dialog(self.ctx)
        castle_dialog.start_dialog()
        self.assertEqual(self.ctx.quests.status(MERE_QUEST_ID), QuestStatus.AVAILABLE)
        castle_dialog._choose(castle_dialog.current.choices[0])
        self.assertEqual(self.ctx.quests.status(MERE_QUEST_ID), QuestStatus.ACTIVE)
        for _ in range(4):
            castle_dialog._goto(castle_dialog.current.auto_next)
        castle_dialog._choose(castle_dialog.current.choices[0])
        self.assertEqual(self.ctx.quests.status(MERE_QUEST_ID), QuestStatus.ACTIVE)
        self.assertEqual(self.ctx.quests.status(PALACE_QUEST_ID), QuestStatus.AVAILABLE)

    def test_grick_accepts_only_when_player_chooses_to_engage(self):
        dialog = grick.build_grick_dialog(self.ctx)
        dialog.start_dialog()
        self.assertEqual(self.ctx.quests.status(GRICK_QUEST_ID), QuestStatus.AVAILABLE)
        for _ in range(3):
            dialog._goto(dialog.current.auto_next)
        self.assertEqual(self.ctx.quests.status(GRICK_QUEST_ID), QuestStatus.AVAILABLE)
        dialog._choose(dialog.current.choices[1])
        self.assertEqual(self.ctx.quests.status(GRICK_QUEST_ID), QuestStatus.ACTIVE)

    def test_zombie_victory_does_not_accept_mere_without_the_baroness(self):
        dialog = MereHaunted.build_mere_haunted_dialog(self.ctx)
        dialog.start_dialog("intro3")
        with patch.object(MereHaunted.TileMap, "load"), \
                patch.object(MereHaunted, "Combat") as combat:
            combat.return_value.run.return_value = "victory"
            with self.assertRaisesRegex(ValueError, "Quest is not active"):
                dialog._choose(dialog.current.choices[0])
        self.assertEqual(self.ctx.quests.status(MERE_QUEST_ID), QuestStatus.AVAILABLE)


if __name__ == "__main__":
    unittest.main()
