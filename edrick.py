"""Edrick's dialog, basement combat, and shop.

Same migration pattern as ``castle.py`` and ``pelor.py``:
  - ``host.city.set_screen("plaza")``  →  ``dialog.pending_transition = Transition.pop_to("plaza")``
  - ``host.X_shop = Store(...)``         →  ``dialog.pending_transition = Transition.replace(StoreScreen(store))``
  - ``host.game_over = True``            →  ``ctx.game_over = True`` + ``Transition.quit()``

The synchronous Combat call (``combat.run()``) is unchanged — it takes over
the window directly. When it returns, we set the appropriate transition on
the dialog and close it; the DialogScreen adapter propagates the transition
to the manager.
"""

from pathlib import Path

import pygame

from dialog import Choice, Dialog, DialogNode
from equipment import torch, shovel, crowbar, rope, lantern
from store import Store
from combat import Combat, TILE_SIZE as COMBAT_TILE_SIZE
from tilemap import TileMap
from monster import GiantRat
from quests import EDRICK_QUEST_ID
from screens import Transition
from guluvia import register_dialog


BACKGROUND = Path(__file__).resolve().parent / "Resources" / "Background" / "LojadoEdrick.png"
BASEMENT_MAP = Path(__file__).resolve().parent / "edrickcellar.json"

EDRICK_QUEST = "edrick_cellar"
EDRICK_INTRO = ("É você que Theron enviou para me ajudar a resolver um probleminha?",)
EDRICK_MISSION_BRIEFING = (
    "Ótimo, isto será fácil para você e seus companheiros. A última carga que "
    "recebi, parece que estava infestada de ratos, mas não quaisquer ratos, ratos "
    "gigantescos que tomaram meu porão e estão impedindo de eu acessar minhas "
    "mercadorias. Por favor, resolvam este problema para mim e terão um desconto "
    "nas minhas mercadorias daqui por diante."
)
EDRICK_REFUSED = (
    "Então você terá que esperar, pois não estou conseguindo acessar meu inventário. "
    "Volte mais tarde."
)
EDRICK_RETURN_GOODS = (
    "Graças a você, meus ratos se foram e posso acessar minhas mercadorias novamente!",
)
EDRICK_RETURN = "De volta à minha loja? O que precisa?"

EDRICK_GOODS = (torch, shovel, crowbar, rope, lantern)


def _set(dialog, transition):
    """Stash the transition on the dialog and close it."""
    dialog.pending_transition = transition
    dialog.close()


def _enter_shop(dialog):
    """Build a Store and ask the manager to replace the dialog with it."""
    from adapters import StoreScreen
    host = dialog.host
    store = Store(
        host.window,
        host.party,
        title="Edrick, o Compra-Tudo",
        greeting="Tenho tudo o que um aventureiro precisa para sobreviver!",
        subtitle="Tochas, cordas, ferramentas e lanternas — o básico bem feito.",
        categories={
            "general": ("Mercadorias", EDRICK_GOODS),
        },
        background_path=BACKGROUND,
    )
    _set(dialog, Transition.replace(StoreScreen(host, store, tag="edrick_shop")))


def _enter_basement(dialog):
    """Run the basement combat synchronously, then set the next transition."""
    host = dialog.host
    try:
        mapa = TileMap.load(
            str(BASEMENT_MAP),
            pygame,
            tile_size=COMBAT_TILE_SIZE,
            tile_path="Resources/Tiles/Tile",
        )
    except Exception as e:
        dialog.set_lines([("Edrick", f"Erro ao carregar o porão: {e}")])
        return None

    combat = Combat(host.window, host.party, mapa, [GiantRat() for _ in range(8)])
    result = combat.run()

    if result == "victory":
        host.complete_quest(EDRICK_QUEST_ID)
        return "cellar_cleared"
    # defeat or quit — signal end-of-game and close the dialog.
    host.game_over = True
    _set(dialog, Transition.quit())
    return None


def build_edrick_dialog(host) -> Dialog:
    background = pygame.transform.smoothscale(
        pygame.image.load(str(BACKGROUND)).convert(), host.window.get_size()
    )

    def _accept(_dialog):
        host.accept_quest(EDRICK_QUEST_ID)
        host.quests.advance(EDRICK_QUEST_ID, "awaiting_cellar")
        return "to_shop"

    nodes = [
        DialogNode(
            "intro0",
            lines=[("Edrick", EDRICK_INTRO[0])],
            choices=[
                Choice("Sim, sou eu. Qual o seu problema?", target=_accept),
                Choice("Não, eu apenas vim aqui comprar equipamentos", target="refused"),
            ],
        ),
        DialogNode(
            "refused",
            lines=[("Edrick", EDRICK_REFUSED)],
            choices=[Choice("Sair", target=None)],
        ),
        DialogNode(
            "to_shop",
            lines=[("Edrick", EDRICK_MISSION_BRIEFING)],
            choices=[
                Choice("Descer ao porão", target=_enter_basement),
                Choice("Sair", target=None),
            ],
        ),
        DialogNode(
            "cellar_cleared",
            lines=[("Edrick", EDRICK_RETURN_GOODS[0])],
            choices=[
                Choice("Ver mercadorias", target=_enter_shop),
                Choice("Sair", target=None),
            ],
        ),
        DialogNode(
            "basement",
            lines=[("Edrick", "A porta range... algo se move lá embaixo. (em breve)")],
            choices=[Choice("Voltar", target="to_shop")],
        ),
        DialogNode(
            "menu",
            lines=[("Edrick", EDRICK_RETURN)],
            choices=[
                Choice("Ver mercadorias", target=_enter_shop),
                Choice("Até logo", target=None),
            ],
        ),
    ]

    if host.quest_completed(EDRICK_QUEST_ID):
        start = "menu"
    elif (
        host.quest_active(EDRICK_QUEST_ID)
        and host.quests.progress(EDRICK_QUEST_ID).stage
    ):
        start = "to_shop"
    else:
        start = "intro0"
    return Dialog(nodes, start, background,
                  default_portrait=host.npc_portraits["Edrick"], host=host)


register_dialog("edrick", build_edrick_dialog)
