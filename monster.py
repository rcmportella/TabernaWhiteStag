"""
Monster and enemy classes for D20 combat
"""
from pathlib import Path

import pygame
import dice
import random
from dataclasses import dataclass
from effects import Condition, TemporaryEffectMixin, apply_damage

CREATURE_TYPES = frozenset((
    "aberration", "beast", "celestial", "construct", "dragon", "elemental",
    "fey", "fiend", "giant", "humanoid", "monstrosity", "ooze", "plant", "undead",
))

# Tamanhos válidos conforme o SRD 5.2.1 (D&D 5e)
CREATURE_SIZES = frozenset(("Tiny", "Small", "Medium", "Large", "Huge"))

# No topo do arquivo, após CREATURE_SIZES:
XP_BY_CR = {
    0: 10,      # ou 0, dependendo do SRD; 10 é o valor "padrão" para CR 0
    "1/8": 25,
    "1/4": 50,
    "1/2": 100,
    1: 200,
    2: 450,
    3: 700,
    4: 1100,
    5: 1800,
    6: 2300,
    7: 2900,
    8: 3900,
    9: 5000,
    10: 5900,
    11: 7200,
    12: 8400,
    13: 10000,
    14: 11500,
    15: 13000,
    16: 15000,
    17: 18000,
    18: 20000,
    19: 22000,
    20: 25000,
}

# Diretório base para as imagens dos monstros
MONSTERS_DIR = Path(__file__).resolve().parent / "Resources" / "Monsters"


@dataclass(frozen=True)
class MonsterAttack:
    """One reusable weapon, natural, or spell attack."""

    name: str
    damage: str
    damage_type: str = "physical"
    range_ft: int = 5
    proficiency_bonus: int = 0
    ability_modifier: int = 0
    magic_bonus: int = 0
    ranged: bool = False

    def __post_init__(self):
        if not self.name.strip():
            raise ValueError("Attack name must be non-empty")
        if any(type(value) is not int for value in (
            self.proficiency_bonus, self.ability_modifier, self.magic_bonus,
        )):
            raise ValueError("Attack modifiers must be integers")
        if type(self.range_ft) is not int or self.range_ft <= 0:
            raise ValueError("Attack range must be a positive integer")
        if type(self.ranged) is not bool:
            raise TypeError("ranged must be a boolean")
        if not isinstance(self.damage, str) or "d" not in self.damage:
            raise ValueError("Attack damage must use dice notation")

    @property
    def attack_bonus(self):
        return (
            self.proficiency_bonus
            + self.ability_modifier
            + self.magic_bonus
        )

    @property
    def damage_modifier(self):
        return self.ability_modifier + self.magic_bonus


@dataclass(frozen=True)
class MonsterLoadout:
    """Equipment configuration applied to a monster species."""

    attack: MonsterAttack
    armor_bonus: int = 0


@dataclass(frozen=True)
class MonsterAbility:
    """Reusable combat ability that can be selected by monster AI."""

    name: str
    effect: str
    action_type: str = "action"
    target_type: str = "enemy"
    range_ft: int = 5
    priority: int = 0
    max_uses: int | None = None
    cooldown_rounds: int = 0
    parameters: dict | None = None

    def __post_init__(self):
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("Ability name must be non-empty")
        if self.action_type not in {
            "action", "bonus_action", "reaction", "trait",
        }:
            raise ValueError(f"Unknown ability action type: {self.action_type}")
        if self.target_type not in {"self", "enemy", "ally", "area"}:
            raise ValueError(f"Unknown ability target type: {self.target_type}")
        if type(self.range_ft) is not int or self.range_ft < 0:
            raise ValueError("Ability range must be a non-negative integer")
        if type(self.priority) is not int:
            raise ValueError("Ability priority must be an integer")
        if self.max_uses is not None and (
                type(self.max_uses) is not int or self.max_uses < 1):
            raise ValueError("Ability max uses must be a positive integer")
        if type(self.cooldown_rounds) is not int or self.cooldown_rounds < 0:
            raise ValueError("Ability cooldown must be a non-negative integer")
        if self.parameters is not None and not isinstance(self.parameters, dict):
            raise ValueError("Ability parameters must be a dictionary")


@dataclass(frozen=True)
class MonsterAction:
    """One decision produced by a monster strategy."""

    kind: str
    target: object | None = None
    ability: MonsterAbility | None = None
    attack: MonsterAttack | None = None

    def __post_init__(self):
        if self.kind not in {"ability", "attack", "move", "wait"}:
            raise ValueError(f"Unknown monster action kind: {self.kind}")
        if self.kind == "ability" and not isinstance(self.ability, MonsterAbility):
            raise ValueError("Ability actions require a MonsterAbility")
        if self.kind == "attack" and not isinstance(self.attack, MonsterAttack):
            raise ValueError("Attack actions require a MonsterAttack")


