"""Castle dialog with the Baroness D'Hmiss.

Refactored: the dialog callbacks no longer reach into ``host.city`` to set
the screen. Instead, they set ``dialog.pending_transition`` to a ``Transition``
and call ``dialog.close()``. The ``DialogScreen`` adapter (in ``adapters.py``)
reads ``pending_transition`` after the dialog closes and propagates it to the
``ScreenManager``, which performs the actual stack mutation.

This is the only change needed to migrate a dialog file:
  - ``host.city.set_screen("plaza")``  →  ``dialog.pending_transition = Transition.pop_to("plaza")``
  - ``host.X_shop = Store(...)``         →  ``dialog.pending_transition = Transition.replace(StoreScreen(store))``
  - ``host.game_over = True``            →  ``ctx.game_over = True`` + ``Transition.quit()``

Everything else (dialog nodes, lines, choices, quest flags) is unchanged.
"""

from pathlib import Path

import pygame

from dialog import Dialog, DialogNode, Choice
from quests import (
    MERE_INVESTIGATE_STAGE, MERE_PLAZA_CLEARED_STAGE, MERE_QUEST_ID, PALACE_QUEST_ID,
)
from screens import Transition


BACKGROUND = (
    Path(__file__).resolve().parent
    / "Resources"
    / "Background"
    / "CastleGuluvia.png"
)

MERE_QUEST = MERE_QUEST_ID

BARONESA_DHMISS_INTRO = (
    "Muito bem, eu suponho que vocês estão em busca de trabalho. Eu tenho algumas tarefas que podem interessar a vocês.",
    "Minha Senhora, eu e meus companheiros estamos à disposição.",
    "Muito bem, então vamos discutir os detalhes das tarefas. Algumas semanas atrás perdemos contato com uma de nossas aldeias. Enviei alguns mercenários para investigar, mas não obtive notícias deles desde então. Então preciso que vocês investiguem o que aconteceu.",
    "Entendido, minha Senhora. Se não for insolente perguntar, qual é o pagamento por esta tarefa?",
    "O pagamento será feito assim que a tarefa for concluída com sucesso. A quantia será justa e proporcional ao risco envolvido. A aldeia se chama Mere e fica ao norte a um dia de viagem daqui.",
    "Entendido, minha Senhora. Partiremos imediatamente para Mere."
)

BARONESA_DHMISS_PALACE = (
    "Descobriram o que aconteceu na aldeia de Mere?",
    "Sim, minha Senhora. Um necromante estava envolvido. Conseguimos lidar com ele e agora a aldeia está segura, mas todos os aldeões foram mortos.",
    "Lamentável. Enviarei mais colonos para Mere assim que possível. Espero que o necromante tenha tido uma morte bem dolorosa. Aqui está a sua recompensa.",
    "Agradeço, minha Senhora. Se tiver algo mais que precise de mim, estamos a sua disposição.",
    "De fato eu tenho. Vocês provaram ser capazes e podem ser úteis ao baronato. Como sabem, muitos anos atrás a minha ancestral, Lady Argenta, tinha um grande castelo ao norte, que foi abandonado após uma série de tragédias. Gostaria que investigassem o local e vejam se recuperam o Cetro de Prata que ainda deve estar por lá. Agora já aviso que é um local perigoso e muitos outros aventureiros já perderam a vida tentando explorá-lo. Esse cetro é de grande importância para o baronato e sua recuperação será muito valorizada e recompensada.",
    "Então os rumores de que há grandes tesouros no Castelo de Prata são verdadeiros. Investigaremos o castelo e tentaremos recuperar o Cetro de Prata.",
    "Fico satisfeita em ouvir isso. Podem ficar com qualquer tesouro que encontrarem no castelo. Só me interessa o Cetro de Prata. E eu saberei se tentarem me enganar.",
    "Entendido, minha Senhora. Partiremos imediatamente para o Castelo de Prata."
)


# --- transition helpers ----------------------------------------------------
# The dialog is pushed on top of the plaza (or outside map) by the hotspot.
# When it closes, ``DialogScreen`` pops itself automatically, returning to
# the screen underneath. So ``_leave`` only needs to mutate game state and
# call ``dialog.close()`` — no explicit transition needed.
#
# Quest transitions are recorded in the shared quest journal.

