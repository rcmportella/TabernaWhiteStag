"""
Spell system based on OGL D20 rules
"""
import re

import dice
from effects import apply_damage


class Spell:
    """Base spell class"""
    
    def __init__(self, name, level, school, casting_time="1 action",
                 range_ft=30, duration="Instantaneous", description="", *,
                 ritual: bool = False, components: tuple[str, ...] = (),
                 material_component: str | None = None, concentration: bool = False,
                 area_shape: str | None = None, area_size_ft: int = 0,
                 material_requirements: tuple[tuple[str, ...], ...] = (),
                 requires_target: bool = False):
        self.name = name
        self.level = level  # 0 for cantrips, 1-9 for spell levels
        self.school = school  # Evocation, Abjuration, etc.
        self.casting_time = casting_time
        self.range_ft = range_ft
        self.duration = duration
        self.description = description
        self.ritual = ritual
        self.components = tuple(components)
        self.material_component = material_component
        self.material_requirements = material_requirements
        self.requires_target = requires_target
        self.concentration = concentration
        if area_shape not in (None, "cone", "line", "sphere"):
            raise ValueError("Area shape must be cone, line, sphere, or None")
        if area_shape and (type(area_size_ft) is not int or area_size_ft <= 0):
            raise ValueError("Area size must be a positive number of feet")
        self.area_shape = area_shape
        self.area_size_ft = area_size_ft

    def duration_in_rounds(self, caster):
        """Convert the spell duration text to six-second combat rounds."""
        if self.duration.casefold() == "instantaneous":
            return 0
        match = re.search(r"(\d+)\s+(round|minute|hour)s?", self.duration, re.I)
        if not match:
            raise ValueError(f"Unsupported spell duration: {self.duration!r}")
        amount = int(match.group(1))
        if "/level" in self.duration.casefold():
            amount *= caster.level
        unit = match.group(2).casefold()
        return amount * {"round": 1, "minute": 10, "hour": 600}[unit]

    def apply_effect(self, caster, target, **effect):
        """Apply a timed effect using this spell's duration."""
        duration_rounds = self.duration_in_rounds(caster)
        if duration_rounds <= 0:
            return
        target.add_temporary_effect(
            self.name.casefold().replace(" ", "_"),
            duration_rounds,
            **effect,
        )

    @staticmethod
    def roll_attack(caster, target, modifier):
        """Roll a spell attack, accounting for effects on the target."""
        attack_roll = caster.roll_attack_check(modifier)
        if target.has_effect_tag("attacks_against_disadvantage"):
            attack_roll = min(attack_roll, caster.roll_attack_check(modifier))
        return attack_roll
        
    def cast(self, caster, target=None):
        """
        Cast the spell. Override in subclasses.
        
        Args:
            caster: Character casting the spell
            target: Target of the spell (can be caster, enemy, or None)
            
        Returns:
            Result description
        """
        return f"{caster.name} casts {self.name}!"
        
    def __str__(self):
        level_str = "Cantrip" if self.level == 0 else f"Level {self.level}"
        return f"{self.name} ({level_str} {self.school}): {self.description}"


class MagicMissile(Spell):
    """Magic Missile spell - automatic hit"""
    
    def __init__(self):
        super().__init__(
            name="Magic Missile",
            level=1,
            school="Evocation",
            range_ft=120,
            components=("V", "S"),
            description="Three glowing darts strike unerringly. Each dart deals 1d4+1 force damage."
        )
        
    def cast(self, caster, target=None):
        if target is None:
            return "No target selected for Magic Missile"
            
        missiles = 3
        total_damage = 0
        for _ in range(missiles):
            damage = dice.d4(1, 1)
            total_damage += damage
            
        total_damage = apply_damage(target, total_damage, "force")
        return f"{self.name} hits {target.name} for {total_damage} force damage!"

class MageArmor(Spell):
    """Mage Armor spell - protective magical force"""
    
    def __init__(self):
        super().__init__(
            name="Mage Armor",
            level=1,
            school="Abjuration",
            range_ft=0,
            duration="8 hours",
            components=("V", "S", "M"),
            material_component="a piece of cured leather",
            material_requirements=(("cured_leather",),),
            description="A protective magical force surrounds the target, granting +4 armor bonus to AC. Ends if the target dons armor."
        )
        
    def cast(self, caster, target=None):
        if target is None:
            target = caster
            
        self.apply_effect(caster, target, modifiers={"armor_class": 4})
        return f"A shimmering magical force surrounds {target.name}! AC increased to {target.get_armor_class()}."

