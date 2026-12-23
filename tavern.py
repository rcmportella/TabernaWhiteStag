"""The tavern hub and its provisional quests and recruits.

Previously this was a 1100-line ``Tavern`` class doing three jobs at once:
tavern screen, game-state container, and screen manager. The state moved to
``GameContext`` (in ``game_context.py``) and the screen-manager role moved to
``ScreenManager`` (in ``screens.py``). What's left here is several small
``Screen`` subclasses, one per modal:

  - ``TavernScreen``          — the tavern room (Theron/Aveline/Board hotspots)
  - ``BoardScreen``           — the quest & recruit board panel
  - ``RecruitDetailsScreen``  — examine-a-recruit modal
  - ``PartyViewScreen``       — character/equipment/spells modal

The dialog builders (``build_theron_dialog``, ``build_aveline_dialog``) are
now module-level functions taking a ``GameContext``, registered in
``screen_registry.DIALOG_FACTORIES`` so map hotspots can open them via the same
``_push_dialog`` mechanism the castle/pelor dialogs use.
"""

from __future__ import annotations

import random
from pathlib import Path
from textwrap import wrap
from typing import Optional

import pygame

from character_creation import (
    ABILITY_LABELS, BUTTON, BUTTON_DISABLED, CLASSES, GOLD, TEXT,
)
from dialog import Dialog, Choice, rumor_choice, DialogNode
from equipment import (
    RationPack, Ring, Armor, Shield, Weapon, group_inventory_items, inventory_item_label,
)
from screen_registry import DIALOG_FACTORIES, LOCATION_FACTORIES
from quests import QuestStatus
from screens import Screen, Transition, NONE


BACKGROUND = Path(__file__).resolve().parent / "Resources" / "Background" / "TabernaPrincipal.png"
TAVERN_MUSIC = Path(__file__).resolve().parent / "Resources" / "Music" / "177_Tavern_Music.mp3"
DIALOGUE_PORTRAIT = pygame.Rect(145, 210, 165, 165)

THERON_INTRO = (
    "Seja bem vindo a Estalagem do Cervo Branco onde toda grande aventura tem início. E bem-vindo ao Baronato de Guluvia, terra das ruínas do famoso Castelo da Princesa Argenta."
    "Pela sua aparência você está a procura de aventuras, correto?",
    "Sim amigo. Estou aqui em busca de tesouros e fama. Meu nome é {name}, "
    "e você como se chama?",
    "Me chamo Theron e sou dono desta estalagem e aventureiro aposentado. "
    "Aqui você pode encontrar um quarto para descanso, alguns equipamentos básicos, "
    "outros aventureiros para se juntar a seu grupo, e no quadro de avisos informações "
    "sobre trabalhos para você e seus camaradas. Se precisar de comida e bebida fale com a Aveline "
    "ali atrás, ela irá cuidar de suas necessidades corporais. Agora diga, o que "
    "posso fazer por você?",
)
THERON_RETURN = "O que posso fazer por você amigo?"
NO_MORE_RUMORS = "Não sei de mais rumores. Volte outra hora e quem sabe terei mais coisas a lhe contar."
THERON_RUMORS = (
    "Uma jovem e valente guerreira chamada Aliegha foi vista recentemente nas aldeias próximas. Muitos dizem que ela carrega uma espada de rubi e é acompanhada por dois anões e um clérigo.   Alguns acreditam que ela é descendente Princesa Argenta.",
    "Muitos seres estranhos tem sido vistos nas redondezas da floresta ao norte. Essas criaturas dizem os sobreviventes que tem três cabeças, três braços e três pernas. Até agora cinco pessoas foram mortas pelas horríveis criaturas. Os fazendeiros reclamam que seu gado, galinhas e outros animais continuam desaparecendo e culpam essas criaturas.",
    "Ouvi dizer que Edrick Compra-Tudo procura gente corajosa no mercado.",
    "Metade do palácio de Lady Argenta está em ruínas, e muitos acreditam que foi por causa do mago da corte que acidentalmente causou a destruição.",
    "A Baronesa D'Hmiss parece estar em busca de ajuda para suas terras.",
)

AVELINE_INTRO = (
    "Olá aventureiro, se quiser uma boa comida e bebida e só falar comigo, "
    "e se quiser uma boa conversa também. Sei de muitas coisas por aqui"
)
AVELINE_RETURN = (
    "Ora, ora, quem está por aqui? Como andam as aventuras? Deve estar com fome, "
    "sente-se e aproveite nossa deliciosa comida"
)
AVELINE_RUMORS = (
    "Você já deve saber que muito tempo atrás havia aqui por perto um antigo castelo cuja dona era a Lady Argenta. Ela era muito bondosa e generosa com os aldeões. De repente, o castelo foi abandonado e ninguém sabe ao certo o que aconteceu.",
    "Alguns viajantes dizem que Lady Argenta ainda pode estar viva e que o castelo esconde muitos segredos.",
    "Dizem também que um tesouro pode estar escondido nas ruínas do castelo, mas poucos tiveram coragem de procurar.",
    "Ouviram uns barulhos estranhos vindos da casa do velho Grick, mas ninguém se atreveu a investigar. Ela fica na praça da estátua central. Atrás do mercado.",
)