class Monster(TemporaryEffectMixin):
    """
    Generic monster/enemy following D20 rules
    """

    @staticmethod
    def _damage_types(types):
        if isinstance(types, str):
            raise TypeError("Damage types must be a collection of names")
        result = set()
        for kind in types:
            if not isinstance(kind, str) or not kind.strip():
                raise ValueError("Damage types must be non-empty strings")
            result.add(kind.strip().casefold())
        return frozenset(result)
    
    def __init__(self, name, hit_dice="1d8", armor_class=10, 
                 attack_bonus=0, damage="1d6", 
                 special_abilities=None, treasure=None, creature_type=None,
                 image_name="monstro.png", initiative_bonus=0,
                 size="Medium", challenge_rating: int | str = 0, experience_points=None, speed=30,
                 attacks=None, attacks_per_action=1, abilities=None,
                 damage_vulnerabilities=(), damage_immunities=(),
                 condition_immunities=Condition.NONE):
        if creature_type is not None and (
                not isinstance(creature_type, str) or creature_type not in CREATURE_TYPES):
            raise ValueError(f"Unknown creature type: {creature_type}")
        if not isinstance(size, str) or size not in CREATURE_SIZES:
            raise ValueError(f"Unknown creature size: {size!r}. "
                             f"Expected one of {sorted(CREATURE_SIZES)}")
        self.name = name
        self.damage_vulnerabilities = self._damage_types(damage_vulnerabilities)
        self.damage_immunities = self._damage_types(damage_immunities)
        if not isinstance(condition_immunities, Condition):
            raise TypeError("Condition immunities must be a Condition")
        self.condition_immunities = condition_immunities
        self.creature_type = creature_type
        self.size = size
        self.hit_dice = hit_dice
        self.armor_class = armor_class
        self.attacks = list(attacks) if attacks is not None else [
            MonsterAttack(
                "Attack",
                damage,
                proficiency_bonus=attack_bonus,
            )
        ]
        if not self.attacks or not all(
                isinstance(attack, MonsterAttack) for attack in self.attacks):
            raise ValueError("Monster attacks must be MonsterAttack instances")
        if type(attacks_per_action) is not int or attacks_per_action <= 0:
            raise ValueError("Attacks per action must be a positive integer")
        self.attacks_per_action = attacks_per_action
        # Keep these attributes for compatibility with existing callers.
        self.attack_bonus = self.attacks[0].attack_bonus
        self.damage = self.attacks[0].damage
        self.special_abilities = special_abilities or []
        self.treasure = treasure or []
        self.abilities = list(abilities) if abilities is not None else []
        if not all(isinstance(ability, MonsterAbility) for ability in self.abilities):
            raise ValueError("Monster abilities must be MonsterAbility instances")
        self._ability_uses = {
            ability.name: ability.max_uses
            for ability in self.abilities
            if ability.max_uses is not None
        }
        self._ability_cooldowns = {}
        self.image_name = image_name
        self.initiative_bonus = initiative_bonus
        self.challenge_rating = challenge_rating
        self.experience_points = (experience_points if experience_points is not None else XP_BY_CR.get(challenge_rating, 0))
        # Calculate HP from hit dice
        self.max_hp = self._roll_hit_points()
        self.current_hp = self.max_hp
        self.speed = speed
        self.temporary_hp = 0
        self.conditions = Condition.NONE
        self._init_temporary_effects()
        
        # Basic saving throws (can be customized per monster)
        self.fortitude_save = 0
        self.reflex_save = 0
        self.will_save = 0

    @property
    def image(self) -> pygame.Surface | None:
        """Retorna a imagem do monstro como Surface do Pygame, com fallback para monstro.png."""
        name = self.image_name if self.image_name else "monstro.png"
        if not isinstance(name, str) or not name or Path(name).name != name or "\\" in name:
            raise ValueError("Monster image must be a filename")
        
        path = MONSTERS_DIR / name
        if path.is_file():
            try:
                return pygame.image.load(str(path)).convert_alpha()
            except Exception as e:
                print(f"Erro ao carregar imagem do monstro {self.name}: {e}")

        # Fallback para a imagem genérica
        generic = MONSTERS_DIR / "monstro.png"
        if generic.is_file():
            try:
                return pygame.image.load(str(generic)).convert_alpha()
            except Exception as e:
                print(f"Erro ao carregar imagem genérica do monstro {self.name}: {e}")

        return None
        
    def _roll_hit_points(self):
        """Roll hit points based on hit dice"""
        if 'd' in self.hit_dice:
            count, sides = self.hit_dice.split('d')
            count = int(count)
            sides = int(sides.split('+')[0].split('-')[0])  # Handle modifiers
            
            hp = 0
            for _ in range(count):
                hp += dice.roll(sides)
                
            # Add any flat modifier
            if '+' in self.hit_dice:
                modifier = int(self.hit_dice.split('+')[1])
                hp += modifier
            elif '-' in self.hit_dice:
                modifier = int(self.hit_dice.split('-')[1])
                hp -= modifier
                
            return max(1, hp)
        else:
            return int(self.hit_dice)
            
    def roll_initiative(self):
        """Rola a iniciativa do monstro."""
        return dice.d20(1, self.initiative_bonus)

    def get_armor_class(self):
        """Retorna a Classe de Armadura do monstro."""
        return self.armor_class + self.get_effect_modifier("armor_class")

    def get_ability_modifier(self, ability):
        """Get a monster's ability modifier by ability name."""
        score = getattr(self, ability.lower(), 10)
        return dice.modifier(score)
            
    def select_attack(self, distance_ft=5):
        """Choose the best available attack for the current distance."""
        usable = [
            attack for attack in self.attacks
            if attack.range_ft >= distance_ft
        ]
        if not usable:
            return None
        return max(usable, key=lambda attack: attack.range_ft)

    def attack(self, target, monster_attack=None, disadvantage=False):
        """
        Attack a target character.
        
        Args:
            target: Character being attacked
            
        Returns:
            Tuple of (hit: bool, damage: int, message: str)
        """
        monster_attack = monster_attack or self.attacks[0]
        if not isinstance(monster_attack, MonsterAttack):
            raise TypeError("monster_attack must be a MonsterAttack")
        modifier = monster_attack.attack_bonus + self.get_effect_modifier("attack")
        attack_roll = dice.d20(1, modifier)
        advantage = target.consume_effect_tag("advantage_on_next_attack")
        advantage = advantage or bool(self.conditions & Condition.INVISIBLE)
        disadvantage = disadvantage or bool(
            target.conditions & Condition.INVISIBLE
        ) or target.has_effect_tag(
            "attacks_against_disadvantage"
        )
        if advantage and not disadvantage:
            attack_roll = max(attack_roll, dice.d20(1, modifier))
        elif disadvantage and not advantage:
            attack_roll = min(attack_roll, dice.d20(1, modifier))
        
        if attack_roll >= target.get_armor_class():
            # Hit!
            damage_dealt = self._roll_damage(
                monster_attack.damage,
                monster_attack.damage_modifier,
            )
            damage_dealt = apply_damage(target, damage_dealt, monster_attack.damage_type)
            return (
                True,
                attack_roll,
                damage_dealt,
                f"{self.name} hits {target.name} with "
                f"{monster_attack.name} for {damage_dealt} "
                f"{monster_attack.damage_type} damage!",
            )
        else:
            return (
                False,
                attack_roll,
                0,
                f"{self.name} misses {target.name} with {monster_attack.name}!",
            )

    def attack_action(self, target, distance_ft=5, monster_attack=None):
        """Perform this monster's normal action, including multiple attacks."""
        monster_attack = monster_attack or self.select_attack(distance_ft)
        if monster_attack is None:
            return False, 0, 0, f"{target.name} is out of {self.name}'s range."

        results = []
        for _ in range(self.attacks_per_action):
            if not target.is_alive():
                break
            results.append(self.attack(
                target,
                monster_attack,
                disadvantage=monster_attack.ranged and distance_ft <= 5,
            ))
        if not results:
            return False, 0, 0, f"{target.name} is already incapacitated."
        return (
            any(result[0] for result in results),
            max(result[1] for result in results),
            sum(result[2] for result in results),
            " ".join(result[3] for result in results),
        )

    def register_ability(self, ability):
        """Add a reusable ability to this monster at runtime."""
        if not isinstance(ability, MonsterAbility):
            raise TypeError("ability must be a MonsterAbility")
        if any(current.name == ability.name for current in self.abilities):
            raise ValueError(f"Monster already has an ability named {ability.name!r}")
        self.abilities.append(ability)
        if ability.max_uses is not None:
            self._ability_uses[ability.name] = ability.max_uses
        return ability

    def advance_ability_cooldowns(self, rounds=1):
        """Advance reusable ability cooldowns at the start of each turn."""
        if type(rounds) is not int or rounds <= 0:
            raise ValueError("Rounds must be a positive integer")
        expired = []
        for name in tuple(self._ability_cooldowns):
            remaining = self._ability_cooldowns[name] - rounds
            if remaining <= 0:
                del self._ability_cooldowns[name]
                expired.append(name)
            else:
                self._ability_cooldowns[name] = remaining
        return expired

    def can_use_ability(self, ability, target=None, distance_ft=0):
        """Check availability, target type, range and one-off uses."""
        if ability.action_type == "trait":
            return False
        if self._ability_cooldowns.get(ability.name, 0) > 0:
            return False
        if ability.name in self._ability_uses:
            if self._ability_uses[ability.name] <= 0:
                return False
        if ability.target_type == "self":
            if ability.effect == "invisibility" and (
                    self.conditions & Condition.INVISIBLE):
                return False
            if ability.effect == "shape_shift":
                form = (ability.parameters or {}).get("form")
                if getattr(self, "_shape_shift_form", None) == form:
                    return False
            return True
        if target is None or not getattr(target, "is_alive", lambda: True)():
            return False
        if ability.range_ft > 0 and distance_ft > ability.range_ft:
            return False
        if ability.effect == "saving_throw_condition":
            parameters = ability.parameters or {}
            condition = parameters.get("condition")
            if condition and getattr(target, "conditions", Condition.NONE) & (
                    target._condition_from_name(condition)):
                return False
        return True

    def choose_ability(self, target=None, distance_ft=0):
        """Select the highest-priority usable action for the monster AI."""
        usable = [
            ability for ability in self.abilities
            if self.can_use_ability(ability, target, distance_ft)
        ]
        if not usable:
            return None
        return max(usable, key=lambda ability: ability.priority)

    def choose_action(self, target=None, distance_ft=0):
        """Choose this monster's next combat action.

        Subclasses can override this method to implement species-specific
        targeting and action priorities.
        """
        ability = self.choose_ability(target, distance_ft)
        if ability is not None:
            return MonsterAction(
                kind="ability",
                target=target,
                ability=ability,
            )

        attack = self.select_attack(distance_ft)
        if attack is not None:
            return MonsterAction(
                kind="attack",
                target=target,
                attack=attack,
            )

        return MonsterAction(kind="move", target=target)

    def choose_target(self, targets):
        """Choose the preferred target from a list of combatants or entities."""
        if not targets:
            return None
        positioned = [
            target for target in targets
            if hasattr(target, "x") and hasattr(target, "y")
        ]
        if positioned:
            reference = positioned[0]
            return min(
                positioned,
                key=lambda target: abs(target.x - reference.x)
                + abs(target.y - reference.y),
            )
        return targets[0]

    def chose_action(self, target=None, distance_ft=0):
        """Backward-compatible spelling alias for choose_action."""
        return self.choose_action(target, distance_ft)

    def use_ability(self, ability, target=None, distance_ft=0):
        """Execute a registered ability through the reusable effect dispatcher."""
        if not isinstance(ability, MonsterAbility):
            raise TypeError("ability must be a MonsterAbility")
        if not self.can_use_ability(
                ability, target, distance_ft):
            return False, f"{self.name} não pode usar {ability.name} agora."

        parameters = ability.parameters or {}
        if ability.effect == "mage_armor":
            if self.has_temporary_effect("mage_armor"):
                return False, f"{self.name} já está protegido por Mage Armor."
            duration = parameters.get("duration_rounds", 600)
            self.add_temporary_effect(
                "mage_armor",
                duration,
                modifiers={"armor_class": 0},
            )
            message = f"{self.name} conjura Mage Armor."
        elif ability.effect == "false_life":
            temporary_hp = dice.d4() + 4
            self.add_temporary_effect(
                "false_life",
                parameters.get("duration_rounds", 10),
                temporary_hp=temporary_hp,
            )
            message = f"{self.name} conjura False Life e ganha {temporary_hp} PV temporários."
        elif ability.effect == "shield":
            self.add_temporary_effect(
                "shield",
                parameters.get("duration_rounds", 1),
                modifiers={"armor_class": 5},
            )
            message = f"{self.name} conjura Shield e ganha +5 de CA."
        elif ability.effect == "chill_touch":
            if target is None:
                return False, f"{ability.name} precisa de um alvo."
            damage = dice.d8()
            damage = apply_damage(target, damage, "necrotic")
            message = f"{ability.name} de {self.name} atinge {target.name} causando {damage} dano necrótico."
        elif ability.effect == "toll_the_dead":
            if target is None:
                return False, f"{ability.name} precisa de um alvo."
            damage = dice.d12() if target.current_hp < target.max_hp else dice.d8()
            damage = apply_damage(target, damage, "necrotic")
            message = f"{ability.name} de {self.name} atinge {target.name} causando {damage} dano necrótico."
        elif ability.effect == "ray_of_sickness":
            if target is None:
                return False, f"{ability.name} precisa de um alvo."
            dc = parameters.get("dc", 13)
            save_roll = target.saving_throw_against_magic("fortitude")
            damage = dice.d8() + dice.d8()
            if save_roll >= dc:
                damage //= 2
            else:
                target.add_condition("Poisoned", duration_rounds=1)
            damage = apply_damage(target, damage, "poison")
            message = f"{self.name} conjura Ray of Sickness em {target.name} causando {damage} dano de veneno."
        elif ability.effect == "blindness":
            if target is None:
                return False, f"{ability.name} precisa de um alvo."
            dc = parameters.get("dc", 13)
            save_roll = target.saving_throw_against_magic("fortitude")
            if save_roll >= dc:
                message = f"{target.name} resiste a {ability.name}."
            else:
                target.add_condition("Blinded", duration_rounds=1)
                message = f"{target.name} fica Blinded por causa de {ability.name}."
        elif ability.effect == "misty_step":
            message = f"{self.name} conjura Misty Step e desaparece em névoa prateada."
        elif ability.effect == "invisibility":
            duration = parameters.get("duration_rounds", 10)
            self.add_temporary_effect(
                "invisibility",
                duration,
                conditions=(Condition.INVISIBLE,),
            )
            message = f"{self.name} torna-se Invisível."
        elif ability.effect == "saving_throw_condition":
            condition = parameters.get("condition")
            dc = parameters.get("dc")
            save_type = parameters.get("save_type", "will")
            if target is None:
                return False, f"{ability.name} precisa de um alvo."
            if dc is None:
                raise ValueError(f"{ability.name} requires a saving throw DC")
            if parameters.get("against_magic"):
                save_roll = target.saving_throw_against_magic(save_type)
            else:
                save_roll = target.saving_throw(save_type)
            if save_roll >= dc:
                message = f"{target.name} resiste a {ability.name}."
            else:
                duration = parameters.get("duration_rounds", 1)
                if target.add_condition(condition, duration_rounds=duration):
                    message = f"{target.name} fica {condition} por causa de {ability.name}."
                else:
                    message = f"{target.name} é imune a {condition}."
        elif ability.effect == "shape_shift":
            form = parameters.get("form", "true")
            speed = parameters.get("speeds", {}).get(form)
            self._shape_shift_form = form
            if speed is not None:
                self.speed = speed
            message = f"{self.name} assume a forma de {form}."
        elif ability.effect == "magic_resistance":
            message = f"{self.name} gains Magic Resistance."
        else:
            raise ValueError(f"Unknown monster ability effect: {ability.effect}")

        if ability.name in self._ability_uses:
            self._ability_uses[ability.name] -= 1
        if ability.cooldown_rounds > 0:
            self._ability_cooldowns[ability.name] = ability.cooldown_rounds
        return True, message
            
    def _roll_damage(self, damage=None, additional_modifier=0):
        """Roll damage dice"""
        damage = self.damage if damage is None else damage
        if '+' in damage:
            dice_part, mod = damage.split('+')
            mod = int(mod)
        elif '-' in damage:
            dice_part, mod = damage.split('-')
            mod = -int(mod)
        else:
            dice_part = damage
            mod = 0
            
        count, sides = dice_part.split('d')
        count = int(count)
        sides = int(sides)
        
        return max(1, dice.roll(sides, count, mod + additional_modifier))
        
    def take_damage(self, damage):
        """Take damage and return True if still alive"""
        if self.temporary_hp:
            absorbed = min(self.temporary_hp, damage)
            self.temporary_hp -= absorbed
            damage -= absorbed
        self.current_hp -= damage
        return self.current_hp > 0

    def add_temporary_hp(self, amount):
        """Keep the highest source of temporary hit points."""
        if amount > 0:
            self.temporary_hp = max(self.temporary_hp, amount)
        return self.temporary_hp
        
    def is_alive(self):
        """Check if monster is still alive"""
        return self.current_hp > 0

    def can_act(self):
        """Return False when a rules condition prevents this monster acting."""
        return not self.conditions & (
            Condition.DEAD
            | Condition.UNCONSCIOUS
            | Condition.PARALYZED
            | Condition.STUNNED
        )
        
    def saving_throw(self, save_type):
        """Make a saving throw"""
        bonus = self.get_effect_modifier("saving_throw")
        if save_type == 'fortitude':
            return dice.d20(1, self.fortitude_save + bonus)
        elif save_type == 'reflex':
            return dice.d20(1, self.reflex_save + bonus)
        elif save_type == 'will':
            return dice.d20(1, self.will_save + bonus)
        else:
            return dice.d20()

    def saving_throw_against_magic(self, save_type):
        """Roll a magic save, with advantage for Magic Resistance."""
        has_magic_resistance = any(
            ability.effect == "magic_resistance"
            and ability.action_type == "trait"
            for ability in self.abilities
        )
        if not has_magic_resistance:
            return self.saving_throw(save_type)

        first = self.saving_throw(save_type)
        second = self.saving_throw(save_type)
        return max(first, second)
            
    def __str__(self):
        return (f"{self.name} ({self.size} {self.creature_type or 'creature'}, "
                f"AC {self.get_armor_class()}, HP {self.current_hp}/{self.max_hp}, "
                f"Init +{self.initiative_bonus})")