def _accept_mere_quest(host):
    host.accept_quest(MERE_QUEST_ID)
    progress = host.quests.progress(MERE_QUEST_ID)
    if not progress.stage and host.quest_active(MERE_QUEST_ID):
        host.quests.advance(MERE_QUEST_ID, MERE_INVESTIGATE_STAGE)


def _accept_mere(dialog):
    _accept_mere_quest(dialog.host)
    return "Mere01_1"


def _leave(dialog):
    """Accept the Mere quest and close (returns to the screen underneath)."""
    _accept_mere_quest(dialog.host)
    dialog.close()

def _leave_in_shame(dialog):
    if dialog.host.quest_active(MERE_QUEST_ID):
        dialog.host.quests.abandon(MERE_QUEST_ID)
    dialog.close()


def _leave_to_the_palace(dialog):
    """Reward for completing the Mere quest; accept the Palace quest; close."""
    host = dialog.host
    host.hero.add_gold(1000)
    host.complete_quest(MERE_QUEST_ID, "reported_to_baroness")
    host.accept_quest(PALACE_QUEST_ID)
    host.quests.advance(PALACE_QUEST_ID, "investigate_silver_palace")
    dialog.close()


def _leave_to_the_palace_unfinished(dialog):
    dialog.close()


def _leave_to_the_palace_finished(dialog):
    # FIM DE JOGO? — reward and close for now. To end the game instead:
    #   dialog.pending_transition = Transition.quit()
    host = dialog.host
    host.hero.add_gold(1000)
    host.complete_quest(PALACE_QUEST_ID)
    dialog.close()