class Sleep(Spell):
    """Sleep spell - puts creatures into magical slumber"""
    
    def __init__(self):
        super().__init__(
            name="Sleep",
            level=1,
            school="Enchantment",
            range_ft=90,
            duration="1 minute",
            components=("V", "S", "M"),
            material_component="a pinch of sand or rose petals",
            material_requirements=(("sand", "rose_petals"),),
            requires_target=True,
            concentration=True,
            description="Creates a magical slumber. Rolls 2d4 hit points of creatures; those with lowest HP fall asleep first. Undead and creatures immune to sleep are unaffected."
        )
        
    def cast(self, caster, target=None):
        if target is None:
            return "No target selected for Sleep"
            
        # Roll 2d4 to determine total HP affected
        hp_pool = dice.d4(2)
        
        # Check if target is immune (undead, etc.)
        if getattr(target, 'is_undead', False):
            return f"{target.name} is undead and immune to Sleep!"
            
        # Check if target's HP is within the pool
        if target.current_hp <= hp_pool:
            self.apply_effect(caster, target,
                              conditions=("unconscious", "incapacitated"))
            return (f"{caster.name} casts Sleep! {target.name} falls into a magical slumber "
                    f"({target.current_hp} HP affected of {hp_pool} pool).")
        else:
            return (f"{caster.name} casts Sleep, but {target.name} has too many hit points "
                    f"({target.current_hp} HP > {hp_pool} pool). No effect.")

class Fireball(Spell):
    """Fireball spell - area effect damage"""
    
    def __init__(self):
        super().__init__(
            name="Fireball",
            level=3,
            school="Evocation",
            range_ft=150,
            components=("V", "S", "M"),
            material_component="a ball of bat guano and sulfur",
            material_requirements=(("bat_guano",), ("sulfur",)),
            area_shape="sphere",
            area_size_ft=20,
            description="A bright streak explodes with a roar dealing 8d6 fire damage. Reflex save DC 15 for half."
        )
        
    def cast(self, caster, targets=None):
        if targets is None:
            targets = []
        if not isinstance(targets, (list, tuple)):
            targets = [targets]
        damage = dice.d6(8)
        save_dc = 15
        results = []
        for target in targets:
            dealt = damage
            save_roll = target.saving_throw_against_magic('reflex')
            if save_roll >= save_dc:
                dealt //= 2
                result = "saved"
            else:
                result = "failed"
            dealt = apply_damage(target, dealt, "fire")
            results.append(
                f"{target.name} {result} and takes {dealt} fire damage")
        if not results:
            return f"{self.name} explodes, but catches no targets."
        return f"{self.name} engulfs the area: {'; '.join(results)}."


class CureWounds(Spell):
    """Cure Light Wounds - healing spell"""
    
    def __init__(self):
        super().__init__(
            name="Cure Light Wounds",
            level=1,
            school="Conjuration",
            range_ft=5,
            casting_time="1 action",
            components=("V", "S"),
            description="Heals 1d8 + caster's Wisdom modifier hit points."
        )
        
    def cast(self, caster, target=None):
        if target is None:
            target = caster
            
        wis_mod = caster.get_ability_modifier('wisdom')
        healing = dice.d8(1, wis_mod)
        target.heal(healing)
        
        return f"{self.name} heals {target.name} for {healing} HP! ({target.current_hp}/{target.max_hp})"
    
class Guidance(Spell):
    """Guidance cantrip - grants a bonus to ability checks"""

    def __init__(self):
        super().__init__(
            name="Guidance",
            level=0,
            school="Divination",
            range_ft=30,
            duration="1 minute",
            components=("V", "S"),
            description="Target can add a d4 to one ability check of its choice within 1 minute."
        )