# Predefined monsters
GOBLIN_LOADOUTS = {
    "scimitar": MonsterLoadout(
        MonsterAttack(
            "Scimitar", "1d6", "slashing",
            proficiency_bonus=2, ability_modifier=2,
        ),
    ),
    "shortbow": MonsterLoadout(
        MonsterAttack(
            "Shortbow", "1d6", "piercing", range_ft=80,
            proficiency_bonus=2, ability_modifier=2, ranged=True,
        ),
    ),
    "spear": MonsterLoadout(
        MonsterAttack(
            "Spear", "1d6", "piercing", range_ft=20,
            proficiency_bonus=2, ability_modifier=-1,
        ),
    ),
    "dagger": MonsterLoadout(
        MonsterAttack(
            "Dagger", "1d4", "piercing", range_ft=20,
            proficiency_bonus=2, ability_modifier=2,
        ),
    ),
}


class Goblin(Monster):
    """Small humanoid configured through reusable weapon loadouts."""

    def __init__(self, *, name="Goblin", weapon="scimitar", shield=False,
                 leader=False, attacks_per_action=1, image_name="goblin.png"):
        if weapon not in GOBLIN_LOADOUTS:
            raise ValueError(f"Unknown goblin weapon: {weapon}")
        if type(shield) is not bool:
            raise TypeError("shield must be a boolean")
        loadout = GOBLIN_LOADOUTS[weapon]
        self.weapon = weapon
        self.shield = shield
        role_bonus = 2 if leader else 0
        attack = MonsterAttack(
            loadout.attack.name,
            loadout.attack.damage,
            loadout.attack.damage_type,
            loadout.attack.range_ft,
            loadout.attack.proficiency_bonus,
            loadout.attack.ability_modifier,
            loadout.attack.magic_bonus,
            loadout.attack.ranged,
        )
        super().__init__(
            name=name,
            hit_dice="3d6" if leader else "2d6",
            armor_class=12 + loadout.armor_bonus + (2 if shield else 0),
            attack_bonus=attack.attack_bonus,
            damage=attack.damage,
            creature_type="humanoid",
            treasure=["10 gold pieces"],
            image_name=image_name,
            initiative_bonus=2,
            size="Small",
            challenge_rating="1" if leader else "1/4",
            attacks=[attack],
            attacks_per_action=attacks_per_action,
            speed=30,
        )
        self.reflex_save = 3
        if leader:
            self.max_hp += role_bonus * 3
            self.current_hp = self.max_hp
            self.special_abilities.append("Redirect Attack: once per round.")


