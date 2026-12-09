"""Thin Screen adapters for the existing reusable classes.

``Dialog``, ``Blacksmith``, ``Store`` and ``PauseMenu`` already implement
``draw()`` and ``handle_event()`` returning strings/None. These adapters wrap
them so they fit the ``Screen`` protocol, translating those string returns
into ``Transition`` objects.

Dialog callbacks (like Castle's ``_leave``) set ``dialog.pending_transition``
to a ``Transition`` before calling ``dialog.close()``. The adapter reads that
attribute on close and propagates it to the manager — that's how a dialog
signals "go back to the plaza" or "replace me with the shop" without ever
touching the manager directly.
"""

from __future__ import annotations

import pygame

from character_creation import BUTTON, GOLD, RESULT_QUIT, TEXT
from pause_menu import RESULT_MENU
from screens import Screen, Transition, NONE


class DialogScreen(Screen):
    """Wraps a ``Dialog`` instance. ``dialog.host`` should be the GameContext."""

    def __init__(self, ctx, dialog, tag=None):
        super().__init__(ctx)
        self.dialog = dialog
        if tag is not None:
            self.tag = tag
        if tag in ("theron", "aveline"):
            from tavern import TAVERN_MUSIC
            self.music_file = TAVERN_MUSIC
        # Ensure Dialog has the attribute callbacks can write to.
        if not hasattr(dialog, "pending_transition"):
            dialog.pending_transition = None

    def on_enter(self) -> None:
        if not self.dialog.open:
            self.dialog.start_dialog()

    def draw(self, window: pygame.Surface) -> None:
        if self.dialog.open:
            self.dialog.draw(window)

    def handle_event(self, event: pygame.event.Event) -> Transition:
        if not self.dialog.open:
            # Already closed before the event arrived — pop ourselves.
            return Transition.pop()
        result = self.dialog.handle_event(event)
        if result == "closed":
            pending = getattr(self.dialog, "pending_transition", None)
            if pending is not None:
                return pending
            return Transition.pop()
        return NONE


class BlacksmithScreen(Screen):
    """Wraps the existing ``Blacksmith`` class unchanged."""

    tag = "blacksmith"

    def __init__(self, ctx, blacksmith=None):
        super().__init__(ctx)
        from blacksmith import Blacksmith
        self.ui = blacksmith if blacksmith is not None else Blacksmith(ctx.window, ctx.party)

    def draw(self, window: pygame.Surface) -> None:
        self.ui.draw()

    def handle_event(self, event: pygame.event.Event) -> Transition:
        result = self.ui.handle_event(event)
        return Transition.pop() if result == "exit" else NONE


class StoreScreen(Screen):
    """Wraps the existing ``Store`` class. Tagged with the shop's name so
    ``pop_to("plaza")`` from a dialog can unwind past it if needed."""

    def __init__(self, ctx, store, tag="store"):
        super().__init__(ctx)
        self.ui = store
        self.tag = tag

    def draw(self, window: pygame.Surface) -> None:
        self.ui.draw()

    def handle_event(self, event: pygame.event.Event) -> Transition:
        result = self.ui.handle_event(event)
        return Transition.pop() if result == "exit" else NONE


