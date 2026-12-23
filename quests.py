"""Reusable quest definitions and serializable quest progress."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class QuestStatus(str, Enum):
    AVAILABLE = "available"
    ACTIVE = "active"
    READY = "ready"
    COMPLETED = "completed"


@dataclass(frozen=True)
class QuestDefinition:
    id: str
    title: str
    description: str
    giver: str
    experience_reward: int
    board_visible: bool = True


@dataclass
class QuestProgress:
    status: QuestStatus = QuestStatus.AVAILABLE
    stage: str = ""
    data: dict[str, Any] = field(default_factory=dict)


QUEST_CATALOG = {
    "edrick_cellar": QuestDefinition(
        id="edrick_cellar",
        title="Ratos no porão",
        description=(
            "Procure Edrick Compra-Tudo no mercado. Ele precisa de ajuda "
            "para limpar o porão de sua loja."
        ),
        giver="Edrick",
        experience_reward=200,
    ),
    "mere_haunting": QuestDefinition(
        id="mere_haunting",
        title="O problema em Mere",
        description=(
            "A Baronesa D'Hmiss pede que o grupo descubra o que aconteceu "
            "na aldeia de Mere."
        ),
        giver="Baronesa D'Hmiss",
        experience_reward=500,
    ),
    "silver_scepter": QuestDefinition(
        id="silver_scepter",
        title="O Cetro de Prata",
        description=(
            "Recupere o Cetro de Prata nas ruínas do antigo castelo da "
            "Lady Argenta."
        ),
        giver="Baronesa D'Hmiss",
        experience_reward=1000,
    ),
    "marten_magic_items": QuestDefinition(
        id="marten_magic_items",
        title="Itens mágicos de Marten",
        description=(
            "Marten Cinta-Dourada paga bem por itens mágicos. Procure-o "
            "no mercado."
        ),
        giver="Marten",
        experience_reward=300,
    ),
    "grick_surprise": QuestDefinition(
        id="grick_surprise",
        title="Surpresa do Grick",
        description=(
            "Investigue os estranhos acontecimentos na casa de Grick."
        ),
        giver="Grick",
        experience_reward=200,
    )
}

EDRICK_QUEST_ID = "edrick_cellar"
MERE_QUEST_ID = "mere_haunting"
MERE_INVESTIGATE_STAGE = "investigate_mere"
MERE_PLAZA_CLEARED_STAGE = "mere_plaza_cleared"
PALACE_QUEST_ID = "silver_scepter"
GRICK_QUEST_ID = "grick_surprise"
MARTEN_QUEST_ID = "marten_magic_items"


def mere_plaza_cleared(quests):
    return (
        quests.is_completed(MERE_QUEST_ID)
        or quests.progress(MERE_QUEST_ID).stage == MERE_PLAZA_CLEARED_STAGE
    )


class QuestJournal:
    """Single API for accepting, advancing, and persisting quests."""

    def __init__(self, entries=None):
        self.entries: dict[str, QuestProgress] = {}
        for quest_id, progress in (entries or {}).items():
            self._require_quest(quest_id)
            if not isinstance(progress, QuestProgress):
                raise TypeError("Quest progress must be a QuestProgress instance")
            self.entries[quest_id] = progress

    @staticmethod
    def _require_quest(quest_id):
        if quest_id not in QUEST_CATALOG:
            raise KeyError(f"Unknown quest: {quest_id}")
        return QUEST_CATALOG[quest_id]

    def definition(self, quest_id):
        return self._require_quest(quest_id)

    def progress(self, quest_id):
        self._require_quest(quest_id)
        return self.entries.setdefault(quest_id, QuestProgress())

    def status(self, quest_id):
        return self.progress(quest_id).status

    def is_available(self, quest_id):
        return self.status(quest_id) is QuestStatus.AVAILABLE

    def is_active(self, quest_id):
        return self.status(quest_id) in (QuestStatus.ACTIVE, QuestStatus.READY)

    def is_ready(self, quest_id):
        return self.status(quest_id) is QuestStatus.READY

    def is_completed(self, quest_id):
        return self.status(quest_id) is QuestStatus.COMPLETED

    def accept(self, quest_id):
        progress = self.progress(quest_id)
        if progress.status is QuestStatus.AVAILABLE:
            progress.status = QuestStatus.ACTIVE
        return progress

    def abandon(self, quest_id):
        progress = self.progress(quest_id)
        if progress.status not in (QuestStatus.AVAILABLE, QuestStatus.COMPLETED):
            self.entries.pop(quest_id, None)
        return progress

    def advance(self, quest_id, stage, **data):
        progress = self.progress(quest_id)
        if progress.status is QuestStatus.AVAILABLE:
            raise ValueError(f"Quest is not active: {quest_id}")
        if progress.status is QuestStatus.COMPLETED:
            raise ValueError(f"Quest is already completed: {quest_id}")
        progress.stage = stage
        progress.data.update(data)
        return progress

    def mark_ready(self, quest_id, stage="ready", **data):
        self.advance(quest_id, stage, **data)
        self.progress(quest_id).status = QuestStatus.READY

    def complete(self, quest_id, stage="completed", **data):
        progress = self.progress(quest_id)
        if progress.status is QuestStatus.AVAILABLE:
            raise ValueError(f"Cannot complete an inactive quest: {quest_id}")
        if progress.status is QuestStatus.COMPLETED:
            return progress
        progress.status = QuestStatus.COMPLETED
        progress.stage = stage
        progress.data.update(data)
        return progress

    def board_quests(self, include_completed=True):
        return [
            definition
            for definition in QUEST_CATALOG.values()
            if definition.board_visible
            and (
                include_completed
                or not self.is_completed(definition.id)
            )
        ]

    def to_dict(self):
        return {
            quest_id: {
                "status": progress.status.value,
                "stage": progress.stage,
                "data": progress.data,
            }
            for quest_id, progress in self.entries.items()
            if progress.status is not QuestStatus.AVAILABLE
                or progress.stage
                or progress.data
        }

    @classmethod
    def from_dict(cls, records):
        if not isinstance(records, dict):
            raise TypeError("Quest data must be an object")
        entries = {}
        for quest_id, value in records.items():
            cls._require_quest(quest_id)
            if not isinstance(value, dict):
                raise TypeError(f"Invalid progress for quest: {quest_id}")
            stage = value.get("stage", "")
            data = value.get("data", {})
            if not isinstance(stage, str) or not isinstance(data, dict):
                raise TypeError(f"Invalid progress for quest: {quest_id}")
            entries[quest_id] = QuestProgress(
                QuestStatus(value.get("status")),
                stage,
                data,
            )
        return cls(entries)
