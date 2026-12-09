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

import editor
from character import Character
from combat import Combat
from monster import GiantRat, GoblinArcher, GoblinWarrior
from party import Party
from tilemap import TileMap


def click(pos):
    return pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos)


def key(value):
    return pygame.event.Event(pygame.KEYDOWN, key=value, unicode="")


class MapEncounterTests(unittest.TestCase):
    def setUp(self):
        pygame.init()
        self.window = pygame.display.set_mode((800, 600))

    def tearDown(self):
        pygame.quit()

    def test_map_monsters_override_encounter_at_selected_positions(self):
        tilemap = TileMap(cols=8, rows=8)
        tilemap.add_monster_position(4, 2, "goblin_warrior")
        tilemap.add_monster_position(7, 3, "goblin_archer")
        tilemap.add_monster_position(5, 3, "goblin_archer")
        restored = TileMap()
        restored.from_dict(tilemap.to_dict())

        with patch.object(Combat, "_roll_initiative"):
            combat = Combat(self.window, Party(Character("Herói")), restored, [GiantRat()])
        enemies = [c for c in combat.combatants if not c.is_player]
        self.assertEqual(
            {(type(c.entity), c.x, c.y) for c in enemies},
            {(GoblinWarrior, 4, 2), (GoblinArcher, 7, 3), (GoblinArcher, 5, 3)},
        )
        self.assertIsNot(enemies[1].entity, enemies[2].entity)

    def test_legacy_encounter_and_invalid_map_types(self):
        tilemap = TileMap(cols=8, rows=8)
        tilemap.from_dict({
            "cols": 8, "rows": 8, "data": [-1] * 64,
            "monster_positions": [[4, 2], [5, 2]],
        })
        fallback = GiantRat()
        with patch.object(Combat, "_roll_initiative"):
            combat = Combat(self.window, Party(Character("Herói")), tilemap, [fallback])
        enemy = next(c for c in combat.combatants if not c.is_player)
        self.assertIs(enemy.entity, fallback)
        self.assertEqual((enemy.x, enemy.y), (4, 2))
        tilemap.add_monster_position(4, 2, "goblin")
        with self.assertRaisesRegex(ValueError, "cada posição"):
            Combat(self.window, Party(Character("Herói")), tilemap, [])
        tilemap.add_monster_position(5, 2, "invalid")
        with self.assertRaisesRegex(ValueError, "desconhecido"):
            Combat(self.window, Party(Character("Herói")), tilemap, [])

    def test_assignments_removed_with_position_and_resize(self):
        tilemap = TileMap(cols=5, rows=5)
        tilemap.add_monster_position(1, 1, "goblin")
        tilemap.add_monster_position(4, 4, "orc")
        tilemap.remove_entity_at(1, 1)
        self.assertNotIn((1, 1), tilemap.monster_types)
        tilemap.resize(3, 3)
        self.assertEqual(tilemap.monster_positions, [])
        self.assertEqual(tilemap.monster_types, {})

    def test_editor_selects_replaces_and_saves_monsters(self):
        first = (editor.PALETTE_WIDTH + 16, editor.HEADER_H + 16)
        second = (first[0] + editor.TILE_SIZE, first[1])
        choices = sorted({cls: name for name, cls in reversed(
            list(editor.MONSTER_TYPES.items()))}.values())

        def palette(kind):
            return (10, editor.HEADER_H + choices.index(kind) * 32 + 10)

        batches = [
            [key(pygame.K_4), click(palette("goblin_archer")), click(first),
             click(palette("goblin_warrior")), click(second), click(first)],
            [key(pygame.K_g)],
            [pygame.event.Event(pygame.QUIT)],
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "battle.json"
            with patch.object(pygame.event, "get", side_effect=batches), \
                    patch.object(editor, "ask_save_path", return_value=str(path)):
                editor.main()
            saved = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(saved["monster_positions"], [[0, 0], [1, 0]])
        self.assertEqual(saved["monster_types"],
                         {"0,0": "goblin_warrior", "1,0": "goblin_warrior"})

    def test_editor_rejects_partial_legacy_encounter_until_completed(self):
        old_map = TileMap(cols=3, rows=3)
        old_map.add_monster_position(0, 0)
        old_map.add_monster_position(1, 0)
        first = (editor.PALETTE_WIDTH + 16, editor.HEADER_H + 16)
        second = (first[0] + editor.TILE_SIZE, first[1])
        batches = [
            [key(pygame.K_l), key(pygame.K_4), click(first), key(pygame.K_F5)],
            [click(second), key(pygame.K_F5)],
            [pygame.event.Event(pygame.QUIT)],
        ]
        with patch.object(pygame.event, "get", side_effect=batches), \
                patch.object(editor, "ask_open_path", return_value="old.json"), \
                patch.object(editor.TileMap, "load", return_value=old_map), \
                patch.object(editor.TileMap, "save", autospec=True) as save, \
                patch.object(editor, "_tk_root"), \
                patch.object(editor.messagebox, "showerror") as error:
            editor.main()
        error.assert_called_once()
        save.assert_called_once()
        self.assertEqual(len(save.call_args.args[0].monster_types), 2)


if __name__ == "__main__":
    unittest.main()
