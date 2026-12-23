import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame

from character import Character
from effects import Condition
from equipment import RationPack
from game_context import GameContext
from party import Party
from quests import PALACE_QUEST_ID, QuestJournal
from savegame import GameState, load_game, save_game
from screen_registry import LOCATION_FACTORIES
from screens import ScreenManager
from spell import RayOfFrost
from guluvia import COUNTY_LOCATIONS, CountyScreen, PalaceArgenta, build_travel_dialog


class TravelRationsTests(unittest.TestCase):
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

    def test_rations_are_shared_and_each_character_eats_daily(self):
        pack = RationPack()
        pack.quantity = 2
        self.ally.add_item(pack)

        report = self.party.consume_travel_rations(1)

        self.assertEqual(pack.quantity, 0)
        self.assertNotIn(pack, self.ally.inventory)
        self.assertEqual(self.hero.exhaustion_level, 0)
        self.assertEqual(self.ally.exhaustion_level, 0)
        self.assertIn("2 refeição", report)

    def test_missing_meal_adds_exhaustion_and_fifth_level_kills(self):
        self.party.consume_travel_rations(4)
        self.assertEqual(self.hero.exhaustion_level, 4)
        self.assertFalse(self.hero.is_dead)

        self.party.consume_travel_rations(1)

        self.assertEqual(self.hero.exhaustion_level, 5)
        self.assertTrue(self.hero.conditions & Condition.DEAD)
        self.assertTrue(self.hero.is_dead)
        self.assertEqual(self.hero.current_hp, 0)

    def test_partial_rations_feed_the_most_exhausted_member_first(self):
        self.ally.add_exhaustion(4)
        pack = RationPack()
        pack.quantity = 1
        self.hero.add_item(pack)

        self.party.consume_travel_rations(1)

        self.assertEqual(self.ally.exhaustion_level, 3)
        self.assertEqual(self.hero.exhaustion_level, 1)

    def test_eating_ration_recovers_one_exhaustion_level(self):
        self.hero.add_exhaustion(3)
        pack = RationPack()

        message = pack.use(self.hero)

        self.assertEqual(self.hero.exhaustion_level, 2)
        self.assertIn("Recuperou 1 nível", message)

    def test_dead_character_cannot_consume_a_ration(self):
        self.hero.add_exhaustion(5)
        pack = RationPack()

        with self.assertRaises(ValueError):
            pack.use(self.hero)

        self.assertEqual(pack.quantity, 10)

    def test_exhaustion_penalizes_attack_saves_and_initiative_but_not_critical(self):
        self.hero.add_exhaustion(2)
        attack_modifier = (
            self.hero.base_attack_bonus
            + self.hero.get_ability_modifier("strength")
            + self.hero.get_effect_modifier("attack")
        )

        def fixed_roll(face):
            return lambda count=1, modifier=0: face * count + modifier

        with patch.object(self.hero, "is_armor_proficient", return_value=True), \
                patch("character.dice.d20", side_effect=fixed_roll(17)):
            _, _, attack_roll = self.hero.attack_roll(100, weapon_damage="1d4")
        self.assertEqual(attack_roll, 17 + attack_modifier - 8)

        with patch.object(self.hero, "is_armor_proficient", return_value=True), \
                patch("character.dice.d20", side_effect=fixed_roll(20)):
            hit, _, critical_roll = self.hero.attack_roll(20, weapon_damage="1d4")
        self.assertTrue(hit)
        self.assertEqual(critical_roll, 20 + attack_modifier)

        with patch("character.dice.d20", side_effect=fixed_roll(15)):
            self.assertEqual(self.hero.saving_throw("will"), 7)
        with patch("character.dice.d20", side_effect=fixed_roll(20)):
            self.assertEqual(self.hero.roll_initiative(), 12)

    def test_spell_attack_uses_exhaustion_penalty(self):
        self.hero.add_exhaustion()
        with patch("character.dice.d20", return_value=15), \
                patch("spell.dice.d8", return_value=1):
            result = RayOfFrost().cast(self.hero, Character("Alvo"))

        self.assertIn("strikes Alvo", result)

    def test_exhaustion_penalizes_death_saves(self):
        self.hero.add_exhaustion()
        self.hero._enter_dying()

        with patch("character.dice.d20", return_value=13):
            success, stabilized, died = self.hero.roll_death_save()

        self.assertFalse(success)
        self.assertFalse(stabilized)
        self.assertFalse(died)
        self.assertEqual(self.hero.death_failures, 1)

    def test_travel_confirmation_consumes_shared_rations_for_all_days(self):
        pack = RationPack()
        self.ally.add_item(pack)
        context = SimpleNamespace(
            window=self.window,
            party=self.party,
            county_location="guluvia",
            map_message="",
        )
        destination = object()
        location = {
            "label": "Destino de teste",
            "rect": pygame.Rect(0, 0, 1, 1),
            "enter": "test_destination",
        }
        with patch("guluvia.pygame.image.load", return_value=self.window), \
                patch("guluvia.pygame.transform.smoothscale", return_value=self.window), \
                patch("guluvia.county_location_lock_message", return_value=None), \
                patch.dict("screen_registry.LOCATION_FACTORIES", {"test_destination": lambda _: destination}), \
                patch.dict(COUNTY_LOCATIONS, {"test_destination": location}):
            dialog = build_travel_dialog(
                context, "test_destination", "Destino de teste", 2)
            dialog.start_dialog()
            dialog.current.choices[0].target(dialog)

        self.assertEqual(pack.quantity, 6)
        self.assertEqual(context.county_location, "test_destination")
        self.assertIn("4 refeição", context.map_message)
        self.assertIs(dialog.pending_transition.screen, destination)

    def palace_context(self):
        context = GameContext(
            self.window, self.hero, self.window, {}, recruits=[(self.ally, "Aliado")]
        )
        context.party = self.party
        context.quests.accept(PALACE_QUEST_ID)
        context.quests.advance(PALACE_QUEST_ID, "investigate_silver_palace")
        return context

    def test_palace_requires_quest_and_is_reachable_from_county(self):
        context = self.palace_context()
        manager = ScreenManager(self.window, context)
        with patch("screens.pygame.mixer.music"):
            manager.push(CountyScreen(context))
            context.quests.abandon(PALACE_QUEST_ID)
            self.assertEqual(manager.top._county_click(context, "silver_palace").kind, "none")
            self.assertIn("bloqueado", context.map_message)
            context.quests.accept(PALACE_QUEST_ID)
            self.assertEqual(manager.top._county_click(context, "silver_palace").kind, "none")
            context.quests.advance(PALACE_QUEST_ID, "investigate_silver_palace")

            transition = manager.top._county_click(context, "silver_palace")
            self.assertEqual(transition.kind, "push")
            self.assertEqual(transition.screen.tag, "travel")
            manager._apply(transition)
            self.assertIn("3 dias", manager.top.dialog.current.lines[0][1])

    def test_palace_travel_and_return_do_not_duplicate_county(self):
        context = self.palace_context()
        manager = ScreenManager(self.window, context)
        pack = RationPack()
        self.ally.add_item(pack)
        with patch("screens.pygame.mixer.music"):
            manager.push(CountyScreen(context))
            manager._apply(manager.top._county_click(context, "silver_palace"))
            dialog = manager.top.dialog
            dialog.draw(self.window)
            choice = dialog._choice_rects[0][0]
            event = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=choice.center)
            manager._apply(manager.top.handle_event(event))

            self.assertIsInstance(manager.top, PalaceArgenta)
            self.assertEqual(manager.top.tag, "silver_palace")
            self.assertEqual(context.county_location, "silver_palace")
            self.assertEqual(pack.quantity, 4)
            self.assertEqual(manager.top.background.get_size(), self.window.get_size())
            self.assertTrue(manager.top.music_file.is_file())
            self.assertEqual(manager.depth, 2)

            exit_hotspot = manager.top.HOTSPOTS[1]
            event = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                       pos=exit_hotspot.rect.center)
            manager._apply(manager.top.handle_event(event))
            self.assertIsInstance(manager.top, CountyScreen)
            self.assertEqual(manager.depth, 1)
            self.assertEqual(context.county_location, "silver_palace")

            transition = manager.top._county_click(context, "silver_palace")
            self.assertEqual(transition.kind, "replace")
            manager._apply(transition)
            self.assertIsInstance(manager.top, PalaceArgenta)
            self.assertEqual(pack.quantity, 4)

    def test_palace_is_registered_for_save_and_restores_current_county_location(self):
        context = self.palace_context()
        manager = ScreenManager(self.window, context)
        self.assertIn("silver_palace", LOCATION_FACTORIES)
        with patch("screens.pygame.mixer.music"), tempfile.TemporaryDirectory() as directory:
            manager.push(PalaceArgenta(context))
            path = Path(directory) / "save.json"
            save_game(context.game_state(), path)
            restored = load_game(path)
            self.assertEqual(restored.location, "silver_palace")
            context.county_location = "guluvia"
            context.apply_game_state(restored)
            manager.replace(LOCATION_FACTORIES[restored.location](context))
            self.assertEqual(context.county_location, "silver_palace")

    def test_exhaustion_is_preserved_in_save_and_load(self):
        self.hero.add_exhaustion(2)
        state = GameState(
            self.hero, self.party, [], QuestJournal(), "county",
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            save_game(state, path)
            restored = load_game(path)

        self.assertEqual(restored.hero.exhaustion_level, 2)

    def test_legacy_save_defaults_exhaustion_to_zero(self):
        state = GameState(
            self.hero, self.party, [], QuestJournal(), "county",
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            save_game(state, path)
            data = json.loads(path.read_text(encoding="utf-8"))
            for character in data["characters"]:
                character.pop("exhaustion_level")
            path.write_text(json.dumps(data), encoding="utf-8")
            restored = load_game(path)

        self.assertEqual(restored.hero.exhaustion_level, 0)

    def test_exhaustion_death_survives_save_and_load(self):
        self.hero.add_exhaustion(5)
        state = GameState(
            self.hero, self.party, [], QuestJournal(), "county",
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            save_game(state, path)
            restored = load_game(path)

        self.assertEqual(restored.hero.exhaustion_level, 5)
        self.assertTrue(restored.hero.conditions & Condition.DEAD)


if __name__ == "__main__":
    unittest.main()
