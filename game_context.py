"""Shared game state — the stuff that survives screen changes.

Everything that used to live on ``Tavern.__init__`` as instance attributes
(party, hero, recruits, npc portraits, quest flags, save slot, intro/rumor
memory, etc.) moves here. Per-screen UI state (scroll, selection, draft spell
list) stays on the ``Screen`` instance so it disappears cleanly when popped.

The ``manager`` back-reference is set by ``ScreenManager.__init__`` and lets
dialog callbacks trigger transitions without needing the manager passed in
explicitly.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import pygame

from character import Character
from character_creation import load_portraits
from equipment import (
    dagger, greataxe, leather_armor, mace, quarterstaff,
)
from party import Party
from savegame import SAVE_PATH
from spell import SPELL_LIBRARY


# Same recruit table that used to live at the top of tavern.py.
RECRUITS = (
    ("Aldric",  "Paladin",  "Paladino",    15, 10, 13,  8, 12, 14),
    ("Celeste", "Cleric",   "Clériga",     14,  8, 13, 10, 15, 12),
    ("Faelan",  "Rogue",    "Ladino",      10, 15, 13, 14, 10, 10),
    ("Isolde",  "Wizard",   "Maga",         8, 12, 13, 15, 14, 10),
    ("Wulfgar", "Fighter",  "Guerreiro",   15, 13, 14, 10, 12,  8),
    ("Maeve",   "Sorcerer", "Feiticeira",  10, 13, 14,  8, 12, 15),
)

# Per-recruit starting spells and equipment. Kept here so the tavern screen
# doesn't need to know these details.
RECRUIT_SPELLS = {
    "Isolde":  ("light", "ray_of_frost", "mage_hand",
                "magic_missile", "mage_armor"),
    "Maeve":   ("light", "shocking_grasp", "sorcerous_burst",
                "burning_hands", "detect_magic", "prestidigitation"),
    "Celeste": ("guidance", "sacred_flame", "thaumaturgy",
                "cure_light_wounds", "bless", "shield_of_faith", "guiding_bolt"),
}
RECRUIT_GEAR = {
    "Faelan":  (dagger, leather_armor),
    "Wulfgar": (greataxe,),
    "Maeve":   (quarterstaff,),
    "Isolde":  (dagger,),
    "Celeste": (mace, leather_armor),
}


@dataclass
class GameContext:
    """The single shared state object passed to every Screen."""
    window: pygame.Surface
    hero: Character
    tavern_background: pygame.Surface
    npc_portraits: dict
    save_directory: object = SAVE_PATH.parent
    save_slot: Optional[int] = None

    # mutable game state
    party: Party = field(init=False)
    recruits: list = field(default_factory=list)
    accepted_quests: set = field(default_factory=set)

    # tavern intros / rumors
    theron_intro_seen: bool = False
    theron_rumors_heard: set = field(default_factory=set)
    aveline_intro_seen: bool = False
    aveline_rumors_heard: set = field(default_factory=set)

    # quest flags
    mere_quest_accepted: bool = False
    mere_quest_completed: bool = False
    palace_quest_accepted: bool = False
    palace_quest_completed: bool = False
    edrick_mission_accepted: bool = False
    edrick_cellar_cleared: bool = False
    mere_plaza_cleared: bool = False

    # player position on the county map — which county location they're at.
    # Used by CountyScreen for travel-time computation and to know which
    # hotspot is "current". Defaults to "guluvia" (the starting town).
    # NOTE: not yet persisted in savegame.py's GameState — add a
    # ``county_location`` field there if you want it saved/loaded.
    county_location: str = "guluvia"

    # global flags
    game_over: bool = False

    # set by ScreenManager.__init__
    manager: object = None

    def __post_init__(self):
        if not hasattr(self, "party") or self.party is None:
            self.party = Party(self.hero)
        if not self.recruits:
            self._build_recruits()

    def _build_recruits(self) -> None:
        """Mirror of the recruit-construction loop from the old Tavern.__init__."""
        portraits = {
            name: (gender, image)
            for gender, entries in load_portraits().items()
            for name, image in entries
        }
        for name, char_class, label, str_, dex, con, int_, wis, cha in RECRUITS:
            recruit = Character(name, char_class)
            recruit.set_abilities(str_, dex, con, int_, wis, cha)
            for spell_id in RECRUIT_SPELLS.get(name, ()):
                recruit.learn_spell(SPELL_LIBRARY[spell_id])
            if recruit.prepared_spell_limit:
                recruit.prepare_spells(
                    [s for s in recruit.known_spells if s.level > 0]
                )
            for factory in RECRUIT_GEAR.get(name, ()):
                item = factory()
                recruit.add_item(item)
                recruit.equip(item)
            if name not in portraits:
                raise ValueError(f"Retrato não encontrado para {name}")
            gender, recruit.portrait = portraits[name]
            recruit.gender = "Male" if gender == "M" else "Female"
            recruit.portrait_id = f"{gender}_{name}"
            self.recruits.append((recruit, label))

    # --- save / load -----------------------------------------------------
    # Valid save locations per savegame._state_data validation. Tags not in
    # this set (dialog tags like "theron"/"castle", modal tags like "board"/
    # "party_view") are skipped by snapshot_location when walking the stack.
    VALID_SAVE_LOCATIONS = frozenset(
        {"tavern", "outside", "blacksmith", "plaza", "county", "edrick", "pelor"}
    )

    def snapshot_location(self) -> str:
        """Best location tag for save files.

        Walks the stack top-to-bottom looking for a tag that's a valid save
        location. This way, saving from a dialog (which sits on top of a map
        screen) saves the location of the map screen underneath, not the
        dialog's tag. Falls back to ``"tavern"``.
        """
        tags = self.manager.tags()
        for tag in reversed(tags):
            if tag in self.VALID_SAVE_LOCATIONS:
                return tag
        return "tavern"

    def game_state(self):
        """Build a ``GameState`` for the savegame module.

        This is the name PauseMenu expects (it mirrors the old
        ``Tavern.game_state()`` method). ``to_game_state`` is an alias kept
        for clarity in new code.
        """
        from savegame import GameState
        return GameState(
            hero=self.hero,
            party=self.party,
            recruits=self.recruits,
            accepted_quests=self.accepted_quests,
            location=self.snapshot_location(),
            theron_intro_seen=self.theron_intro_seen,
            aveline_intro_seen=self.aveline_intro_seen,
            theron_rumors_heard=set(self.theron_rumors_heard),
            aveline_rumors_heard=set(self.aveline_rumors_heard),
            edrick_mission_accepted=self.edrick_mission_accepted,
            edrick_cellar_cleared=self.edrick_cellar_cleared,
        )

    # Alias for new code; ``game_state`` above is the compatibility name.
    to_game_state = game_state

    def apply_game_state(self, state) -> None:
        """Restore shared state from a saved GameState. Stack rebuild happens
        in ``main.py``'s ``load_slot`` using ``state.location``."""
        self.hero = state.hero
        self.party = state.party
        self.recruits = state.recruits
        self.accepted_quests = state.accepted_quests
        self.theron_intro_seen = state.theron_intro_seen
        self.theron_rumors_heard = set(state.theron_rumors_heard)
        self.aveline_intro_seen = state.aveline_intro_seen
        self.aveline_rumors_heard = set(state.aveline_rumors_heard)
        self.edrick_mission_accepted = state.edrick_mission_accepted
        self.edrick_cellar_cleared = state.edrick_cellar_cleared

    # Alias matching the old ``Tavern.apply_state`` name, in case PauseMenu
    # or other legacy code calls host.apply_state(state).
    apply_state = apply_game_state