# Layout constants — unchanged from the original tavern.py.
THERON = pygame.Rect(430, 100, 670, 785)
AVELINE = pygame.Rect(95, 190, 280, 690)
BOARD = pygame.Rect(1125, 0, 411, 805)
EXIT_BUTTON = pygame.Rect(1255, 940, 250, 52)
PANEL = pygame.Rect(330, 170, 876, 660)
CLOSE_BUTTON = pygame.Rect(1115, 190, 65, 45)
QUEST_TAB = pygame.Rect(355, 245, 220, 48)
RECRUIT_TAB = pygame.Rect(590, 245, 220, 48)
COMPLETED_TAB = pygame.Rect(900, 245, 255, 48)
ROW_HEIGHT = 70
BOARD_VISIBLE_ROWS = 6
DETAILS_BACK = pygame.Rect(100, 915, 200, 52)
DETAILS_RECRUIT = pygame.Rect(1236, 915, 200, 52)
DETAILS_LIST = pygame.Rect(100, 570, 1336, 280)
DETAILS_LINE_HEIGHT = 29
PARTY_PREVIOUS = pygame.Rect(610, 915, 60, 52)
PARTY_NEXT = pygame.Rect(866, 915, 60, 52)
PARTY_EQUIPMENT = pygame.Rect(1236, 915, 200, 52)
PARTY_SPELLS = pygame.Rect(1000, 915, 200, 52)
LEVEL_UP_BUTTON = pygame.Rect(100, 450, 300, 52)
BACKPACK_LIST = pygame.Rect(780, 200, 656, 650)
PARTY_ACTION = pygame.Rect(100, 650, 200, 48)
RING_RIGHT_BUTTON = pygame.Rect(320, 650, 200, 48)
PARTY_TRANSFER = pygame.Rect(540, 650, 200, 48)
TARGET_PREVIOUS = pygame.Rect(100, 730, 50, 45)
TARGET_NEXT = pygame.Rect(480, 730, 50, 45)
TARGET_CONFIRM = pygame.Rect(540, 730, 180, 45)
TARGET_CANCEL = pygame.Rect(320, 790, 180, 45)
EQUIPMENT_SLOTS = (
    ("Arma", "weapon"), ("Armadura", "armor"), ("Escudo", "shield"),
    ("Anel esquerdo", "ring_left"), ("Anel direito", "ring_right"),
)
RECRUITMENT_REASONS = {
    "already_joined": "Já está no grupo",
    "charisma": "Carisma maior que o do herói",
    "level": "Nível maior que o do herói",
    "full": "Limite de recrutas atingido",
}


# ---------------------------------------------------------------------------
# Shared drawing helpers — extracted from the old Tavern class so every
# Screen in this module can use them without copy-pasting.
# ---------------------------------------------------------------------------
def _gold_text(amount: float) -> str:
    return f"{amount:.4f}".rstrip("0").rstrip(".")


def _text(window, text, pos, font=None, color=TEXT, center=False):
    surface = (font or pygame.font.Font(None, 30)).render(text, True, color)
    rect = surface.get_rect(center=pos) if center else surface.get_rect(topleft=pos)
    window.blit(surface, rect)


def _button(window, rect, label, selected=False, font=None, enabled=True):
    color = (130, 90, 40) if selected else BUTTON
    pygame.draw.rect(window, color if enabled else BUTTON_DISABLED,
                     rect, border_radius=6)
    pygame.draw.rect(window, GOLD, rect, 2, border_radius=6)
    _text(window, label, rect.center, font, center=True)


# ---------------------------------------------------------------------------
# Dialog builders — now module-level functions taking a GameContext.
# They are registered in screen_registry.DIALOG_FACTORIES.
# ---------------------------------------------------------------------------
def build_theron_dialog(host) -> Dialog:
    hero = host.hero
    heard = host.theron_rumors_heard

    def _show_rumor(dialog):
        text = dialog.message
        dialog.message = ""
        dialog.set_lines([("Theron", text)])

    def _theron_lodging(dialog):
        cost = len(host.party)
        if host.party.total_gold() < cost:
            dialog.set_lines([(
                "Theron",
                f"A hospedagem custa {cost} peça(s) de ouro para o grupo inteiro. "
                "Vocês não possuem ouro suficiente."
            )])
            return "lodging"

        remaining = cost
        for member in host.party.members:
            contribution = min(max(member.gold, 0), remaining)
            member.gold -= contribution
            remaining -= contribution
            if remaining <= 0:
                break
        for member in host.party.members:
            member.long_rest()
        dialog.set_lines([(
            "Theron",
            f"Excelente. A hospedagem custou {cost} peça(s) de ouro. "
            "Vocês descansam durante a noite e acordam totalmente recuperados."
        )])
        return "lodging"

    nodes = [
        DialogNode("intro0",
            lines=[("Theron", THERON_INTRO[0].format(name=hero.name))],
            auto_next="intro1"),
        DialogNode("intro1",
            lines=[(hero.name, THERON_INTRO[1].format(name=hero.name))],
            portrait=hero.portrait, auto_next="intro2"),
        DialogNode("intro2",
            lines=[("Theron", THERON_INTRO[2])],
            auto_next="menu"),
        DialogNode("menu",
            lines=[("Theron", THERON_RETURN)],
            choices=[
                Choice("Hospedagem", target="lodging"),
                rumor_choice("Rumores", THERON_RUMORS, heard, "rumor", NO_MORE_RUMORS),
                Choice("Equipamentos", target="equipment_placeholder"),
                Choice("Nos vemos mais tarde", target=None),
            ]),
        DialogNode("lodging",
            lines=[("Theron", "Uma noite de hospedagem custará 1 peça de ouro por membro do grupo.")],
            choices=[
                Choice("Alugar quarto", target=_theron_lodging),
                Choice("Voltar ao menu", target="menu"),
                Choice("Nos vemos mais tarde", target=None),
            ]),
        DialogNode("equipment_placeholder",
            lines=[("Theron", "Equipamentos: disponível futuramente.")],
            choices=[
                Choice("Voltar ao menu", target="menu"),
                Choice("Nos vemos mais tarde", target=None),
            ]),
        DialogNode("rumor",
            lines=[],
            on_enter=_show_rumor,
            choices=[
                Choice("Voltar ao menu", target="menu"),
                Choice("Nos vemos mais tarde", target=None),
            ]),
    ]

    return Dialog(
        nodes,
        "menu" if host.theron_intro_seen else "intro0",
        host.tavern_background,
        default_portrait=host.npc_portraits["Theron"],
        host=host,
    )