class GoblinArcher(Goblin):
    def __init__(self):
        super().__init__(
            name="Goblin Archer",
            weapon="shortbow",
            image_name="GoblinArcher.png",
        )

class GoblinWarrior(Goblin):
    def __init__(self):
        super().__init__(
            name="Goblin Warrior",
            weapon="scimitar",
            shield=True,
            image_name="GoblinGrunt.png",
        )

class GoblinBoss(Goblin):
    """A stronger goblin leader with multiple attacks."""

    def __init__(self):
        super().__init__(
            name="Goblin Boss",
            weapon="scimitar",
            shield=True,
            leader=True,
            attacks_per_action=2,
            image_name="GoblinBoss.png",
        )
        self.fortitude_save = 2
        self.will_save = 1


class GoblinShaman(Goblin):
    """Goblin caster with melee and ranged magical attacks."""

    def __init__(self):
        fire_bolt = MonsterAttack(
            "Fire Bolt", "2d10", "fire", range_ft=120,
            proficiency_bonus=2, ability_modifier=2)
        dagger = GOBLIN_LOADOUTS["dagger"].attack
        super().__init__(
            name="Goblin Shaman",
            weapon="dagger",
            attacks_per_action=1,
        )
        self.attacks = [fire_bolt, dagger]
        self.special_abilities.extend([
            "Spellcasting: Fire Bolt.",
            "Saving Throw: Wisdom +3.",
        ])
        self.will_save = 3


