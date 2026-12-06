"""
Character system following OGL D20 rules
"""
import dice
from effects import Condition, TemporaryEffectMixin
from equipment import (
    Armor, Equipment, HolySymbol, HolyWater, Potion, RationPack, Ring, Shield, Weapon,
    Scroll, group_inventory_items,  inventory_item_label,holy_symbol_cruz_latina,holy_symbol_cruz_celta
)
from items import describe_spell_materials, spell_materials
from spell import DragonsBreath, SPELL_LIBRARY, SPELL_LISTS


# Classes that can only have a specific alignment
CLASS_ALIGNMENT_RESTRICTIONS = {"Paladin": "Lawful Good"}

CLASS_PROFICIENCIES = {
    "Barbarian": {
        "weapons": {"simple", "martial"},
        "armor": {"light", "medium", "shield"},
        "saving_throws": {"strength", "constitution"},
    },
    "Cleric": {
        "weapons": {"simple"},
        "armor": {"light", "medium", "shield"},
        "saving_throws": {"wisdom", "charisma"},
    },
    "Fighter": {
        "weapons": {"simple", "martial"},
        "armor": {"light", "medium", "heavy", "shield"},
        "saving_throws": {"strength", "constitution"},
    },
    "Paladin": {
        "weapons": {"simple", "martial"},
        "armor": {"light", "medium", "heavy", "shield"},
        "saving_throws": {"wisdom", "charisma"},
    },
    "Ranger": {
        "weapons": {"simple", "martial"},
        "armor": {"light", "medium", "shield"},
        "saving_throws": {"strength", "dexterity"},
    },
    "Rogue": {
        "weapons": {
            "simple", "hand crossbow", "longsword", "rapier", "shortsword",
        },
        "armor": {"light"},
        "saving_throws": {"dexterity", "intelligence"},
    },
    "Sorcerer": {
        "weapons": {"dagger", "dart", "sling", "quarterstaff", "light crossbow"},
        "armor": set(),
        "saving_throws": {"constitution", "charisma"},
    },
    "Wizard": {
        "weapons": {"dagger", "dart", "sling", "quarterstaff", "light crossbow"},
        "armor": set(),
        "saving_throws": {"intelligence", "wisdom"},
    },
}

SAVING_THROW_ABILITIES = {
    "fortitude": "constitution",
    "reflex": "dexterity",
    "will": "wisdom",
}

PREPARED_SPELL_LIMITS = {
    "Wizard": (4, 5, 6, 7, 9, 10, 11, 12, 14, 15, 16, 16, 17, 18, 19, 21, 22, 23, 24, 25),
    "Cleric": (4, 5, 6, 7, 9, 10, 11, 12, 14, 15, 16, 16, 17, 17, 18, 18, 19, 20, 21, 22),
    "Sorcerer": (2, 4, 6, 7, 9, 10, 11, 12, 14, 15, 16, 16, 17, 17, 18, 18, 19, 20, 21, 22),
    "Paladin": (2, 3, 4, 5, 6, 6, 7, 7, 9, 9, 10, 10, 11, 11, 12, 12, 14, 14, 15, 15),
    "Ranger": (2, 3, 4, 5, 6, 6, 7, 7, 9, 9, 10, 10, 11, 11, 12, 12, 14, 14, 15, 15),
}

MAX_EXHAUSTION_LEVEL = 5
EXHAUSTION_PENALTY_PER_LEVEL = 4
EXPERIENCE_THRESHOLDS = {
    1: 0,
    2: 300,
    3: 900,
    4: 2_700,
    5: 6_500,
    6: 14_000,
    7: 23_000,
    8: 34_000,
    9: 48_000,
    10: 64_000,
    11: 85_000,
    12: 100_000,
    13: 120_000,
    14: 140_000,
    15: 165_000,
    16: 195_000,
    17: 225_000,
    18: 265_000,
    19: 305_000,
    20: 355_000,
}
MAX_CHARACTER_LEVEL = max(EXPERIENCE_THRESHOLDS)

