from pathlib import Path
import pygame

from dialog import Dialog, DialogNode, Choice
from store import Store

from equipment import (
    healing_potion,
    greater_healing_potion,
    superior_healing_potion,
    supreme_healing_potion,
)

BACKGROUND = (
    Path(__file__).resolve().parent
    / "Resources"
    / "Background"
    / "TemplodePelor.png"
)

PELOR_GOODS = (
    healing_potion,
    greater_healing_potion,
    superior_healing_potion,
    supreme_healing_potion,
)

def _open_shop(dialog):
    dialog.host.pelor_shop = Store(
        dialog.host.window,
        dialog.host.party,
        title="Templo de Pelor",
        greeting="Que a luz do Sol Eterno ilumine seu caminho.",
        subtitle="Poções, curas e auxílio aos necessitados.",
        categories={
            "potions": ("Poções", PELOR_GOODS),
        },
        background_path=BACKGROUND,
        allow_sell=False,
    )
    dialog.close()

def _leave(dialog):
    dialog.host.city.set_screen("plaza")
    dialog.close()


def build_pelor_dialog(host):
    def _shop(dialog):
        return _open_shop(dialog)

    nodes = [
        DialogNode(
            "menu",
            lines=[
                (
                    "Alarico",
                    "Sejam bem-vindos aventureiros. O que vocês precisam? "
                    "Curas, ressuscitar um companheiro, ou comprar algumas poções?"
                )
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
                (
                    "Alarico",
                    "Em breve poderemos oferecer curas, remoção de doenças e ressurreição."
                )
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