class Sacred_Flame(Spell):
    """Sacred Flame cantrip - radiant damage"""

    def __init__(self):
        super().__init__(
            name="Sacred Flame",
            level=0,
            school="Evocation",
            range_ft=60,
            components=("V", "S"),
            description="Flame-like radiance descends on a target, dealing 1d8 radiant damage. Target can make a Dexterity save for half."
        )

    def cast(self, caster, target=None):
        if target is None:
            return "No target selected for Sacred Flame"

        damage = dice.d8()

        save_dc = 13
        save_roll = target.saving_throw_against_magic('dexterity')

        if save_roll >= save_dc:
            damage = apply_damage(target, damage // 2, "radiant")
            result = f"{target.name} partially avoids the flame! Takes {damage} radiant damage (halved)."
        else:
            damage = apply_damage(target, damage, "radiant")
            result = f"{target.name} is engulfed! Takes {damage} radiant damage!"

        return f"{self.name} strikes {target.name}! {result}"

class Thaumaturgy(Spell):
    """Thaumaturgy cantrip - minor magical effects"""

    def __init__(self):
        super().__init__(
            name="Thaumaturgy",
            level=0,
            school="Transmutation",
            range_ft=30,
            duration="1 minute",
            components=("V",),
            description="You create minor magical effects within range."
        )

    def cast(self, caster, target=None):
        if target is None:
            target = caster

        bonus = dice.d4()
        self.apply_effect(caster, target, modifiers={"ability_check": bonus})
        return f"{self.name} grants {target.name} a +{bonus} bonus to their next ability check."

class Shield(Spell):
    """Shield spell - protective magic"""
    
    def __init__(self):
        super().__init__(
            name="Shield",
            level=1,
            school="Abjuration",
            range_ft=0,
            duration="1 round",
            components=("V", "S"),
            description="An invisible barrier grants +4 to AC until your next turn."
        )
        
    def cast(self, caster, target=None):
        if target is None:
            target = caster
            
        self.apply_effect(caster, target, modifiers={"armor_class": 4})
        return f"A shimmering shield surrounds {target.name}! AC increased to {target.get_armor_class()}."


class BurningHands(Spell):
    """Burning Hands - cone of fire"""
    
    def __init__(self):
        super().__init__(
            name="Burning Hands",
            level=1,
            school="Evocation",
            range_ft=15,
            components=("V", "S"),
            area_shape="cone",
            area_size_ft=15,
            description="A cone of fire deals 3d6 fire damage. Reflex save DC 13 for half."
        )
        
    def cast(self, caster, targets=None):
        if targets is None:
            targets = []
        if not isinstance(targets, (list, tuple)):
            targets = [targets]
        damage = dice.d6(3)
        save_dc = 13
        results = []
        for target in targets:
            dealt = damage
            save_roll = target.saving_throw_against_magic('reflex')
            if save_roll >= save_dc:
                dealt //= 2
                result = "dodges"
            else:
                result = "is engulfed"
            dealt = apply_damage(target, dealt, "fire")
            results.append(f"{target.name} {result} and takes {dealt} fire damage")
        if not results:
            return f"Flames shoot from {caster.name}'s hands but hit nobody."
        return (
            f"Flames shoot from {caster.name}'s hands: "
            f"{'; '.join(results)}."
        )


class LightningBolt(Spell):
    """Lightning Bolt - line of electricity"""
    
    def __init__(self):
        super().__init__(
            name="Lightning Bolt",
            level=3,
            school="Evocation",
            range_ft=120,
            components=("V", "S", "M"),
            material_component="a bit of fur and a crystal rod",
            material_requirements=(("fur",), ("crystal_rod",)),
            area_shape="line",
            area_size_ft=120,
            description="A stroke of lightning deals 8d6 electricity damage. Reflex save DC 15 for half."
        )
        
    def cast(self, caster, targets=None):
        if targets is None:
            targets = []
        if not isinstance(targets, (list, tuple)):
            targets = [targets]
        damage = dice.d6(8)
        save_dc = 15
        results = []
        for target in targets:
            dealt = damage
            if target.saving_throw_against_magic('reflex') >= save_dc:
                dealt //= 2
                result = "partially evades"
            else:
                result = "is struck"
            dealt = apply_damage(target, dealt, "lightning")
            results.append(
                f"{target.name} {result} and takes {dealt} electricity damage"
            )
        if not results:
            return "A bolt of lightning streaks forth but hits nobody."
        return (
            "A bolt of lightning streaks forth: "
            f"{'; '.join(results)}."
        )


class Bless(Spell):
    """Bless - buff spell"""
    
    def __init__(self):
        super().__init__(
            name="Bless",
            level=1,
            school="Enchantment",
            duration="1 minute",
            components=("V", "S", "M"),
            material_component="a holy symbol worth at least 5 gp",
            material_requirements=(("holy_symbol",),),
            description="Allies gain +1 to attack rolls and saving throws."
        )
        
    def cast(self, caster, target=None):
        if target is None:
            target = caster
            
        self.apply_effect(
            caster, target,
            modifiers={"attack": 1, "saving_throw": 1},
        )
        return f"{target.name} is blessed! Attack bonus increased."

class ProtectionFromEvilandGood(Spell):
    """Protection from Evil and Good - defensive buff"""

    def __init__(self):
        super().__init__(
            name="Protection from Evil and Good",
            level=1,
            school="Abjuration",
            duration="10 minutes",
            components=("V", "S", "M"),
            material_component="a flask of holy water",
            material_requirements=(("holy water",),),
            concentration=True,
            description="Grants a +2 bonus to AC and saving throws against evil creatures."
        )

    def cast(self, caster, target=None):
        if target is None:
            target = caster

        self.apply_effect(
            caster, target,
            modifiers={"ac": 2, "saving_throw": 2},
        )
        return f"{target.name} is protected from evil and good! AC and saving throws increased."


class DetectMagic(Spell):
    """Detect Magic - senses magical auras"""
    
    def __init__(self):
        super().__init__(
            name="Detect Magic",
            level=1,
            school="Divination",
            range_ft=60,
            duration="Concentration, up to 1 minute",
            ritual=True,
            components=("V", "S"),
            description="Sense the presence of magic within 60 feet."
        )
        
    def cast(self, caster, target=None):
        return f"{caster.name} senses magical auras in the area..."

class Prestidigitation(Spell):
    """Prestidigitation cantrip - minor magical effects"""

    def __init__(self):
        super().__init__(
            name="Prestidigitation",
            level=0,
            school="Transmutation",
            range_ft=10,
            duration="1 hour",
            components=("V", "S"),
            description="Create minor magical effects within range."
        )

    def cast(self, caster, target=None):
        return f"{caster.name} performs a minor magical effect."


class RayOfFrost(Spell):
    """Ray of Frost cantrip"""
    
    def __init__(self):
        super().__init__(
            name="Ray of Frost",
            level=0,
            school="Evocation",
            range_ft=60,
            components=("V", "S"),
            description="A frigid beam deals 1d8 cold damage."
        )
        
    def cast(self, caster, target=None):
        if target is None:
            return "No target selected for Ray of Frost"
            
        # Make a ranged touch attack
        int_mod = caster.get_ability_modifier('intelligence')
        attack_roll = self.roll_attack(
            caster,
            target,
            caster.base_attack_bonus + caster.get_effect_modifier("attack") + int_mod,
        )
        
        if attack_roll >= target.get_armor_class():
            damage = dice.d8()
            damage = apply_damage(target, damage, "cold")
            return f"A ray of frost strikes {target.name} for {damage} cold damage!"
        else:
            return f"The ray of frost misses {target.name}!"

class AcidSplash(Spell):
    """Acid Splash cantrip - hurls a bubble of acid"""
    
    def __init__(self):
        super().__init__(
            name="Acid Splash",
            level=0,
            school="Conjuration",
            range_ft=60,
            components=("V", "S"),
            description="You hurl a bubble of acid. One creature takes 1d6 acid damage. Reflex save DC 13 negates."
        )
        
    def cast(self, caster, target=None):
        if target is None:
            return "No target selected for Acid Splash"
            
        damage = dice.d6()
        
        save_dc = 13
        save_roll = target.saving_throw_against_magic('reflex')
        
        if save_roll >= save_dc:
            return f"{target.name} dodges the acid splash! No damage."
        else:
            damage = apply_damage(target, damage, "acid")
            return f"{self.name} hits {target.name} for {damage} acid damage!"

class ChillTouch(Spell):
    """Chill Touch cantrip - creates a ghostly skeletal hand that delivers a chilling touch"""

    def __init__(self):
        super().__init__(
            name="Chill Touch",
            level=0,
            school="Necromancy",
            range_ft=60,
            components=("V", "S"),
            description="A ghostly skeletal hand delivers a chilling touch. Deals 1d8 cold damage."
        )

    def cast(self, caster, target=None):
        if target is None:
            return "No target selected for Chill Touch"

        damage = dice.d8()
        damage = apply_damage(target, damage, "cold")
        return f"{self.name} hits {target.name} for {damage} cold damage!"

class TollTheDead(Spell):
    """Toll the Dead cantrip - necrotic damage becomes worse on wounded targets."""

    def __init__(self):
        super().__init__(
            name="Toll the Dead",
            level=0,
            school="Necromancy",
            range_ft=60,
            components=("V", "S"),
            description="A bell's sound deals necrotic damage. Wounded targets suffer 1d12.",
        )

    def cast(self, caster, target=None):
        if target is None:
            return "No target selected for Toll the Dead"
        damage = dice.d12() if target.current_hp < target.max_hp else dice.d8()
        damage = apply_damage(target, damage, "necrotic")
        return f"{self.name} deals {damage} necrotic damage to {target.name}!"


class FalseLife(Spell):
    """False Life grants temporary hit points."""

    def __init__(self):
        super().__init__(
            name="False Life",
            level=1,
            school="Necromancy",
            range_ft=0,
            duration="1 hour",
            components=("V", "S"),
            description="Grants 1d4 + 4 temporary hit points.",
        )

    def cast(self, caster, target=None):
        if target is None:
            target = caster
        temporary_hp = dice.d4() + 4
        target.add_temporary_hp(temporary_hp)
        return f"{target.name} gains {temporary_hp} temporary hit points."


class RayOfSickness(Spell):
    """Ray of Sickness - necromancy ray that can poison its target."""

    def __init__(self):
        super().__init__(
            name="Ray of Sickness",
            level=1,
            school="Necromancy",
            range_ft=60,
            components=("V", "S"),
            requires_target=True,
            description="Deals 2d8 poison damage and may poison the target.",
        )

    def cast(self, caster, target=None):
        if target is None:
            return "No target selected for Ray of Sickness"
        dc = caster.spell_save_dc if hasattr(caster, "spell_save_dc") else 13
        save_roll = target.saving_throw_against_magic("fortitude")
        damage = dice.d8() + dice.d8()
        if save_roll >= dc:
            damage //= 2
        else:
            target.add_condition("Poisoned", duration_rounds=1)
        damage = apply_damage(target, damage, "poison")
        return f"{self.name} deals {damage} poison damage to {target.name}."


class BlindnessDeafness(Spell):
    """Blindness/Deafness necromancy spell."""

    def __init__(self):
        super().__init__(
            name="Blindness/Deafness",
            level=2,
            school="Necromancy",
            range_ft=60,
            components=("V", "S"),
            requires_target=True,
            description="A target must succeed on a Constitution save or become blinded.",
        )

    def cast(self, caster, target=None):
        if target is None:
            return "No target selected for Blindness/Deafness"
        dc = caster.spell_save_dc if hasattr(caster, "spell_save_dc") else 13
        save_roll = target.saving_throw_against_magic("fortitude")
        if save_roll >= dc:
            return f"{target.name} resists Blindness/Deafness."
        target.add_condition("Blinded", duration_rounds=1)
        return f"{target.name} becomes blinded."


class MistyStep(Spell):
    """Misty Step teleportation spell."""

    def __init__(self):
        super().__init__(
            name="Misty Step",
            level=2,
            school="Conjuration",
            casting_time="1 bonus action",
            range_ft=30,
            components=("V",),
            description="Teleport up to 30 feet to an unoccupied location.",
        )

    def cast(self, caster, target=None):
        if target is None:
            target = caster
        return f"{caster.name} disappears in silver mist and reappears nearby."

class FireBolt(Spell):
    """Fire Bolt cantrip - hurls a mote of fire"""

    def __init__(self):
        super().__init__(
            name="Fire Bolt",
            level=0,
            school="Evocation",
            range_ft=120,
            components=("V", "S"),
            description="You hurl a mote of fire. One creature takes 1d10 fire damage. Reflex save DC 13 negates."
        )

    def cast(self, caster, target=None):
        if target is None:
            return "No target selected for Fire Bolt"

        damage = dice.d10()

        save_dc = 13
        save_roll = target.saving_throw_against_magic('reflex')

        if save_roll >= save_dc:
            return f"{target.name} dodges the fire bolt! No damage."
        else:
            damage = apply_damage(target, damage, "fire")
            return f"{self.name} hits {target.name} for {damage} fire damage!"

class SorcerousBurst(Spell):
    """Sorcerous Burst cantrip - releases a burst of magical energy"""

    def __init__(self):
        super().__init__(
            name="Sorcerous Burst",
            level=0,
            school="Evocation",
            range_ft=120,
            components=("V", "S"),
            description="You release a burst of magical energy. One creature takes 1d8 force damage. Reflex save DC 13 negates."
        )

    def cast(self, caster, target=None):
        if target is None:
            return "No target selected for Sorcerous Burst"

        damage = dice.d8()

        save_dc = 13
        save_roll = target.saving_throw_against_magic('reflex')

        if save_roll >= save_dc:
            return f"{target.name} dodges the sorcerous burst! No damage."
        else:
            damage = apply_damage(target, damage, "force")
            return f"{self.name} hits {target.name} for {damage} force damage!"

class Light(Spell):
    """Light cantrip - creates a magical light source"""

    def __init__(self):
        super().__init__(
            name="Light",
            level=0,
            school="Evocation",
            range_ft=60,
            components=("V", "M"),
            material_component="a firefly or phosphorescent moss",
            material_requirements=(("firefly", "phosphorescent_moss"),),
            description="You create a magical light source. The light lasts for 1 hour."
        )

    def cast(self, caster, target=None):
        return f"{self.name} creates a magical light source."

class MageHand(Spell):
    """Mage Hand cantrip - creates a spectral hand"""

    def __init__(self):
        super().__init__(
            name="Mage Hand",
            level=0,
            school="Conjuration",
            range_ft=30,
            components=("V", "S"),
            description="You create a spectral hand that can manipulate objects at a distance."
        )

    def cast(self, caster, target=None):
        return f"{self.name} creates a spectral hand."

class ShockingGrasp(Spell):
    """Shocking Grasp cantrip - delivers a jolt of electricity"""

    def __init__(self):
        super().__init__(
            name="Shocking Grasp",
            level=0,
            school="Evocation",
            range_ft=5,
            components=("V", "S"),
            description="You deliver a jolt of electricity to a creature within range."
        )

    def cast(self, caster, target=None):
        if target is None:
            return "No target selected for Shocking Grasp"

        damage = dice.d8()
        damage = apply_damage(target, damage, "lightning")
        return f"{self.name} hits {target.name} for {damage} lightning damage!"

class FeatherFall(Spell):
    """Feather Fall - slows the descent of falling creatures"""

    def __init__(self):
        super().__init__(
            name="Feather Fall",
            level=1,
            school="Transmutation",
            range_ft=60,
            duration="1 minute/level",
            components=("V", "M"),
            material_component="a small feather or a piece of down",
            material_requirements=(("feather", "down"),),
            description="You slow the descent of up to five falling creatures within range."
        )

    def cast(self, caster, target=None):
        return f"{self.name} slows the descent of falling creatures."

class Thunderwave(Spell):
    """Thunderwave - creates a wave of thunderous force"""

    def __init__(self):
        super().__init__(
            name="Thunderwave",
            level=1,
            school="Evocation",
            range_ft=15,
            components=("V", "S"),
            description="You create a wave of thunderous force that damages and pushes creatures away."
        )

    def cast(self, caster, target=None):
        return f"{self.name} creates a wave of thunderous force."

class Guiding_Bolt(Spell):
    """Guiding Bolt - a radiant attack that grants advantage on the next attack"""

    def __init__(self):
        super().__init__(
            name="Guiding Bolt",
            level=1,
            school="Evocation",
            range_ft=120,
            duration="1 round",
            components=("V", "S"),
            description="A flash of light streaks toward a creature, dealing radiant damage and granting advantage on the next attack against it."
        )

    def cast(self, caster, target=None):
        if target is None:
            return "No target selected for Guiding Bolt"

        damage = dice.d6() + dice.d6()  # 2d6 radiant damage
        damage = apply_damage(target, damage, "radiant")
        self.apply_effect(caster, target, tags=("advantage_on_next_attack",))
        return f"{self.name} hits {target.name} for {damage} radiant damage and grants advantage on the next attack against it!"

class Shield_of_Faith(Spell):

    """Shield of Faith - grants a target a bonus to AC"""

    def __init__(self):
        super().__init__(
            name="Shield of Faith",
            level=1,
            school="Abjuration",
            range_ft=60,
            components=("V", "S"),
            duration="10 minutes",
            description="A shimmering field appears and surrounds a creature of your choice, granting it a bonus to AC."
        )

    def cast(self, caster, target=None):
        if target is None:
            target = caster

        self.apply_effect(caster, target, modifiers={"armor_class": 2})
        return f"A shimmering field surrounds {target.name}! AC increased to {target.get_armor_class()}."

class Lay_on_Hands(Spell):

    """Lay on Hands - heals a target for a pool of hit points"""

    def __init__(self):
        super().__init__(
            name="Lay on Hands",
            level=0,
            school="Evocation",
            range_ft=5,
            components=("V", "S"),
            description="You touch a creature and restore a number of hit points from your pool."
        )

    def cast(self, caster, target=None, points_to_spend=5):
        if target is None:
            return "No target selected for Lay on Hands"
        # Verifica se há pontos de Lay on Hands disponíveis
        if caster.layonhands_pool <= 0:
            return f"{caster.name} has no Lay on Hands points available"
        # Limita o gasto ao que está disponível e ao que foi pedido
        actual_heal = min(points_to_spend, caster.layonhands_pool)

        # Gasta o pool e cura o alvo
        caster.layonhands_pool -= actual_heal
        target.heal(actual_heal)

        return (f"{self.name} heals {target.name} for {actual_heal} hit points! "
                f"({caster.name}'s pool remaining: {caster.layonhands_pool})")

class Heroism(Spell):

    """Heroism - grants a target temporary hit points and immunity to fear"""

    def __init__(self):
        super().__init__(
            name="Heroism",
            level=1,
            school="Enchantment",
            range_ft=5,
            duration="1 minute/level",
            components=("V", "S"),
            concentration=True,
            description="A willing creature you touch is imbued with bravery, gaining temporary hit points and immunity to fear."
        )

    def cast(self, caster, target=None):
        if target is None:
            return "No target selected for Heroism"

        temp_hp = max(0, caster.get_ability_modifier('charisma'))
        self.apply_effect(
            caster,
            target,
            tags=("fear_immunity",),
            temporary_hp=temp_hp,
        )
        return f"{self.name} grants {target.name} {temp_hp} hit points and immunity to fear!"


class Aid(Spell):
    """Aid - grants temporary hit points to up to three creatures."""

    def __init__(self):
        super().__init__(
            name="Aid",
            level=2,
            school="Abjuration",
            range_ft=30,
            duration="8 hours",
            components=("V", "S", "M"),
            material_component="a tiny strip of white cloth",
            material_requirements=(("white_cloth",),),
            description=(
                "Bolsters up to three creatures with 5 temporary hit points "
                "each for 8 hours."
            ),
        )

    def cast(self, caster, target=None):
        if target is None:
            targets = [caster]
        elif isinstance(target, (list, tuple)):
            targets = list(target)
        else:
            targets = [target]

        if not targets:
            raise ValueError("No targets selected for Aid")
        if len(targets) > 3:
            raise ValueError("Aid can target at most three creatures")

        for affected in targets:
            self.apply_effect(caster, affected, temporary_hp=5)
        names = ", ".join(affected.name for affected in targets)
        return f"{self.name} grants {names} 5 temporary hit points for 8 hours!"


class Blur(Spell):
    """Blur - makes attacks against the caster harder to land."""

    def __init__(self):
        super().__init__(
            name="Blur",
            level=2,
            school="Illusion",
            range_ft=0,
            duration="1 minute",
            components=("V",),
            concentration=True,
            description=(
                "The caster becomes blurred and attacks against them have "
                "disadvantage for 1 minute."
            ),
        )

    def cast(self, caster, target=None):
        if target is not None and target is not caster:
            return "Blur can only be cast on the caster"
        self.apply_effect(
            caster,
            caster,
            tags=("attacks_against_disadvantage",),
        )
        return f"{caster.name} is blurred; attacks against them have disadvantage!"


class DragonsBreath(Spell):
    """Grant an ally a single elemental breath attack."""

    DAMAGE_TYPES = ("acid", "cold", "fire", "lightning", "poison")

    def __init__(self):
        super().__init__(
            name="Dragon's Breath", level=2, school="Transmutation",
            range_ft=5, duration="1 minute", components=("V", "S", "M"),
            material_component="a hot pepper", concentration=True,
            material_requirements=(("hot_pepper",),),
            description="Grant one creature a 3d6 elemental breath in a 15-foot cone.",
        )

    def cast(self, caster, target=None, *, damage_type):
        if damage_type not in self.DAMAGE_TYPES:
            raise ValueError(f"Invalid Dragon's Breath damage type: {damage_type!r}")
        if target is None:
            target = caster
        caster.end_dragon_breath_concentration()
        target.add_temporary_effect(
            "dragons_breath", self.duration_in_rounds(caster),
            tags=("dragons_breath",),
        )
        ability = "charisma" if caster.char_class == "Sorcerer" else "intelligence"
        target.active_effects["dragons_breath"].update(
            caster=caster, damage_type=damage_type,
            save_dc=8 + caster.proficiency_bonus + caster.get_ability_modifier(ability),
        )
        caster.dragon_breath_target = target
        return f"{target.name} gains a {damage_type} breath attack."

    def exhale(self, source, targets):
        effect = source.active_effects.get("dragons_breath")
        if effect is None:
            raise ValueError("Dragon's Breath is not active")
        damage_type = effect["damage_type"]
        damage = dice.d6(3)
        results = []
        for target in targets:
            saved = target.saving_throw_against_magic("dexterity") >= effect["save_dc"]
            dealt = damage // 2 if saved else damage
            dealt = apply_damage(target, dealt, damage_type)
            results.append(f"{target.name} takes {dealt} {damage_type} damage")
        source.remove_temporary_effect("dragons_breath")
        return "; ".join(results) if results else f"{source.name} breathes {damage_type}, hitting no one."


class DivineSmite(Spell):
    """Divine Smite - radiant damage delivered after a successful weapon hit."""

    def __init__(self):
        super().__init__(
            name="Divine Smite",
            level=1,
            school="Invocation",
            casting_time="1 bonus action",
            range_ft=5,
            components=(),
            description=(
                "After a successful hit, deal 2d8 radiant damage, or 3d8 if "
                "the target is a fiend or undead."
            ),
        )

    def cast(self, caster, target=None):
        if target is None:
            return "No target selected for Divine Smite"

        extra_die = (
            1 if getattr(target, "creature_type", None) in ("fiend", "undead")
            else 0
        )
        damage = dice.d8(2 + extra_die)
        damage = apply_damage(target, damage, "radiant")
        bonus_text = " (including 1d8 against fiend or undead)" if extra_die else ""
        return (
            f"{self.name} deals {damage} radiant damage to {target.name}"
            f"{bonus_text}!"
        )


class AcidArrow(Spell):
    """Acid Arrow spell"""

    def __init__(self):
        super().__init__(
            name="Acid Arrow",
            level=2,
            school="Evocation",
            range_ft=90,
            components=("V", "S", "M"),
            material_component="a powdered rhubarb leaf",
            material_requirements=(("powdered_rhubarb",),),
            requires_target=True,
            description="A magical arrow of acid deals 4d4 acid damage on hit."
        )

    def cast(self, caster, target=None):
        if target is None:
            return "No target selected for Acid Arrow"

        # Make a ranged touch attack
        int_mod = caster.get_ability_modifier('intelligence')
        attack_roll = self.roll_attack(
            caster,
            target,
            caster.base_attack_bonus + caster.get_effect_modifier("attack") + int_mod,
        )

        if attack_roll >= target.get_armor_class():
            damage = dice.d4(4,0)
            damage = apply_damage(target, damage, "acid")
            return f"An acid arrow strikes {target.name} for {damage} acid damage!"
        else:
            damage = dice.d4(4,0) // 2  # Optional: splash damage could be applied here if desired
            return f"The acid arrow splashes {target.name} for {damage} acid damage!"


# Spell library - available spells
SPELL_LIBRARY = {
    # Cantrips (Level 0)
    'ray_of_frost': RayOfFrost(),
    'acid_splash': AcidSplash(),
    'chill_touch': ChillTouch(),
    'toll_the_dead': TollTheDead(),
    'fire_bolt': FireBolt(),
    'light': Light(),
    'mage_hand': MageHand(),
    'sorcerous_burst': SorcerousBurst(),
    'prestidigitation': Prestidigitation(),
    'shocking_grasp': ShockingGrasp(),
    'guidance': Guidance(),
    'sacred_flame': Sacred_Flame(),
    'thaumaturgy': Thaumaturgy(),
    'lay_on_hands': Lay_on_Hands(),
    
    # Level 1
    'detect_magic': DetectMagic(),
    'magic_missile': MagicMissile(),
    'cure_light_wounds': CureWounds(),
    'shield': Shield(),
    'burning_hands': BurningHands(),
    'bless': Bless(),
    'mage_armor': MageArmor(),
    'sleep': Sleep(),
    'feather_fall': FeatherFall(),
    'thunderwave': Thunderwave(),
    'guiding_bolt': Guiding_Bolt(),
    'shield_of_faith': Shield_of_Faith(),
    'heroism': Heroism(),
    'divine_smite': DivineSmite(),
    'false_life': FalseLife(),
    'ray_of_sickness': RayOfSickness(),

    # Level 2
    'acid_arrow': AcidArrow(),
    'aid': Aid(),
    'blur': Blur(),
    'dragons_breath': DragonsBreath(),
    'blindness_deafness': BlindnessDeafness(),
    'misty_step': MistyStep(),

    # Level 3
    'fireball': Fireball(),
    'lightning_bolt': LightningBolt(),
}

SPELL_LISTS = {
    "Wizard": {
        # Cantrips (Nível 0)
        "ray_of_frost", 
        "acid_splash", 
        "chill_touch", 
        "fire_bolt", 
        "light", 
        "mage_hand",
        "toll_the_dead",
        
        # Nível 1
        "detect_magic", 
        "magic_missile", 
        "shield", 
        "burning_hands", 
        "mage_armor", 
        "false_life",
        "ray_of_sickness",
        "sleep", 
        "feather_fall", 
        "thunderwave",

        # Nível 2
        "acid_arrow",
        "blur",
        "dragons_breath",
        "blindness_deafness",
        "misty_step",

        # Nível 3
        "fireball", 
        "lightning_bolt"
    },
    
    "Sorcerer": {
        # Cantrips (Nível 0)
        "ray_of_frost", 
        "acid_splash", 
        "chill_touch", 
        "fire_bolt", 
        "light", 
        "sorcerous_burst",
        
        # Nível 1
        "detect_magic", 
        "magic_missile", 
        "shield", 
        "burning_hands", 
        "mage_armor", 
        "sleep", 
        "feather_fall", 
        "thunderwave",

        # Nível 2
        "blur",
        "dragons_breath",

        # Nível 3
        "fireball", 
        "lightning_bolt"
    },
    "Cleric": {
        # Cantrips (Nível 0)
        "guidance",
        "sacred_flame",
        "thaumaturgy",

        # Nível 1
        "cure_light_wounds",
        "bless",
        "shield_of_faith",
        "guiding_bolt",

        # Nível 2
        "aid"
    },
    "Paladin": {
        # Cantrips (Nível 0)
        "lay_on_hands",

        # Nível 1
        "cure_light_wounds",
        "bless",
        "shield_of_faith",
        "heroism",
        "divine_smite",

        # Nível 2
        "aid"
    },
    "Bard": {"aid"},
    "Druid": {"aid"},
    "Ranger": {"aid"},
}

def get_spell(spell_name):
    """Get a spell from the library by name"""
    return SPELL_LIBRARY.get(spell_name.lower().replace("'", "").replace(' ', '_'))


def list_spells_by_level(level):
    """List all spells of a given level"""
    return [spell for spell in SPELL_LIBRARY.values() if spell.level == level]
