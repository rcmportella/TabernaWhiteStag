"""Grick's dialog, Grick combat.
    Same migration pattern as ``edrick.py`` and ``pelor.py``:
  - ``host.city.set_screen("plaza")``  →  ``dialog.pending_transition =   - ``host.game_over = True``            →  ``ctx.game_over = True`` + ``Transition.quit()``

The synchronous Combat call (``combat.run()``) is unchanged — it takes over
the window directly. When it returns, we set the appropriate transition on
the dialog and close it; the DialogScreen adapter propagates the transition
to the manager.
"""

from pathlib import Path

import pygame

from dialog import Choice, Dialog, DialogNode
from combat import Combat, TILE_SIZE as COMBAT_TILE_SIZE
from tilemap import TileMap
from monster import  GoblinArcher, GoblinWarrior
from quests import GRICK_QUEST_ID
from screens import Transition
from guluvia import register_dialog


BACKGROUND = Path(__file__).resolve().parent / "Resources" / "Background" / "CasadoGrick.png"
GRICK_MAP = Path(__file__).resolve().parent / "GrickSurprise.json"

GRICK_QUEST_ID = "grick_surprise"
GRICK_INTRO = ("Você bate a porta e quem abre é uma figura estranha, um velho enrugado com orelhas pontudas, e unhas longas e sujas.",
               "Ahh, meu bom jjjovem, entre e tttome uma xxxicinha de chá!",
               "A voz dele é rouca e tem um sotaque estranho, e você sente um arrepio na espinha. Ao chegar ao centro da sala, percebe que os móveis estão cobertos de poeira e teias de aranha, e há um cheiro forte de fezes e urina no ar.",
               "Sente-se à vvvontade e deixe suas arrrrmas na entrada. Relaxxxx e aproveite o chá."
               )
GRICK_RETURN = "A casa está vazia. Nenhum sinal do velho Grick. O que será que os goblins fizeram com ele?"


def _set(dialog, transition):
    """Stash the transition on the dialog and close it."""
    dialog.pending_transition = transition
    dialog.close()



def _enter_combat(dialog):
    """Run the basement combat synchronously, then set the next transition."""
    host = dialog.host
    try:
        mapa = TileMap.load(
            str(GRICK_MAP),
            pygame,
            tile_size=COMBAT_TILE_SIZE,
            tile_path="Resources/Tiles/Tile",
        )
    except Exception as e:
        dialog.set_lines([("Edrick", f"Erro ao carregar o porão: {e}")])
        return None

    monsters = ([GoblinWarrior() for _ in range(2)]
        + [GoblinArcher() for _ in range(4)])

    combat = Combat(host.window, host.party, mapa, monsters)
    result = combat.run()

    if result == "victory":
        host.complete_quest(GRICK_QUEST_ID)
        return "house_empty"
    # defeat or quit — signal end-of-game and close the dialog.
    host.game_over = True
    _set(dialog, Transition.quit())
    return None

def _relax(dialog):
    """Handle the player choosing to relax and leave their weapons."""
    host = dialog.host
    for character in host.party.members:
        character.unequip_weapon()
        character.unequip_shield()
    try:
        mapa = TileMap.load(
            str(GRICK_MAP),
            pygame,
            tile_size=COMBAT_TILE_SIZE,
            tile_path="Resources/Tiles/Tile",
        )
    except Exception as e:
        dialog.set_lines([("Edrick", f"Erro ao carregar o porão: {e}")])
        return None

    monsters = ([GoblinWarrior() for _ in range(2)]
        + [GoblinArcher() for _ in range(4)])

    combat = Combat(host.window, host.party, mapa, monsters)
    result = combat.run()

    if result == "victory":
        host.complete_quest(GRICK_QUEST_ID)
        return "house_empty"
    # defeat or quit — signal end-of-game and close the dialog.
    host.game_over = True
    _set(dialog, Transition.quit())
    return None

def change_background(dialog):
    image = pygame.image.load(
        str(BACKGROUND.parent  / "CasadoGrickVazia.png")
    ).convert()
    dialog.background = image


def build_grick_dialog(host) -> Dialog:
    background = pygame.transform.smoothscale(
        pygame.image.load(str(BACKGROUND)).convert(), host.window.get_size()
    )

    nodes = [
        DialogNode(
            "grick0",
            lines=[("Narrador", GRICK_INTRO[0])],
            auto_next="grick1",
        ),
        DialogNode(
            "grick1",
            lines=[("Grick", GRICK_INTRO[1])],
            portrait=host.npc_portraits["Grick"],
            auto_next="grick2",
        ),
        DialogNode(
            "grick2",
            lines=[("Narrador", GRICK_INTRO[2])],
            auto_next="grick3",
        ),
        DialogNode(
            "grick3",
            lines=[("Grick", GRICK_INTRO[3])],
            portrait=host.npc_portraits["Grick"],
            choices=[
                Choice("Rapazes, deixem suas armas na entrada.", target="grick4"),
                Choice("O que está havendo aqui? Quem é você?", target="grick5"),
            ],
        ),
        DialogNode(
            "grick4",
            lines=[("Grick", "Hahahaha, matem esses idiotas!")],
            portrait=host.npc_portraits["Grick"],
            choices=[
                Choice("Defenda-se", target=_relax),
            ],
        ),
        DialogNode(
            "grick5",
            lines=[("Grick", "MMMMalditos. Matem esses idiotas!")],
            portrait=host.npc_portraits["Grick"],
            choices=[Choice("Defenda-se", target=_enter_combat),
            ],
        ),
        DialogNode(
            "house_empty",
            lines=[("Grick", GRICK_RETURN)],
            on_enter=change_background,
            choices=[
                Choice("Voltar", target=None),
            ],
        ),
    ]

    host.accept_quest(GRICK_QUEST_ID)

    if host.quest_completed(GRICK_QUEST_ID):
        start = "house_empty"
    else:
        start = "grick0"
    return Dialog(nodes, start, background,
                   host=host)


register_dialog("grick", build_grick_dialog)
