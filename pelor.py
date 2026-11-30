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

import dice
from dialog import Dialog, DialogNode, Choice
from effects import Condition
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

PELOR_SERVICES = {
    "raise_dead": ("Raise Dead", 100),
    "lesser_restoration": ("Lesser Restoration", 10),
    "cure_wounds": ("Cure Wounds", 5),
}

RESTORABLE_CONDITIONS = (
    Condition.BLINDED,
    Condition.DEAFENED,
    Condition.PARALYZED,
    Condition.POISONED,
)


def pelor_service_issue(party, target, service):
    """Return why a temple service cannot be provided, or None."""
    if service not in PELOR_SERVICES:
        raise ValueError(f"Unknown Pelor service: {service}")
    if target not in party.members:
        return "Esse personagem não pertence ao grupo."

    _, cost = PELOR_SERVICES[service]
    if party.total_gold() < cost:
        return f"O grupo precisa de {cost} po."

    if service == "raise_dead":
        return None if target.is_dead else "Não está morto."
    if service == "lesser_restoration":
        if target.is_dead:
            return "Mortos não podem receber Lesser Restoration."
        if not any(target.conditions & condition
                   for condition in RESTORABLE_CONDITIONS):
            return "Não possui uma condição restaurável."
        return None
    if target.is_dead:
        return "Não pode curar um morto."
    if target.current_hp >= target.max_hp:
        return "Já está com todos os pontos de vida."
    return None


def _spend_party_gold(party, cost):
    """Pay a temple service using the party's shared gold."""
    if party.total_gold() < cost:
        raise ValueError("O grupo não possui ouro suficiente.")
    remaining = cost
    for member in party.members:
        contribution = min(max(member.gold, 0), remaining)
        member.gold -= contribution
        remaining -= contribution
        if remaining == 0:
            return


def provide_pelor_service(party, target, service):
    """Provide a paid temple service and return its result message."""
    issue = pelor_service_issue(party, target, service)
    if issue:
        raise ValueError(issue)

    service_name, cost = PELOR_SERVICES[service]
    _spend_party_gold(party, cost)

    if service == "raise_dead":
        target.clear_temporary_effects()
        target.conditions = Condition.NONE
        target.current_hp = 1
        target.dying = False
        target.stable = False
        target.death_successes = 0
        target.death_failures = 0
        return (
            f"{target.name} retorna à vida com 1 ponto de vida. "
            f"({service_name}: {cost} po)"
        )

    if service == "lesser_restoration":
        restored = []
        for condition in RESTORABLE_CONDITIONS:
            if target.conditions & condition:
                target.remove_condition(condition)
                restored.append(condition.name.lower())
        names = ", ".join(restored)
        return (
            f"As condições de {target.name} foram restauradas: {names}. "
            f"({service_name}: {cost} po)"
        )

    healing = dice.d8(2, 7)
    before = target.current_hp
    target.heal(healing)
    amount = target.current_hp - before
    return (
        f"{target.name} recuperou {amount} pontos de vida. "
        f"({service_name} de nível 7, {cost} po)"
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

    def _provide_service(dialog, member, service):
        message = provide_pelor_service(host.party, member, service)
        dialog.nodes["service_result"].lines = [("Alarico", message)]
        dialog._goto("service_result")

    def _populate_service_choices(dialog):
        service = dialog.current.id
        choices = []
        for member in host.party.members:
            issue = pelor_service_issue(host.party, member, service)
            choices.append(Choice(
                member.name,
                target=(
                    lambda current, selected=member, chosen=service:
                    _provide_service(current, selected, chosen)
                ),
                enabled=issue is None,
                hint=issue or "",
            ))
        choices.append(Choice("Voltar aos serviços", target="services"))
        dialog.current.choices = choices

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
                 "Por uma contribuição ao templo, posso curar ferimentos, "
                 "restaurar condições ou devolver alguém à vida.")
            ],
            choices=[
                Choice("Raise Dead — 100 po", target="raise_dead"),
                Choice("Lesser Restoration — 10 po", target="lesser_restoration"),
                Choice("Cure Wounds — 5 po (conjurador de nível 7)",
                       target="cure_wounds"),
                Choice("Voltar", target="menu"),
                Choice("Até logo", target=_leave),
            ],
        ),
        DialogNode(
            "raise_dead",
            lines=[("Alarico", "Quem deve retornar à vida por 100 po?")],
            on_enter=_populate_service_choices,
        ),
        DialogNode(
            "lesser_restoration",
            lines=[(
                "Alarico",
                "Quem deseja receber a bênção restauradora por 10 po?",
            )],
            on_enter=_populate_service_choices,
        ),
        DialogNode(
            "cure_wounds",
            lines=[(
                "Alarico",
                "Por 5 po, posso curar 2d8 + 7 pontos de vida de um membro.",
            )],
            on_enter=_populate_service_choices,
        ),
        DialogNode(
            "service_result",
            lines=[],
            choices=[
                Choice("Outro serviço", target="services"),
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