def build_aveline_dialog(host) -> Dialog:
    def _show_rumor(dialog):
        text = dialog.message
        dialog.message = ""
        dialog.set_lines([("Aveline", text)])

    def _shop_enter(dialog):
        member = host.party.members[host.aveline_member_index]
        rations = RationPack()
        dialog.set_lines([
            ("Aveline", "Escolha quem receberá os suprimentos."),
            ("Aveline", f"Integrante: {member.name}"),
            ("Aveline", f"Ouro do grupo: {_gold_text(host.party.total_gold())} po"),
            ("Aveline", f"Rações (10) — {_gold_text(rations.cost)} po | {rations.weight} lb"),
        ] + ([("Aveline", dialog.message)] if dialog.message else []))

    def _prev_member(dialog):
        host.aveline_member_index = (host.aveline_member_index - 1) % len(host.party)
        dialog.message = ""
        return "shop"

    def _next_member(dialog):
        host.aveline_member_index = (host.aveline_member_index + 1) % len(host.party)
        dialog.message = ""
        return "shop"

    def _buy_rations(dialog):
        member = host.party.members[host.aveline_member_index]
        if host.party.purchase_item(RationPack(), member):
            dialog.message = f"Rações compradas para {member.name}."
        else:
            dialog.message = "Ouro do grupo insuficiente."
        return "shop"

    nodes = [
        DialogNode("menu",
            lines=[("Aveline",
                    AVELINE_RETURN if host.aveline_intro_seen else AVELINE_INTRO)],
            choices=[
                Choice("Comidas e bebidas", target="shop"),
                rumor_choice("Rumores", AVELINE_RUMORS,
                             host.aveline_rumors_heard, "rumor", NO_MORE_RUMORS),
                Choice("Nos vemos mais tarde", target=None),
            ]),
        DialogNode("shop",
            lines=[],
            on_enter=_shop_enter,
            choices=[
                Choice("<", target=_prev_member),
                Choice(">", target=_next_member),
                Choice("Comprar rações", target=_buy_rations),
                Choice("Voltar", target="menu"),
            ]),
        DialogNode("rumor",
            lines=[],
            on_enter=_show_rumor,
            choices=[
                Choice("Voltar", target="menu"),
                Choice("Nos vemos mais tarde", target=None),
            ]),
    ]

    # Ensure host has the per-dialog state we need. (Lives on host rather than
    # on a screen because Aveline's member index persists across re-opens.)
    if not hasattr(host, "aveline_member_index"):
        host.aveline_member_index = 0

    return Dialog(
        nodes, "menu", host.tavern_background,
        default_portrait=host.npc_portraits["Aveline"],
        host=host,
    )


# ---------------------------------------------------------------------------
# TavernScreen — the room itself.
#
# All of the old Tavern.draw_scene() "if outside: city.draw(); elif X: X.draw();
# elif Y: ..." chain is gone. The manager handles that. TavernScreen just draws
# the room and routes clicks to ``Transition.push(...)`` for each hotspot.
# ---------------------------------------------------------------------------
class TavernScreen(Screen):
    tag = "tavern"
    music_file = TAVERN_MUSIC

    def __init__(self, ctx):
        super().__init__(ctx)
        self.font = pygame.font.Font(None, 30)
        self.small_font = pygame.font.Font(None, 25)
        self.title_font = pygame.font.Font(None, 48)

    # --- drawing ---------------------------------------------------------
    def draw(self, window: pygame.Surface) -> None:
        window.blit(self.ctx.tavern_background, (0, 0))
        info = pygame.Surface((440, 82), pygame.SRCALPHA)
        info.fill((20, 14, 10, 220))
        window.blit(info, (20, 20))
        hero = self.ctx.hero
        _text(window, f"{hero.name}  |  Carisma: {hero.charisma}", (35, 29))
        _text(window,
              f"Grupo: {len(self.ctx.party)}/6  |  Recrutas: "
              f"{len(self.ctx.party) - 1}/{self.ctx.party.recruitment_limit}",
              (35, 62), self.small_font)
        # Exit is always available — no quest-acceptance gate.
        _button(window, EXIT_BUTTON, "Sair da taverna")

    # --- input -----------------------------------------------------------
    def handle_event(self, event: pygame.event.Event) -> Transition:
        if self.ctx.game_over:
            return Transition.quit()
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            from adapters import PauseMenuScreen
            return Transition.push(PauseMenuScreen(self.ctx))
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return NONE
        # Exit hotspot — always available, no quest gate.
        if EXIT_BUTTON.collidepoint(event.pos):
            return Transition.replace(LOCATION_FACTORIES["outside"](self.ctx))
        if THERON.collidepoint(event.pos):
            return self._open_dialog("theron", intro_flag=ctx_theron_intro)
        if AVELINE.collidepoint(event.pos):
            return self._open_dialog("aveline", intro_flag=ctx_aveline_intro)
        if BOARD.collidepoint(event.pos):
            return Transition.push(BoardScreen(self.ctx))
        return NONE

    def _open_dialog(self, name: str, intro_flag=None) -> Transition:
        """Look up the dialog builder in ``screen_registry.DIALOG_FACTORIES`` and push
        a ``DialogScreen`` wrapping it. ``intro_flag`` is an optional callable
        taking ``ctx`` that marks the intro as seen."""
        from adapters import DialogScreen
        dialog = DIALOG_FACTORIES[name](self.ctx)
        dialog.start_dialog()
        if intro_flag is not None:
            intro_flag(self.ctx)
        return Transition.push(DialogScreen(self.ctx, dialog, tag=name))


def ctx_theron_intro(ctx):
    ctx.theron_intro_seen = True


def ctx_aveline_intro(ctx):
    ctx.aveline_intro_seen = True