# --- dialog builder --------------------------------------------------------
def build_castle_dialog(host) -> Dialog:
    if host.hero.level < 2:
        baroness_line = ("Que grupo patético! Se vocês estão pensando em me impressionar, vão ter que tentar muito mais. Os últimos que enviei para Mere não voltaram, imaginem um bando de fracotes como vocês. Voltem quando forem mais fortes.")
    else:
        baroness_line = ("Ah, vejo que vocês estão mais preparados agora. Talvez possam ser úteis em Mere.")
    nodes = [
        DialogNode("Mere01",
            lines=[("Baronesa DHmiss", baroness_line)],
            portrait=host.npc_portraits["BaronesaDHmiss"],
            choices=[Choice("Aceitar a missão", enabled=host.hero.level >= 2,
                            hint="Você precisa ser pelo menos nível 2.",
                            target=_accept_mere),
                    Choice("Recusar a missão", target=_leave_in_shame)]
            ),
        DialogNode("Mere01_1",
            lines=[(host.hero.name, BARONESA_DHMISS_INTRO[1])],
            portrait=host.hero.portrait, auto_next="Mere01_2"),
        DialogNode("Mere01_2",
            lines=[("Baronesa DHmiss", BARONESA_DHMISS_INTRO[2])],
            portrait=host.npc_portraits["BaronesaDHmiss"], auto_next="Mere01_3"),
        DialogNode("Mere01_3",
            lines=[(host.hero.name, BARONESA_DHMISS_INTRO[3])],
            portrait=host.hero.portrait, auto_next="Mere01_4"),
        DialogNode("Mere01_4",
            lines=[("Baronesa DHmiss", BARONESA_DHMISS_INTRO[4])],
            portrait=host.npc_portraits["BaronesaDHmiss"], auto_next="Mere01_5"),
        DialogNode("Mere01_5",
            lines=[(host.hero.name, BARONESA_DHMISS_INTRO[5])],
            portrait=host.hero.portrait,
            choices=[Choice("Até logo", target=_leave)]),

        DialogNode("MereUnfinished",
            lines=[("Baronesa DHmiss", "Descobriram o que aconteceu na aldeia de Mere?")],
            portrait=host.npc_portraits["BaronesaDHmiss"], auto_next="MereUnfinished_1"),
        DialogNode("MereUnfinished_1",
            lines=[(host.hero.name, "Ainda não, minha Senhora.")],
            portrait=host.hero.portrait, auto_next="MereUnfinished_2"),
        DialogNode("MereUnfinished_2",
            lines=[("Baronesa DHmiss",
                    "Então, estão fazendo o que aqui em meu castelo antes de resolverem a situação em Mere?")],
            portrait=host.npc_portraits["BaronesaDHmiss"],
            choices=[Choice("Até logo", target=_leave)]),

        DialogNode("Palace",
            lines=[("Baronesa DHmiss", BARONESA_DHMISS_PALACE[0])],
            portrait=host.npc_portraits["BaronesaDHmiss"], auto_next="Palace_1"),
        DialogNode("Palace_1",
            lines=[(host.hero.name, BARONESA_DHMISS_PALACE[1])],
            portrait=host.hero.portrait, auto_next="Palace_2"),
        DialogNode("Palace_2",
            lines=[("Baronesa DHmiss", BARONESA_DHMISS_PALACE[2])],
            portrait=host.npc_portraits["BaronesaDHmiss"], auto_next="Palace_3"),
        DialogNode("Palace_3",
            lines=[(host.hero.name, BARONESA_DHMISS_PALACE[3])],
            portrait=host.hero.portrait,
            auto_next="Palace_4"),
        DialogNode("Palace_4",
            lines=[("Baronesa DHmiss", BARONESA_DHMISS_PALACE[4])],
            portrait=host.npc_portraits["BaronesaDHmiss"], auto_next="Palace_5"),
        DialogNode("Palace_5",
            lines=[(host.hero.name, BARONESA_DHMISS_PALACE[5])],
            portrait=host.hero.portrait, auto_next="Palace_6"),
        DialogNode("Palace_6",
            lines=[("Baronesa DHmiss", BARONESA_DHMISS_PALACE[6])],
            portrait=host.npc_portraits["BaronesaDHmiss"], auto_next="Palace_7"),
        DialogNode("Palace_7",
            lines=[(host.hero.name, BARONESA_DHMISS_PALACE[7])],
            portrait=host.hero.portrait,
            choices=[Choice("Até logo", target=_leave_to_the_palace)]),

        DialogNode("PalaceUnfinished",
            lines=[("Baronesa DHmiss", "Trouxeram o Cetro de Prata?")],
            portrait=host.npc_portraits["BaronesaDHmiss"], auto_next="PalaceUnfinished_1"),
        DialogNode("PalaceUnfinished_1",
            lines=[(host.hero.name, "Não, minha Senhora.")],
            portrait=host.hero.portrait, auto_next="PalaceUnfinished_2"),
        DialogNode("PalaceUnfinished_2",
            lines=[("Baronesa DHmiss",
                    "Então, o que estão fazendo parados aqui seus incompetentes? "
                    "Só retornem quando trouxerem o Cetro de Prata.")],
            portrait=host.npc_portraits["BaronesaDHmiss"],
            choices=[Choice("Até logo", target=_leave_to_the_palace_unfinished)]),

        DialogNode("PalaceFinished",
            lines=[
                ("Baronesa DHmiss", "Trouxeram o Cetro de Prata?"),
                (host.hero.name, "Sim, minha Senhora."),
                ("Baronesa DHmiss",
                 "Excelente! Sabia que podia contar com vocês. Aqui está a sua recompensa."),
                (host.hero.name, "Obrigado, minha Senhora."),
            ],
            choices=[Choice("Até logo", target=_leave_to_the_palace_finished)]),
        DialogNode("PalaceReported",
            lines=[(
                "Baronesa DHmiss",
                "O Cetro de Prata está seguro. O baronato não esquecerá seus serviços.",
            )],
            choices=[Choice("Até logo", target=_leave_in_shame)]),
    ]

    mere_progress = host.quests.progress(MERE_QUEST_ID)
    if host.quests.is_available(MERE_QUEST_ID) or (
        host.quest_active(MERE_QUEST_ID) and not mere_progress.stage
    ):
        start = "Mere01"
    elif mere_progress.stage == MERE_PLAZA_CLEARED_STAGE or (
        host.quests.is_active(MERE_QUEST_ID)
        and not host.quest_ready(MERE_QUEST_ID)
    ):
        start = "MereUnfinished"
    elif host.quest_ready(MERE_QUEST_ID):
        start = "Palace"
    elif host.quests.is_available(PALACE_QUEST_ID):
        start = "Palace"
    elif host.quest_active(PALACE_QUEST_ID) and not host.quest_ready(PALACE_QUEST_ID):
        start = "PalaceUnfinished"
    elif host.quest_ready(PALACE_QUEST_ID):
        start = "PalaceFinished"
    else:
        start = "PalaceReported"

    return Dialog(
        nodes,
        start,
        pygame.transform.smoothscale(
            pygame.image.load(str(BACKGROUND)).convert(),
            host.window.get_size(),
        ),
        default_portrait=host.npc_portraits["BaronesaDHmiss"],
        host=host,
    )
