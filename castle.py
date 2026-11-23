from pathlib import Path
import pygame

from dialog import Dialog, DialogNode, Choice

BACKGROUND = (
    Path(__file__).resolve().parent
    / "Resources"
    / "Background"
    / "CastleGuluvia.png"
)

MERE_QUEST = " A Baronesa D'Hmiss precisa de ajuda com um problema em suas terras."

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



def _leave(dialog):
    host = dialog.host
    host.mere_quest_accepted = True
    host.city.set_screen("plaza")
    dialog.close()

def _leave_to_the_palace(dialog):
    host = dialog.host
    host.hero.add_gold(1000)  # Reward for completing the Mere quest
    host.palace_quest_accepted = True
    host.city.set_screen("plaza")
    dialog.close()

def _leave_to_the_palace_unfinished(dialog):
    host = dialog.host
    host.city.set_screen("plaza")
    dialog.close()

def _leave_to_the_palace_finished(dialog):
    #FIM DE JOGO?
    host = dialog.host
    host.hero.add_gold(1000)  # Reward for completing the Palace quest
    host.city.set_screen("plaza")
    dialog.close()

def build_castle_dialog(host):

    nodes = [
            DialogNode("Mere01",
                lines=[("Baronesa DHmiss",BARONESA_DHMISS_INTRO[0])],
                portrait=host.npc_portraits["BaronesaDHmiss"],auto_next="Mere01_1"),
            DialogNode("Mere01_1",
                lines=[(host.hero.name,BARONESA_DHMISS_INTRO[1])],
                portrait=host.hero.portrait,auto_next="Mere01_2"),
            DialogNode("Mere01_2",
                lines=[("Baronesa DHmiss",BARONESA_DHMISS_INTRO[2])],
                portrait=host.npc_portraits["BaronesaDHmiss"],auto_next="Mere01_3"),
            DialogNode("Mere01_3",
                lines=[(host.hero.name,BARONESA_DHMISS_INTRO[3])],
                portrait=host.hero.portrait,auto_next="Mere01_4"),
            DialogNode("Mere01_4",
                lines=[("Baronesa DHmiss",BARONESA_DHMISS_INTRO[4])],
                portrait=host.npc_portraits["BaronesaDHmiss"],auto_next="Mere01_5"),
            DialogNode("Mere01_5",
                lines=[(host.hero.name,BARONESA_DHMISS_INTRO[5])],
                portrait=host.hero.portrait,
                choices=[Choice("Até logo", target=_leave),]),
            DialogNode("MereUnfinished",
                lines=[("Baronesa DHmiss","Descobriram o que aconteceu na aldeia de Mere?")],portrait=host.npc_portraits["BaronesaDHmiss"], auto_next="MereUnfinished_1"),
             DialogNode("MereUnfinished_1",
                lines=[(host.hero.name,"Ainda não, minha Senhora.")],portrait=host.hero.portrait, auto_next="MereUnfinished_2"),
            DialogNode("MereUnfinished_2",
                lines=[("Baronesa DHmiss","Então, estão fazendo o que aqui em meu castelo antes de resolverem a situação em Mere?")],
                portrait=host.npc_portraits["BaronesaDHmiss"],
                choices=[Choice("Até logo", target=_leave),]),
            DialogNode("Palace",
                lines=[("Baronesa DHmiss",BARONESA_DHMISS_PALACE[0])],
                portrait=host.npc_portraits["BaronesaDHmiss"],auto_next="Palace_1"),
            DialogNode("Palace_1",
                lines=[(host.hero.name,BARONESA_DHMISS_PALACE[1])],
                portrait=host.hero.portrait, auto_next="Palace_2"),
            DialogNode("Palace_2",
                lines=[("Baronesa DHmiss",BARONESA_DHMISS_PALACE[2])],
                portrait=host.npc_portraits["BaronesaDHmiss"], auto_next="Palace_3"),
            DialogNode("Palace_3",
                lines=[(host.hero.name,BARONESA_DHMISS_PALACE[3])],
                portrait=host.hero.portrait,
                choices=[Choice("Até logo", target=_leave_to_the_palace),]),
            DialogNode("Palace_4",
                lines=[("Baronesa DHmiss",BARONESA_DHMISS_PALACE[4])],
                portrait=host.npc_portraits["BaronesaDHmiss"], auto_next="Palace_5"),
            DialogNode("Palace_5",
                lines=[(host.hero.name,BARONESA_DHMISS_PALACE[5])],
                portrait=host.hero.portrait,auto_next="Palace_6"),
            DialogNode("Palace_6",
                lines=[("Baronesa DHmiss",BARONESA_DHMISS_PALACE[6])],
                portrait=host.npc_portraits["BaronesaDHmiss"],auto_next="Palace_7"),
            DialogNode("Palace_7",
                lines=[(host.hero.name,BARONESA_DHMISS_PALACE[7])],
                portrait=host.hero.portrait,
                choices=[Choice("Até logo", target=_leave_to_the_palace),]),
            DialogNode(
                "PalaceUnfinished",
                lines=[("Baronesa DHmiss",
                    "Trouxeram o Cetro de Prata?")],
                portrait=host.npc_portraits["BaronesaDHmiss"], auto_next="PalaceUnfinished_1"),
            DialogNode("PalaceUnfinished_1",
                lines=[(host.hero.name, "Não, minha Senhora.")],
                portrait=host.hero.portrait, auto_next="PalaceUnfinished_2"),
            DialogNode("PalaceUnfinished_2",
                lines=[("Baronesa DHmiss", "Então, o que estão fazendo parados aqui seus incompetentes?Só retornem quando trouxerem o Cetro de Prata.")],
                portrait=host.npc_portraits["BaronesaDHmiss"],
                choices=[
                    Choice("Até logo", target=_leave_to_the_palace_unfinished),
                ],
            ),
        DialogNode(
            "PalaceFinished",
            lines=[
                (
                    "Baronesa DHmiss",
                    "Trouxeram o Cetro de Prata?"
                ),
                (
                    host.hero.name,
                    "Sim, minha Senhora."
                ),
                (
                    "Baronesa DHmiss",
                    "Excelente! Sabia que podia contar com vocês. Aqui está a sua recompensa."
                ),
                (
                    host.hero.name,
                    "Obrigado, minha Senhora."
                )
            ],
            choices=[
                Choice("Até logo", target=_leave_to_the_palace),
            ],
        ),
    ]

    if not host.mere_quest_accepted:
        start = "Mere01"
    elif not host.mere_quest_completed:
        start = "MereUnfinished"
    elif not host.palace_quest_accepted:
        start = "Palace"
    elif not host.palace_quest_completed:
        start = "PalaceUnfinished"
    else:
        start = "PalaceFinished"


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