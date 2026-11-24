"""Pelor temple dialog and shop.

Same migration pattern as ``castle.py``: callbacks set
``dialog.pending_transition`` to a ``Transition`` and call ``dialog.close()``.
The ``DialogScreen`` adapter propagates the transition to the manager.

``_open_shop`` builds a ``StoreScreen`` (which wraps the existing ``Store``
class unchanged) and asks the manager to replace the dialog with it. When the
player clicks "exit" in the store, ``StoreScreen`` returns ``Transition.pop``
and the player ends up back on the plaza map underneath.
"""

from pathlib import Path

import pygame

from dialog import Dialog, DialogNode, Choice
from store import Store
from screens import Transition
from guluvia import register_dialog


BACKGROUND = (
    Path(__file__).resolve().parent
    / "Resources"
    / "Background"
    / "TemplodePelor.png"
)

PELOR_GOODS = (
    "healing_potion",
    "greater_healing_potion",
    "superior_healing_potion",
    "supreme_healing_potion",
)


def _open_shop(dialog):
    from adapters import StoreScreen
    from equipment import (
        healing_potion, greater_healing_potion,
        superior_healing_potion, supreme_healing_potion,
    )
    host = dialog.host
    store = Store(
        host.window,
        host.party,
        title="Templo de Pelor",
        greeting="Que a luz do Sol Eterno ilumine seu caminho.",
        subtitle="Poções, curas e auxílio aos necessitados.",
        categories={
            "potions": ("Poções", (
                healing_potion, greater_healing_potion,
                superior_healing_potion, supreme_healing_potion,
            )),
        },
        background_path=BACKGROUND,
        allow_sell=False,
    )
    dialog.pending_transition = Transition.replace(StoreScreen(host, store, tag="pelor_shop"))
    dialog.close()


def _leave(dialog):
    """Close the dialog; returns to the plaza underneath automatically."""
    dialog.close()


def build_pelor_dialog(host) -> Dialog:
    def _shop(dialog):
        return _open_shop(dialog)

    nodes = [
        DialogNode(
            "menu",
            lines=[
                ("Alarico",
                 "Sejam bem-vindos aventureiros. O que vocês precisam? "
                 "Curas, ressuscitar um companheiro, ou comprar algumas poções?")
            ],
            choices=[
                Choice("Serviços", target="services"),
                Choice("Loja", target=_shop),
                Choice("Até logo", target=_leave),
            ],
        ),
        DialogNode(
            "services",
            lines=[
                ("Alarico",
                 "Em breve poderemos oferecer curas, remoção de doenças e ressurreição.")
            ],
            choices=[
                Choice("Voltar", target="menu"),
                Choice("Até logo", target=_leave),
            ],
        ),
    ]

    return Dialog(
        nodes,
        "menu",
        pygame.transform.smoothscale(
            pygame.image.load(str(BACKGROUND)).convert(),
            host.window.get_size(),
        ),
        default_portrait=host.npc_portraits["Alarico"],
        host=host,
    )


register_dialog("pelor", build_pelor_dialog)
