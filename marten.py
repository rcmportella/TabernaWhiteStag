"""Marten's dialog, basement combat, and shop.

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
from equipment import ring_of_protection, ring_of_protection_plus_two, ring_of_protection_plus_three, spellbook, writing_kit, enhanced_writing_kit, scroll_of_magic_missile, scroll_of_burning_hands
from items import COMPONENT_FACTORIES
from store import Store
from combat import Combat, TILE_SIZE as COMBAT_TILE_SIZE
from tilemap import TileMap
from monster import Quasit
from quests import MARTEN_QUEST_ID
from screens import Transition
from guluvia import register_dialog


BACKGROUND = Path(__file__).resolve().parent / "Resources" / "Background" / "LojadoMarten.png"
BASEMENT_MAP = Path(__file__).resolve().parent / "MartenCellar.json"

MARTEN_QUEST = "marten_magic_items"
MARTEN_INTRO = ("Ora se não são os novos aventureiros que chegaram em Guluvia! O que posso fazer por vocês?",
                "Muito bem, de fato, eu perdi um anel importante no meu porão, e os meus assistentes estão fora. Será que poderiam me ajudar a achá-lo? Darei 100 moedas de ouro como recompensa.",
                "Ótimo, o porão está logo ali. Boa sorte na busca pelo anel!",
                "Que pena que não possam me ajudar. Quando quiserem tentar novamente, estarei aqui.",
)
MARTEN_RETURN_GOODS = (
    "Conseguiram encontrar o anel! Aqui está a sua recompensa.",
    "Você poderia ter nos avisado que tinham criaturas perigosas no porão!",
    "Ora, eu pensei que aventureiros como vocês sabiam que itens mágicos atraem perigos! Mas vocês conseguiram lidar com isso, pelo menos.",
)
MARTEN_RETURN = "Ahh, meus aventureiros favoritos! Se tiverem itens mágicos com vocês, eu pago bem por eles."

MARTEN_GOODS = (ring_of_protection, ring_of_protection_plus_two, ring_of_protection_plus_three, spellbook, writing_kit, enhanced_writing_kit, scroll_of_magic_missile, scroll_of_burning_hands)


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
        title="Marten, o Cinta-Dourada",
        greeting="Compro e vendo itens mágicos!",
        subtitle="Pergaminhos, varinhas e outros itens mágicos.",
        categories={"magical": ("Mercadorias", MARTEN_GOODS),
                    "components": ("Componentes", COMPONENT_FACTORIES),},
        background_path=BACKGROUND,
    )
    _set(dialog, Transition.replace(StoreScreen(host, store, tag="marten_shop")))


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
        dialog.set_lines([("Marten", f"Erro ao carregar o porão: {e}")])
        return None

    combat = Combat(host.window, host.party, mapa, [Quasit() for _ in range(3)])
    result = combat.run()

    if result == "victory":
        host.hero.add_gold(100)  # Assuming the reward is 100 gold
        host.complete_quest(MARTEN_QUEST_ID)
        return "cellar_cleared"
    # defeat or quit — signal end-of-game and close the dialog.
    host.game_over = True
    _set(dialog, Transition.quit())
    return None


def build_marten_dialog(host) -> Dialog:
    background = pygame.transform.smoothscale(
        pygame.image.load(str(BACKGROUND)).convert(), host.window.get_size()
    )

    def _accept(_dialog):
        host.accept_quest(MARTEN_QUEST_ID)
        host.quests.advance(MARTEN_QUEST_ID, "awaiting_cellar")
        return "intro2"

    nodes = [
        DialogNode(
            "intro0",
            lines=[("Marten", MARTEN_INTRO[0])],
            choices=[
                Choice("Podemos ajudar em algo?", target="intro1"),
                Choice("Loja", target=_enter_shop),
            ],
        ),
        DialogNode(
            "intro1",
            lines=[("Marten", MARTEN_INTRO[1])],
            choices=[
                Choice("Claro que sim.", target=_accept),
                Choice("Infelizmente estamos ocupados agora", target="refused"),
            ],
        ),
        DialogNode(
            "intro2",
            lines=[("Marten", MARTEN_INTRO[2])],
            choices=[
                Choice("Claro, vamos lá", target=_enter_basement),
            ],
        ),
        DialogNode(
            "refused",
            lines=[("Marten", MARTEN_INTRO[3])],
            choices=[Choice("Sair", target=None)],
        ),
        DialogNode(
            "cellar_cleared",
            lines=[("Marten", MARTEN_RETURN_GOODS[0])],
            auto_next="return1"
        ),
        DialogNode(
            "return1",
            lines=[(host.hero.name, MARTEN_RETURN_GOODS[1])],
            portrait=host.hero.portrait,
            auto_next="return2"
        ),
        DialogNode(
            "return2",
            lines=[("Marten", MARTEN_RETURN_GOODS[2])],
            portrait=host.npc_portraits["Marten"],
            choices=[
                Choice("Loja", target=_enter_shop),
                Choice("Até logo", target=None),
            ],
        ),
        DialogNode(
            "menu",
            lines=[("Marten", MARTEN_RETURN)],
            choices=[
                Choice("Loja", target=_enter_shop),
                Choice("Até logo", target=None),
            ],
        ),
    ]

    if host.quest_completed(MARTEN_QUEST_ID):
        start = "menu"
    else:
        start = "intro0"
    return Dialog(nodes, start, background,
                  default_portrait=host.npc_portraits["Marten"], host=host)


register_dialog("marten", build_marten_dialog)