class Orc(Monster):
    """Medium humanoid warrior"""
    def __init__(self):
        super().__init__(
            name="Orc",
            hit_dice="2d8",
            armor_class=13,
            attack_bonus=1,
            damage="1d8",
            creature_type="humanoid",
            treasure=["20 gold pieces", "Battle axe"],
            image_name="orc.png",
            initiative_bonus=1,
            size="Medium",
            challenge_rating="1/2",
        )
        self.fortitude_save = 3


SKELETON_LOADOUTS = {
    "shortsword": MonsterAttack("Shortsword", "1d6", "piercing",
                                proficiency_bonus=2, ability_modifier=3),
    "shortbow": MonsterAttack("Shortbow", "1d6", "piercing", range_ft=80,
                             proficiency_bonus=2, ability_modifier=3, ranged=True),
    "longsword": MonsterAttack("Longsword", "1d8", "slashing",
                              proficiency_bonus=2, ability_modifier=3),
}


class Skeleton(Monster):
    """Undead warrior."""
    def __init__(self, *, name="Skeleton", weapon="shortsword", shield=False,
                 image_name="Skeleton.png"):
        if weapon not in SKELETON_LOADOUTS:
            raise ValueError(f"Unknown skeleton weapon: {weapon}")
        if type(shield) is not bool:
            raise TypeError("shield must be a boolean")
        self.weapon = weapon
        self.shield = shield
        attack = SKELETON_LOADOUTS[weapon]
        super().__init__(
            name=name,
            hit_dice="2d8+4",
            armor_class=14 + (2 if shield else 0),
            attacks=[attack],
            creature_type="undead",
            special_abilities=["Immune to charm, fear and poison; vulnerable to bludgeoning."],
            treasure=[],
            image_name=image_name,
            initiative_bonus=3,
            size="Medium",
            challenge_rating="1/4",
            speed=30,
            damage_vulnerabilities=("bludgeoning",),
            damage_immunities=("poison",),
            condition_immunities=Condition.CHARMED | Condition.FRIGHTENED | Condition.POISONED,
        )
        self.reflex_save = 3
        self.will_save = -2