# ---------------------------------------------------------------------------
# BoardScreen — the quest & recruit board modal.
# Was: ``self.panel == "board"`` branch in Tavern.draw_panel + handle_event.
# ---------------------------------------------------------------------------
class BoardScreen(Screen):
    tag = "board"
    music_file = TAVERN_MUSIC

    def __init__(self, ctx):
        super().__init__(ctx)
        self.tab = "quests"
        self.scroll = 0
        self.show_completed = True
        self.selected_quest = None
        self.font = pygame.font.Font(None, 30)
        self.small_font = pygame.font.Font(None, 25)
        self.detail_font = pygame.font.Font(None, 20)
        self.title_font = pygame.font.Font(None, 48)

    @staticmethod
    def row_rect(index):
        return pygame.Rect(355, 330 + index * ROW_HEIGHT, 826, 62)

    def visible_quests(self):
        return self.ctx.quests.board_quests(
            include_completed=self.show_completed
        )

    def visible_entries(self):
        if self.tab == "quests":
            return self.visible_quests()
        return self.ctx.recruits

    def max_scroll(self):
        return max(0, len(self.visible_entries()) - BOARD_VISIBLE_ROWS)

    def clamp_scroll(self):
        self.scroll = max(0, min(self.max_scroll(), self.scroll))

    def draw(self, window: pygame.Surface) -> None:
        # Keep the tavern room visible behind the board panel.
        window.blit(self.ctx.tavern_background, (0, 0))
        pygame.draw.rect(window, (20, 14, 10), PANEL, border_radius=8)
        pygame.draw.rect(window, GOLD, PANEL, 2, border_radius=8)
        _button(window, CLOSE_BUTTON, "X")
        _text(window, "Quadro de avisos", (355, 195), self.title_font, GOLD)
        _button(window, QUEST_TAB, "Missões", self.tab == "quests", self.font)
        _button(window, RECRUIT_TAB, "Recrutas", self.tab == "recruits", self.font)
        if self.tab == "quests":
            quests = self.visible_quests()
            if self.selected_quest not in {quest.id for quest in quests}:
                self.selected_quest = None
            _button(
                window,
                COMPLETED_TAB,
                "Mostrar concluídas" if not self.show_completed
                else "Ocultar concluídas",
                font=self.small_font,
            )
            if self.selected_quest is None:
                hint = "Clique para ver os avisos. Missões são aceitas nos diálogos."
            else:
                quest = self.ctx.quests.definition(self.selected_quest)
                hint = f"{quest.title} — Fale com {quest.giver}."
            _text(window, hint, (355, 305), self.small_font)
            for index, quest in enumerate(
                quests[self.scroll:self.scroll + BOARD_VISIBLE_ROWS]
            ):
                rect = self.row_rect(index)
                status = self.ctx.quests.status(quest.id)
                pygame.draw.rect(window, BUTTON, rect)
                pygame.draw.rect(window, GOLD if quest.id == self.selected_quest else BUTTON_DISABLED,
                                 rect, 2)
                _text(window, quest.title, (rect.x + 15, rect.y + 5), self.small_font)
                _text(window, quest.description, (rect.x + 15, rect.y + 31), self.detail_font)
                label = {
                    QuestStatus.AVAILABLE: "Disponível",
                    QuestStatus.ACTIVE: "Em andamento",
                    QuestStatus.READY: "Pronta para concluir",
                    QuestStatus.COMPLETED: "Concluída",
                }[status]
                _text(window, label,
                      (rect.right - 15 - self.detail_font.size(label)[0], rect.y + 21),
                      self.detail_font, GOLD)
        else:
            _text(window,
                  f"Recrutas: {len(self.ctx.party) - 1}/{self.ctx.party.recruitment_limit}  |  "
                  f"Carisma máximo: {self.ctx.hero.charisma}",
                  (355, 305), self.small_font)
            for index, (recruit, label) in enumerate(
                self.ctx.recruits[
                    self.scroll:self.scroll + BOARD_VISIBLE_ROWS
                ]
            ):
                rect = self.row_rect(index)
                pygame.draw.rect(window, BUTTON, rect)
                _text(window,
                      f"{recruit.name} — {label}  |  Nível {recruit.level}  |  "
                      f"Carisma {recruit.charisma}",
                      (rect.x + 15, rect.y + 19), self.font)
                _text(window, "Examinar",
                      (rect.right - 160, rect.y + 20), self.small_font, GOLD)
        self.clamp_scroll()
        if self.max_scroll() > 0:
            _text(
                window,
                f"{self.scroll + 1}-{min(self.scroll + BOARD_VISIBLE_ROWS, len(self.visible_entries()))}"
                f"/{len(self.visible_entries())}",
                (990, 800),
                self.small_font,
                GOLD,
            )
        _text(window, "X para fechar", (355, 785), self.small_font)

    def handle_event(self, event: pygame.event.Event) -> Transition:
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            return Transition.pop()
        if event.type == pygame.MOUSEWHEEL:
            if self.tab == "quests" or self.tab == "recruits":
                self.scroll -= event.y
                self.clamp_scroll()
            return NONE
        if event.type == pygame.KEYDOWN and event.key in (
            pygame.K_UP, pygame.K_DOWN, pygame.K_PAGEUP, pygame.K_PAGEDOWN,
        ):
            if event.key == pygame.K_UP:
                self.scroll -= 1
            elif event.key == pygame.K_DOWN:
                self.scroll += 1
            elif event.key == pygame.K_PAGEUP:
                self.scroll -= BOARD_VISIBLE_ROWS
            else:
                self.scroll += BOARD_VISIBLE_ROWS
            self.clamp_scroll()
            return NONE
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return NONE
        pos = event.pos
        if CLOSE_BUTTON.collidepoint(pos):
            return Transition.pop()
        if QUEST_TAB.collidepoint(pos):
            self.tab = "quests"
            self.scroll = 0
            return NONE
        if RECRUIT_TAB.collidepoint(pos):
            self.tab = "recruits"
            self.scroll = 0
            return NONE
        if self.tab == "quests" and COMPLETED_TAB.collidepoint(pos):
            self.show_completed = not self.show_completed
            self.clamp_scroll()
            if self.selected_quest is not None and not any(
                quest.id == self.selected_quest for quest in self.visible_quests()
            ):
                self.selected_quest = None
            return NONE
        if self.tab == "quests":
            for index, quest in enumerate(
                self.visible_quests()[
                    self.scroll:self.scroll + BOARD_VISIBLE_ROWS
                ]
            ):
                if self.row_rect(index).collidepoint(pos):
                    self.selected_quest = quest.id
                    break
        else:
            for index, entry in enumerate(
                self.ctx.recruits[
                    self.scroll:self.scroll + BOARD_VISIBLE_ROWS
                ]
            ):
                if self.row_rect(index).collidepoint(pos):
                    # Push the recruit details screen on top of the board.
                    return Transition.push(RecruitDetailsScreen(self.ctx, entry))
        return NONE