class Character(TemporaryEffectMixin):
    """
    Player character with D20 attributes and stats
    """
    creature_type = "humanoid"
    
    def __init__(self, name, char_class="Fighter", level=1):
        self.name = name
        self.char_class = char_class
        self.level = level

        # Identity
        self.gender = None
        self.alignment = None
        self.portrait = None
        self.portrait_id = None
        
        # Core ability scores (3-18 range typically)
        self.strength = 10
        self.dexterity = 10
        self.constitution = 10
        self.intelligence = 10
        self.wisdom = 10
        self.charisma = 10
        
        # Combat stats
        self.max_hp = 10
        self.current_hp = 10
        self.temporary_hp = 0
        self.base_attack_bonus = 0
        self._armor_class_bonus = 0
        self.proficiency_bonus = 2  # Default starting proficiency bonus for level 1 characters
        self.speed = 30
        
        # Saving throws (Fortitude, Reflex, Will)
        self.fortitude_save = 0
        self.reflex_save = 0
        self.will_save = 0
        
        # Inventory and equipment
        self.inventory = []
        self.equipped_weapon = None
        self.equipped_armor = None
        self.equipped_shield = None
        self.equipped_ring_left = None
        self.equipped_ring_right = None
        if self.char_class in ("Paladin"):
            self.add_item(holy_symbol_cruz_latina())
        if self.char_class in ("Cleric"):
            self.add_item(holy_symbol_cruz_celta())
        
        # Spells (for spellcasting classes)
        self.known_spells = []
        self.prepared_spells = []
        self.always_prepared_spells = []
        self.preparation_replacements = 0  # None means unrestricted after a long rest
        self.spell_slots = {}  # {level: available_slots}
        # Paladin-specific spell setup
        self.layonhands_pool = 0  # Simplified pool of hit points for Lay on Hands
        if self.char_class == "Paladin":
            self.learn_spell(SPELL_LIBRARY["lay_on_hands"])
        # Barbarian-specific state
        self.rage_active = False
        self.rage_uses = 0          # set by _update_derived_stats
        # Experience and wealth
        self.experience = 0
        self.gold = 0

        # Conditions and death state
        self.conditions = Condition.NONE
        self.exhaustion_level = 0
        self._init_temporary_effects()
        self.dying = False          # True enquanto está fazendo death saves
        self.stable = False         # True após 3 sucessos, ainda unconscious
        self.death_successes = 0
        self.death_failures = 0
        self.death_save_dc = 10     # o número que precisa tirar no d20
        
        # Initialize derived stats (HP, spell slots, etc)
        self._update_derived_stats()
        self.current_hp = self.max_hp # primeira inicialização do HP atual

    @staticmethod
    def required_alignment(char_class):
        """Alignment imposed by the class, or None if unrestricted"""
        return CLASS_ALIGNMENT_RESTRICTIONS.get(char_class)

    def set_alignment(self, alignment):
        required = self.required_alignment(self.char_class)
        if required and alignment != required:
            raise ValueError(f"{self.char_class} must be {required}")
        self.alignment = alignment

    def roll_abilities(self):
        """Roll ability scores using 4d6 drop lowest method"""
        self.strength = dice.ability_score()
        self.dexterity = dice.ability_score()
        self.constitution = dice.ability_score()
        self.intelligence = dice.ability_score()
        self.wisdom = dice.ability_score()
        self.charisma = dice.ability_score()
        self._update_derived_stats()
        self.current_hp = self.max_hp # atualiza HP atual ao rolar habilidades

    def set_abilities(self, str_score, dex, con, int_score, wis, cha):
        """Set ability scores manually"""
        self.strength = str_score
        self.dexterity = dex
        self.constitution = con
        self.intelligence = int_score
        self.wisdom = wis
        self.charisma = cha
        self._update_derived_stats()
        self.current_hp = self.max_hp # atualiza HP atual ao definir manualmente as habilidades

    def _update_derived_stats(self):
        """Update HP, AC, and other derived stats based on abilities"""
        self.proficiency_bonus = min(6, 2 + (self.level - 1) // 4)
        con_mod = self.get_ability_modifier('constitution')
        
        # Update HP based on class and constitution
        if self.char_class == "Fighter":
            self.max_hp = 10 + con_mod + (self.level - 1) * (6 + con_mod)
            self.base_attack_bonus = self.level
            self.fortitude_save = 2 + (self.level // 2)
            self.reflex_save = 0 + (self.level // 3)
            self.will_save = 0 + (self.level // 3)
        elif self.char_class == "Paladin":
            self.max_hp = 10 + con_mod + (self.level - 1) * (6 + con_mod)
            self.base_attack_bonus = self.level
            self.fortitude_save = 2 + (self.level // 2)
            self.reflex_save = 0 + (self.level // 3)
            self.will_save = 0 + (self.level // 3)
            self.layonhands_pool = 5 * self.level
            self._setup_paladin_spells()
        elif self.char_class == "Barbarian":
            self.max_hp = 12 + con_mod + (self.level - 1) * (6 + con_mod)
            self.base_attack_bonus = self.level
            self.fortitude_save = 2 + (self.level // 2)
            self.reflex_save = 0 + (self.level // 3)
            self.will_save = 0 + (self.level // 3)
            # Rage uses per long rest: 2 at levels 1-4, 3 at 5-11,
            # 4 at 12-16, 5 at 17-19, unlimited at 20.
            if self.level >= 20:
                self.rage_uses = 999
            elif self.level >= 17:
                self.rage_uses = 5
            elif self.level >= 12:
                self.rage_uses = 4
            elif self.level >= 5:
                self.rage_uses = 3
            else:
                self.rage_uses = 2
        elif self.char_class == "Ranger":
            self.max_hp = 10 + con_mod + (self.level - 1) * (6 + con_mod)
            self.base_attack_bonus = self.level
            self.fortitude_save = 2 + (self.level // 2)
            self.reflex_save = 0 + (self.level // 3)
            self.will_save = 0 + (self.level // 3)
        elif self.char_class == "Wizard":
            self.max_hp = 4 + con_mod + (self.level - 1) * (3 + con_mod)
            self.base_attack_bonus = self.level // 2
            self.fortitude_save = 0 + (self.level // 3)
            self.reflex_save = 0 + (self.level // 3)
            self.will_save = 2 + (self.level // 2)
            self._setup_wizard_spells()
        elif self.char_class == "Sorcerer":
            self.max_hp = 4 + con_mod + (self.level - 1) * (3 + con_mod)
            self.base_attack_bonus = self.level // 2
            self.fortitude_save = 0 + (self.level // 3)
            self.reflex_save = 0 + (self.level // 3)
            self.will_save = 2 + (self.level // 2)
            self._setup_sorcerer_spells()
        elif self.char_class == "Rogue":
            self.max_hp = 6 + con_mod + (self.level - 1) * (4 + con_mod)
            self.base_attack_bonus = (self.level * 3) // 4
            self.fortitude_save = 0 + (self.level // 3)
            self.reflex_save = 2 + (self.level // 2)
            self.will_save = 0 + (self.level // 3)
        elif self.char_class == "Cleric":
            self.max_hp = 8 + con_mod + (self.level - 1) * (5 + con_mod)
            self.base_attack_bonus = (self.level * 3) // 4
            self.fortitude_save = 2 + (self.level // 2)
            self.reflex_save = 0 + (self.level // 3)
            self.will_save = 2 + (self.level // 2)
            self._setup_cleric_spells()
        
        # Ensure HP is at least 1 per level
        self.max_hp = max(self.max_hp, self.level)
        
        self._armor_class_bonus = 0
        
    def _setup_wizard_spells(self):
        """Setup spell slots for wizard"""
        # Simplified spell slots per level
        slots_per_level = {
            1: {0: 3, 1: 2},
            2: {0: 3, 1: 3},
            3: {0: 3, 1: 4, 2: 2},
            4: {0: 4, 1: 4, 2: 3},
            5: {0: 4, 1: 4, 2: 3, 3: 2}
        }
        self.spell_slots = slots_per_level.get(self.level, {0: 4, 1: 4, 2: 3, 3: 2})
        
    def _setup_cleric_spells(self):
        """Setup spell slots for cleric"""
        # Simplified spell slots per level
        slots_per_level = {
            1: {0: 3, 1: 2},
            2: {0: 3, 1: 3},
            3: {0: 3, 1: 4, 2: 2},
            4: {0: 5, 1: 4, 2: 3},
            5: {0: 5, 1: 4, 2: 3, 3: 2}
        }
        self.spell_slots = slots_per_level.get(self.level, {0: 3, 1: 1})

    def _setup_sorcerer_spells(self):
        """Setup spell slots for sorcerer"""
        # Simplified spell slots per level
        slots_per_level = {
            1: {0: 4, 1: 2},
            2: {0: 4, 1: 3},
            3: {0: 4, 1: 4, 2: 2},
            4: {0: 5, 1: 4, 2: 3},
            5: {0: 5, 1: 4, 2: 3, 3: 2}
        }
        self.spell_slots = slots_per_level.get(self.level, {0: 4, 1: 4, 2: 3, 3: 2})

    def _setup_paladin_spells(self):
        """Setup spell slots for paladin"""
        # Simplified spell slots per level
        slots_per_level = {
            1: {0: 1, 1: 2},
            2: {0: 2, 1: 2},
            3: {0: 2, 1: 3},
            4: {0: 2, 1: 3},
            5: {0: 2, 1: 4, 2: 2}
        }
        self.spell_slots = slots_per_level.get(self.level, {0: 3, 1: 3, 2: 2})
        
    def get_ability_modifier(self, ability):
        """Get the modifier for an ability score"""
        score = getattr(self, ability.lower())
        return dice.modifier(score)
    
    def _base_armor_class(self):
        dex_mod = self.get_ability_modifier('dexterity')
        if isinstance(self.equipped_armor, Armor):
            return self.equipped_armor.armor_class(dex_mod)
        # Barbarian Unarmored Defense: 10 + Dex + Con when not wearing armor.
        if self.char_class == "Barbarian" and self.equipped_armor is None:
            con_mod = self.get_ability_modifier('constitution')
            return 10 + dex_mod + con_mod
        # Preserve compatibility with older equipment objects.
        return 10 + dex_mod + getattr(self.equipped_armor, 'ac_bonus', 0)

    @property
    def armor_class(self):
        return self.get_armor_class()

    @armor_class.setter
    def armor_class(self, value):
        shield_bonus = self.equipped_shield.ac_bonus if self.equipped_shield else 0
        self._armor_class_bonus = value - self._base_armor_class() - shield_bonus - self._ring_armor_bonus()

    def _ring_armor_bonus(self):
        bonuses = {}
        for ring in (self.equipped_ring_left, self.equipped_ring_right):
            if ring is not None:
                key = ring.name.casefold()
                bonuses[key] = max(bonuses.get(key, 0), ring.ac_bonus)
        return sum(bonuses.values())

    def get_armor_class(self):
        """Calculate AC from the equipped armor and other modifiers."""
        shield_bonus = self.equipped_shield.ac_bonus if self.equipped_shield else 0
        return (self._base_armor_class() + shield_bonus + self._ring_armor_bonus()
                + self._armor_class_bonus + self.get_effect_modifier("armor_class"))
    
    def get_weapon_damage(self):
        """
        Get damage dice from equipped weapon
        
        Returns:
            Damage dice string (e.g., "1d8") or "1d3" for unarmed
        """
        if self.equipped_weapon and hasattr(self.equipped_weapon, 'damage'):
            return self.equipped_weapon.damage
        
        # Unarmed damage
        return "1d3"

    def weapon_proficiencies(self):
        """Return the weapon categories and individual weapons for this class."""
        return CLASS_PROFICIENCIES.get(
            self.char_class, {}).get("weapons", set())

    def armor_proficiencies(self):
        """Return the armor categories and shield training for this class."""
        return CLASS_PROFICIENCIES.get(
            self.char_class, {}).get("armor", set())

    def saving_throw_proficiencies(self):
        """Return the abilities in which this class is proficient."""
        return CLASS_PROFICIENCIES.get(
            self.char_class, {}).get("saving_throws", set())

    def is_weapon_proficient(self, weapon=None):
        """Return whether the character is proficient with a weapon."""
        weapon = self.equipped_weapon if weapon is None else weapon
        if weapon is None:
            return True
        if not isinstance(weapon, Weapon):
            return False
        proficiencies = self.weapon_proficiencies()
        category = "martial" if weapon.martial else "simple"
        return category in proficiencies or weapon.name.casefold() in proficiencies

    def is_armor_proficient(self, equipment=None):
        """Return whether the character can use equipped armor or a shield."""
        if equipment is None:
            return all(
                self.is_armor_proficient(item)
                for item in (self.equipped_armor, self.equipped_shield)
                if item is not None
            )
        if isinstance(equipment, Shield):
            return "shield" in self.armor_proficiencies()
        if isinstance(equipment, Armor):
            return equipment.category in self.armor_proficiencies()
        return False

    def is_proficient_with(self, equipment):
        """Return proficiency with a weapon, armor, or shield."""
        if isinstance(equipment, Weapon):
            return self.is_weapon_proficient(equipment)
        if isinstance(equipment, (Armor, Shield)):
            return self.is_armor_proficient(equipment)
        return False

    def saving_throw_modifier(self, save_type):
        """Return the d20 modifier for an ability-based saving throw."""
        ability = SAVING_THROW_ABILITIES.get(save_type, save_type).lower()
        if ability not in {
            "strength", "dexterity", "constitution",
            "intelligence", "wisdom", "charisma",
        }:
            raise ValueError(f"Unknown saving throw: {save_type}")
        modifier = self.get_ability_modifier(ability)
        if ability in self.saving_throw_proficiencies():
            modifier += self.proficiency_bonus
        return modifier

    @property
    def exhaustion_penalty(self):
        return self.exhaustion_level * EXHAUSTION_PENALTY_PER_LEVEL

    def add_exhaustion(self, levels=1):
        if type(levels) is not int or levels <= 0:
            raise ValueError("Exhaustion levels must be a positive integer")
        if self.is_dead:
            return self.exhaustion_level
        self.exhaustion_level = min(
            MAX_EXHAUSTION_LEVEL, self.exhaustion_level + levels,
        )
        if self.exhaustion_level >= MAX_EXHAUSTION_LEVEL:
            self._die()
        return self.exhaustion_level

    def recover_exhaustion(self, levels=1):
        if type(levels) is not int or levels <= 0:
            raise ValueError("Recovery levels must be a positive integer")
        if self.is_dead:
            return 0
        recovered = min(levels, self.exhaustion_level)
        self.exhaustion_level -= recovered
        return recovered

    def roll_attack_check(self, modifier=0):
        """Roll an attack d20, ignoring exhaustion on a natural 20."""
        roll = dice.d20(1, modifier)
        if roll - modifier != 20:
            roll -= self.exhaustion_penalty
        return roll

    def roll_initiative(self):
        """Roll initiative with the character's exhaustion penalty."""
        modifier = self.get_ability_modifier("dexterity")
        return dice.d20(1, modifier) - self.exhaustion_penalty

    def attack_roll(
        self, target_ac, weapon_damage=None, advantage=False, disadvantage=False
    ):
        """
        Make an attack roll against a target.
        
        Args:
            target_ac: Target's Armor Class
            weapon_damage: Damage dice (e.g., "1d8", "2d6"), or None to use equipped weapon
            
        Returns:
            Tuple of (hit: bool, damage: int, attack_roll: int)
        """
        # Use equipped weapon damage if no weapon specified
        using_equipped_weapon = weapon_damage is None
        if using_equipped_weapon:
            weapon_damage = self.get_weapon_damage()
        
        ability_mod = self.get_ability_modifier('strength')
        weapon_bonus = 0
        if using_equipped_weapon and isinstance(self.equipped_weapon, Weapon):
            weapon = self.equipped_weapon
            dex_mod = self.get_ability_modifier('dexterity')
            if weapon.finesse:
                ability_mod = max(ability_mod, dex_mod)
            elif weapon.ranged:
                ability_mod = dex_mod
            weapon_bonus = weapon.magic_bonus
        proficiency_bonus = (
            self.proficiency_bonus
            if using_equipped_weapon and self.is_weapon_proficient()
            else 0
        )
        attack_bonus = (
            self.base_attack_bonus
            + proficiency_bonus
            + self.get_effect_modifier("attack")
        )
        attack_modifier = attack_bonus + ability_mod + weapon_bonus
        attack_roll = self.roll_attack_check(attack_modifier)
        advantage = advantage or bool(self.conditions & Condition.INVISIBLE)
        disadvantage = disadvantage or not self.is_armor_proficient()
        if advantage and not disadvantage:
            second_roll = self.roll_attack_check(attack_modifier)
            attack_roll = max(attack_roll, second_roll)
        elif disadvantage and not advantage:
            second_roll = self.roll_attack_check(attack_modifier)
            attack_roll = min(attack_roll, second_roll)
        
        if attack_roll >= target_ac:
            # Hit! Roll damage
            damage = self._roll_damage(weapon_damage) + ability_mod + weapon_bonus
            return True, max(1, damage), attack_roll
        else:
            return False, 0, attack_roll
            
    def _roll_damage(self, damage_dice):
        """Parse and roll damage dice string (e.g., '2d6', '1d8+2')"""
        if '+' in damage_dice:
            dice_part, mod = damage_dice.split('+')
            mod = int(mod)
        elif '-' in damage_dice:
            dice_part, mod = damage_dice.split('-')
            mod = -int(mod)
        else:
            dice_part = damage_dice
            mod = 0
            
        # Parse dice notation
        count, sides = dice_part.split('d')
        count = int(count)
        sides = int(sides)
        
        return dice.roll(sides, count, mod)

    def _enter_dying(self):
        """Muda para o estado de morte quando o HP chega a 0."""
        if self.is_dead:
            return
        self.end_dragon_breath_concentration()
        self.dying = True
        self.stable = False
        self.death_successes = 0
        self.death_failures = 0
        self.conditions |= Condition.UNCONSCIOUS
        self.conditions |= Condition.INCAPACITATED

    def take_damage(self, damage):
        """Take damage and return True if still alive"""
        if damage<=0:
            return self.current_hp > 0

        if self.dragon_breath_target is not None:
            if self.saving_throw("constitution") < max(10, damage // 2):
                self.end_dragon_breath_concentration()
        
        # Temporary HP absorb damage first
        if self.temporary_hp > 0:
            absorbed = min(self.temporary_hp, damage)
            self.temporary_hp -= absorbed
            damage -= absorbed
            # If all damage was absorbed by temporary HP, return early
            if damage == 0:
                return self.current_hp > 0
            
        # Remaining damage is applied to current HP
        self.current_hp -= damage
        if self.current_hp <= 0:
            self.current_hp = 0
            self._enter_dying()
        return self.current_hp > 0
        
    def roll_death_save(self):
        """Rola um death saving throw. Retorna (sucesso: bool, estabilizou: bool, morreu: bool).

        Só deve ser chamado quando self.dying é True. O loop de combate chama
        uma vez por turno do personagem.
        """
        if not self.dying:
            return None, False, False

        natural_roll = dice.d20()
        roll = natural_roll - self.exhaustion_penalty
        if roll >= self.death_save_dc:
            self.death_successes += 1
            success = True
        else:
            self.death_failures += 1
            success = False

        # 20 natural: apenas estabiliza imediatamente
        if natural_roll == 20:
            self._stabilize()
            return True, True, False

        # 1 natural: conta como duas falhas
        if natural_roll == 1:
            self.death_failures += 1

        if self.death_failures >= 3:
            self._die()
            return False, False, True

        if self.death_successes >= 3:
            self._stabilize()
            return True, True, False

        return success, False, False

    def _stabilize(self, heal=0):
        """Personagem estabiliza: para de morrer.

        Com ``heal > 0`` (natural 20 no death save): apenas estabiliza imediatamente.
        Sem heal (3 sucessos): fica estável mas unconscious a 0 HP.
        """
        self.dying = False
        self.stable = True
        self.death_successes = 0
        self.death_failures = 0
        if heal:
            self.current_hp = heal
            self.conditions &= ~Condition.UNCONSCIOUS
            self.conditions &= ~Condition.INCAPACITATED
        else:
            # 3 sucessos: estável mas ainda unconscious a 0 HP.
            self.conditions |= Condition.UNCONSCIOUS
            self.conditions |= Condition.INCAPACITATED

    def _die(self):
        """Personagem morre."""
        self.end_dragon_breath_concentration()
        self.dying = False
        self.stable = False
        self.current_hp = 0
        self.conditions = Condition.DEAD  # morto não tem outras condições

    def end_combat(self):
        """Restaura o personagem estabilizado ao final do combate."""
        if (self.stable or self.dying) and not self.is_dead:
            self.current_hp = 1
            self.stable = False
            self.dying = False
            self.conditions &= ~Condition.UNCONSCIOUS
            self.conditions &= ~Condition.INCAPACITATED

    def heal(self, amount):
        if self.is_dead:
            return                          # morto não cura
        self.current_hp = min(self.current_hp + amount, self.max_hp)
        if self.current_hp > 0 and (self.dying or self.stable):
            self.dying = False
            self.stable = False
            self.death_successes = 0
            self.death_failures = 0
            self.conditions &= ~Condition.UNCONSCIOUS
            self.conditions &= ~Condition.INCAPACITATED

    def add_temporary_hp(self, amount):
        """Add temporary hit points, replacing any existing temporary HP if higher"""
        if amount <= 0:
            return self.temporary_hp
        
        # Temporary HP do not stack; only the highest value is kept
        if amount > self.temporary_hp:
            self.temporary_hp = amount
            
        return self.temporary_hp

    def is_alive(self):
        """Check if character is still alive"""
        return self.current_hp > 0

    @property
    def is_dead(self):
        return bool(self.conditions & Condition.DEAD)

    @property
    def is_unconscious(self):
        return bool(self.conditions & Condition.UNCONSCIOUS)
        
    def saving_throw(self, save_type):
        """
        Make a saving throw.
        
        Args:
            save_type: 'fortitude', 'reflex', or 'will'
            
        Returns:
            Roll result
        """
        modifier = (
            self.saving_throw_modifier(save_type)
            + self.get_effect_modifier("saving_throw")
        )
        roll = dice.d20(1, modifier)
        ability = SAVING_THROW_ABILITIES.get(save_type, save_type).lower()
        if (
            ability in {"strength", "dexterity"}
            and not self.is_armor_proficient()
        ):
            roll = min(roll, dice.d20(1, modifier))
        return roll - self.exhaustion_penalty

    def saving_throw_against_magic(self, save_type):
        """Make a saving throw against a magical effect."""
        return self.saving_throw(save_type)
            
    def add_item(self, item):
        """Add item to inventory"""
        if isinstance(item, Equipment) and any(existing is item for existing in self.inventory):
            raise ValueError("This equipment is already in the inventory")
        if isinstance(item, Potion) and item.used:
            raise ValueError("A used potion cannot be added to inventory")
        if isinstance(item, HolyWater) and item.used:
            raise ValueError("Used holy water cannot be added to inventory")
        if isinstance(item, Scroll) and item.used:
            raise ValueError("A used scroll cannot be added to inventory")
        self.inventory.append(item)

    def equip(self, item, slot=None):
        """Equip an inventory item; rings require a ring_left or ring_right slot."""
        if not isinstance(item, (Weapon, Armor, Shield, Ring)):
            raise TypeError("Only weapons, armor, shields and rings can be equipped")
        if not any(existing is item for existing in self.inventory):
            raise ValueError("Equipment must be in the inventory")
        if isinstance(item, Ring):
            if slot not in ("ring_left", "ring_right"):
                raise ValueError("A ring must be equipped in ring_left or ring_right")
            other = "ring_right" if slot == "ring_left" else "ring_left"
            if getattr(self, f"equipped_{other}") is item:
                setattr(self, f"equipped_{other}", None)
            setattr(self, f"equipped_{slot}", item)
            return
        if slot is not None:
            raise ValueError("Only rings accept an explicit slot")
        if isinstance(item, Weapon):
            if item.two_handed:
                self.unequip_shield()
            self.equipped_weapon = item
        elif isinstance(item, Armor):
            self.equipped_armor = item
            self.remove_temporary_effect("mage_armor")
        else:
            if isinstance(self.equipped_weapon, Weapon) and self.equipped_weapon.two_handed:
                self.unequip_weapon()
            self.equipped_shield = item

    def unequip_weapon(self):
        self.equipped_weapon = None

    def unequip_armor(self):
        self.equipped_armor = None

    def unequip_shield(self):
        self.equipped_shield = None

    def unequip_ring(self, slot):
        if slot not in ("ring_left", "ring_right"):
            raise ValueError("Ring slot must be ring_left or ring_right")
        setattr(self, f"equipped_{slot}", None)
    
    def add_gold(self, amount):
        """Add gold to character's wealth"""
        self.gold += amount
        return self.gold
    
    def remove_gold(self, amount):
        """Remove gold from character. Returns True if successful, False if not enough gold."""
        if self.gold >= amount:
            self.gold -= amount
            return True
        return False
    
    def count_item(self, item_name):
        """Count how many items with the given name are in inventory."""
        count = 0
        for item in self.inventory:
            # Handle both string items and item objects
            if hasattr(item, 'name'):
                if item.name.lower() == item_name.lower():
                    count += 1
            elif isinstance(item, str):
                if item.lower() == item_name.lower():
                    count += 1
        return count

    def remove_item(self, item):
        """Remove a particular inventory object and unequip it if necessary."""
        for index, existing in enumerate(self.inventory):
            if existing is item:
                self.inventory.pop(index)
                self._unequip_missing_items()
                return
        raise ValueError("Item is not in the inventory")

    def _unequip_missing_items(self):
        for slot in ("weapon", "armor", "shield", "ring_left", "ring_right"):
            item = getattr(self, f"equipped_{slot}")
            if item is not None and not any(existing is item for existing in self.inventory):
                setattr(self, f"equipped_{slot}", None)
    
    def remove_items(self, item_name, quantity):
        """Remove a specific quantity of items. Returns True if successful, False if not enough."""
        if self.count_item(item_name) >= quantity:
            removed = 0
            # Create a new list without the removed items
            new_inventory = []
            for item in self.inventory:
                # Check if this is the item to remove
                is_target = False
                if hasattr(item, 'name'):
                    is_target = item.name.lower() == item_name.lower()
                elif isinstance(item, str):
                    is_target = item.lower() == item_name.lower()
                
                # Remove if we haven't removed enough yet
                if is_target and removed < quantity:
                    removed += 1
                else:
                    new_inventory.append(item)
            
            self.inventory = new_inventory
            self._unequip_missing_items()
            return True
        return False
        
    def use_item(self, item_name, target=None):
        """Use an inventory item on the character or on the specified target."""
        for item in self.inventory:
            if getattr(item, 'name', '').lower() == item_name.lower():
                return self.use_inventory_item(item, target)
        return None

    def use_inventory_item(self, item, target=None, spell=None):
        """Use a specific inventory object on this character or a target."""
        if not any(existing is item for existing in self.inventory):
            raise ValueError("Item is not in the inventory")
        if not callable(getattr(item, 'use', None)):
            raise TypeError(f"{item.name} cannot be used as a consumable")
        if isinstance(item, Scroll):
            effect = item.use(self, target, spell)
        else:
            effect = item.use(self if target is None else target)
        if item.consumable and not (isinstance(item, RationPack) and item.quantity > 0):
            self.remove_item(item)
        return effect
        
    def learn_spell(self, spell):
        """Learn a new spell"""
        if spell not in self.known_spells:
            self.known_spells.append(spell)

    def has_holy_symbol(self):
        """Check if the character has a Holy Symbol in inventory"""
        return any(isinstance(item, HolySymbol) for item in self.inventory)

    @property
    def prepared_spell_limit(self):
        return self.spell_limit_for_level(self.level)

    def spell_limit_for_level(self, level):
        limits = PREPARED_SPELL_LIMITS.get(self.char_class)
        if limits is None:
            return 0
        if type(level) is not int or not 1 <= level <= len(limits):
            raise ValueError("Prepared spell limits are defined for levels 1-20")
        return limits[level - 1]

    @property
    def level_up_spell_choice_limit(self):
        if not self.can_level_up:
            return 0
        return self.spell_limit_for_level(self.level + 1)

    def max_spell_level_for_level(self, level):
        if not 1 <= level <= MAX_CHARACTER_LEVEL:
            raise ValueError("Spell levels are defined for character levels 1-20")
        if self.char_class in ("Paladin", "Ranger"):
            return min(5, (level + 3) // 4)
        return min(9, (level + 1) // 2)

    def level_up_spell_candidates(self):
        if not self.can_level_up or not self.level_up_spell_choice_limit:
            return []
        max_spell_level = self.max_spell_level_for_level(self.level + 1)
        candidates = {
            SPELL_LIBRARY[key]
            for key in SPELL_LISTS.get(self.char_class, ())
            if key in SPELL_LIBRARY
            and SPELL_LIBRARY[key].level <= max_spell_level
            and SPELL_LIBRARY[key] not in self.known_spells
        }
        return sorted(candidates, key=lambda spell: (spell.level, spell.name.casefold()))

    def prepare_spells(self, spells):
        """Replace the complete list of ordinary prepared spells atomically."""
        spells = list(spells)
        if self.char_class not in PREPARED_SPELL_LIMITS:
            raise ValueError("This class does not have prepared spells")
        if len(spells) > self.prepared_spell_limit:
            raise ValueError("Prepared spell limit exceeded")
        if len(set(spells)) != len(spells):
            raise ValueError("A spell cannot be prepared twice")
        for spell in spells:
            if spell not in self.known_spells or spell.level < 1:
                raise ValueError("Only known level 1+ spells can be prepared")
            if spell in self.always_prepared_spells:
                raise ValueError("This spell is already always prepared")
            max_level = self.max_spell_level_for_level(self.level)
            if spell.level > max_level:
                raise ValueError("Spell level is too high for this character")
        removed = sum(spell not in spells for spell in self.prepared_spells)
        if len(spells) < len(self.prepared_spells):
            raise ValueError("Prepared spells must be replaced, not removed")
        if self.preparation_replacements is not None and removed > self.preparation_replacements:
            raise ValueError("Prepared spells cannot be replaced now")
        self.prepared_spells = spells
        if removed:
            if self.preparation_replacements is None:
                self.preparation_replacements = 0
            else:
                self.preparation_replacements -= removed

    def grant_always_prepared_spell(self, spell):
        """Grant a spell that does not count against the preparation limit."""
        if spell.level < 1:
            raise ValueError("Cantrips do not need preparation")
        self.learn_spell(spell)
        if spell in self.prepared_spells:
            self.prepared_spells.remove(spell)
        if spell not in self.always_prepared_spells:
            self.always_prepared_spells.append(spell)
            
    def can_cast_spell(self, spell):
        """Check if character can cast a spell"""
        if not self.is_armor_proficient():
            return False
        if spell not in self.known_spells:
            return False
        if spell_materials(self.inventory, spell) is None:
            return False
        if (self.char_class in PREPARED_SPELL_LIMITS and spell.level > 0
                and spell not in self.prepared_spells
                and spell not in self.always_prepared_spells):
            return False
        if spell.level == 0:
            return True
        spell_level = spell.level
        return self.spell_slots.get(spell_level, 0) > 0
        
    def cast_spell(self, spell, target=None, **options):
        """Cast a spell"""
        materials = spell_materials(self.inventory, spell)
        if materials is None:
            return False, f"Componente material necessário: {describe_spell_materials(spell)}"
        if not self.can_cast_spell(spell):
            return False, "Cannot cast spell"
        if spell.requires_target and target is None:
            return False, f"No target selected for {spell.name}"

        if spell.concentration and not isinstance(spell, DragonsBreath):
            self.end_dragon_breath_concentration()
        # Execute spell effect
        result = spell.cast(self, target, **options)
        for item in materials:
            self.remove_item(item)
        if spell.level > 0:
            self.spell_slots[spell.level] -= 1
        return True, result
        
    # --- Barbarian Rage -------------------------------------------------
    @property
    def rage_damage_bonus(self):
        """Bonus melee damage while raging: +2 (levels 1-8), +3 (level 9+)."""
        if not self.rage_active:
            return 0
        return 3 if self.level >= 9 else 2

    def enter_rage(self):
        """Enter rage if uses are available. Returns True on success."""
        if self.char_class != "Barbarian":
            return False
        if self.rage_active:
            return False
        if self.rage_uses <= 0:
            return False
        if not self.can_act():
            return False
        self.rage_active = True
        if self.rage_uses < 999:  # 999 = unlimited at level 20
            self.rage_uses -= 1
        return True

    def end_rage(self):
        """End rage (called when rage duration expires or combat ends)."""
        self.rage_active = False

    def short_rest(self):
        """Short rest to restore some HP"""
        heal_amount = max(1, self.level)
        self.heal(heal_amount)
        
    def long_rest(self):
        """Long rest to restore all HP and spell slots"""
        if self.is_dead:
            return
        self.end_dragon_breath_concentration()
        self.clear_temporary_effects()
        self.current_hp = self.max_hp
        self._update_derived_stats()  # Restore spell slots
        if self.char_class in ("Wizard", "Cleric"):
            self.preparation_replacements = None
        elif self.char_class in ("Paladin", "Ranger"):
            self.preparation_replacements = 1
        if not self.is_dead:
            self.dying = False
            self.stable = False
            self.death_successes = 0
            self.death_failures = 0
            self.rage_active = False
            self.conditions = Condition.NONE  # remove todas as condições, inclusive poisons

    def can_act(self):
        """False se o personagem não pode realizar ações no turno."""
        if self.is_dead:
            return False
        # vou comentar a verificação de is_alive, pois já temos is_dead
        # if not self.is_alive():
        #     return False
        if self.conditions & (Condition.UNCONSCIOUS | Condition.PARALYZED | Condition.STUNNED):
            return False
        return True

    def rest(self):
        """Alias for long_rest for backward compatibility"""
        self.long_rest()
        
    def gain_experience(self, xp):
        """Gain experience points"""
        self.experience += xp

    @property
    def can_level_up(self):
        return (
            self.level < MAX_CHARACTER_LEVEL
            and self.experience >= EXPERIENCE_THRESHOLDS[self.level + 1]
        )
            
    def level_up(self):
        """Level up the character"""
        if self.level >= MAX_CHARACTER_LEVEL:
            return
        self.level += 1
        self._update_derived_stats()
        if self.char_class == "Sorcerer":
            self.preparation_replacements = 1
    
    def get_character_sheet(self, detailed=True):
        """
        Get a formatted character sheet.
        
        Args:
            detailed: If True, shows full character sheet. If False, shows compact version.
        
        Returns:
            Formatted character sheet string
        """
        if detailed:
            # Detailed character sheet
            sheet = "=" * 60 + "\n"
            sheet += f"  {self.name.upper()}\n"
            sheet += f"  Level {self.level} {self.char_class}\n"
            sheet += "=" * 60 + "\n\n"
            
            # Combat Stats
            sheet += "COMBAT STATS:\n"
            sheet += f"  Hit Points:        {self.current_hp}/{self.max_hp}\n"
            sheet += f"  Armor Class:       {self.get_armor_class()}\n"
            sheet += f"  Base Attack Bonus: +{self.base_attack_bonus}\n"
            sheet += f"  Exhaustion:        {self.exhaustion_level}/5\n"
            sheet += f"  Experience:        {self.experience} XP\n"
            sheet += f"  Gold:              {self.gold} gp\n\n"
            
            # Ability Scores with Modifiers
            sheet += "ABILITY SCORES:\n"
            sheet += f"  Strength:      {self.strength:2d} ({self.get_ability_modifier('strength'):+d})\n"
            sheet += f"  Dexterity:     {self.dexterity:2d} ({self.get_ability_modifier('dexterity'):+d})\n"
            sheet += f"  Constitution:  {self.constitution:2d} ({self.get_ability_modifier('constitution'):+d})\n"
            sheet += f"  Intelligence:  {self.intelligence:2d} ({self.get_ability_modifier('intelligence'):+d})\n"
            sheet += f"  Wisdom:        {self.wisdom:2d} ({self.get_ability_modifier('wisdom'):+d})\n"
            sheet += f"  Charisma:      {self.charisma:2d} ({self.get_ability_modifier('charisma'):+d})\n\n"
            
            # Saving Throws
            sheet += "SAVING THROWS:\n"
            for label, ability in (
                ("Strength", "strength"),
                ("Dexterity", "dexterity"),
                ("Constitution", "constitution"),
                ("Intelligence", "intelligence"),
                ("Wisdom", "wisdom"),
                ("Charisma", "charisma"),
            ):
                proficient = ability in self.saving_throw_proficiencies()
                marker = "*" if proficient else ""
                sheet += (
                    f"  {label}: "
                    f"{self.saving_throw_modifier(ability):+d}{marker}\n"
                )
            sheet += "\n"
            sheet += f"  Proficiency Bonus: +{self.proficiency_bonus}\n\n"
            
            # Equipment
            sheet += "EQUIPMENT:\n"
            if self.equipped_weapon:
                sheet += f"  Weapon: {self.equipped_weapon}\n"
            if self.equipped_armor:
                sheet += f"  Armor:  {self.equipped_armor}\n"
            if self.equipped_shield:
                sheet += f"  Shield: {self.equipped_shield}\n"
            if not self.equipped_weapon and not self.equipped_armor and not self.equipped_shield:
                sheet += "  None equipped\n"
            
            # Inventory
            if self.inventory:
                sheet += f"\nINVENTORY ({len(self.inventory)} items):\n"
                for item, count in group_inventory_items(self.inventory):
                    sheet += f"  - {inventory_item_label(item, count)}\n"
            
            # Spells
            if self.known_spells:
                sheet += f"\nKNOWN SPELLS ({len(self.known_spells)}):\n"
                for spell in self.known_spells:
                    sheet += f"  - {spell.name}\n"
            if self.char_class in PREPARED_SPELL_LIMITS:
                sheet += f"\nPREPARED SPELLS ({len(self.prepared_spells)}/{self.prepared_spell_limit}):\n"
                for spell in self.prepared_spells:
                    sheet += f"  - {spell.name}\n"
                for spell in self.always_prepared_spells:
                    sheet += f"  - {spell.name} (always prepared)\n"
            if self.conditions:
                sheet += f"\nCONDITIONS: {', '.join(c.name for c in Condition if self.conditions & c)}\n"
            if self.active_effects:
                effect_names = ", ".join(
                    f"{name.replace('_', ' ')} ({effect['rounds_remaining']} rounds)"
                    for name, effect in self.active_effects.items()
                )
                sheet += f"\nEFFECTS: {effect_names}\n"
            
            sheet += "=" * 60
            return sheet
        else:
            # Compact version (original format)
            return (f"{self.name} - Level {self.level} {self.char_class}\n"
                    f"HP: {self.current_hp}/{self.max_hp} | AC: {self.get_armor_class()} | Gold: {self.gold}\n"
                    f"STR: {self.strength} DEX: {self.dexterity} CON: {self.constitution}\n"
                    f"INT: {self.intelligence} WIS: {self.wisdom} CHA: {self.charisma}")
        
    def __str__(self):
        """Default string representation - returns compact version"""
        return self.get_character_sheet(detailed=False)
