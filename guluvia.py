"""City map and county map screens.

Three screen types in the game:
  1. **Map screens** (this file) — full-screen location views with clickable
     hotspots. Navigation is purely hotspot-driven: click a hotspot to
     ``Transition.replace`` (move to another map) or ``Transition.push``
     (open a dialog/shop on top). No back button.
  2. **Dialog/shop screens** (adapters.py) — Theron, Aveline, Edrick, Pelor,
     Castle, Blacksmith, Store. These are pushed on top of a map screen and
     ``Transition.pop`` back to it when closed.
  3. **CountyScreen** (unique) — like a map screen but also tracks the
     player's current position (``ctx.county_location``) and computes travel
     time between locations. Clicking the current location enters it;
     clicking a different one shows a travel confirmation.

To add a new town/location: add a ``MapScreen`` subclass, register it in
``screen_registry``, and add a ``Hotspot`` on whatever map leads to it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

import pygame

from character_creation import BUTTON, GOLD, TEXT
from quests import MERE_INVESTIGATE_STAGE, MERE_PLAZA_CLEARED_STAGE, mere_plaza_cleared
from screen_registry import DIALOG_FACTORIES, LOCATION_FACTORIES
from screens import Screen, Transition, NONE


BACKGROUND_DIR = Path(__file__).resolve().parent / "Resources" / "Background"
HOMECOMING_MUSIC = Path(__file__).resolve().parent / "Resources" / "Music" / "397_Homecoming.mp3"
ARGENTA_CASTLE_MUSIC = Path(__file__).resolve().parent / "Resources" / "Music" / "O_Trono_de_Raizes.mp3"
MAP_SIZE = (1536, 1024)
COUNTY_SIZE = (1024, 1536)


# ---------------------------------------------------------------------------
# Hotspot — a clickable rectangle on a map that produces a Transition.
# ---------------------------------------------------------------------------
class Hotspot:
    __slots__ = ("label", "rect", "on_click", "message")

    def __init__(self, label: str, rect: pygame.Rect,
                 on_click: Optional[Callable] = None, message: str = ""):
        self.label = label
        self.rect = rect
        self.on_click = on_click
        self.message = message

    def click(self, ctx) -> Transition:
        if self.on_click is None:
            ctx.map_message = self.message or f"{self.label}: disponível futuramente."
            return NONE
        return self.on_click(ctx)


# --- hotspot factory helpers ----------------------------------------------
def _to(tag: str) -> Callable:
    """Navigate to another map screen (replace)."""
    def factory(ctx):
        return Transition.replace(LOCATION_FACTORIES[tag](ctx))
    return factory


def _to_county(ctx):
    manager = getattr(ctx, "manager", None)
    if manager is not None and "county" in manager.tags():
        return Transition.pop_to("county")
    return Transition.replace(CountyScreen(ctx))


def _leave_mere(ctx, from_dialog=False):
    county = _to_county(ctx)
    return [Transition.pop(), county] if from_dialog and county.kind == "replace" else county


def _push_dialog(factory_name: str) -> Callable:
    """Open a dialog on top of the current map (push)."""
    def factory(ctx):
        dialog = DIALOG_FACTORIES[factory_name](ctx)
        from adapters import DialogScreen
        return Transition.push(DialogScreen(ctx, dialog, tag=factory_name))
    return factory


def _push_blacksmith(ctx) -> Transition:
    from adapters import BlacksmithScreen
    return Transition.push(BlacksmithScreen(ctx))


# ---------------------------------------------------------------------------
# MapScreen — base class for type 1 (hotspot-driven) screens.
#
# No back button. Navigation is entirely via hotspots. Subclasses just
# declare BACKGROUND_FILE, MAP_SIZE, and HOTSPOTS.
# ---------------------------------------------------------------------------
class MapScreen(Screen):
    BACKGROUND_FILE: str = ""
    MAP_SIZE: tuple = MAP_SIZE
    HOTSPOTS: list = []

    _backgrounds: dict = {}   # class-level cache shared across instances

    def __init__(self, ctx):
        super().__init__(ctx)
        if not hasattr(ctx, "map_message"):
            ctx.map_message = ""
        self.message = ctx.map_message

    # --- background ------------------------------------------------------
    @property
    def background_file(self) -> str:
        return self.BACKGROUND_FILE

    @property
    def background(self) -> pygame.Surface:
        key = (self.background_file, self.ctx.window.get_size())
        if key not in MapScreen._backgrounds:
            image = pygame.image.load(str(BACKGROUND_DIR / self.background_file)).convert()
            rect = self.image_rect()
            surface = pygame.Surface(self.ctx.window.get_size())
            surface.fill((20, 14, 10))
            surface.blit(pygame.transform.smoothscale(image, rect.size), rect)
            MapScreen._backgrounds[key] = surface
        return MapScreen._backgrounds[key]

    def image_rect(self) -> pygame.Rect:
        width, height = self.ctx.window.get_size()
        scale = min(width / self.MAP_SIZE[0], height / self.MAP_SIZE[1])
        size = (round(self.MAP_SIZE[0] * scale), round(self.MAP_SIZE[1] * scale))
        return pygame.Rect((0, 0), size).move(
            (width - size[0]) // 2, (height - size[1]) // 2)

    # --- interaction helpers --------------------------------------------
    def hotspot_at(self, pos) -> Optional[Hotspot]:
        image_rect = self.image_rect()
        if not image_rect.collidepoint(pos):
            return None
        map_pos = (
            (pos[0] - image_rect.x) * self.MAP_SIZE[0] / image_rect.width,
            (pos[1] - image_rect.y) * self.MAP_SIZE[1] / image_rect.height,
        )
        return next((h for h in self.HOTSPOTS if h.rect.collidepoint(map_pos)), None)

    # --- drawing ---------------------------------------------------------
    def draw(self, window: pygame.Surface) -> None:
        window.blit(self.background, (0, 0))
        mouse_pos = pygame.mouse.get_pos()
        hovered = self.hotspot_at(mouse_pos)
        if hovered and not self.message:
            self._draw_label(window, hovered.label)
        elif self.message:
            self._draw_label(window, self.message, color=GOLD)
        # Subclasses (CountyScreen) can override _draw_extras to add markers.
        self._draw_extras(window)

    def _draw_extras(self, window: pygame.Surface) -> None:
        """Hook for subclasses to draw location markers, highlights, etc."""
        pass

    def _draw_label(self, window, text, color=TEXT):
        font = pygame.font.Font(None, 30)
        max_width = window.get_width() - 48
        lines = []
        line = ""
        for word in text.split():
            candidate = f"{line} {word}".strip()
            if line and font.size(candidate)[0] > max_width:
                lines.append(line)
                line = word
            else:
                line = candidate
        if line or not lines:
            lines.append(line)
        surfaces = [font.render(part, True, color) for part in lines]
        content_width = max(surface.get_width() for surface in surfaces)
        content_height = font.get_linesize() * len(surfaces)
        rect = pygame.Rect(
            (window.get_width() - content_width) // 2,
            20,
            content_width,
            content_height,
        )
        panel = rect.inflate(24, 16)
        pygame.draw.rect(window, (20, 14, 10), panel, border_radius=6)
        pygame.draw.rect(window, GOLD, panel, 2, border_radius=6)
        for index, surface in enumerate(surfaces):
            window.blit(surface, (rect.x, rect.y + index * font.get_linesize()))

    # --- input -----------------------------------------------------------
    def handle_event(self, event: pygame.event.Event) -> Transition:
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            from adapters import PauseMenuScreen
            return Transition.push(PauseMenuScreen(self.ctx))
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            hotspot = self.hotspot_at(event.pos)
            if hotspot is not None:
                self.message = ""
                self.ctx.map_message = ""
                return hotspot.click(self.ctx)
        return NONE


# ---------------------------------------------------------------------------
# Town screens — type 1 map screens within the town of Guluvia.
# ---------------------------------------------------------------------------
class OutsideScreen(MapScreen):
    """The streets of Guluvia town. Hotspots lead to the tavern, blacksmith,
    plaza."""
    tag = "outside"
    music_file = HOMECOMING_MUSIC
    BACKGROUND_FILE = "Guluvia.png"

    HOTSPOTS = [
        Hotspot("Taverna", pygame.Rect(0, 60, 460, 900),
                on_click=_to("tavern")),
        Hotspot("Loja de armas e armaduras", pygame.Rect(1270, 520, 266, 445),
                on_click=_push_blacksmith),
        Hotspot("Estátua — Praça", pygame.Rect(805, 560, 95, 235),
                on_click=_to("plaza")),
    ]


class PlazaScreen(MapScreen):
    """The plaza of Guluvia. Hotspots lead to Edrick's shop, the market, the
    temple, or out of town to the county map."""
    tag = "plaza"
    music_file = HOMECOMING_MUSIC
    BACKGROUND_FILE = "PlazadeGuluvia.png"

    HOTSPOTS = [
        Hotspot("Loja do Edrick", pygame.Rect(698, 599, 442, 237),
            on_click=_push_dialog("edrick")),
        Hotspot("Loja de Magica", pygame.Rect(11, 551, 309, 293),
            on_click=_push_dialog("marten")),
        Hotspot("Templo de Pelor", pygame.Rect(612, 230, 425, 357),
            on_click=_push_dialog("pelor")),
        Hotspot("Castelo de Guluvia", pygame.Rect(237, 51, 367, 198),
            on_click=_push_dialog("castle")),
        Hotspot("Casa do Grick", pygame.Rect(174, 392, 191, 155),
            on_click=_push_dialog("grick")),
        Hotspot("Saida de Guluvia", pygame.Rect(1198, 426, 223, 280),
            on_click=_to("county")),
        # Walk back to the streets.
        Hotspot("Plaza da Taverna", pygame.Rect(1447, 244, 85, 774),
            on_click=_to("outside")),
    ]

class PalaceArgenta(MapScreen):
    """The Palace of Princess Argenta. Leads to the palace gate and back
    to the county map."""
    tag = "silver_palace"
    music_file = ARGENTA_CASTLE_MUSIC
    BACKGROUND_FILE = "CasteloPrincesaArgenta.png"

    HOTSPOTS = [
        Hotspot("Portão do Palácio", pygame.Rect(819, 530, 123, 164),
            message="Entrada: disponível futuramente."),
        Hotspot("Voltar ao mapa do condado", pygame.Rect(566, 913, 481, 109),
            on_click=_to_county),
    ]

    def on_enter(self) -> None:
        self.ctx.county_location = self.tag


# ---------------------------------------------------------------------------
# MereScreen — the haunted village of Mere.
#
# After clearing the zombies, the player can enter the temple or return to
# the county map.
# ---------------------------------------------------------------------------
class MereScreen(MapScreen):
    tag = "mere"
    BACKGROUND_FILE = "MereHaunted.png"

    HOTSPOTS = [
        Hotspot("Estrada para o condado", pygame.Rect(1255, 940, 250, 52),
                on_click=_leave_mere),
        Hotspot("Templo de Mere", pygame.Rect(866, 49, 465, 529),
                on_click=_push_dialog("meretemple")),
    ]

    @property
    def background_file(self) -> str:
        if mere_plaza_cleared(self.ctx.quests):
            from MereHaunted import DESTROYED_BACKGROUND
            return DESTROYED_BACKGROUND.name
        return self.BACKGROUND_FILE

    def on_enter(self) -> None:
        from adapters import DialogScreen
        dialog = DIALOG_FACTORIES["mere_haunted"](self.ctx)
        dialog.start_dialog()
        self.ctx.manager.push(DialogScreen(self.ctx, dialog, tag="mere_haunted"))


# ---------------------------------------------------------------------------
# County map — type 3: the unique travel-hub screen.
# ---------------------------------------------------------------------------
class CountyScreen(MapScreen):
    tag = "county"
    BACKGROUND_FILE = "CondadodeGuluvia.png"
    MAP_SIZE = COUNTY_SIZE

    # Hotspots are built dynamically in __init__ from COUNTY_LOCATIONS so
    # the "current location" check works at click time.
    HOTSPOTS = []  # overridden per-instance

    def __init__(self, ctx):
        super().__init__(ctx)
        # Rebuild hotspots from the registry each time — the "current
        # location" logic is in _county_click, not in static Hotspot objects.
        self.HOTSPOTS = [
            Hotspot(entry["label"], entry["rect"],
                    on_click=self._make_click_handler(tag))
            for tag, entry in COUNTY_LOCATIONS.items()
        ]

    def _make_click_handler(self, location_tag: str) -> Callable:
        """Build a click handler that knows which county location was clicked."""
        def handler(ctx):
            return self._county_click(ctx, location_tag)
        return handler

    def _county_click(self, ctx, location_tag: str) -> Transition:
        entry = COUNTY_LOCATIONS[location_tag]
        current = ctx.county_location

        locked_message = county_location_lock_message(ctx, location_tag)
        if locked_message:
            ctx.map_message = locked_message
            return NONE

        # Clicking where you already are → enter that location.
        if location_tag == current:
            destination = entry.get("enter")
            if destination is None:
                ctx.map_message = f"{entry['label']}: disponível futuramente."
                return NONE
            return Transition.replace(LOCATION_FACTORIES[destination](ctx))

        # Clicking somewhere else → check if travelable.
        if not entry.get("enter"):
            ctx.map_message = f"{entry['label']}: disponível futuramente."
            return NONE

        # Travelable destination → push travel confirmation dialog.
        days = travel_time(current, location_tag)
        dialog = build_travel_dialog(ctx, location_tag, entry["label"], days)
        from adapters import DialogScreen
        return Transition.push(DialogScreen(ctx, dialog, tag="travel"))

    # --- draw the current-location marker --------------------------------
    def _draw_extras(self, window: pygame.Surface) -> None:
        image_rect = self.image_rect()
        scale_x = image_rect.width / self.MAP_SIZE[0]
        scale_y = image_rect.height / self.MAP_SIZE[1]
        font = pygame.font.Font(None, 24)
        locked_surface = pygame.Surface((1, 1), pygame.SRCALPHA)
        locked_surface.fill((60, 10, 10, 150))
        for location_tag, entry in COUNTY_LOCATIONS.items():
            if not county_location_lock_message(self.ctx, location_tag):
                continue
            rect = entry["rect"]
            screen_rect = pygame.Rect(
                image_rect.x + rect.x * scale_x,
                image_rect.y + rect.y * scale_y,
                rect.width * scale_x,
                rect.height * scale_y,
            )
            window.blit(
                pygame.transform.scale(locked_surface, screen_rect.size),
                screen_rect,
            )
            pygame.draw.rect(window, (170, 55, 55), screen_rect, 2)
            label = font.render("Bloqueado", True, (235, 180, 180))
            window.blit(
                label,
                label.get_rect(midtop=(screen_rect.centerx, screen_rect.bottom + 4)),
            )

        entry = COUNTY_LOCATIONS.get(self.ctx.county_location)
        if entry is None:
            return
        rect = entry["rect"]
        screen_rect = pygame.Rect(
            image_rect.x + rect.x * scale_x,
            image_rect.y + rect.y * scale_y,
            rect.width * scale_x,
            rect.height * scale_y,
        )
        # Draw a pulsing gold border around the current location.
        pygame.draw.rect(window, GOLD, screen_rect.inflate(12, 12), 3, border_radius=4)
        font = pygame.font.Font(None, 26)
        label = font.render("Você está aqui", True, GOLD)
        window.blit(label, label.get_rect(midbottom=(screen_rect.centerx,
                                                      screen_rect.top - 4)))


# ---------------------------------------------------------------------------
# County locations registry.
#
# Each entry has:
#   "label"    — display name
#   "rect"     — clickable rectangle in county-map coordinates
#   "enter"    — registered screen tag, or None if not yet available
#
# To add a new county location (e.g. Thorold when it has content):
#   1. Add an entry here with the location's registered screen tag.
#   2. Add travel times to TRAVEL_TIMES below.
#   3. The county map hotspot and travel dialog appear automatically.
# ---------------------------------------------------------------------------
COUNTY_LOCATIONS = {
    "guluvia": {
        "label": "Guluvia (Galluovia)",
        "rect": pygame.Rect(453, 670, 81, 73),
        "enter": "outside",
    },
    "thorold": {
        "label": "Thorold",
        "rect": pygame.Rect(245, 300, 110, 100),
        "enter": None,   # not yet available
    },
    "mere": {
        "label": "Mere",
        "rect": pygame.Rect(679, 384, 61, 64),
        "enter": "mere",
        "required_quest": "mere_haunting",
        "required_quest_stage": MERE_INVESTIGATE_STAGE,
        "additional_quest_stages": (MERE_PLAZA_CLEARED_STAGE,),
    },
    "onsau": {
        "label": "ON'Sau",
        "rect": pygame.Rect(150, 560, 110, 100),
        "enter": None,
    },
    "deadmule": {
        "label": "Dead Mule",
        "rect": pygame.Rect(360, 885, 110, 100),
        "enter": None,
    },
    "velorso": {
        "label": "Velorso",
        "rect": pygame.Rect(700, 1125, 120, 110),
        "enter": None,
    },
    "silver_palace": {
        "label": "Palácio da Princesa de Prata",
        "rect": pygame.Rect(120, 160, 160, 140),
        "enter": "silver_palace",
        "required_quest": "silver_scepter",
        "required_quest_stage": "investigate_silver_palace",
    },
}


def county_location_lock_message(ctx, location_tag: str) -> str | None:
    """Return why a destination is unavailable, or None when travel is allowed."""
    entry = COUNTY_LOCATIONS[location_tag]
    quest_id = entry.get("required_quest")
    if not quest_id:
        return None
    required_stage = entry.get("required_quest_stage")
    progress = ctx.quests.progress(quest_id)
    stage_reached = (
        required_stage is None
        or progress.stage in (required_stage, *entry.get("additional_quest_stages", ()))
        or ctx.quests.is_completed(quest_id)
        or ctx.quests.is_ready(quest_id)
    )
    if ctx.quests.is_active(quest_id) and stage_reached:
        return None
    if ctx.quests.is_completed(quest_id):
        return None
    quest = ctx.quests.definition(quest_id)
    return (
        f"{entry['label']} está bloqueado. "
        f"Aceite a missão \"{quest.title}\" primeiro."
    )


# ---------------------------------------------------------------------------
# Travel times between county locations (in days).
#
# Only need to specify one direction — ``travel_time`` auto-fills the reverse.
# When you add a new location with an ``enter`` screen tag, add its travel times
# here so the confirmation dialog shows the right number.
# ---------------------------------------------------------------------------
TRAVEL_TIMES = {
    ("guluvia", "thorold"): 1,
    ("guluvia", "mere"): 1,
    ("guluvia", "onsau"): 2,
    ("guluvia", "deadmule"): 2,
    ("guluvia", "velorso"): 3,
    ("guluvia", "silver_palace"): 3,
    ("thorold", "mere"): 2,
    ("thorold", "onsau"): 2,
    ("mere", "silver_palace"): 2,
}


def travel_time(from_tag: str, to_tag: str) -> int:
    """Travel time in days between two county locations. Symmetric."""
    if from_tag == to_tag:
        return 0
    if (from_tag, to_tag) in TRAVEL_TIMES:
        return TRAVEL_TIMES[(from_tag, to_tag)]
    if (to_tag, from_tag) in TRAVEL_TIMES:
        return TRAVEL_TIMES[(to_tag, from_tag)]
    return 1  # default for unlisted pairs


# ---------------------------------------------------------------------------
# Travel confirmation dialog.
#
# Shows "Viajar para {name}? ({days} dia(s) de viagem)" with Sim/Não choices.
#   Sim  → update ctx.county_location, replace with the destination screen.
#   Não  → close dialog, return to county map (DialogScreen pops automatically).
# ---------------------------------------------------------------------------
def build_travel_dialog(ctx, location_tag: str, label: str, days: int):
    from dialog import Dialog, DialogNode, Choice
    from pathlib import Path

    background_path = BACKGROUND_DIR / "CondadodeGuluvia.png"
    background = pygame.transform.smoothscale(
        pygame.image.load(str(background_path)).convert(),
        ctx.window.get_size(),
    )

    def _do_travel(dialog):
        locked_message = county_location_lock_message(ctx, location_tag)
        if locked_message:
            ctx.map_message = locked_message
            dialog.close()
            return
        ctx.map_message = ctx.party.consume_travel_rations(days)
        ctx.county_location = location_tag
        destination = COUNTY_LOCATIONS[location_tag]["enter"]
        dialog.pending_transition = Transition.replace(LOCATION_FACTORIES[destination](ctx))
        dialog.close()

    day_word = "dia" if days == 1 else "dias"
    nodes = [
        DialogNode(
            "confirm",
            lines=[("Viajante",
                    f"Viajar para {label}? ({days} {day_word} de viagem)")],
            choices=[
                Choice("Sim", target=_do_travel),
                Choice("Não", target=None),   # None → dialog.close() → pop
            ],
        ),
    ]

    return Dialog(nodes, "confirm", background, host=ctx)
