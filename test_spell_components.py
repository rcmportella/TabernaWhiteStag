import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame

from character import Character
from combat import Combat, Combatant
from edrick import BACKGROUND
from equipment import HolySymbol, Scroll
from equipment_shop import CATALOG, SLOTS, EquipmentShop
from items import COMPONENT_FACTORIES, SpellComponent, spell_materials
from monster import GiantRat
from party import Party
from savegame import GameState, load_game, save_game
from spell import SPELL_LIBRARY
from store import Store
from tilemap import TileMap


class SpellComponentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.window = pygame.display.set_mode((1536, 1024))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def wizard(self, key, level=5):
        hero = Character("Maga", "Wizard", level)
        spell = SPELL_LIBRARY[key]
        hero.learn_spell(spell)
        if spell.level:
            hero.prepare_spells([spell])
        return hero, spell

    def test_all_library_materials_have_available_items(self):
        available = [factory() for factory in COMPONENT_FACTORIES]
        for spell in SPELL_LIBRARY.values():
            with self.subTest(spell=spell.name):
                if "M" in spell.components:
                    self.assertTrue(spell.material_requirements)
                    for alternatives in spell.material_requirements:
                        for alternative in alternatives:
                            item = (HolySymbol() if alternative == "holy_symbol"
                                    else SpellComponent(alternative))
                            self.assertTrue(any(
                                type(candidate) is type(item)
                                and getattr(candidate, "component_id", None)
                                == getattr(item, "component_id", None)
                                for candidate in available))
                    self.assertIsNotNone(spell_materials(available, spell))
                else:
                    self.assertEqual(spell_materials([], spell), [])

    def test_missing_component_preserves_slot_action_and_existing_concentration(self):
        hero, spell = self.wizard("dragons_breath", 3)
        ally = Character("Aliada")
        spell.cast(hero, ally, damage_type="cold")
        success, message = hero.cast_spell(spell, hero, damage_type="fire")
        self.assertFalse(success)
        self.assertIn("Pimenta ardida", message)
        self.assertEqual(hero.spell_slots[2], 2)
        self.assertTrue(ally.has_temporary_effect("dragons_breath"))

    def test_consumes_one_component_per_successful_cast(self):
        hero, spell = self.wizard("mage_armor")
        first, second = SpellComponent("cured_leather"), SpellComponent("cured_leather")
        hero.add_item(first)
        hero.add_item(second)
        self.assertTrue(hero.cast_spell(spell)[0])
        self.assertNotIn(first, hero.inventory)
        self.assertIn(second, hero.inventory)
        self.assertTrue(hero.cast_spell(spell)[0])
        self.assertFalse(hero.can_cast_spell(spell))
        self.assertNotIn(second, hero.inventory)

    def test_alternative_material_and_cantrip(self):
        hero, spell = self.wizard("light")
        firefly = SpellComponent("firefly")
        moss = SpellComponent("phosphorescent_moss")
        hero.add_item(moss)
        hero.add_item(firefly)
        self.assertTrue(hero.cast_spell(spell, hero)[0])
        self.assertNotIn(moss, hero.inventory)
        self.assertIn(firefly, hero.inventory)

    def test_cantrips_can_be_cast_repeatedly_without_consuming_slots(self):
        hero, spell = self.wizard("fire_bolt")
        initial_cantrip_slots = hero.spell_slots[0]

        for _ in range(initial_cantrip_slots + 2):
            self.assertTrue(hero.can_cast_spell(spell))
            self.assertTrue(hero.cast_spell(spell, GiantRat())[0])

        self.assertEqual(hero.spell_slots[0], initial_cantrip_slots)
        self.assertTrue(hero.can_cast_spell(spell))

    def test_multiple_ingredients_are_all_required_and_consumed(self):
        hero, spell = self.wizard("fireball")
        guano = SpellComponent("bat_guano")
        sulfur = SpellComponent("sulfur")
        hero.add_item(guano)
        self.assertFalse(hero.cast_spell(spell, [])[0])
        self.assertIn(guano, hero.inventory)
        self.assertEqual(hero.spell_slots[3], 2)
        hero.add_item(sulfur)
        self.assertTrue(hero.cast_spell(spell, [])[0])
        self.assertNotIn(guano, hero.inventory)
        self.assertNotIn(sulfur, hero.inventory)
        self.assertEqual(hero.spell_slots[3], 1)

    def test_bless_consumes_only_a_holy_symbol_worth_at_least_five(self):
        hero = Character("Clérigo", "Cleric", 3)
        for item in list(hero.inventory):
            hero.remove_item(item)
        cheap, valid = HolySymbol(cost=4), HolySymbol(cost=5)
        hero.add_item(cheap)
        spell = SPELL_LIBRARY["bless"]
        hero.learn_spell(spell)
        hero.prepare_spells([spell])
        self.assertFalse(hero.cast_spell(spell, hero)[0])
        hero.add_item(valid)
        self.assertTrue(hero.cast_spell(spell, hero)[0])
        self.assertIn(cheap, hero.inventory)
        self.assertNotIn(valid, hero.inventory)

    def test_aid_requires_white_cloth_in_the_casters_inventory(self):
        hero = Character("Clérigo", "Cleric", 3)
        spell = SPELL_LIBRARY["aid"]
        hero.learn_spell(spell)
        hero.prepare_spells([spell])

        success, message = hero.cast_spell(spell, hero)
        self.assertFalse(success)
        self.assertIn("Tira de tecido branco", message)
        self.assertEqual(hero.spell_slots[2], 2)

        cloth = SpellComponent("white_cloth")
        hero.add_item(cloth)
        self.assertTrue(hero.cast_spell(spell, hero)[0])
        self.assertNotIn(cloth, hero.inventory)

    def test_material_spells_are_blocked_by_adjacent_enemies(self):
        hero = Character("Clérigo", "Cleric", 3)
        spell = SPELL_LIBRARY["aid"]
        hero.learn_spell(spell)
        hero.prepare_spells([spell])
        cloth = SpellComponent("white_cloth")
        hero.add_item(cloth)
        combat = Combat(self.window, Party(hero), TileMap(
            tile_size=96, cols=8, rows=8, tile_count=1), [])
        caster = combat.combatants[0]
        enemy = Combatant(GiantRat(), False, tile_size=96)
        combat.combatants.append(enemy)
        caster.x, caster.y = 1, 1
        enemy.x, enemy.y = 2, 1
        combat.turn_index = 0

        self.assertNotIn(spell, combat._get_castable_spells())
        combat._cast_spell_on_target(spell, caster)
        self.assertIn("inimigos adjacentes", combat.log[-1])
        self.assertIn(cloth, hero.inventory)
        self.assertEqual(hero.spell_slots[2], 2)
        self.assertFalse(caster.has_acted)

        enemy.x, enemy.y = 4, 1
        self.assertIn(spell, combat._get_castable_spells())
        combat._cast_spell_on_target(spell, caster)
        self.assertTrue(caster.has_acted)
        self.assertNotIn(cloth, hero.inventory)
        self.assertEqual(hero.spell_slots[2], 1)

    def test_material_area_spells_are_blocked_by_adjacent_enemies(self):
        hero = Character("Maga", "Wizard", 5)
        spell = SPELL_LIBRARY["fireball"]
        hero.learn_spell(spell)
        hero.prepare_spells([spell])
        guano, sulfur = SpellComponent("bat_guano"), SpellComponent("sulfur")
        hero.add_item(guano)
        hero.add_item(sulfur)
        combat = Combat(self.window, Party(hero), TileMap(
            tile_size=96, cols=8, rows=8, tile_count=1), [])
        caster = combat.combatants[0]
        enemy = Combatant(GiantRat(), False, tile_size=96)
        combat.combatants.append(enemy)
        caster.x, caster.y = 1, 1
        enemy.x, enemy.y = 2, 1
        combat.turn_index = 0
        initial_slots = hero.spell_slots[3]

        combat._cast_spell_in_area(spell, 5, 1)

        self.assertIn("inimigos adjacentes", combat.log[-1])
        self.assertIn(guano, hero.inventory)
        self.assertIn(sulfur, hero.inventory)
        self.assertEqual(hero.spell_slots[3], initial_slots)
        self.assertFalse(caster.has_acted)

    def test_exception_does_not_consume_material_slot_or_scroll(self):
        hero, spell = self.wizard("dragons_breath", 3)
        pepper = SpellComponent("hot_pepper")
        hero.add_item(pepper)
        with self.assertRaises(ValueError):
            hero.cast_spell(spell, hero, damage_type="invalid")
        scroll = Scroll("Pergaminho", 1, 0, [spell])
        hero.add_item(scroll)
        with self.assertRaises(ValueError):
            scroll.use(hero, hero, spell, damage_type="invalid")
        self.assertIn(pepper, hero.inventory)
        self.assertIn(scroll, hero.inventory)
        self.assertFalse(scroll.used)
        self.assertEqual(hero.spell_slots[2], 2)

    def test_missing_target_does_not_consume_material(self):
        hero, spell = self.wizard("sleep")
        sand = SpellComponent("sand")
        hero.add_item(sand)
        success, _ = hero.cast_spell(spell)
        self.assertFalse(success)
        scroll = Scroll("Pergaminho", 1, 0, [spell])
        hero.add_item(scroll)
        with self.assertRaisesRegex(ValueError, "No target selected"):
            hero.use_inventory_item(scroll, spell=spell)
        self.assertIn(sand, hero.inventory)
        self.assertIn(scroll, hero.inventory)
        self.assertEqual(hero.spell_slots[1], 4)

    def test_scroll_requires_and_consumes_material_without_slot(self):
        hero = Character("Maga", "Wizard", 3)
        spell = SPELL_LIBRARY["mage_armor"]
        scroll = Scroll("Pergaminho", 1, 0, [spell])
        hero.add_item(scroll)
        with self.assertRaisesRegex(ValueError, "Componente material"):
            hero.use_inventory_item(scroll, hero, spell)
        self.assertFalse(scroll.used)
        component = SpellComponent("cured_leather")
        hero.add_item(component)
        slots = hero.spell_slots[1]
        hero.use_inventory_item(scroll, hero, spell)
        self.assertNotIn(component, hero.inventory)
        self.assertNotIn(scroll, hero.inventory)
        self.assertEqual(hero.spell_slots[1], slots)

    def test_combat_area_scroll_checks_and_consumes_components(self):
        hero = Character("Maga", "Wizard", 5)
        spell = SPELL_LIBRARY["fireball"]
        scroll = Scroll("Pergaminho", 1, 0, [spell])
        hero.add_item(scroll)
        combat = Combat(self.window, Party(hero), TileMap(
            tile_size=96, cols=8, rows=8, tile_count=1), [])
        player = combat.combatants[0]
        enemy = Combatant(GiantRat(), False, tile_size=96)
        combat.combatants.append(enemy)
        player.x, player.y = 1, 1
        enemy.x, enemy.y = 5, 1
        combat.turn_index = 0
        combat._cast_spell_in_area(spell, 5, 1)
        self.assertFalse(player.has_acted)
        self.assertIn("Componente material", combat.log[-1])
        self.assertIn(scroll, hero.inventory)
        for key in ("bat_guano", "sulfur"):
            hero.add_item(SpellComponent(key))
        combat._cast_spell_in_area(spell, 5, 1)
        self.assertTrue(player.has_acted)
        self.assertNotIn(scroll, hero.inventory)
        self.assertIsNone(spell_materials(hero.inventory, spell))

    def test_components_are_buyable_and_survive_save_load(self):
        hero = Character("Maga", "Wizard", 3)
        hero.gold = 10
        shop = EquipmentShop(self.window, hero)
        entry = next(entry for entry in CATALOG
                     if getattr(entry.factory(), "component_id", None) == "hot_pepper")
        shop.handle_event(pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=1, pos=SLOTS["backpack"][1].center))
        index = shop.options().index(entry)
        shop.scroll_options(index)
        shop.handle_event(pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=1,
            pos=shop.row_rect(index - shop.option_scroll).center))
        self.assertEqual(len(hero.inventory), 1)
        store = Store(self.window, Party(hero), title="Loja", greeting="Olá",
                      subtitle="", categories={"components": ("Componentes", COMPONENT_FACTORIES)},
                      background_path=BACKGROUND)
        store.buy(next(item for item in store.items()
                       if getattr(item, "component_id", None) == "hot_pepper"))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            save_game(GameState(hero, Party(hero), [], set(), "tavern"), path)
            restored = load_game(path).hero
        self.assertEqual(sum(isinstance(item, SpellComponent)
                             and item.component_id == "hot_pepper"
                             for item in restored.inventory), 2)
        spell = SPELL_LIBRARY["dragons_breath"]
        restored.learn_spell(spell)
        restored.prepare_spells([spell])
        self.assertTrue(restored.cast_spell(spell, restored, damage_type="fire")[0])
        self.assertEqual(sum(isinstance(item, SpellComponent)
                             and item.component_id == "hot_pepper"
                             for item in restored.inventory), 1)


if __name__ == "__main__":
    unittest.main()
