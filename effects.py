"""Shared conditions and temporary effects for characters and monsters."""
from enum import Flag, auto


class Condition(Flag):
    NONE = 0
    BLINDED = auto()
    CHARMED = auto()
    DEAFENED = auto()
    FRIGHTENED = auto()
    GRAPPLED = auto()
    INCAPACITATED = auto()
    INVISIBLE = auto()
    PARALYZED = auto()
    PETRIFIED = auto()
    POISONED = auto()
    PRONE = auto()
    RESTRAINED = auto()
    STUNNED = auto()
    UNCONSCIOUS = auto()
    DEAD = auto()


def apply_damage(target, damage, damage_type):
    """Apply typed damage and return the amount after the target's affinities."""
    if type(damage) is not int or damage < 0:
        raise ValueError("Damage must be a non-negative integer")
    if not isinstance(damage_type, str) or not damage_type.strip():
        raise ValueError("A damage type is required")
    damage_type = damage_type.strip().casefold()
    if damage_type in getattr(target, "damage_immunities", ()):
        damage = 0
    elif damage_type in getattr(target, "damage_vulnerabilities", ()):
        damage *= 2
    target.take_damage(damage)
    return damage


class TemporaryEffectMixin:
    """Track timed spell effects and keep their numeric modifiers reversible."""

    def _init_temporary_effects(self):
        self.active_effects = {}
        self.dragon_breath_target = None

    def end_dragon_breath_concentration(self):
        target = self.dragon_breath_target
        if target is not None:
            self.dragon_breath_target = None
            effect = target.active_effects.get("dragons_breath")
            if effect and effect.get("caster") is self:
                target.remove_temporary_effect("dragons_breath")

    @staticmethod
    def _condition_from_name(condition):
        if isinstance(condition, Condition):
            return condition
        if isinstance(condition, str):
            key = condition.strip().upper().replace(" ", "_").replace("-", "_")
            if key in Condition.__members__ and key != "NONE":
                return Condition[key]
        raise ValueError(f"Unknown condition: {condition!r}")

    def add_condition(self, condition, duration_rounds=None):
        condition = self._condition_from_name(condition)
        condition &= ~getattr(self, "condition_immunities", Condition.NONE)
        if condition == Condition.NONE:
            return False
        if condition is Condition.FRIGHTENED and self.has_effect_tag("fear_immunity"):
            return False
        if condition & (Condition.INCAPACITATED | Condition.UNCONSCIOUS |
                        Condition.PARALYZED | Condition.STUNNED |
                        Condition.PETRIFIED | Condition.DEAD):
            self.end_dragon_breath_concentration()
        if duration_rounds is None:
            self.conditions |= condition
        else:
            self.add_temporary_effect(
                f"condition_{condition.name.lower()}",
                duration_rounds,
                conditions=(condition,),
            )
        return True

    def remove_condition(self, condition):
        condition = self._condition_from_name(condition)
        self.conditions &= ~condition

    def add_temporary_effect(self, name, duration_rounds, *, modifiers=None,
                             conditions=(), tags=(), temporary_hp=0):
        if not isinstance(name, str) or not name:
            raise ValueError("Effect name must be a non-empty string")
        if type(duration_rounds) is not int or duration_rounds <= 0:
            raise ValueError("Effect duration must be a positive number of combat rounds")
        if type(temporary_hp) is not int or temporary_hp < 0:
            raise ValueError("Temporary HP must be a non-negative integer")

        self.remove_temporary_effect(name)
        immunities = getattr(self, "condition_immunities", Condition.NONE)
        parsed_conditions = tuple(
            self._condition_from_name(condition) & ~immunities
            for condition in conditions
        )
        if any(condition & (Condition.INCAPACITATED | Condition.UNCONSCIOUS |
                            Condition.PARALYZED | Condition.STUNNED |
                            Condition.PETRIFIED | Condition.DEAD)
               for condition in parsed_conditions):
            self.end_dragon_breath_concentration()
        modifiers = dict(modifiers or {})
        if any(type(value) is not int for value in modifiers.values()):
            raise ValueError("Effect modifiers must be integers")

        added_conditions = Condition.NONE
        for condition in parsed_conditions:
            if not self.conditions & condition:
                added_conditions |= condition
        self.conditions |= added_conditions

        temporary_hp_granted = 0
        if temporary_hp > self.temporary_hp:
            self.add_temporary_hp(temporary_hp)
            temporary_hp_granted = temporary_hp

        self.active_effects[name] = {
            "rounds_remaining": duration_rounds,
            "modifiers": modifiers,
            "added_conditions": added_conditions,
            "tags": frozenset(tags),
            "temporary_hp_granted": temporary_hp_granted,
        }
        return self.active_effects[name]

    def remove_temporary_effect(self, name):
        effect = self.active_effects.pop(name, None)
        if effect is None:
            return None
        if name == "dragons_breath":
            caster = effect.get("caster")
            if caster is not None and caster.dragon_breath_target is self:
                caster.dragon_breath_target = None
        self.conditions &= ~effect["added_conditions"]
        granted = effect["temporary_hp_granted"]
        if granted:
            self.temporary_hp = max(0, self.temporary_hp - granted)
        return effect

    def clear_temporary_effects(self):
        for name in tuple(self.active_effects):
            self.remove_temporary_effect(name)

    def advance_temporary_effects(self, rounds=1):
        if type(rounds) is not int or rounds <= 0:
            raise ValueError("Rounds must be a positive integer")
        expired = []
        for name, effect in tuple(self.active_effects.items()):
            effect["rounds_remaining"] -= rounds
            if effect["rounds_remaining"] <= 0:
                self.remove_temporary_effect(name)
                expired.append(name)
        return expired

    def get_effect_modifier(self, modifier):
        return sum(
            effect["modifiers"].get(modifier, 0)
            for effect in self.active_effects.values()
        )

    def has_temporary_effect(self, name):
        return name in self.active_effects

    def has_effect_tag(self, tag):
        return any(tag in effect["tags"] for effect in self.active_effects.values())

    def consume_effect_tag(self, tag):
        for name, effect in tuple(self.active_effects.items()):
            if tag in effect["tags"]:
                self.remove_temporary_effect(name)
                return True
        return False