class Skeleton_Archer(Skeleton):
    """Undead warrior"""
    def __init__(self):
        super().__init__(
            name="Skeleton Archer",
            weapon="shortbow",
            image_name="Skeleton_Archer.png"
        )

class Skeleton_Knight(Skeleton):
    """Undead warrior"""
    def __init__(self):
        super().__init__(
            name="Skeleton Knight",
            weapon="longsword",
            shield=True,
            image_name="Skeleton_Knight.png"
        )


class Ogre(Monster):
    """Large giant enemy"""
    def __init__(self):
        super().__init__(
            name="Ogre",
            hit_dice="4d8+8",
            armor_class=16,
            attack_bonus=8,
            damage="2d8+7",
            creature_type="giant",
            treasure=["50 gold pieces", "Large club"],
            image_name="ogre.png",
            initiative_bonus=-1,
            size="Large",
            challenge_rating="2",
        )
        self.fortitude_save = 5


class Dragon(Monster):
    """Powerful dragon boss"""
    def __init__(self):
        super().__init__(
            name="Young Red Dragon",
            hit_dice="16d10+48",
            armor_class=21,
            attack_bonus=18,
            damage="2d6+7",
            creature_type="dragon",
            special_abilities=["Breath Weapon: 8d10 fire damage, Reflex DC 19 for half"],
            treasure=["500 gold pieces", "Magic sword +1", "Ruby worth 1000gp"],
            image_name="dragon.png",
            initiative_bonus=0,
            size="Large",
            challenge_rating="10",
        )
        self.fortitude_save = 11
        self.reflex_save = 8
        self.will_save = 8
        
    def breath_weapon(self, target):
        """Dragon's breath weapon attack"""
        damage = dice.d10(8)
        save_roll = target.saving_throw('reflex')
        
        if save_roll >= 19:
            damage = damage // 2
        damage = apply_damage(target, damage, "fire")
        if save_roll >= 19:
            result = f"{target.name} dodges! Takes {damage} fire damage (halved)."
        else:
            result = f"{target.name} is burned! Takes {damage} fire damage!"
        return f"{self.name} breathes fire! {result}"


class GiantSpider(Monster):
    """Venomous spider"""
    def __init__(self):
        super().__init__(
            name="Giant Spider",
            hit_dice="4d10+4",
            armor_class=14,
            attack_bonus=5,
            damage="1d8+3",
            creature_type="beast",
            special_abilities=["Poison: DC 14 Fort save or 1d4 STR damage"],
            treasure=[],
            image_name="giant_spider.png",
            initiative_bonus=3,
            size="Large",
            challenge_rating="1",
        )
        self.reflex_save = 4


class Zombie(Monster):
    """Slow undead creature"""
    def __init__(self):
        zombie_images = ["ZumbiM.png", "ZumbiF.png"]
        super().__init__(
            name="Zombie",
            hit_dice="2d12+3",
            armor_class=11,
            attack_bonus=2,
            damage="1d6+1",
            creature_type="undead",
            special_abilities=["Undead: immune to mind-affecting"],
            treasure=[],
            image_name=random.choice(zombie_images),
            initiative_bonus=-2,
            size="Medium",
            challenge_rating="1/4",
            speed=20,
        )
        self.fortitude_save = 3
        self.will_save = -2


class Troll(Monster):
    """Regenerating monster"""
    def __init__(self):
        super().__init__(
            name="Troll",
            hit_dice="6d8+36",
            armor_class=16,
            attack_bonus=9,
            damage="1d6+6",
            creature_type="giant",
            special_abilities=["Regeneration 5: heals 5 HP per round"],
            treasure=["30 gold pieces"],
            image_name="troll.png",
            initiative_bonus=1,
            size="Large",
            challenge_rating="5",
        )
        self.fortitude_save = 9