# ---------------------------------------------------------------------------
# RecruitDetailsScreen — examine a recruit and possibly recruit them.
# Was: ``self.examined = entry`` branch in Tavern.draw_scene + handle_event.
# ---------------------------------------------------------------------------
class RecruitDetailsScreen(Screen):
    tag = "recruit_details"
    music_file = TAVERN_MUSIC

    def __init__(self, ctx, entry):
        super().__init__(ctx)
        self.recruit, self.label = entry
        self.scroll = 0
        self.message = ""
        self.font = pygame.font.Font(None, 30)
        self.small_font = pygame.font.Font(None, 25)
        self.title_font = pygame.font.Font(None, 48)

    def detail_lines(self):
        recruit = self.recruit
        lines = [
            "Equipamentos:",
            f"  Arma: {recruit.equipped_weapon or 'Nenhuma'}",
            f"  Armadura: {recruit.equipped_armor or 'Nenhuma'}",
            f"  Escudo: {recruit.equipped_shield or 'Nenhum'}",
            "Inventário:",
        ]
        lines.extend(f"  {inventory_item_label(item, count)}"
                     for item, count in group_inventory_items(recruit.inventory))
        if not recruit.inventory:
            lines.append("  Vazio")
        lines.append("Magias conhecidas:")
        lines.extend(f"  {spell.name}" for spell in recruit.known_spells)
        if not recruit.known_spells:
            lines.append("  Nenhuma")
        if recruit.prepared_spell_limit:
            lines.append(f"Magias preparadas: {len(recruit.prepared_spells)}/{recruit.prepared_spell_limit}")
            lines.extend(f"  {spell.name}" for spell in recruit.prepared_spells)
        lines.append("Espaços de magia:")
        if recruit.spell_slots:
            lines.extend(f"  Nível {level}: {count}"
                         for level, count in sorted(recruit.spell_slots.items()))
        else:
            lines.append("  Nenhum")
        return [part for line in lines for part in (wrap(line, 100) or [""])]

    def max_scroll(self):
        visible = DETAILS_LIST.height // DETAILS_LINE_HEIGHT
        return max(0, len(self.detail_lines()) - visible)

    def draw_details_background(self, window):
        window.blit(self.ctx.tavern_background, (0, 0))
        overlay = pygame.Surface(window.get_size(), pygame.SRCALPHA)
        overlay.fill((20, 14, 10, 240))
        window.blit(overlay, (0, 0))

    def draw_character_summary(self, window, recruit, label):
        if recruit.portrait is None:
            pygame.draw.rect(window, BUTTON_DISABLED, (100, 120, 300, 300))
            _text(window, "Sem retrato", (250, 270), self.font, GOLD, True)
        else:
            window.blit(recruit.portrait, (100, 120))
        pygame.draw.rect(window, GOLD, (100, 120, 300, 300), 2)
        _text(window, recruit.name, (440, 90), self.title_font, GOLD)
        _text(window, f"{label}  |  Nível {recruit.level}", (440, 140), self.font)
        gender = {"Male": "Masculino", "Female": "Feminino"}.get(recruit.gender, "Não definido")
        _text(window, f"Gênero: {gender}  |  Alinhamento: {recruit.alignment or 'Não definido'}",
              (440, 180), self.small_font)
        _text(window, "Atributos", (440, 230), self.font, GOLD)
        for index, (ability, ability_label) in enumerate(ABILITY_LABELS.items()):
            score = getattr(recruit, ability)
            modifier = recruit.get_ability_modifier(ability)
            _text(window, f"{ability_label}: {score} ({modifier:+d})",
                  (440, 270 + index * 40), self.font)
        _text(window, "Combate e recursos", (900, 230), self.font, GOLD)
        stats = (
            f"Pontos de vida: {recruit.current_hp}/{recruit.max_hp}",
            f"Classe de armadura: {recruit.get_armor_class()}",
            f"Bônus base de ataque: {recruit.base_attack_bonus:+d}",
            f"Fortitude: {recruit.fortitude_save:+d}",
            f"Reflexos: {recruit.reflex_save:+d}",
            f"Vontade: {recruit.will_save:+d}",
            f"Experiência: {recruit.experience} XP",
            f"Ouro: {recruit.gold} po",
        )
        for index, stat in enumerate(stats):
            _text(window, stat, (900, 270 + index * 34), self.small_font)
        if self.message:
            _text(window, self.message, (100, 515), self.small_font, GOLD)

    def draw(self, window: pygame.Surface) -> None:
        self.draw_details_background(window)
        self.draw_character_summary(window, self.recruit, self.label)
        pygame.draw.rect(window, BUTTON_DISABLED, DETAILS_LIST)
        pygame.draw.rect(window, GOLD, DETAILS_LIST, 2)
        previous_clip = window.get_clip()
        window.set_clip(DETAILS_LIST.inflate(-12, -8))
        visible = DETAILS_LIST.height // DETAILS_LINE_HEIGHT
        lines = self.detail_lines()
        for index, line in enumerate(lines[self.scroll:self.scroll + visible]):
            _text(window, line,
                  (DETAILS_LIST.x + 15, DETAILS_LIST.y + 8 + index * DETAILS_LINE_HEIGHT),
                  self.small_font)
        window.set_clip(previous_clip)
        _text(window, "Roda do mouse ou setas: rolar ficha", (100, 863), self.small_font)
        reason = self.ctx.party.recruitment_error(self.recruit)
        _text(window,
              RECRUITMENT_REASONS[reason] if reason else "Disponível para recrutamento",
              (DETAILS_RECRUIT.centerx, 883), self.small_font, GOLD, True)
        _button(window, DETAILS_BACK, "Voltar")
        if reason is None:
            _button(window, DETAILS_RECRUIT, "Recrutar")
        else:
            pygame.draw.rect(window, BUTTON_DISABLED, DETAILS_RECRUIT, border_radius=6)
            _text(window, "Recrutar", DETAILS_RECRUIT.center, color=(120, 110, 100), center=True)

    def handle_event(self, event: pygame.event.Event) -> Transition:
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            return Transition.pop()
        if event.type == pygame.MOUSEWHEEL:
            self.scroll = max(0, min(self.max_scroll(), self.scroll - event.y))
        elif event.type == pygame.KEYDOWN and event.key in (pygame.K_UP, pygame.K_DOWN):
            step = -1 if event.key == pygame.K_UP else 1
            self.scroll = max(0, min(self.max_scroll(), self.scroll + step))
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if DETAILS_BACK.collidepoint(event.pos):
                return Transition.pop()
            if DETAILS_RECRUIT.collidepoint(event.pos):
                self.ctx.party.add_member(self.recruit)
                return Transition.pop()
        return NONE


