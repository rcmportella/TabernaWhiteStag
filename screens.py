"""Screen stack and transition protocol.

A ``Screen`` is one drawable, event-handling unit. The ``ScreenManager`` owns
a stack of them: the bottom screen is drawn first, the top screen last (so
modals naturally overlay). Only the top screen receives events each frame.

Screens signal intent by returning a ``Transition`` from ``handle_event`` (or
by calling ``manager.push/replace/pop`` directly). The manager applies the
transition at the end of the event loop, so screens never mutate the stack
themselves. Synchronous subroutines can request a deferred transition through
``ScreenManager.request_transition``.

Replacing the old scattered ``if self.X is not None: ... elif self.Y ...``
chain in ``Tavern`` with this single stack is the whole point of the refactor.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import pygame


@dataclass(frozen=True)
class Transition:
    """What a Screen tells the manager to do with the stack.

    Immutable so callbacks can safely compose and return one without worrying
    that a caller will mutate it.
    """
    kind: str                       # "none" | "push" | "replace" | "pop" | "pop_to" | "quit"
    screen: Optional["Screen"] = None
    tag: Optional[str] = None       # target tag for "pop_to"

    @classmethod
    def push(cls, screen: "Screen") -> "Transition":
        return cls("push", screen)

    @classmethod
    def replace(cls, screen: "Screen") -> "Transition":
        return cls("replace", screen)

    @classmethod
    def pop(cls) -> "Transition":
        return cls("pop")

    @classmethod
    def pop_to(cls, tag: str) -> "Transition":
        return cls("pop_to", tag=tag)

    @classmethod
    def quit(cls) -> "Transition":
        return cls("quit")

    @classmethod
    def reset(cls, screen: "Screen") -> "Transition":
        """Clear the entire stack and push ``screen`` as the new root.

        Used for "go back to title screen" — the title was replaced (not
        pushed) when the game started, so ``pop_to("title")`` can't find it.
        ``reset`` discards the entire game stack and starts fresh.
        """
        return cls("reset", screen)


# Sentinel: "nothing to do, keep running". Returned by the default
# ``Screen.handle_event`` so subclasses can omit the return statement.
NONE = Transition("none")


class Screen:
    """Base class. Subclasses override ``draw`` and ``handle_event``.

    ``tag`` is an optional string identifier used by ``Transition.pop_to`` so
    a dialog deep in the stack can say "go back to the plaza" without knowing
    how many screens are above it.

    ``music_file`` is looped while this screen is on top. Screens sharing the
    same file keep it playing across transitions.

    ``ctx`` is the shared ``GameContext`` (party, hero, portraits, save slot,
    quest flags, etc.). Per-screen UI state (scroll position, selected item,
    draft spell list) lives on the Screen instance, not on ctx — that way it
    disappears cleanly when the screen is popped.
    """
    tag: Optional[str] = None
    music_file: Optional[Path] = None

    def __init__(self, ctx):
        self.ctx = ctx

    # --- lifecycle hooks -------------------------------------------------
    def on_enter(self) -> None: pass
    def on_leave(self) -> None: pass
    def on_pause(self) -> None: pass      # something was pushed on top of us
    def on_resume(self) -> None: pass     # we are the top again after a pop

    # --- per-frame -------------------------------------------------------
    def update(self, dt: float) -> None: pass
    def draw(self, window: pygame.Surface) -> None: pass

    def handle_event(self, event: pygame.event.Event) -> Transition:
        return NONE


class ScreenManager:
    """Owns the window, the shared context, and the screen stack.

    ``handle_event`` may return a single ``Transition`` or a list of them;
    lists are applied in order within the same frame. Returning a list is how
    a screen performs multi-step navigation in response to one click — e.g.
    ``[Transition.replace(tavern), Transition.push(theron_dialog)]``.
    """

    def __init__(self, window: pygame.Surface, ctx):
        self.window = window
        self.ctx = ctx
        # Give ctx a back-reference so screens/dialog callbacks can reach the
        # manager without us passing it through every constructor.
        ctx.manager = self
        self.stack: list[Screen] = []
        self.clock = pygame.time.Clock()
        self.running = True
        self._pending_transition: Optional[Transition] = None
        self._music_file: Optional[Path] = None

    @property
    def top(self) -> Optional[Screen]:
        return self.stack[-1] if self.stack else None

    @property
    def depth(self) -> int:
        return len(self.stack)

    def tags(self) -> list[str]:
        """Snapshot of the stack's tags, bottom-to-top. Useful for save/load."""
        return [s.tag for s in self.stack if s.tag is not None]

    # --- direct stack manipulation (callable from outside the loop too) ---
    def push(self, screen: Screen) -> None:
        self._apply(Transition.push(screen))

    def replace(self, screen: Screen) -> None:
        self._apply(Transition.replace(screen))

    def pop(self) -> None:
        self._apply(Transition.pop())

    def pop_to(self, tag: str) -> None:
        self._apply(Transition.pop_to(tag))

    def quit(self) -> None:
        self.running = False

    def request_transition(self, transition: Transition) -> None:
        """Apply a transition after the current screen callback returns."""
        if self._pending_transition is not None:
            raise RuntimeError("Já existe uma transição de tela pendente")
        self._pending_transition = transition

    def _take_pending_transition(self) -> Optional[Transition]:
        transition = self._pending_transition
        self._pending_transition = None
        return transition

    def _sync_music(self) -> None:
        music_file = self.top.music_file if self.top is not None else None
        if music_file == self._music_file:
            return
        if music_file is None:
            pygame.mixer.music.stop()
        else:
            pygame.mixer.music.load(str(music_file))
            pygame.mixer.music.play(loops=-1)
        self._music_file = music_file

    def _apply(self, t: Transition) -> None:
        if t.kind == "none":
            return
        if t.kind == "quit":
            self.running = False
            return

        if t.kind == "push":
            if self.stack:
                self.stack[-1].on_pause()
            self.stack.append(t.screen)
            t.screen.on_enter()

        elif t.kind == "replace":
            if self.stack:
                self.stack.pop().on_leave()
            self.stack.append(t.screen)
            t.screen.on_enter()

        elif t.kind == "pop":
            if self.stack:
                self.stack.pop().on_leave()
            if self.stack:
                self.stack[-1].on_resume()
            else:
                # Popping the root ends the run. ``main.py`` can interpret
                # this as "return to title" or "exit" depending on context.
                self.running = False

        elif t.kind == "pop_to":
            while self.stack and self.stack[-1].tag != t.tag:
                self.stack.pop().on_leave()
            if self.stack:
                self.stack[-1].on_resume()
            else:
                self.running = False

        elif t.kind == "reset":
            # Clear the entire stack (calling on_leave on each) and push the
            # new screen as the sole root. The manager keeps running.
            while self.stack:
                self.stack.pop().on_leave()
            self.stack.append(t.screen)
            t.screen.on_enter()

        self._sync_music()

    def run(self, root: Screen) -> None:
        """Main loop. Returns when the root is popped or ``quit()`` is called."""
        self.stack.append(root)
        root.on_enter()
        self._sync_music()
        while self.running and self.stack:
            pending = self._take_pending_transition()
            if pending is not None:
                self._apply(pending)
                if not self.running or not self.stack:
                    break
            dt = self.clock.tick(60) / 1000.0
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.running = False
                    break
                top = self.top
                if top is None:
                    break
                result = top.handle_event(event)
                pending = self._take_pending_transition()
                if pending is not None:
                    result = pending
                transitions = result if isinstance(result, list) else [result]
                for t in transitions:
                    if t.kind != "none":
                        self._apply(t)
                    if not self.running:
                        break
                if not self.running:
                    break
            if self.top is not None:
                self.top.update(dt)
            pending = self._take_pending_transition()
            if pending is not None:
                self._apply(pending)
                if not self.running or not self.stack:
                    break
            # Bottom-to-top so modals overlay whatever is underneath.
            for screen in self.stack:
                screen.draw(self.window)
            pygame.display.flip()
        while self.stack:
            self.stack.pop().on_leave()
        self._sync_music()