class GiantRat(Monster):
    """Small beast, pack tactics, from D&D 5e."""
    def __init__(self):
        super().__init__(
            name="Giant Rat",
            hit_dice="2d6",           # HP 7 (2d6)
            armor_class=13,
            attack_bonus=5,           # +2 proficiência + 3 Des (SRD diz +5)
            damage="1d4+3",           # Bite: 1d4 + 3
            creature_type="beast",
            special_abilities=[
                "Pack Tactics: Vantagem no ataque se aliado a 5 pés do alvo.",
                "Darkvision 60 ft.",
                "Perception +2",
                "Speed 30 ft., Climb 30 ft."
            ],
            treasure=[],
            image_name="giant_rat.png",
            initiative_bonus=3,
            size="Small",
            challenge_rating="1/8",
            experience_points= 25,
        )
        # Saving throws baseados nos modificadores da imagem
        self.reflex_save = 3          # Destreza +3
        self.fortitude_save = 0       # Constituição +0
        self.will_save = 0            # Sabedoria +0


class MalacharVane(Monster):
    """Level 3 human necromancer with defensive and anti-divine tactics."""

    def __init__(self):
        dagger = MonsterAttack(
            "Dagger",
            "1d4",
            "piercing",
            range_ft=5,
            proficiency_bonus=2,
            ability_modifier=2,
        )
        abilities = [
            MonsterAbility(
                "Mage Armor",
                "mage_armor",
                action_type="action",
                target_type="self",
                range_ft=0,
                priority=130,
                max_uses=1,
                cooldown_rounds=600,
                parameters={"duration_rounds": 600},
            ),
            MonsterAbility(
                "False Life",
                "false_life",
                action_type="action",
                target_type="self",
                range_ft=0,
                priority=120,
                max_uses=1,
                parameters={"duration_rounds": 10},
            ),
            MonsterAbility(
                "Shield",
                "shield",
                action_type="reaction",
                target_type="self",
                range_ft=0,
                priority=110,
                max_uses=1,
                parameters={"duration_rounds": 1},
            ),
            MonsterAbility(
                "Misty Step",
                "misty_step",
                action_type="bonus_action",
                target_type="self",
                range_ft=0,
                priority=105,
                max_uses=1,
            ),
            MonsterAbility(
                "Blindness/Deafness",
                "blindness",
                action_type="action",
                target_type="enemy",
                range_ft=60,
                priority=100,
                max_uses=1,
                parameters={"dc": 13, "condition": "Blinded"},
            ),
            MonsterAbility(
                "Ray of Sickness",
                "ray_of_sickness",
                action_type="action",
                target_type="enemy",
                range_ft=60,
                priority=95,
                max_uses=1,
                parameters={"dc": 13},
            ),
            MonsterAbility(
                "Chill Touch",
                "chill_touch",
                action_type="action",
                target_type="enemy",
                range_ft=120,
                priority=85,
            ),
            MonsterAbility(
                "Toll the Dead",
                "toll_the_dead",
                action_type="action",
                target_type="enemy",
                range_ft=60,
                priority=80,
            ),
        ]
        super().__init__(
            name="Malachar Vane",
            hit_dice="3d6",
            armor_class=15,
            creature_type="humanoid",
            special_abilities=[
                "Grim Harvest: recovers HP when killing with leveled necromancy.",
                "Necromancy Savant.",
                "Spellcasting: Intelligence 16.",
            ],
            treasure=["Spellbook", "Arcane focus"],
            image_name="malachar_vane.png",
            initiative_bonus=2,
            size="Medium",
            challenge_rating="3",
            experience_points=700,
            speed=30,
            attacks=[dagger],
            attacks_per_action=1,
            abilities=abilities,
        )
        self.max_hp = 20
        self.current_hp = 20
        self.strength = 8
        self.dexterity = 14
        self.constitution = 14
        self.intelligence = 16
        self.wisdom = 10
        self.charisma = 10
        self.fortitude_save = 2
        self.reflex_save = 2
        self.will_save = 2
        self.level = 3
        self.spellcasting_ability = "intelligence"
        self.spell_save_dc = 13
        self.spell_attack_bonus = 5
        self.spell_slots = {1: 4, 2: 2}
        self.prepared_spells = [
            "mage_armor",
            "shield",
            "false_life",
            "ray_of_sickness",
            "blindness_deafness",
            "misty_step",
        ]
        self.known_spells = list(self.prepared_spells) + [
            "chill_touch",
            "toll_the_dead",
        ]

    def choose_target(self, targets):
        """Prefer clerics and paladins, especially for offensive spells."""
        if not targets:
            return None
        divine_classes = {"Cleric", "Paladin"}

        def divine_priority(target):
            entity = getattr(target, "entity", target)
            char_class = getattr(entity, "char_class", "")
            return 0 if char_class in divine_classes else 1

        return min(targets, key=lambda target: (
            divine_priority(target),
            getattr(target, "x", 0),
            getattr(target, "y", 0),
        ))

    def choose_action(self, target=None, distance_ft=0):
        mage_armor = next(
            (ability for ability in self.abilities
             if ability.name == "Mage Armor"),
            None,
        )
        if (mage_armor is not None
                and not self.has_temporary_effect("mage_armor")
                and self.can_use_ability(mage_armor, target, distance_ft)):
            return MonsterAction("ability", target, mage_armor)

        false_life = next(
            (ability for ability in self.abilities
             if ability.name == "False Life"),
            None,
        )
        if (false_life is not None
                and self.temporary_hp == 0
                and self.can_use_ability(false_life, target, distance_ft)):
            return MonsterAction("ability", target, false_life)

        shield = next(
            (ability for ability in self.abilities
             if ability.name == "Shield"),
            None,
        )
        if (shield is not None
                and self.current_hp <= self.max_hp // 3
                and self.can_use_ability(shield, target, distance_ft)):
            return MonsterAction("ability", target, shield)

        if distance_ft <= 5:
            misty_step = next(
                (ability for ability in self.abilities
                 if ability.name == "Misty Step"),
                None,
            )
            if (misty_step is not None
                    and self.can_use_ability(misty_step, target, distance_ft)):
                return MonsterAction("ability", target, misty_step)

        entity = getattr(target, "entity", target)
        is_divine_target = getattr(entity, "char_class", "") in {
            "Cleric",
            "Paladin",
        }
        offensive_priority = [
            "Blindness/Deafness",
            "Ray of Sickness",
            "Toll the Dead",
            "Chill Touch",
        ]
        if not is_divine_target:
            offensive_priority = [
                "Ray of Sickness",
                "Blindness/Deafness",
                "Toll the Dead",
                "Chill Touch",
            ]

        for name in offensive_priority:
            ability = next(
                (candidate for candidate in self.abilities
                 if candidate.name == name),
                None,
            )
            if (ability is not None
                    and ability.action_type == "action"
                    and self.can_use_ability(ability, target, distance_ft)):
                return MonsterAction("ability", target, ability)

        attack = self.select_attack(distance_ft)
        if attack is not None:
            return MonsterAction("attack", target, attack=attack)
        return MonsterAction("move", target)


