"""Malachar's dialog, Mere temple combat.
Defeat and quit are routed by combat to the screen manager.

The synchronous Combat call takes over the window directly.
"""

from pathlib import Path

import pygame

from adapters import DialogScreen
from dialog import Choice, Dialog, DialogNode
from combat import Combat, TILE_SIZE as COMBAT_TILE_SIZE
from screens import Transition
from tilemap import TileMap
from quests import MERE_PLAZA_CLEARED_STAGE, MERE_QUEST_ID


BACKGROUND = Path(__file__).resolve().parent / "Resources" / "Background" / "MereTemple.png"
DESTROYED_BACKGROUND = BACKGROUND.with_name("MereTempleDestroyed.png")
TEMPLE_MAP = Path(__file__).resolve().parent / "MereTemple.json"

TEMPLE_INTRO = ("Ahhh, mais materiais para o meu exército! Servos, preparem esta carne para o ritual!",
                "Pelos poderes de Pelor! Destruam esse necromante e seu exército!"
               )
TEMPLE_RETURN = "Depois da terrível batalha, o templo está em ruínas, mas a atmosfera já não é tão opressiva."


def _enter_combat(dialog):
    """Run the temple combat synchronously, then set the next transition."""
    host = dialog.host
    try:
        mapa = TileMap.load(
            str(TEMPLE_MAP),
            pygame,
            tile_size=COMBAT_TILE_SIZE,
            tile_path="Resources/Tiles/Tile",
        )
    except (OSError, pygame.error, KeyError, TypeError, ValueError) as e:
        dialog.set_lines([("MereTemple", f"Erro ao carregar o mapa do templo: {e}")])
        return None

    try:
        combat = Combat(host.window, host.party, mapa, [])
    except ValueError as e:
        dialog.set_lines([("MereTemple", f"Erro ao preparar o combate: {e}")])
        return None
    result = combat.run(host)

    if result == "victory":
        host.complete_quest(MERE_QUEST_ID)
        return "temple_return"
    return None

def change_background(dialog):
    image = pygame.image.load(str(DESTROYED_BACKGROUND)).convert()
    dialog.background = pygame.transform.smoothscale(
        image, dialog.host.window.get_size()
    )


def _return_to_mere(dialog):
    from MereHaunted import build_mere_haunted_dialog
    host = dialog.host
    dialog.pending_transition = Transition.replace(
        DialogScreen(host, build_mere_haunted_dialog(host), tag="mere_haunted")
    )
    dialog.close()


def build_meretemple_dialog(host) -> Dialog:
    background = pygame.transform.smoothscale(
        pygame.image.load(str(BACKGROUND)).convert(), host.window.get_size()
    )

    nodes = [
        DialogNode(
            "temple0",
            lines=[("Malachar", TEMPLE_INTRO[0])],
            portrait=host.npc_portraits["malachar_vane"],
            auto_next="temple1",
        ),
        DialogNode(
            "temple1",
            lines=[("Malachar", TEMPLE_INTRO[1])],
            portrait=host.hero.portrait,
            choices=[Choice("Mate o necromante", target=_enter_combat)],
        ),
        DialogNode(
            "temple_return",
            lines=[("Narrador", TEMPLE_RETURN)],
            on_enter=change_background,
            choices=[
                Choice("Voltar", target=_return_to_mere),
            ],
        ),
        DialogNode(
            "temple_locked",
            lines=[(
                "Narrador",
                "O templo ainda está protegido. Primeiro, investigue a aldeia de Mere.",
            )],
            choices=[Choice("Voltar", target=None)],
        ),
    ]

    if host.quest_completed(MERE_QUEST_ID):
        start = "temple_return"
    elif host.quests.progress(MERE_QUEST_ID).stage == MERE_PLAZA_CLEARED_STAGE:
        start = "temple0"
    else:
        start = "temple_locked"
    return Dialog(nodes, start, background,
                   host=host)
