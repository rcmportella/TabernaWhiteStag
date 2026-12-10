"""Game bootstrap.

The old ``main.py`` did menu animation, save-slot picking, and the game loop
all in one function. With the new architecture the game loop lives in
``ScreenManager.run``; ``main.py`` builds the ``GameContext``, builds the
manager, and runs a ``TitleScreen`` as the root.

Save/load rebuilds the screen stack from the saved location tag using
``guluvia.LOCATION_FACTORIES`` (for map locations) or ``TavernScreen`` as the
default fallback.

Run::

    python main.py
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

import pygame

from character_creation import BUTTON, GOLD, TEXT, run_character_creation, RESULT_NEXT, RESULT_QUIT
from game_context import GameContext, NPC_PORTRAITS_DIR
from party import Party
from quests import QuestJournal
from savegame import (
    SAVE_PATH, SaveError, last_saved_slot, load_game as load_saved_game,
    slot_exists, slot_path,
)
from save_slots import SlotSelector
from screens import Screen, ScreenManager, Transition, NONE
from pause_menu import BOX, NO_BUTTON, YES_BUTTON

# Import dialog/location modules for their side effect of registering their
# builders with guluvia.DIALOG_FACTORIES and LOCATION_FACTORIES. These must
# be imported before the manager starts running so hotspots can find them.
import castle   # noqa: F401  (registers "castle" dialog)
import pelor    # noqa: F401  (registers "pelor" dialog)
import edrick   # noqa: F401  (registers "edrick" dialog)
import marten   # noqa: F401  (registers "marten" dialog)
import grick   # noqa: F401  (registers "grick" dialog)
import MereHaunted  # noqa: F401  (registers "mere_haunted" dialog)
import meretemple  # noqa: F401  (registers "meretemple" dialog)
import tavern   # noqa: F401  (registers "theron" + "aveline" dialogs; defines TavernScreen)


BACKGROUND_DIR = Path(__file__).resolve().parent / "Resources" / "Background"


# ---------------------------------------------------------------------------
# TitleScreen — replaces the old menu/animation logic.
# ---------------------------------------------------------------------------
class TitleScreen(Screen):
    tag = "title"
    music_file = tavern.TAVERN_MUSIC
    background_name = "TavernaWhiteStag.png"
    show_title = True

    def __init__(self, ctx):
        super().__init__(ctx)
        self.font = pygame.font.Font(None, 28)
        self.message = ""
        self.slot_selector: Optional[SlotSelector] = None
        self.pending_continue_slot: Optional[int] = None

        self.background = pygame.image.load(
            str(BACKGROUND_DIR / self.background_name)).convert()
        self.title = (
            pygame.image.load(str(BACKGROUND_DIR / "Titulo.png")).convert_alpha()
            if self.show_title else None
        )
        self.menu = pygame.image.load(
            str(BACKGROUND_DIR / "Menu.png")).convert_alpha()
        self.menu = pygame.transform.smoothscale(
            self.menu,
            (round(self.menu.get_width() * 0.5), round(self.menu.get_height() * 0.5)),
        )
        self.menu_rect = self.menu.get_rect(bottomright=self.background.get_rect().bottomright)

        button_specs = {
            "new_game": pygame.Rect(28, 54, 934, 208),
            "continue": pygame.Rect(28, 282, 934, 208),
            "load_game": pygame.Rect(28, 510, 934, 208),
            "exit": pygame.Rect(28, 740, 934, 208),
        }
        self.buttons = {
            name: pygame.Rect(
                round(rect.x * 0.5), round(rect.y * 0.5),
                round(rect.width * 0.5), round(rect.height * 0.5),
            ).move(self.menu_rect.topleft)
            for name, rect in button_specs.items()
        }
        self._animation_start = pygame.time.get_ticks()
        self._animation_duration = 1000

    # --- drawing ---------------------------------------------------------
    def draw(self, window: pygame.Surface) -> None:
        window.blit(self.background, (0, 0))
        elapsed = pygame.time.get_ticks() - self._animation_start
        animating = self.title is not None and elapsed < self._animation_duration
        if self.title is not None:
            scale = (1 - 0.7 * min(elapsed / self._animation_duration, 1)) if animating else 0.3
            width = round(self.title.get_width() * scale)
            height = round(self.title.get_height() * scale)
            window.blit(
                pygame.transform.smoothscale(self.title, (width, height)),
                ((self.background.get_width() - width) // 2,
                 self.background.get_height() - height),
            )
        if not animating:
            window.blit(self.menu, self.menu_rect)
        if self.message:
            text = self.font.render(self.message, True, (255, 215, 160))
            window.blit(text, (30, 30))
        if self.slot_selector is not None:
            self.slot_selector.draw()
        if self.pending_continue_slot is not None:
            shade = pygame.Surface(window.get_size(), pygame.SRCALPHA)
            shade.fill((0, 0, 0, 180))
            window.blit(shade, (0, 0))
            pygame.draw.rect(window, (20, 14, 10), BOX, border_radius=8)
            pygame.draw.rect(window, GOLD, BOX, 2, border_radius=8)
            for text, y in (
                (f"Carregar o último salvamento (slot {self.pending_continue_slot})?", 370),
                ("O progresso em memória será perdido.", 405),
            ):
                image = self.font.render(text, True, TEXT)
                window.blit(image, image.get_rect(center=(768, y)))
            for rect, label in ((YES_BUTTON, "Sim"), (NO_BUTTON, "Não")):
                pygame.draw.rect(window, BUTTON, rect, border_radius=6)
                pygame.draw.rect(window, GOLD, rect, 2, border_radius=6)
                image = self.font.render(label, True, TEXT)
                window.blit(image, image.get_rect(center=rect.center))

    # --- input -----------------------------------------------------------
    def handle_event(self, event: pygame.event.Event) -> Transition:
        # Sub-modal: slot selector open
        if self.slot_selector is not None:
            selection = self.slot_selector.handle_event(event)
            if selection == "cancel":
                self.slot_selector = None
                return NONE
            if isinstance(selection, int):
                slot = selection
                self.slot_selector = None
                return self._load_slot(slot)
            return NONE
        # Sub-modal: "are you sure?" confirmation
        if self.pending_continue_slot is not None:
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self.pending_continue_slot = None
                return NONE
            if (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
                    and NO_BUTTON.collidepoint(event.pos)):
                self.pending_continue_slot = None
                return NONE
            if (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
                    and YES_BUTTON.collidepoint(event.pos)):
                slot = self.pending_continue_slot
                self.pending_continue_slot = None
                return self._load_slot(slot)
            return NONE
        # Main menu buttons
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return NONE
        for name, rect in self.buttons.items():
            if rect.collidepoint(event.pos):
                if name == "exit":
                    return Transition.quit()
                if name == "new_game":
                    return self._start_new_game()
                if name == "continue":
                    return self._continue()
                if name == "load_game":
                    self.slot_selector = SlotSelector(
                        self.ctx.window, SAVE_PATH.parent, "carregar")
                    return NONE
        return NONE

    # --- actions ---------------------------------------------------------
    def _start_new_game(self) -> Transition:
        result, character = run_character_creation(self.ctx.window, self.background)
        if result == RESULT_QUIT:
            return Transition.quit()
        if result != RESULT_NEXT:
            return NONE
        # Reset ctx for a new game.
        self.ctx.hero = character
        self.ctx.party = Party(character)
        self.ctx.recruits = []
        self.ctx._build_recruits()
        self.ctx.quests = QuestJournal()
        self.ctx.theron_intro_seen = False
        self.ctx.theron_rumors_heard = set()
        self.ctx.aveline_intro_seen = False
        self.ctx.aveline_rumors_heard = set()
        self.ctx.save_slot = None
        self.ctx.game_over = False
        # Replace title with the tavern, then push Theron's intro dialog on
        # top. Returning a list applies both in one frame.
        from tavern import TavernScreen
        from guluvia import DIALOG_FACTORIES
        from adapters import DialogScreen
        tavern = TavernScreen(self.ctx)
        dialog = DIALOG_FACTORIES["theron"](self.ctx)
        dialog.start_dialog()
        self.ctx.theron_intro_seen = True
        return [
            Transition.replace(tavern),
            Transition.push(DialogScreen(self.ctx, dialog, tag="theron")),
        ]

    def _continue(self) -> Transition:
        try:
            slot = last_saved_slot(SAVE_PATH.parent)
        except (SaveError, OSError) as exc:
            self.message = f"Erro ao identificar o último salvamento: {exc}"
            return NONE
        if slot is None:
            self.message = "Nenhum jogo salvo encontrado."
            return NONE
        # If a game is already running, ask before overwriting.
        if self.ctx.manager.depth > 1:
            self.pending_continue_slot = slot
            return NONE
        return self._load_slot(slot)

    def _load_slot(self, slot: int) -> Transition:
        path = slot_path(slot, SAVE_PATH.parent)
        try:
            if not slot_exists(path):
                self.message = f"O slot {slot} está vazio."
                return NONE
            state = load_saved_game(path)
        except (SaveError, OSError, pygame.error) as exc:
            self.message = f"Erro ao carregar: {exc}"
            return NONE
        self.ctx.apply_game_state(state)
        self.ctx.save_slot = slot
        self.ctx.game_over = False
        # Rebuild the stack from the saved location tag.
        from guluvia import LOCATION_FACTORIES
        from tavern import TavernScreen
        factory = LOCATION_FACTORIES.get(state.location, lambda ctx: TavernScreen(ctx))
        return Transition.replace(factory(self.ctx))


class GameOverScreen(TitleScreen):
    tag = "game_over"
    music_file = None
    background_name = "GameOver.png"
    show_title = False


# ---------------------------------------------------------------------------
# Bootstrap
# ---------------------------------------------------------------------------
def _build_context() -> GameContext:
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    pygame.init()
    background = pygame.image.load(str(BACKGROUND_DIR / "TavernaWhiteStag.png"))
    window = pygame.display.set_mode(background.get_size())
    pygame.display.set_caption("Taverna White Stag")
    background = background.convert()

    # Placeholder hero until character creation / load replaces it.
    from character import Character
    hero = Character("Herói", "Fighter")
    tavern_bg = pygame.image.load(
        str(Path(__file__).resolve().parent / "Resources" / "Background" / "TabernaPrincipal.png")
    ).convert()
    npc_portrait_names = (
        "Theron", "Aveline", "Edrick", "Alarico", "BaronesaDHmiss",
        "Grick", "Marten", "malachar_vane",
    )
    npc_portraits = {
        name: pygame.transform.smoothscale(
            pygame.image.load(str(NPC_PORTRAITS_DIR / f"{name}.png")).convert_alpha(),
            (165, 165),
        )
        for name in npc_portrait_names
    }

    return GameContext(
        window=window,
        hero=hero,
        tavern_background=tavern_bg,
        npc_portraits=npc_portraits,
    )


def main() -> None:
    ctx = _build_context()
    manager = ScreenManager(ctx.window, ctx)
    title = TitleScreen(ctx)
    manager.run(title)
    pygame.quit()


if __name__ == "__main__":
    main()