class PauseMenuScreen(Screen):
    """Wraps ``PauseMenu``.

    The original ``PauseMenu`` was constructed with a ``Tavern`` as host and
    called rendering helpers on it — ``host.text(...)``, ``host.button(...)``,
    ``host.title_font`` — and also accessed game state (``host.party``,
    ``host.hero``, ``host.save_slot``, etc.).

    We pass ``self`` as the host and provide the rendering helpers directly.
    Game-state attributes are delegated to the ``GameContext`` via
    ``__getattr__``, so PauseMenu works unchanged.

    Signaling: the adapter detects resume/quit via several conventions —
    string returns from ``handle_event``, or the old Tavern pattern of
    setting ``host.result = RESULT_QUIT``. If your PauseMenu uses a different
    convention (e.g. setting ``host.pause = None`` to resume), the detection
    below catches that too. Adjust if needed.
    """

    def __init__(self, ctx):
        super().__init__(ctx)
        from pause_menu import PauseMenu
        # Fonts PauseMenu expects on its host (matching Tavern's font sizes).
        self.font = pygame.font.Font(None, 30)
        self.small_font = pygame.font.Font(None, 25)
        self.title_font = pygame.font.Font(None, 48)
        # Transient signal slot PauseMenu may write to (old Tavern pattern).
        self.result = None
        # Pass OURSELF as the host — we provide the rendering helpers PauseMenu
        # calls on host.text/host.button/host.title_font, and __getattr__ below
        # delegates party/hero/save_slot/etc. to ctx.
        self.ui = PauseMenu(self)

    # --- persistent vs. transient attribute writes ----------------------
    # Attributes PauseMenu might WRITE that should persist on ctx (so they
    # survive after the pause menu closes). Everything else (result, pause,
    # font, etc.) stays on the adapter instance.
    _PERSISTENT = frozenset({"save_slot", "save_directory"})

    def __setattr__(self, name, value):
        # Delegate persistent state writes to ctx so save_slot updates survive.
        ctx = self.__dict__.get("ctx")
        if name in PauseMenuScreen._PERSISTENT and ctx is not None:
            setattr(ctx, name, value)
        else:
            object.__setattr__(self, name, value)

    # --- rendering helpers PauseMenu expects on its host -----------------
    def text(self, text, pos, font=None, color=TEXT, center=False):
        surface = (font or self.font).render(text, True, color)
        rect = surface.get_rect(center=pos) if center else surface.get_rect(topleft=pos)
        self.ctx.window.blit(surface, rect)

    def button(self, rect, label, selected=False):
        pygame.draw.rect(self.ctx.window, (130, 90, 40) if selected else BUTTON,
                         rect, border_radius=6)
        pygame.draw.rect(self.ctx.window, GOLD, rect, 2, border_radius=6)
        self.text(label, rect.center, center=True)

    @property
    def window(self):
        # PauseMenu likely reads host.window; delegate to ctx.
        return self.ctx.window

    # --- delegate game-state access to ctx -------------------------------
    def __getattr__(self, name):
        # Only called when normal lookup fails (i.e. the attribute isn't on
        # PauseMenuScreen itself). Delegate to ctx so PauseMenu can read
        # party, hero, save_slot, save_directory, quest journal, etc.
        ctx = self.__dict__.get("ctx")
        if ctx is None:
            raise AttributeError(name)
        return getattr(ctx, name)

    # --- apply_state: called by PauseMenu.load() -------------------------
    # This OVERRIDES the __getattr__ delegation because it's defined directly
    # on the class. PauseMenu.load() does:
    #   state = load_game(path)
    #   self.tavern.apply_state(state)
    #   self.tavern.save_slot = slot
    #   self.tavern.pause = None
    # We update ctx state here AND stash a pending Transition.reset(...) so
    # the next handle_event rebuilds the screen stack from the loaded
    # location. Without this, the user would see the old screen with the new
    # game state — e.g. the tavern screen with a plaza save's data.
    def apply_state(self, state) -> None:
        """Restore shared state from a saved GameState and stash a pending
        ``Transition.reset(...)`` that rebuilds the screen stack from the
        saved location tag."""
        self.ctx.apply_game_state(state)
        from guluvia import LOCATION_FACTORIES
        from tavern import TavernScreen
        load_tag = state.location
        # Map dialog-only tags to their parent map screen. "edrick"/"pelor"
        # were city screens in the original; now they're dialog tags, so load
        # to the plaza where those dialogs are opened from.
        if load_tag not in LOCATION_FACTORIES:
            load_tag = "plaza" if load_tag in ("edrick", "pelor") else "tavern"
        factory = LOCATION_FACTORIES.get(load_tag, lambda ctx: TavernScreen(ctx))
        object.__setattr__(self, "_pending_load",
                           Transition.reset(factory(self.ctx)))

    # --- save / load convenience methods ---------------------------------
    # PauseMenu imports savegame.save_game directly and calls host.game_state(),
    # so save_game() below is NOT called by PauseMenu — it's a convenience for
    # other callers. load_game() delegates to apply_state() above.

    def save_game(self, slot):
        """Save the current game to ``slot``. Updates ``ctx.save_slot``."""
        from savegame import save_game as _save_game, slot_path
        state = self.ctx.game_state()
        path = slot_path(slot, self.ctx.save_directory)
        _save_game(state, path)
        self.ctx.save_slot = slot

    def load_game(self, slot):
        """Load from ``slot``. Delegates to ``apply_state`` which stashes a
        pending ``Transition.reset(...)`` for the next handle_event."""
        from savegame import load_game as _load_game, slot_path, slot_exists, SaveError
        path = slot_path(slot, self.ctx.save_directory)
        if not slot_exists(path):
            raise SaveError(f"O slot {slot} está vazio.")
        state = _load_game(path)
        self.apply_state(state)
        self.ctx.save_slot = slot

    # --- Screen protocol -------------------------------------------------
    def draw(self, window: pygame.Surface) -> None:
        self.ui.draw()

    def handle_event(self, event: pygame.event.Event) -> Transition:
        # NOTE: ESC is NOT intercepted here. PauseMenu handles ESC itself:
        #  - ESC in "menu" mode → host.pause = None (resume)
        #  - ESC in a confirmation mode → go back to slot selection
        #  - ESC in slot selection → SlotSelector returns "cancel" → mode = "menu"
        # All of these are handled inside self.ui.handle_event below; the
        # resulting signal (pause=None) is detected afterwards.
        # Reset transient signal before handling, so we can detect what
        # PauseMenu sets during this event.
        self.result = None
        result = self.ui.handle_event(event)

        # Priority 1: pending load transition (set by apply_state during load).
        # Takes priority over everything because ctx state already changed —
        # returning anything else would show the wrong screen.
        pending = self.__dict__.pop("_pending_load", None)
        if pending is not None:
            return pending

        # Priority 2: host.result = RESULT_QUIT (exit the game).
        if self.result == RESULT_QUIT:
            return Transition.quit()

        # Priority 3: host.result = RESULT_MENU (go back to title screen).
        # PauseMenu sets this when the user picks "Tela Principal".
        if self.result == RESULT_MENU:
            from main import TitleScreen
            return Transition.reset(TitleScreen(self.ctx))

        # Priority 4: host.pause = None (resume — close the pause menu).
        # PauseMenu sets this for: RESUME button, ESC in menu mode, after load.
        if self.__dict__.get("pause", "unset") is None:
            return Transition.pop()

        # Priority 5: string returns from PauseMenu.handle_event.
        # "party" → push PartyViewScreen on top of the pause menu. Popping the
        # party view returns here, so the flow is:
        #   [Map, PauseMenu] → click "Grupo" → [Map, PauseMenu, PartyView]
        #   → close party view → [Map, PauseMenu] → resume → [Map]
        if isinstance(result, str):
            if result == "party":
                from tavern import PartyViewScreen
                return Transition.push(PartyViewScreen(self.ctx, "character"))
            if result in ("exit", "quit"):
                return Transition.quit()
            if result in ("resume", "close", "back"):
                return Transition.pop()

        return NONE