# ---------------------------------------------------------------------------
# PartyViewScreen — character sheet / equipment / spell preparation.
# Was: ``self.party_view`` branch in Tavern.draw_scene + handle_event.
#
# ``mode`` replaces the old ``party_view`` string: one of
# ``"character"`` | ``"equipment"`` | ``"spells"``.
# ---------------------------------------------------------------------------
class PartyViewScreen(Screen):
    tag = "party_view"

    def __init__(self, ctx, mode: str = "character"):
        super().__init__(ctx)
        self.mode = mode
        self.member_index = 0
        self.scroll = 0
        self.selected_item = None
        self.target_index: Optional[int] = None
        self.target_action: Optional[str] = None
        self.message = ""
        self.spell_selection = []
        self.font = pygame.font.Font(None, 30)
        self.small_font = pygame.font.Font(None, 25)
        self.title_font = pygame.font.Font(None, 48)
        if mode == "spells":
            self.open_spell_mode()

    # --- helpers ---------------------------------------------------------
    @property
    def character(self):
        return self.ctx.party.members[self.member_index]

    def list_rect(self):
        return BACKPACK_LIST if self.mode == "equipment" else DETAILS_LIST

    def backpack_rows(self):
        character = self.character
        equipped = [getattr(character, f"equipped_{slot}") for _, slot in EQUIPMENT_SLOTS]
        items = [item for item in character.inventory
                 if not any(item is e for e in equipped)]
        rows = []
        for item, count in group_inventory_items(items):
            label = inventory_item_label(item, count)
            rows.extend((item, part) for part in (wrap(label, 48) or [""]))
        return rows

    def party_lines(self):
        character = self.character
        if self.mode == "equipment":
            return [line for _, line in self.backpack_rows()] or ["Mochila vazia"]
        if self.mode in ("spells", "level_up_spells"):
            return ([f"[{'X' if s in self.spell_selection else ' '}] "
                     f"{s.name} (nível {s.level})"
                     for s in self.spell_candidates()] or ["Nenhuma magia disponível"])
        lines = ["Magias conhecidas:"]
        lines.extend(f"  {s.name}" for s in character.known_spells)
        if not character.known_spells:
            lines.append("  Nenhuma")
        if character.prepared_spell_limit:
            lines.append(f"Magias preparadas: {len(character.prepared_spells)}/{character.prepared_spell_limit}")
            lines.extend(f"  {s.name}" for s in character.prepared_spells)
            lines.extend(f"  {s.name} (sempre preparada)" for s in character.always_prepared_spells)
        lines.append("Espaços de magia:")
        if character.spell_slots:
            lines.extend(f"  Nível {level}: {count}"
                         for level, count in sorted(character.spell_slots.items()))
        else:
            lines.append("  Nenhum")
        return [part for line in lines for part in (wrap(line, 100) or [""])]

    def spell_candidates(self):
        character = self.character
        if self.mode == "level_up_spells":
            return character.level_up_spell_candidates()
        return [s for s in character.known_spells
                if s.level > 0 and s not in character.always_prepared_spells]

    def max_scroll(self):
        visible = self.list_rect().height // DETAILS_LINE_HEIGHT
        return max(0, len(self.party_lines()) - visible)

    def open_spell_mode(self):
        self.mode = "spells"
        self.scroll = 0
        self.spell_selection = self.character.prepared_spells.copy()
        self.message = ""

    def open_level_up_spell_mode(self):
        self.mode = "level_up_spells"
        self.scroll = 0
        self.spell_selection = []
        self.message = ""

    def clear_selection(self):
        self.selected_item = None
        self.target_index = None
        self.target_action = None
        self.message = ""

    def apply_item(self, slot=None):
        character = self.character
        item = self.selected_item
        try:
            if self.target_index is not None:
                target = self.ctx.party.members[self.target_index]
                if self.target_action == "transfer":
                    if target is character:
                        raise ValueError("Escolha outro personagem do grupo")
                    target.add_item(item)
                    character.remove_item(item)
                    message = f"{item} transferido para {target.name}."
                else:
                    message = character.use_inventory_item(item, target)
            else:
                prev_weapon, prev_shield = character.equipped_weapon, character.equipped_shield
                character.equip(item, slot)
                message = f"{item} equipado."
                if prev_shield is not None and character.equipped_shield is None:
                    message += " Escudo desequipado."
                elif prev_weapon is not None and character.equipped_weapon is None:
                    message += " Arma desequipada."
        except (TypeError, ValueError) as exc:
            action = {
                "transfer": "transferir o item",
                "use": "usar o item",
                None: "equipar o item",
            }[self.target_action]
            self.message = f"Não foi possível {action}: {exc}"
            return
        self.clear_selection()
        self.message = message
        self.scroll = min(self.scroll, self.max_scroll())

    # --- drawing ---------------------------------------------------------
    def draw_details_background(self, window):
        window.blit(self.ctx.tavern_background, (0, 0))
        overlay = pygame.Surface(window.get_size(), pygame.SRCALPHA)
        overlay.fill((20, 14, 10, 240))
        window.blit(overlay, (0, 0))

    def draw_character_summary(self, window, character, label):
        # Same as RecruitDetailsScreen.draw_character_summary; duplicated
        # rather than extracted to keep this file self-contained.
        if character.portrait is None:
            pygame.draw.rect(window, BUTTON_DISABLED, (100, 120, 300, 300))
            _text(window, "Sem retrato", (250, 270), self.font, GOLD, True)
        else:
            window.blit(character.portrait, (100, 120))
        pygame.draw.rect(window, GOLD, (100, 120, 300, 300), 2)
        _text(window, character.name, (440, 90), self.title_font, GOLD)
        _text(window, f"{label}  |  Nível {character.level}", (440, 140), self.font)
        gender = {"Male": "Masculino", "Female": "Feminino"}.get(character.gender, "Não definido")
        _text(window, f"Gênero: {gender}  |  Alinhamento: {character.alignment or 'Não definido'}",
              (440, 180), self.small_font)
        _text(window, "Atributos", (440, 230), self.font, GOLD)
        for index, (ability, ability_label) in enumerate(ABILITY_LABELS.items()):
            score = getattr(character, ability)
            modifier = character.get_ability_modifier(ability)
            _text(window, f"{ability_label}: {score} ({modifier:+d})",
                  (440, 270 + index * 40), self.font)
        _text(window, "Combate e recursos", (900, 230), self.font, GOLD)
        stats = (
            f"Pontos de vida: {character.current_hp}/{character.max_hp}",
            f"Exaustão: {character.exhaustion_level}/5",
            f"Classe de armadura: {character.get_armor_class()}",
            f"Bônus base de ataque: {character.base_attack_bonus:+d}",
            f"Fortitude: {character.fortitude_save:+d}",
            f"Reflexos: {character.reflex_save:+d}",
            f"Vontade: {character.will_save:+d}",
            f"Experiência: {character.experience} XP",
            f"Ouro: {character.gold} po",
        )
        for index, stat in enumerate(stats):
            _text(window, stat, (900, 270 + index * 34), self.small_font)

    def draw_item_actions(self, window):
        for index, line in enumerate(wrap(self.message, 58)):
            _text(window, line, (100, 520 + index * 25), self.small_font, GOLD)
        item = self.selected_item
        if item is None:
            _text(window, "Clique em um item da mochila.", (100, 590), self.small_font)
            return
        for index, line in enumerate(wrap(f"Selecionado: {item}", 52)):
            _text(window, line, (100, 575 + index * 25), self.small_font, GOLD)
        if self.target_index is not None:
            target = self.ctx.party.members[self.target_index]
            label = "Destinatário" if self.target_action == "transfer" else "Alvo"
            _text(window, f"{label}: {target.name}", (315, 752), self.small_font, GOLD, True)
            _button(window, TARGET_PREVIOUS, "<")
            _button(window, TARGET_NEXT, ">")
            confirm_label = "Transferir" if self.target_action == "transfer" else "Confirmar"
            _button(window, TARGET_CONFIRM, confirm_label)
            _button(window, TARGET_CANCEL, "Cancelar")
        elif isinstance(item, Ring):
            _button(window, PARTY_ACTION, "Anel esquerdo")
            _button(window, RING_RIGHT_BUTTON, "Anel direito")
            _button(window, PARTY_TRANSFER, "Transferir")
        elif isinstance(item, (Weapon, Armor, Shield)):
            _button(window, PARTY_ACTION, "Equipar")
            _button(window, PARTY_TRANSFER, "Transferir")
        elif getattr(item, "consumable", False) and callable(getattr(item, "use", None)):
            _button(window, PARTY_ACTION, "Usar")
            _button(window, PARTY_TRANSFER, "Transferir")
        else:
            _text(window, "Este item não pode ser equipado ou usado.", (100, 650), self.small_font)
            _button(window, PARTY_TRANSFER, "Transferir")

    def draw(self, window: pygame.Surface) -> None:
        character = self.character
        self.draw_details_background(window)
        if self.mode == "character":
            label = next((l for l, name in CLASSES if name == character.char_class),
                         character.char_class)
            self.draw_character_summary(window, character, label)
        elif self.mode == "equipment":
            _text(window, f"Equipamentos — {character.name}", (100, 90), self.title_font, GOLD)
            for index, (label, slot) in enumerate(EQUIPMENT_SLOTS):
                item = getattr(character, f"equipped_{slot}")
                _text(window, f"{label}: {item or 'Nenhum'}", (100, 210 + index * 65), self.font)
            _text(window, "Mochila", (780, 150), self.font, GOLD)
        elif self.mode == "spells":
            _text(window, f"Preparar magias — {character.name}", (100, 90), self.title_font, GOLD)
            _text(window,
                  f"Selecionadas: {len(self.spell_selection)}/{character.prepared_spell_limit}",
                  (100, 160), self.font)
            _text(window, "Clique nas magias conhecidas para selecionar; confirme as alterações.",
                  (100, 210), self.small_font)
            _text(window, "Trocas: descanso longo (mago/clérigo/paladino/patrulheiro);",
                  (100, 250), self.small_font)
            _text(window, "feiticeiro: ao subir de nível.", (100, 280), self.small_font)
            for index, line in enumerate(wrap(self.message, 90)):
                _text(window, line, (100, 350 + index * 30), self.small_font, GOLD)
        else:
            _text(
                window,
                f"Aprender magias — nível {character.level + 1}",
                (100, 90),
                self.title_font,
                GOLD,
            )
            _text(
                window,
                f"Selecionadas: {len(self.spell_selection)}/"
                f"{character.level_up_spell_choice_limit}",
                (100, 160),
                self.font,
            )
            _text(
                window,
                "Escolha novas magias da lista da classe. Elas ficarão conhecidas; "
                "magias de nível 1+ poderão ser preparadas depois; truques ficam "
                "disponíveis imediatamente.",
                (100, 210),
                self.small_font,
            )
            for index, line in enumerate(wrap(self.message, 90)):
                _text(window, line, (100, 350 + index * 30), self.small_font, GOLD)

        rect = self.list_rect()
        pygame.draw.rect(window, BUTTON_DISABLED, rect)
        pygame.draw.rect(window, GOLD, rect, 2)
        previous_clip = window.get_clip()
        window.set_clip(rect.inflate(-12, -8))
        visible = rect.height // DETAILS_LINE_HEIGHT
        rows = self.backpack_rows() if self.mode == "equipment" else []
        for index, line in enumerate(self.party_lines()[self.scroll:self.scroll + visible]):
            if self.mode == "equipment":
                row_index = self.scroll + index
                if row_index < len(rows) and rows[row_index][0] is self.selected_item:
                    pygame.draw.rect(window, BUTTON,
                                     (rect.x + 8, rect.y + 5 + index * DETAILS_LINE_HEIGHT,
                                      rect.width - 16, DETAILS_LINE_HEIGHT))
            _text(window, line,
                  (rect.x + 15, rect.y + 8 + index * DETAILS_LINE_HEIGHT),
                  self.small_font)
        window.set_clip(previous_clip)
        if self.mode == "equipment":
            self.draw_item_actions(window)
        _text(window, "Roda do mouse ou setas: rolar", (100, 863), self.small_font)
        _button(window, DETAILS_BACK, "Sair" if self.mode == "character" else "Voltar")
        if self.mode == "character":
            _button(window, PARTY_EQUIPMENT, "Equipamentos")
            _button(
                window, LEVEL_UP_BUTTON, "Aumentar nível",
                enabled=character.can_level_up,
            )
            if character.prepared_spell_limit:
                _button(window, PARTY_SPELLS, "Magias")
        elif self.mode == "spells":
            _button(window, PARTY_EQUIPMENT, "Confirmar")
        elif self.mode == "level_up_spells":
            _button(window, PARTY_EQUIPMENT, "Subir nível")
        if len(self.ctx.party) > 1 and self.mode != "level_up_spells":
            _button(window, PARTY_PREVIOUS, "<")
            _button(window, PARTY_NEXT, ">")
            _text(window, f"{self.member_index + 1}/{len(self.ctx.party)}",
                  (768, PARTY_PREVIOUS.centery), self.font, GOLD, True)

    # --- input -----------------------------------------------------------
    def handle_event(self, event: pygame.event.Event) -> Transition:
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            if self.mode == "character":
                return Transition.pop()
            if self.mode == "level_up_spells":
                self.spell_selection = []
            self.mode = "character"
            self.scroll = 0
            self.clear_selection()
            return NONE
        if event.type == pygame.MOUSEWHEEL:
            self.scroll = max(0, min(self.max_scroll(), self.scroll - event.y))
        elif event.type == pygame.KEYDOWN and event.key in (pygame.K_UP, pygame.K_DOWN):
            step = -1 if event.key == pygame.K_UP else 1
            self.scroll = max(0, min(self.max_scroll(), self.scroll + step))
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            return self._handle_click(event.pos)
        return NONE

    def _handle_click(self, pos) -> Transition:
        if DETAILS_BACK.collidepoint(pos):
            if self.mode == "character":
                return Transition.pop()
            if self.mode == "level_up_spells":
                self.spell_selection = []
            self.mode = "character"
            self.scroll = 0
            self.clear_selection()
            return NONE
        if self.mode == "character" and PARTY_EQUIPMENT.collidepoint(pos):
            self.mode = "equipment"
            self.scroll = 0
            self.clear_selection()
            return NONE
        if self.mode == "character" and LEVEL_UP_BUTTON.collidepoint(pos):
            if self.character.can_level_up:
                if self.character.level_up_spell_candidates():
                    self.open_level_up_spell_mode()
                else:
                    self.character.level_up()
                    self.message = f"Nível aumentado para {self.character.level}."
            return NONE
        if (self.mode == "character" and PARTY_SPELLS.collidepoint(pos)
                and self.character.prepared_spell_limit):
            self.open_spell_mode()
            return NONE
        if self.mode == "spells" and PARTY_EQUIPMENT.collidepoint(pos):
            try:
                self.character.prepare_spells(self.spell_selection)
                self.message = "Magias preparadas."
            except ValueError as exc:
                self.message = f"Não foi possível preparar magias: {exc}"
            return NONE
        if self.mode == "level_up_spells" and PARTY_EQUIPMENT.collidepoint(pos):
            available = set(self.character.level_up_spell_candidates())
            limit = self.character.level_up_spell_choice_limit
            if (not self.character.can_level_up or len(self.spell_selection) > limit
                    or any(spell not in available for spell in self.spell_selection)):
                self.message = "A seleção de magias não é válida para este nível."
                return NONE
            learned = self.spell_selection.copy()
            self.character.level_up()
            for spell in learned:
                self.character.learn_spell(spell)
            self.mode = "character"
            self.scroll = 0
            self.message = f"Nível aumentado para {self.character.level}."
            if learned:
                self.message += " Magias aprendidas: " + ", ".join(
                    spell.name for spell in learned
                ) + "."
            else:
                self.message += " Nenhuma magia nova aprendida."
            self.spell_selection = []
            return NONE
        if (len(self.ctx.party) > 1 and self.mode != "level_up_spells"
                and (PARTY_PREVIOUS.collidepoint(pos) or PARTY_NEXT.collidepoint(pos))):
            step = -1 if PARTY_PREVIOUS.collidepoint(pos) else 1
            self.member_index = (self.member_index + step) % len(self.ctx.party)
            self.scroll = 0
            self.clear_selection()
            if self.mode == "spells":
                if self.character.prepared_spell_limit:
                    self.open_spell_mode()
                else:
                    self.mode = "character"
            return NONE
        if self.mode == "equipment":
            self._handle_backpack_click(pos)
            return NONE
        if (self.mode in ("spells", "level_up_spells")
                and DETAILS_LIST.inflate(-12, -8).collidepoint(pos)):
            relative = (pos[1] - DETAILS_LIST.y - 8) // DETAILS_LINE_HEIGHT
            index = relative + self.scroll
            candidates = self.spell_candidates()
            if (0 <= relative < DETAILS_LIST.height // DETAILS_LINE_HEIGHT
                    and index < len(candidates)):
                spell = candidates[index]
                if spell in self.spell_selection:
                    self.spell_selection.remove(spell)
                else:
                    if self.mode == "level_up_spells":
                        limit = self.character.level_up_spell_choice_limit
                        if len(self.spell_selection) >= limit:
                            self.message = f"Você pode escolher no máximo {limit} magias."
                            return NONE
                    self.spell_selection.append(spell)
                self.message = ""
            return NONE
        return NONE

    def _handle_backpack_click(self, pos):
        if BACKPACK_LIST.inflate(-12, -8).collidepoint(pos):
            relative = (pos[1] - BACKPACK_LIST.y - 8) // DETAILS_LINE_HEIGHT
            rows = self.backpack_rows()
            index = relative + self.scroll
            if (0 <= relative < BACKPACK_LIST.height // DETAILS_LINE_HEIGHT
                    and index < len(rows)):
                self.clear_selection()
                self.selected_item = rows[index][0]
            return
        item = self.selected_item
        if item is None:
            return
        if self.target_index is not None:
            if TARGET_PREVIOUS.collidepoint(pos) or TARGET_NEXT.collidepoint(pos):
                step = -1 if TARGET_PREVIOUS.collidepoint(pos) else 1
                if self.target_action == "transfer":
                    recipients = [
                        index for index in range(len(self.ctx.party))
                        if index != self.member_index
                    ]
                    current = recipients.index(self.target_index)
                    self.target_index = recipients[
                        (current + step) % len(recipients)
                    ]
                else:
                    self.target_index = (self.target_index + step) % len(self.ctx.party)
            elif TARGET_CANCEL.collidepoint(pos):
                self.target_index = None
                self.target_action = None
            elif TARGET_CONFIRM.collidepoint(pos):
                self.apply_item()
        elif isinstance(item, Ring) and (
                PARTY_ACTION.collidepoint(pos)
                or RING_RIGHT_BUTTON.collidepoint(pos)):
            if PARTY_ACTION.collidepoint(pos):
                self.apply_item("ring_left")
            elif RING_RIGHT_BUTTON.collidepoint(pos):
                self.apply_item("ring_right")
        elif isinstance(item, (Weapon, Armor, Shield)) and PARTY_ACTION.collidepoint(pos):
            self.apply_item()
        elif (getattr(item, "consumable", False) and callable(getattr(item, "use", None))
              and PARTY_ACTION.collidepoint(pos)):
            self.target_action = "use"
            self.target_index = self.member_index
            if len(self.ctx.party) == 1:
                self.apply_item()
        elif PARTY_TRANSFER.collidepoint(pos):
            recipients = [
                index for index in range(len(self.ctx.party))
                if index != self.member_index
            ]
            if not recipients:
                self.message = "Não há outro personagem no grupo para receber o item."
                return
            self.target_action = "transfer"
            self.target_index = recipients[0]
