"""Material components used by spells."""

from functools import partial

from equipment import Equipment, HolySymbol, holy_symbol


COMPONENTS = {
    "cured_leather": ("Couro curtido", 0.1, 0.01),
    "sand": ("Porção de areia", 0.01, 0.01),
    "rose_petals": ("Pétalas de rosa", 0.1, 0.01),
    "bat_guano": ("Guano de morcego", 0.1, 0.01),
    "sulfur": ("Enxofre", 0.1, 0.01),
    "fur": ("Pedaço de pelo", 0.1, 0.01),
    "crystal_rod": ("Bastão de cristal", 1, 0.1),
    "firefly": ("Vagalume", 0.1, 0.01),
    "phosphorescent_moss": ("Musgo fosforescente", 0.1, 0.01),
    "feather": ("Pena pequena", 0.1, 0.01),
    "down": ("Pedaço de penugem", 0.1, 0.01),
    "white_cloth": ("Tira de tecido branco", 0.1, 0.01),
    "hot_pepper": ("Pimenta ardida", 0.1, 0.01),
    "powdered_rhubarb": ("Folha de ruibarbo em pó", 0.1, 0.01),
}


class SpellComponent(Equipment):
    """One expendable unit of a spell component."""

    def __init__(self, component_id):
        if component_id not in COMPONENTS:
            raise ValueError(f"Unknown spell component: {component_id!r}")
        self.component_id = component_id
        super().__init__(*COMPONENTS[component_id])


COMPONENT_FACTORIES = tuple(
    partial(SpellComponent, component_id) for component_id in COMPONENTS
) + (holy_symbol,)


def describe_spell_materials(spell):
    names = {key: data[0] for key, data in COMPONENTS.items()}
    names["holy_symbol"] = "Símbolo sagrado (5 po ou mais)"
    return " + ".join(
        " ou ".join(names[key] for key in alternatives)
        for alternatives in spell.material_requirements
    )


def spell_materials(inventory, spell):
    """Return one inventory item per required ingredient, or None if missing."""
    if "M" not in spell.components:
        return []
    if not spell.material_requirements:
        raise ValueError(f"Material requirements are not defined for {spell.name}")
    selected = []
    for alternatives in spell.material_requirements:
        item = next((
            item for item in inventory
            if not any(item is previous for previous in selected)
            and (
                isinstance(item, SpellComponent)
                and item.component_id in alternatives
                or "holy_symbol" in alternatives
                and isinstance(item, HolySymbol) and item.cost >= 5
            )
        ), None)
        if item is None:
            return None
        selected.append(item)
    return selected