class Quasit(Monster):
    """Tiny fiend demon from the SRD 5.2.1."""

    def __init__(self):
        rend = MonsterAttack(
            "Rend",
            "1d4",
            "slashing",
            range_ft=5,
            proficiency_bonus=2,
            ability_modifier=3,
        )
        abilities = [
            MonsterAbility(
                "Magic Resistance",
                "magic_resistance",
                action_type="trait",
                target_type="self",
                priority=100,
            ),
            MonsterAbility(
                "Invisibility",
                "invisibility",
                action_type="action",
                target_type="self",
                range_ft=0,
                priority=90,
                parameters={"duration_rounds": 10},
            ),
            MonsterAbility(
                "Scare",
                "saving_throw_condition",
                action_type="action",
                target_type="enemy",
                range_ft=20,
                priority=80,
                max_uses=1,
                parameters={
                    "save_type": "will",
                    "dc": 10,
                    "condition": "Frightened",
                    "duration_rounds": 1,
                },
            ),
        ]
        super().__init__(
            name="Quasit",
            hit_dice="10d4",
            armor_class=13,
            creature_type="fiend",
            special_abilities=[
                "Magic Resistance: Advantage on saving throws against spells "
                "and other magical effects.",
                "Darkvision 120 ft.",
                "Stealth +5.",
                "Invisibility.",
                "Scare (1/Day): DC 10 Wisdom saving throw.",
                "Resistances: Cold, Fire, Lightning.",
                "Immunities: Poison; Poisoned.",
            ],
            treasure=[],
            image_name="Quasit.png",
            initiative_bonus=3,
            size="Tiny",
            challenge_rating="1",
            experience_points=200,
            speed=40,
            attacks=[rend],
            abilities=abilities,
            damage_immunities=("poison",),
            condition_immunities=Condition.POISONED,
        )
        self.fortitude_save = 0
        self.reflex_save = 3
        self.will_save = 0

    def attack(self, target, monster_attack=None, disadvantage=False):
        result = super().attack(
            target,
            monster_attack,
            disadvantage=disadvantage,
        )
        if result[0] and (
                monster_attack is None
                or monster_attack.name == "Rend"):
            target.add_condition("Poisoned", duration_rounds=1)
        return result

    def scare(self, target):
        """Use the Quasit's Scare action once per day."""
        if getattr(self, "_scare_used", False):
            return False, "Scare (1/Day) has already been used."
        self._scare_used = True
        save_roll = target.saving_throw("will")
        if save_roll >= 10:
            return False, f"{target.name} resists the Quasit's Scare."
        if target.add_condition("Frightened", duration_rounds=1):
            return True, f"{target.name} is Frightened by the Quasit."
        return True, f"{target.name} is immune to being Frightened."


# Monster factory
MONSTER_TYPES = {
    'goblin': Goblin,
    'goblin_archer': GoblinArcher,
    'goblin_warrior': GoblinWarrior,
    'goblin_boss': GoblinBoss,
    'goblin_shaman': GoblinShaman,
    'malachar_vane': MalacharVane,
    'orc': Orc,
    'skeleton': Skeleton,
    'skeleton_archer': Skeleton_Archer,
    'skeleton_knight': Skeleton_Knight,
    'ogre': Ogre,
    'dragon': Dragon,
    'giant_spider': GiantSpider,
    'zombie': Zombie,
    'troll': Troll,
    'giant_rat': GiantRat,
    'quasit': Quasit,
    'malachar_vane': MalacharVane,
    'malachar': MalacharVane,
    'necromancer': MalacharVane,
}


def create_monster(monster_type):
    """
    Create a monster by type name.
    
    Args:
        monster_type: String name of monster type
        
    Returns:
        Monster instance
    """
    monster_class = MONSTER_TYPES.get(monster_type.lower())
    if monster_class:
        return monster_class()
    else:
        # Default generic monster
        return Monster(name="Unknown Creature", hit_dice="1d4", armor_class=10, size="Medium", challenge_rating=0, experience_points=10)