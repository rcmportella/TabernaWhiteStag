"""Mere village — haunted plaza combat and aftermath.

When the player travels to Mere on the county map, ``MereScreen`` (defined
in ``guluvia.py``) is entered, which auto-opens this dialog. The dialog
narrates the haunted village, runs a zombie combat, and after victory
offers the choice to rest in Guluvia or investigate the temple (future).
"""

from pathlib import Path

import pygame

from dialog import Choice, Dialog, DialogNode
from guluvia import register_dialog
from screens import Transition
from combat import Combat, TILE_SIZE as COMBAT_TILE_SIZE
from tilemap import TileMap
from monster import Zombie
from quests import MERE_QUEST_ID


BACKGROUND = Path(__file__).resolve().parent / "Resources" / "Background" / "MereHaunted.png"
MERE_PLAZA_MAP = Path(__file__).resolve().parent / "MereHaunted.json"


def build_mere_haunted_dialog(host) -> Dialog:
    background = pygame.transform.smoothscale(
        pygame.image.load(str(BACKGROUND)).convert(), host.window.get_size()
    )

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
            host.accept_quest(MERE_QUEST_ID)
            host.quests.mark_ready(MERE_QUEST_ID, "mere_plaza_cleared")
            return "plazacleared"
        return None

    # --- post-battle callbacks ------------------------------------------
    def _rest_in_guluvia(dialog):
        """Return to the county map. The player stays positioned at Mere
        (county_location remains "mere") so they can travel back to Guluvia
        or elsewhere from the map."""
        from guluvia import CountyScreen
        dialog.pending_transition = Transition.replace(CountyScreen(host))
        dialog.close()

    def _investigate_temple(dialog):
        """Future content — just show a message, stay on the node."""
        dialog.message = "O templo estará disponível futuramente."
        return None  # don't navigate — stay on plazacleared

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
            choices=[
                Choice("Descansar em Guluvia", target=_rest_in_guluvia),
                Choice("Investigar o templo", target=_investigate_temple),
            ],
        ),
    ]

    start = (
        "plazacleared"
        if host.quest_ready(MERE_QUEST_ID)
        or host.quest_completed(MERE_QUEST_ID)
        else "intro0"
    )
    return Dialog(nodes, start, background, host=host)


register_dialog("mere_haunted", build_mere_haunted_dialog)
