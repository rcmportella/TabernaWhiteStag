"""Mere village — haunted plaza combat and aftermath.

When the player travels to Mere on the county map, ``MereScreen`` (defined
in ``guluvia.py``) is entered, which auto-opens this dialog. The dialog
narrates the haunted village, runs a zombie combat, and after victory
offers the choice to return to the county map or enter the temple. After the
temple is cleared, the village offers a way back to the county map.
"""

from pathlib import Path

import pygame

from dialog import Choice, Dialog, DialogNode
from screens import Transition
from combat import Combat, TILE_SIZE as COMBAT_TILE_SIZE
from tilemap import TileMap
from monster import Zombie
from quests import MERE_PLAZA_CLEARED_STAGE, MERE_QUEST_ID, mere_plaza_cleared


BACKGROUND = Path(__file__).resolve().parent / "Resources" / "Background" / "MereHaunted.png"
DESTROYED_BACKGROUND = BACKGROUND.with_name("MereDestroyed.png")
MERE_PLAZA_MAP = Path(__file__).resolve().parent / "MereHaunted.json"


def build_mere_haunted_dialog(host) -> Dialog:
    def _background(path):
        return pygame.transform.smoothscale(
            pygame.image.load(str(path)).convert(), host.window.get_size()
        )

    def _show_destroyed_background(dialog):
        dialog.background = _background(DESTROYED_BACKGROUND)

    # --- combat callback ------------------------------------------------
    def _enter_zombie_battle(dialog):
        try:
            mapa = TileMap.load(
                str(MERE_PLAZA_MAP),
                pygame,
                tile_size=COMBAT_TILE_SIZE,
                tile_path="Resources/Tiles/Tile",
            )
        except Exception as e:
            dialog.set_lines([("Narrador", f"Erro ao carregar a batalha: {e}")])
            return None

        try:
            combat = Combat(host.window, host.party, mapa, [Zombie() for _ in range(10)])
        except ValueError as e:
            dialog.set_lines([("Narrador", f"Erro ao preparar o combate: {e}")])
            return None
        result = combat.run(host)

        if result == "victory":
            host.quests.advance(MERE_QUEST_ID, MERE_PLAZA_CLEARED_STAGE)
            return "plazacleared"
        return None

    # --- post-battle callbacks ------------------------------------------
    def _return_to_county(dialog):
        from guluvia import _leave_mere
        dialog.pending_transition = _leave_mere(host, from_dialog=True)
        dialog.close()

    def _investigate_temple(dialog):
        from adapters import DialogScreen
        from meretemple import build_meretemple_dialog
        temple = build_meretemple_dialog(host)
        dialog.pending_transition = Transition.replace(
            DialogScreen(host, temple, tag="meretemple")
        )
        dialog.close()

    # --- nodes -----------------------------------------------------------
    # Use f-string for the hero's battle cry so {name} is substituted.
    hero_battle_cry = (
        f"Às armas!, grita {host.hero.name}, vários vultos surgem de lugares "
        f"escuros e dão gritos guturais e avançam em direção aos heróis."
    )

    nodes = [
        DialogNode(
            "intro0",
            lines=[("Narrador",
                    "A aldeia de Mere parece completamente deserta e assombrada.")],
            auto_next="intro1",
        ),
        DialogNode(
            "intro1",
            lines=[(host.hero.name, "Vamos investigar o que está acontecendo.")],
            portrait=host.hero.portrait,
            auto_next="intro2",
        ),
        DialogNode(
            "intro2",
            lines=[("Narrador",
                    "Quando os heróis chegam ao centro da aldeia, percebem "
                    "que algo está errado.")],
            auto_next="intro3",
        ),
        DialogNode(
            "intro3",
            lines=[(host.hero.name, hero_battle_cry)],
            portrait=host.hero.portrait,
            choices=[Choice("Derrote os zumbis", target=_enter_zombie_battle)],
        ),
        DialogNode(
            "plazacleared",
            lines=[(host.hero.name,
                    "Parece que esse foi o fim dos moradores da aldeia. Foram "
                    "transformados em zumbis. Pelo aspecto do templo local, "
                    "parece que ali está a fonte dos problemas. O que fazemos agora?")],
            on_enter=_show_destroyed_background,
            choices=[
                Choice("Investigar o templo", target=_investigate_temple),
                Choice("Voltar ao mapa do condado", target=_return_to_county),
            ],
        ),
        DialogNode(
            "questcompleted",
            lines=[("Narrador",
                    "Malachar foi derrotado e a ameaça sobre Mere chegou ao fim. "
                    "A aldeia está em ruínas, mas vocês podem seguir viagem.")],
            on_enter=_show_destroyed_background,
            choices=[
                Choice("Voltar ao mapa do condado", target=_return_to_county),
                Choice("Explorar Mere", target=None),
            ],
        ),
    ]

    if host.quest_completed(MERE_QUEST_ID):
        start = "questcompleted"
    else:
        start = "plazacleared" if mere_plaza_cleared(host.quests) else "intro0"
    return Dialog(nodes, start, _background(BACKGROUND), host=host)
