"""
combat.py
Sistema de combate tático por turnos em grid, seguindo as regras do SRD 5.2.1.
"""
import math
import heapq
import random
from collections import deque
from pathlib import Path

import pygame

import dice
from character_creation import BUTTON, BUTTON_DISABLED, GOLD, TEXT
from effects import Condition, apply_damage
from equipment import Scroll
from items import describe_spell_materials, spell_materials
from monster import MONSTER_TYPES
from party import Party
from tilemap import TileMap
from spell import SPELL_LIBRARY, Spell

# Ajuste do Grid para tiles de 96x96
GRID_OFFSET_X = 50
GRID_OFFSET_Y = 64
TILE_SIZE = 96
SPRITE_SIZE = 76 # Tamanho do sprite dentro do tile

LOG_WIDTH = 280

FEET_PER_TILE = 5
MOVEMENT_SPEED_FEET = 30
MOVEMENT_TILES = MOVEMENT_SPEED_FEET // FEET_PER_TILE
MOVE_ANIMATION_MS = 180
ANIMATION_FPS = 60


class Combatant:
    """Wrapper para unificar Character e Monster no combate."""
    def __init__(self, entity, is_player, tile_size=TILE_SIZE):
        self.entity = entity
        self.is_player = is_player
        self.initiative = 0
        self.x = 0
        self.y = 0
        self.has_moved = False
        self.has_acted = False
        self.has_bonus_acted = False
        self.has_reacted = False
        self.move_left = MOVEMENT_TILES
        
        img_surface = getattr(entity, 'portrait', None) or getattr(entity, 'image', None)
        
        self.sprite = None
        if isinstance(img_surface, pygame.Surface):
            sprite_size = min(SPRITE_SIZE, max(1, tile_size - 10))
            self.sprite = pygame.transform.smoothscale(
                img_surface, (sprite_size, sprite_size))

class Combat:
    def __init__(self, window: pygame.Surface, party: Party, tilemap: TileMap, monsters,):
        self.window = window
        self.party = party
        self.tilemap = tilemap
        self.tile_size = tilemap.tile_size
        self.screen_w, self.screen_h = window.get_size()
        self.log_x = self.screen_w - LOG_WIDTH - 10
        self.end_turn_button = pygame.Rect(
            self.log_x, self.screen_h - 60, 150, 40)
        self.font = pygame.font.Font(None, 24)
        self.small_font = pygame.font.Font(None, 20)
        self.title_font = pygame.font.Font(None, 36)
        self.log = []
        self.round = 0
        self.state = "initiative"
        self.turn_index = 0
        self.hover_cell = None
        self._spell_area_preview = set()
        self.result = None
        self._movement_animation = None
        self._animation_clock = pygame.time.Clock()
        self.spell_selection_active = False
        self.selected_spell = None
        self.spell_buttons = []
        self.pending_divine_smite_target = None
        prompt_width = min(560, self.screen_w - 40)
        prompt_height = 190
        prompt_x = (self.screen_w - prompt_width) // 2
        prompt_y = (self.screen_h - prompt_height) // 2
        self.divine_smite_prompt_rect = pygame.Rect(
            prompt_x, prompt_y, prompt_width, prompt_height)
        button_width = (prompt_width - 60) // 2
        self.divine_smite_yes_button = pygame.Rect(
            prompt_x + 20, prompt_y + 125, button_width, 44)
        self.divine_smite_no_button = pygame.Rect(
            prompt_x + 40 + button_width, prompt_y + 125, button_width, 44)
        self.breath_action_button = None
        self.breath_aiming = False
        self.breath_choosing_type = False
        self.breath_damage_type = None
        self.breath_type_buttons = []
        self.breath_area = Spell(
            "Dragon's Breath", 2, "Transmutation",
            area_shape="cone", area_size_ft=15,
        )

        # Map scroll offsets — adjusted by arrow keys so large maps can be
        # panned. ``offset_x/y`` are the effective screen position of grid
        # cell (0, 0); all drawing and click detection use these.
        self.scroll_x = 0
        self.scroll_y = 0
        self.offset_x = GRID_OFFSET_X
        self.offset_y = GRID_OFFSET_Y
        self._update_scroll()

        self.background = pygame.Surface(window.get_size())
        self.background.fill((30, 30, 40))

        # Carrega ícone de herói morto
        try:
            self.dead_hero_icon = pygame.image.load(Path("Resources/Portraits/Heroes/Dead_Hero.png"))
            self.dead_hero_icon = pygame.transform.scale(self.dead_hero_icon, (self.tile_size, self.tile_size))
        except (pygame.error, FileNotFoundError):
            self.dead_hero_icon = None
        #Carrega ícone de herói caído (criticamente ferido)
        try:
            self.critical_hero_icon = pygame.image.load(Path("Resources/Portraits/Heroes/Fallen_Hero.png"))
            self.critical_hero_icon = pygame.transform.scale(self.critical_hero_icon, (self.tile_size, self.tile_size))
        except (pygame.error, FileNotFoundError):
            self.critical_hero_icon = None

        self.combatants = []
        self._setup_entities(monsters)
        self._roll_initiative()

    def _setup_entities(self, monsters):
        self.tilemap.validate_monster_types()
        if self.tilemap.monster_types:
            monsters = []
            for position in self.tilemap.monster_positions:
                kind = self.tilemap.monster_types[position]
                if kind not in MONSTER_TYPES:
                    raise ValueError(f"Tipo de monstro desconhecido no mapa: {kind!r}")
                monsters.append(MONSTER_TYPES[kind]())

        for i, char in enumerate(self.party.members):
            c = Combatant(char, True, self.tile_size)
            if i < len(self.tilemap.party_positions):
                c.x, c.y = self.tilemap.party_positions[i]
            else:
                c.x, c.y = i, 0
            self.combatants.append(c)

        for i, mon in enumerate(monsters):
            c = Combatant(mon, False, self.tile_size)
            if i < len(self.tilemap.monster_positions):
                c.x, c.y = self.tilemap.monster_positions[i]
            else:
                c.x, c.y = i + 5, 5
            self.combatants.append(c)

    def _update_scroll(self):
        """Recompute ``offset_x/y`` from ``scroll_x/y`` and clamp to map
        bounds so the player can't scroll past the map edges."""
        map_w = self.tilemap.cols * self.tile_size
        map_h = self.tilemap.rows * self.tile_size
        # Visible area: from the grid offset to the log panel (x) / bottom (y)
        visible_w = self.log_x - GRID_OFFSET_X
        visible_h = self.screen_h - GRID_OFFSET_Y - 60  # 60 = HUD height
        max_scroll_x = max(0, map_w - visible_w)
        max_scroll_y = max(0, map_h - visible_h)
        self.scroll_x = max(0, min(self.scroll_x, max_scroll_x))
        self.scroll_y = max(0, min(self.scroll_y, max_scroll_y))
        self.offset_x = GRID_OFFSET_X - self.scroll_x
        self.offset_y = GRID_OFFSET_Y - self.scroll_y

    def _roll_initiative(self):
        for c in self.combatants:
            if c.is_player:
                c.initiative = c.entity.roll_initiative()
            else:
                c.initiative = c.entity.roll_initiative()
        
        self.combatants.sort(key=lambda c: c.initiative, reverse=True)
        self.log.append("=== INÍCIO DO COMBATE ===")
        for c in self.combatants:
            self.log.append(f"{c.entity.name} (Iniciativa: {c.initiative})")
        
        self.turn_index = -1
        self._next_turn()

    @property
    def current_combatant(self):
        return self.combatants[self.turn_index]

    def _next_turn(self):
        if not any(
            c.is_player and c.entity.is_alive() and not c.entity.is_dead
            for c in self.combatants
        ):
            self.state = "defeat"
            self.result = "defeat"
            self.log.append("O grupo foi derrotado...")
            return
        if not any(not c.is_player and c.entity.is_alive() for c in self.combatants):
            self.state = "victory"
            self.result = "victory"
            self.log.append("Vitória! Todos os monstros foram derrotados.")
            experience_reward = 0  # Example experience reward, can be adjusted
            for m in self.combatants:
                if not m.is_player:
                    experience_reward += m.entity.experience_points  # Assuming each enemy has an experience_value attribute
            self.log.append(f"Experiência total ganha: {experience_reward}")
            experience_reward=experience_reward//sum(1 for c in self.combatants if c.is_player and c.entity.is_alive())
            for c in self.combatants:
                if c.is_player:
                    c.entity.gain_experience(experience_reward)
                    c.entity.end_combat()
                    #colocar no futuro aqui a lógica de recompensas, experiência, loot, etc.
            return

        for _ in range(len(self.combatants)):
            self.turn_index = (self.turn_index + 1) % len(self.combatants)
            if self._needs_turn(self.current_combatant):
                break
        
        if self.turn_index == 0:
            self.round += 1
            self.log.append(f"--- Rodada {self.round} ---")
            
        c = self.current_combatant
        expired_effects = c.entity.advance_temporary_effects()
        for effect_name in expired_effects:
            self.log.append(f"{effect_name.replace('_', ' ').title()} expirou em {c.entity.name}.")
        if hasattr(c.entity, "advance_ability_cooldowns"):
            c.entity.advance_ability_cooldowns()
        c.has_moved = False
        c.has_acted = False
        c.has_bonus_acted = False
        c.has_reacted = False
        self.pending_divine_smite_target = None
        self.breath_aiming = False
        # Per-entity speed: if the entity has a ``speed`` attribute (in feet),
        # use it; otherwise default to 30 ft (6 tiles at 5 ft/tile).
        entity_speed = getattr(c.entity, 'speed', MOVEMENT_SPEED_FEET)
        c.move_left = entity_speed // FEET_PER_TILE
        
        if c.is_player:
            if c.entity.dying:
                success, stabilized, died = c.entity.roll_death_save()
                if died:
                    self.log.append(f"{c.entity.name} falhou nos death saves e morreu.")
                    self._next_turn()
                    return
                if stabilized:
                    self.log.append(f"{c.entity.name} estabilizou e está inconsciente.")
                    self._next_turn()
                    return
                status = "sucesso" if success else "falha"
                self.log.append(
                    f"{c.entity.name} rola death save: {status} "
                    f"({c.entity.death_successes} sucessos / {c.entity.death_failures} falhas)."
                )
                self._next_turn()
                return
            if not c.entity.can_act():
                self.log.append(f"{c.entity.name} está impossibilitado de agir.")
                self._next_turn()
                return
            self.state = "player_turn"
            self.log.append(f"Turno de {c.entity.name}.")
        else:
            self.state = "enemy_turn"
            self.log.append(f"Turno de {c.entity.name}.")
            self._enemy_action()

    def _needs_turn(self, c):
        if c.is_player:
            if c.entity.is_dead:
                return False
            return True
        return c.entity.is_alive()

    def _enemy_action(self):
        monster = self.current_combatant
        if not monster.entity.is_alive():
            self._next_turn()
            return
        if not monster.entity.can_act():
            self.log.append(f"{monster.entity.name} está impossibilitado de agir.")
            self._next_turn()
            return

        unconscious_targets = [
            c for c in self.combatants
            if c.is_player
            and c.entity.is_unconscious
            and not c.entity.is_dead
            and abs(c.x - monster.x) + abs(c.y - monster.y) == 1
        ]
        if unconscious_targets:
            target = unconscious_targets[0]
            self._end_invisibility(monster.entity)
            target.entity._die()
            self.log.append(
                f"{monster.entity.name} attacks unconscious {target.entity.name}. "
                "The attack hits and kills them!"
            )
            pygame.time.wait(500)
            self._next_turn()
            return

        targets = [c for c in self.combatants if c.is_player and c.entity.is_alive()]
        if not targets:
            self._next_turn()
            return

        targets = sorted(
            targets,
            key=lambda t: abs(t.x - monster.x) + abs(t.y - monster.y),
        )
        target = (
            monster.entity.choose_target(targets)
            if hasattr(monster.entity, "choose_target")
            else targets[0]
        )
        if target is None:
            self._next_turn()
            return
        if hasattr(target, "entity") and hasattr(target, "is_player"):
            selected_target = target
        else:
            selected_target = next(
                (candidate for candidate in targets
                 if candidate.entity is target),
                targets[0],
            )
            target = selected_target
        dist = abs(target.x - monster.x) + abs(target.y - monster.y)
        distance_ft = dist * FEET_PER_TILE

        action = monster.entity.choose_action(
            target.entity,
            distance_ft,
        ) if hasattr(monster.entity, "choose_action") else None
        fallback_action_target = target.entity

        if action is not None and getattr(action, "kind", None) in {"attack", "move"}:
            action_target = getattr(action, "target", None)
            selected_target = next(
                (candidate for candidate in targets
                 if candidate.entity is action_target),
                None,
            )
            if selected_target is not None:
                target = selected_target
                dist = abs(target.x - monster.x) + abs(target.y - monster.y)
                distance_ft = dist * FEET_PER_TILE

        consider_fallback_attack = action is None
        if action is not None and getattr(action, "kind", None) == "ability":
            action_target = action.target or target.entity
            used, ability_message = monster.entity.use_ability(
                action.ability,
                action_target,
                distance_ft,
            )
            self.log.append(ability_message)
            if used and action.ability.action_type == "action":
                pygame.time.wait(500)
                self._next_turn()
                return
            action_kind = "attack" if monster.entity.select_attack(distance_ft) is not None else "move"
            consider_fallback_attack = True
        else:
            action_kind = getattr(action, "kind", None) if action is not None else "move"

        if action_kind == "attack":
            available_attack = (
                getattr(action, "attack", None)
                if action is not None and getattr(action, "kind", None) == "attack"
                else monster.entity.select_attack(distance_ft)
            )
            if available_attack is None:
                action_kind = "move"
            else:
                if action is not None and getattr(action, "kind", None) == "attack":
                    action_target = getattr(action, "target", None) or fallback_action_target
                else:
                    action_target = fallback_action_target
                _, _, _, msg = monster.entity.attack_action(
                    action_target,
                    distance_ft,
                    monster_attack=available_attack,
                )
                self._end_invisibility(monster.entity)
                self.log.append(msg)

        if action_kind == "move":
            available_attack = (
                monster.entity.select_attack(distance_ft)
                if consider_fallback_attack
                and hasattr(monster.entity, "select_attack")
                else None
            )
            if available_attack is not None:
                action_target = fallback_action_target
                _, _, _, msg = monster.entity.attack_action(
                    action_target,
                    distance_ft,
                    monster_attack=available_attack,
                )
                self._end_invisibility(monster.entity)
                self.log.append(msg)
            else:
                paths = self._get_reachable_paths(monster)
                if paths:
                    destination = min(
                        paths,
                        key=lambda cell: (
                            abs(target.x - cell[0]) + abs(target.y - cell[1]),
                            len(paths[cell]),
                        ),
                    )
                    if not self._move_combatant(monster, paths[destination]):
                        return
                    self.log.append(f"{monster.entity.name} moveu-se.")
                else:
                    self.log.append(f"{monster.entity.name} está bloqueado.")
        elif action_kind == "wait":
            self.log.append(f"{monster.entity.name} espera.")

        pygame.time.wait(500)
        self._next_turn()

    def _occupant_at(self, x, y):
        return next((
            c for c in self.combatants
            if c.x == x and c.y == y and c.entity.is_alive()
        ), None)

    def _is_occupied(self, x, y):
        return self._occupant_at(x, y) is not None

    def _is_in_enemy_zoc(self, combatant, x, y):
        return any(
            other.entity.is_alive()
            and other.is_player != combatant.is_player
            and abs(other.x - x) + abs(other.y - y) == 1
            for other in self.combatants
        )

    def _get_reachable_paths(self, combatant):
        start = (combatant.x, combatant.y)
        paths = {}
        shortest = {start: 0}
        pending = [(0, 0, start, [])]
        sequence = 1

        while pending:
            cost, _, (x, y), path = heapq.heappop(pending)
            if cost != shortest.get((x, y)):
                continue

            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                next_cell = (x + dx, y + dy)
                nx, ny = next_cell
                if (
                    not self.tilemap.in_bounds(nx, ny)
                    or self.tilemap.is_blocked(nx, ny, "N")
                ):
                    continue
                occupant = self._occupant_at(nx, ny)
                if occupant and occupant.is_player != combatant.is_player:
                    continue

                movement_cost = 2 if occupant else 1
                distance = cost + movement_cost
                if (
                    distance > combatant.move_left
                    or distance >= shortest.get(next_cell, float("inf"))
                ):
                    continue

                next_path = path + [next_cell]
                shortest[next_cell] = distance
                if occupant is None:
                    paths[next_cell] = next_path
                enters_zoc = (
                    not self._is_in_enemy_zoc(combatant, x, y)
                    and self._is_in_enemy_zoc(combatant, nx, ny)
                )
                if not enters_zoc:
                    heapq.heappush(
                        pending, (distance, sequence, next_cell, next_path)
                    )
                    sequence += 1

        return paths

    def _opportunity_attackers(self, combatant, x, y):
        return [
            other for other in self.combatants
            if other.entity.is_alive()
            and other.is_player != combatant.is_player
            and not other.has_reacted
            and abs(other.x - combatant.x) + abs(other.y - combatant.y) == 1
            and abs(other.x - x) + abs(other.y - y) > 1
        ]

    def _opportunity_attack(self, attacker, target):
        attacker.has_reacted = True
        if attacker.is_player:
            weapon = attacker.entity.equipped_weapon
            hit, damage, roll = attacker.entity.attack_roll(
                target.entity.get_armor_class(),
                disadvantage=(
                    bool(weapon and weapon.ranged)
                    or bool(target.entity.conditions & Condition.INVISIBLE)
                    or target.entity.has_effect_tag(
                        "attacks_against_disadvantage"
                    )
                ),
            )
            if hit:
                damage = apply_damage(
                    target.entity, damage, weapon.damage_type if weapon else "bludgeoning")
                self.log.append(
                    f"{attacker.entity.name} acerta {target.entity.name} "
                    f"com ataque de oportunidade ({roll}, dano: {damage}).")
            else:
                self.log.append(
                    f"{attacker.entity.name} erra o ataque de oportunidade "
                    f"contra {target.entity.name} ({roll}).")
        else:
            monster_attack = attacker.entity.select_attack(FEET_PER_TILE)
            if monster_attack and monster_attack.ranged:
                _, _, _, message = attacker.entity.attack(
                    target.entity,
                    monster_attack,
                    disadvantage=True,
                )
            else:
                _, _, _, message = attacker.entity.attack(target.entity)
            self.log.append(f"{message} (ataque de oportunidade)")

        self._end_invisibility(attacker.entity)
        if not target.entity.is_alive():
            self.log.append(f"{target.entity.name} caiu!")

    def _animate_step(self, combatant, destination):
        start = (combatant.x, combatant.y)
        end = destination
        started_at = pygame.time.get_ticks()

        while True:
            elapsed = pygame.time.get_ticks() - started_at
            progress = min(elapsed / MOVE_ANIMATION_MS, 1.0)
            self._movement_animation = (combatant, start, end, progress)
            self.draw()
            pygame.display.flip()
            pygame.event.pump()
            if progress >= 1:
                break
            self._animation_clock.tick(ANIMATION_FPS)

        self._movement_animation = None

    def _move_combatant(self, combatant, path):
        for x, y in path:
            current = (combatant.x, combatant.y)
            movement_cost = (
                2 if self._occupant_at(x, y) is not None else 1
            )
            was_in_zoc = self._is_in_enemy_zoc(combatant, *current)
            for attacker in self._opportunity_attackers(combatant, x, y):
                self._opportunity_attack(attacker, combatant)
                if not combatant.entity.is_alive():
                    self._next_turn()
                    return False

            self._animate_step(combatant, (x, y))
            combatant.x, combatant.y = x, y
            combatant.move_left -= movement_cost
            combatant.has_moved = True

            if (not was_in_zoc
                    and self._is_in_enemy_zoc(combatant, x, y)):
                break

        return True

    def get_grid_cell(self, screen_pos):
        mx, my = screen_pos
        gx = (mx - self.offset_x) // self.tile_size
        gy = (my - self.offset_y) // self.tile_size
        if 0 <= gx < self.tilemap.cols and 0 <= gy < self.tilemap.rows:
            return gx, gy
        return None

    def handle_event(self, event):
        # Map scrolling with arrow keys — works in any state (player turn,
        # enemy turn, spell selection). Scrolls by one tile per press.
        if (self.pending_divine_smite_target is None
                and event.type == pygame.KEYDOWN and event.key in (
            pygame.K_LEFT, pygame.K_RIGHT, pygame.K_UP, pygame.K_DOWN
        )):
            step = self.tile_size
            if event.key == pygame.K_LEFT:
                self.scroll_x -= step
            elif event.key == pygame.K_RIGHT:
                self.scroll_x += step
            elif event.key == pygame.K_UP:
                self.scroll_y -= step
            elif event.key == pygame.K_DOWN:
                self.scroll_y += step
            self._update_scroll()
            return None

        if self.state in ("victory", "defeat"):
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                return "exit"
            return None

        if self.breath_aiming:
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self.breath_aiming = False
                self._spell_area_preview.clear()
            elif event.type == pygame.MOUSEMOTION:
                cell = self.get_grid_cell(event.pos)
                self._spell_area_preview = (
                    self.spell_area_cells(self.breath_area, *cell) if cell else set()
                )
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                cell = self.get_grid_cell(event.pos)
                if cell is None:
                    self.log.append("Escolha uma direção no mapa.")
                else:
                    self._exhale_dragons_breath(*cell)
            return None

        if self.spell_selection_active:
            if self.breath_choosing_type:
                if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    self.breath_choosing_type = False
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    for damage_type, rect in self.breath_type_buttons:
                        if rect.collidepoint(event.pos):
                            self.breath_damage_type = damage_type
                            self.selected_spell = SPELL_LIBRARY["dragons_breath"]
                            self.breath_choosing_type = False
                            self.log.append("Escolha um aliado para Dragon's Breath.")
                            break
                return None
            if event.type == pygame.MOUSEMOTION and self.selected_spell:
                cell = self.get_grid_cell(event.pos)
                self._spell_area_preview = (
                    self.spell_area_cells(self.selected_spell, *cell)
                    if cell and self.selected_spell.area_shape
                    else set()
                )
                return None
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                # First check if spell button was clicked
                for spell, button_rect in self.spell_buttons:
                    if button_rect.collidepoint(event.pos):
                        if spell is SPELL_LIBRARY["dragons_breath"]:
                            self.breath_choosing_type = True
                            self.selected_spell = None
                            self.breath_type_buttons = [
                                (damage_type, pygame.Rect(
                                    self.log_x + 10, 90 + index * 35,
                                    LOG_WIDTH - 20, 30))
                                for index, damage_type in enumerate(spell.DAMAGE_TYPES)
                            ]
                            return None
                        self.selected_spell = spell
                        self._spell_area_preview.clear()
                        self.log.append(f"Escolha um alvo para {spell.name} (ou clique em ESC para cancelar).")
                        return None
                
                # If selected_spell exists, we're in target selection mode
                if self.selected_spell:
                    cell = self.get_grid_cell(event.pos)
                    if not cell:
                        self.log.append("Clique em uma célula do mapa para selecionar alvo.")
                        return None
                    
                    gx, gy = cell
                    if self.selected_spell.area_shape:
                        error = self._cast_spell_in_area(
                            self.selected_spell, gx, gy)
                        if error:
                            self.log.append(error)
                        return None
                    target, error = self._resolve_spell_target(
                        self.selected_spell, gx, gy)
                    if target:
                        self._cast_spell_on_target(self.selected_spell, target)
                    else:
                        self.log.append(error)
                    return None
                else:
                    # Clicked outside spell panel to cancel
                    if event.pos[0] < self.log_x:
                        self._cancel_spell_selection()
                        return None
                        
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                if self.selected_spell:
                    self.selected_spell = None
                    self._spell_area_preview.clear()
                    self.log.append("Seleção de alvo cancelada. Escolha outro spell ou pressione ESC para sair.")
                else:
                    self._cancel_spell_selection()
                return None
            
            return None

        if self.state == "player_turn":
            if self.pending_divine_smite_target is not None:
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    if self.divine_smite_yes_button.collidepoint(event.pos):
                        self._use_divine_smite()
                    elif self.divine_smite_no_button.collidepoint(event.pos):
                        self._decline_divine_smite()
                elif event.type == pygame.KEYDOWN:
                    if event.key in (pygame.K_y, pygame.K_RETURN):
                        self._use_divine_smite()
                    elif event.key in (pygame.K_n, pygame.K_ESCAPE):
                        self._decline_divine_smite()
                return None
            if not self.current_combatant.entity.can_act():
                self._end_player_turn()
                return None
            if event.type == pygame.MOUSEMOTION:
                self.hover_cell = self.get_grid_cell(event.pos)
                
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                # Verifica clique no botão de terminar turno
                if self.end_turn_button.collidepoint(event.pos):
                    self._end_player_turn()
                    return None

                if (self.breath_action_button is not None
                        and self.breath_action_button.collidepoint(event.pos)
                        and not self.current_combatant.has_acted
                        and self.current_combatant.entity.has_temporary_effect("dragons_breath")):
                    self.breath_aiming = True
                    self.log.append("Escolha a direção do sopro (ESC cancela).")
                    return None

                # Verifica clique no botão de castear magia
                if hasattr(self, 'spell_button') and self.spell_button.collidepoint(event.pos):
                    if not self.current_combatant.has_acted:
                        self._start_spell_selection()
                    else:
                        self.log.append("Você já usou sua ação neste turno.")
                    return None

                cell = self.get_grid_cell(event.pos)
                if not cell:
                    return None
                
                gx, gy = cell
                # Tenta atacar
                for c in self.combatants:
                    if not c.is_player and c.entity.is_alive() and c.x == gx and c.y == gy:
                        dist = abs(c.x - self.current_combatant.x) + abs(c.y - self.current_combatant.y)
                        weapon = self.current_combatant.entity.equipped_weapon
                        attack_range = (
                            weapon.long_range_ft
                            if weapon and weapon.ranged else FEET_PER_TILE
                        )
                        if dist * FEET_PER_TILE <= attack_range:
                            if not self.current_combatant.has_acted:
                                self._player_attack(c)
                            else:
                                self.log.append("Você já usou sua ação de ataque.")
                            return None
                        else:
                            self.log.append("Alvo fora de alcance.")
                            return None
                
                paths = self._get_reachable_paths(self.current_combatant)
                path = paths.get(cell)
                if path:
                    mover = self.current_combatant
                    if self._move_combatant(mover, path):
                        self.log.append(
                            f"{mover.entity.name} moveu-se.")
                else:
                    self.log.append("Célula fora de alcance ou bloqueada.")

            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_SPACE:
                    if not getattr(event, "repeat", False):
                        self._end_player_turn()
                elif event.key == pygame.K_s and not self.current_combatant.has_acted:
                    self._start_spell_selection()
        return None

    def _end_player_turn(self):
        """Encerra o turno do jogador atual."""
        self.log.append(f"{self.current_combatant.entity.name} encerrou o turno.")
        self._next_turn()

    def _player_attack(self, target_combatant):
        player = self.current_combatant
        target = target_combatant
        self.pending_divine_smite_target = None
        player.entity.remove_temporary_effect("dragons_breath")

        advantage = target.entity.consume_effect_tag("advantage_on_next_attack")
        weapon = player.entity.equipped_weapon
        ranged_attack = bool(weapon and weapon.ranged)
        distance_ft = (abs(target.x - player.x) + abs(target.y - player.y)) * FEET_PER_TILE
        ranged_disadvantage = ranged_attack and (
            distance_ft > weapon.range_ft
            or any(
                not other.is_player and other.entity.is_alive()
                and other.entity.can_act()
                and abs(other.x - player.x) + abs(other.y - player.y) == 1
                for other in self.combatants
            )
        )
        hit, dmg, attack_roll = player.entity.attack_roll(
            target.entity.get_armor_class(),
            advantage=advantage,
            disadvantage=(
                ranged_disadvantage
                or bool(target.entity.conditions & Condition.INVISIBLE)
                or target.entity.has_effect_tag("attacks_against_disadvantage")
            ),
        )
        self._end_invisibility(player.entity)
        
        if hit:
            dmg = apply_damage(
                target.entity, dmg, weapon.damage_type if weapon else "bludgeoning")
            self.log.append(f"{player.entity.name} acerta {target.entity.name} com {attack_roll} (Dano: {dmg}).")
            if (
                target.entity.is_alive()
                and not ranged_attack
                and not player.has_bonus_acted
                and player.entity.char_class == "Paladin"
                and player.entity.can_cast_spell(SPELL_LIBRARY["divine_smite"])
            ):
                self.pending_divine_smite_target = target
            if not target.entity.is_alive():
                if not target.is_player:
                    self.log.append(f"{target.entity.name} caiu!")
                elif target.entity.is_dead:
                    self.log.append(f"{target.entity.name} morreu!")
                else:
                    self.log.append(f"{target.entity.name} caiu e está morrendo!")
        else:
            self.log.append(f"{player.entity.name} erra {target.entity.name} com {attack_roll}.")

        player.has_acted = True

    def _use_divine_smite(self):
        player = self.current_combatant.entity
        target_combatant = self.pending_divine_smite_target
        spell = SPELL_LIBRARY["divine_smite"]
        if self.current_combatant.has_bonus_acted:
            self.log.append("Você já usou sua ação bônus neste turno.")
            return
        if (player.char_class != "Paladin" or target_combatant is None
                or not target_combatant.entity.is_alive()
                or not player.can_cast_spell(spell)):
            self.log.append("Divine Smite não está disponível.")
            return

        success, result = player.cast_spell(spell, target_combatant.entity)
        if not success:
            self.log.append(f"Falha ao lançar {spell.name}: {result}")
            return
        self.current_combatant.has_bonus_acted = True
        self.pending_divine_smite_target = None
        self.log.append(f"{player.name} usa {spell.name}: {result}")
        if not target_combatant.entity.is_alive() and not target_combatant.is_player:
            self.log.append(f"{target_combatant.entity.name} caiu!")

    def _decline_divine_smite(self):
        target = self.pending_divine_smite_target
        if target is None:
            return
        self.pending_divine_smite_target = None
        self.log.append(
            f"{self.current_combatant.entity.name} escolheu não usar "
            f"Divine Smite contra {target.entity.name}."
        )

    def _get_castable_spells(self):
        """Get list of spells the current player can cast.
        
        Returns prepared spells (if slots available) and all cantrips (level 0).
        Cantrips can be cast without preparation and don't consume spell slots.
        """
        player = self.current_combatant.entity
        castable = []
        adjacent_enemy = self._has_adjacent_enemy()
        
        # Add prepared spells (level 0 or with available slots)
        for spell in player.prepared_spells:
            if (
                spell.casting_time != "1 bonus action"
                and (spell.level == 0 or player.spell_slots.get(spell.level, 0) > 0)
                and not (adjacent_enemy and "M" in spell.components)
            ):
                castable.append(spell)
        
        # Add cantrips from known_spells that aren't already listed
        # D&D 5e: Cantrips can be cast without preparation
        for spell in player.known_spells:
            if (spell.level == 0 and spell not in castable
                    and not (adjacent_enemy and "M" in spell.components)):
                castable.append(spell)

        # Scroll spells are available directly from the backpack. They do not
        # require preparation or spell slots and become unusable if an enemy
        # is adjacent to the caster.
        if not adjacent_enemy:
            for item in player.inventory:
                if isinstance(item, Scroll):
                    for spell in item.spells:
                        if (
                            spell.casting_time == "1 bonus action"
                            or not item.can_cast_spell(player, spell)
                        ):
                            continue
                        library_spell = next(
                            (
                                known for known in SPELL_LIBRARY.values()
                                if type(known) is type(spell)
                                and known.name == spell.name
                            ),
                            spell,
                        )
                        if library_spell not in castable:
                            castable.append(library_spell)
        
        return castable

    def _is_beneficial_spell(self, spell):
        """Detect if spell is beneficial (targets allies or self).
        
        Beneficial spells include heals, buffs, and self-cast spells.
        Detection uses name patterns (cure, heal, bless, etc.) and range_ft == 0.
        Note: This is a heuristic approach; ideal solution would add spell_type to Spell class.
        """
        beneficial_names = [
            'cure', 'heal', 'bless', 'shield', 'mage armor', 'heroism',
            'shield of faith', 'lay on hands', 'guidance', 'prestidigitation',
            'light', 'mending', 'resistance', 'aid', "dragon's breath"
        ]
        spell_name_lower = spell.name.lower()
        
        # Check by name pattern
        for name in beneficial_names:
            if name in spell_name_lower:
                return True
        
        # Check by range 0 (self-cast spells are typically beneficial like Shield, Mage Armor)
        if spell.range_ft == 0:
            return True
        
        return False

    def _is_valid_spell_target(self, spell, target_combatant):
        is_same_team = (
            target_combatant.is_player == self.current_combatant.is_player
        )
        if spell.range_ft == 0:
            return target_combatant is self.current_combatant
        if self._is_beneficial_spell(spell):
            return (
                is_same_team
                and not getattr(target_combatant.entity, "is_dead", False)
            )
        return not is_same_team and target_combatant.entity.is_alive()

    def _resolve_spell_target(self, spell, x, y):
        candidates = [
            c for c in self.combatants
            if c.x == x and c.y == y
        ]
        for target in candidates:
            if self._is_valid_spell_target(spell, target):
                return target, None

        if not candidates:
            return None, "Nenhum alvo nessa célula."

        if spell.range_ft == 0:
            return None, "Essa magia só pode ser lançada em você mesmo."

        if self._is_beneficial_spell(spell):
            same_team = [
                c for c in candidates
                if c.is_player == self.current_combatant.is_player
            ]
            dead_ally = next(
                (
                    c for c in same_team
                    if getattr(c.entity, "is_dead", False)
                ),
                None,
            )
            if dead_ally:
                return (
                    None,
                    f"{dead_ally.entity.name} está morto e não pode ser curado.",
                )
            return None, "Essa magia só funciona em aliados."

        enemies = [
            c for c in candidates
            if c.is_player != self.current_combatant.is_player
        ]
        if enemies:
            return None, f"{enemies[0].entity.name} já está caído."
        return None, "Você não pode atacar aliados com essa magia!"

    def _has_adjacent_enemy(self):
        caster = self.current_combatant
        return any(
            combatant.is_player is False
            and combatant.entity.is_alive()
            and abs(combatant.x - caster.x)
            + abs(combatant.y - caster.y) <= 1
            for combatant in self.combatants
        )

    def _validate_spell_materials(self, spell):
        player = self.current_combatant.entity
        if spell_materials(player.inventory, spell) is None:
            self.log.append(
                f"Componente material necessário: {describe_spell_materials(spell)}"
            )
            return False
        if "M" in spell.components and self._has_adjacent_enemy():
            self.log.append(
                "Não é possível lançar magias com componentes materiais "
                "enquanto houver inimigos adjacentes."
            )
            return False
        return True

    def _find_scroll_for_spell(self, spell):
        caster = self.current_combatant.entity
        for item in caster.inventory:
            if isinstance(item, Scroll) and item.can_cast_spell(caster, spell):
                return item
        return None

    def _start_spell_selection(self):
        """Enter spell selection mode"""
        spells = self._get_castable_spells()
        if not spells:
            self.log.append("Nenhuma magia disponível!")
            return
        
        self.spell_selection_active = True
        self.spell_buttons = []
        
        spell_panel_x = self.log_x + 10
        spell_panel_y = 90
        button_height = 30
        button_width = LOG_WIDTH - 20
        
        for i, spell in enumerate(spells):
            slot_info = f" (cantrip)" if spell.level == 0 else f" (slot {self.current_combatant.entity.spell_slots.get(spell.level, 0)})"
            button_rect = pygame.Rect(
                spell_panel_x,
                spell_panel_y + i * (button_height + 5),
                button_width,
                button_height
            )
            self.spell_buttons.append((spell, button_rect))

    def _cast_spell_on_target(self, spell, target_combatant):
        """Cast spell on a target.
        
        Handles three spell types:
        1. Cantrips (level 0): No slot cost, cast at-will if learned
        2. Beneficial spells (healing/buffs): Can target allies or self
        3. Offensive spells: Target enemies only
        4. Self-cast (range_ft == 0): Target must be caster
        """
        player = self.current_combatant.entity
        target = target_combatant.entity
        if spell.casting_time == "1 bonus action":
            self.log.append(
                "Essa magia deve ser usada pela ação bônus após um acerto."
            )
            return
        scroll = self._find_scroll_for_spell(spell)
        if scroll is not None and self._has_adjacent_enemy():
            self.log.append("Você não pode usar um pergaminho com inimigos adjacentes.")
            return

        if not self._is_valid_spell_target(spell, target_combatant):
            if spell.range_ft == 0:
                self.log.append("Essa magia só pode ser lançada em você mesmo.")
            elif self._is_beneficial_spell(spell):
                if getattr(target, "is_dead", False):
                    self.log.append(
                        f"{target.name} está morto e não pode ser curado."
                    )
                else:
                    self.log.append("Essa magia só funciona em aliados.")
            elif target_combatant.is_player == self.current_combatant.is_player:
                self.log.append("Você não pode atacar aliados com essa magia!")
            else:
                self.log.append(f"{target.name} já está caído.")
            return

        if not self._validate_spell_materials(spell):
            return

        # Scrolls bypass known/prepared spell and spell-slot restrictions.
        if scroll is not None:
            pass
        # For cantrips (level 0), check if learned (don't need preparation)
        elif spell.level == 0:
            if spell not in player.known_spells:
                self.log.append("Você não conhece essa magia!")
                return
        else:
            # For prepared spells, check if spell slot available
            if not player.can_cast_spell(spell):
                self.log.append("Não é possível lançar essa magia!")
                return
        
        # Check range (convert ft to tiles: 5 ft = 1 tile)
        distance = abs(target_combatant.x - self.current_combatant.x) + abs(target_combatant.y - self.current_combatant.y)
        spell_range_tiles = spell.range_ft // 5 if spell.range_ft > 0 else 0
        
        # Range 0 is self-only: target must be caster
        if spell.range_ft == 0:
            if target_combatant != self.current_combatant:
                self.log.append("Essa magia só pode ser lançada em você mesmo.")
                return
        elif distance > spell_range_tiles:
            self.log.append(f"Alvo fora do alcance da magia ({distance} tiles > {spell_range_tiles} tiles).")
            return
        
        options = {}
        if spell is SPELL_LIBRARY["dragons_breath"]:
            if self.breath_damage_type not in spell.DAMAGE_TYPES:
                self.log.append("Escolha o tipo de dano de Dragon's Breath.")
                return
            options["damage_type"] = self.breath_damage_type
        previous_breath = player.active_effects.get("dragons_breath")
        if scroll is not None:
            try:
                result_msg = scroll.use(player, target, spell, **options)
            except (TypeError, ValueError) as exc:
                self.log.append(f"Falha ao usar {scroll.name}: {exc}")
                return
            success = True
            player.remove_item(scroll)
        else:
            success, result_msg = player.cast_spell(spell, target, **options)
        if success:
            if (previous_breath is not None
                    and player.active_effects.get("dragons_breath") is previous_breath):
                player.remove_temporary_effect("dragons_breath")
            self._end_invisibility(player)
            self.log.append(f"{player.name} lança {spell.name}: {result_msg}")
            self.current_combatant.has_acted = True
            self.spell_selection_active = False
            self.selected_spell = None
            self.breath_damage_type = None
            self._spell_area_preview.clear()
        else:
            self.log.append(f"Falha ao lançar {spell.name}: {result_msg}")

    def spell_area_cells(self, spell, target_x, target_y):
        """Return grid cells affected by a cone or sphere area spell."""
        caster = self.current_combatant
        radius_tiles = spell.area_size_ft // FEET_PER_TILE

        if spell.area_shape == "sphere":
            return {
                (x, y)
                for y in range(
                    max(0, target_y - radius_tiles),
                    min(self.tilemap.rows, target_y + radius_tiles + 1),
                )
                for x in range(
                    max(0, target_x - radius_tiles),
                    min(self.tilemap.cols, target_x + radius_tiles + 1),
                )
                if (x - target_x) ** 2 + (y - target_y) ** 2
                <= radius_tiles ** 2
            }

        dx = target_x - caster.x
        dy = target_y - caster.y
        if dx == 0 and dy == 0:
            return set()
        if abs(dx) >= abs(dy):
            forward_x, forward_y = 1 if dx > 0 else -1, 0
        else:
            forward_x, forward_y = 0, 1 if dy > 0 else -1

        if spell.area_shape == "line":
            return {
                (
                    caster.x + forward_x * distance,
                    caster.y + forward_y * distance,
                )
                for distance in range(1, radius_tiles + 1)
                if self.tilemap.in_bounds(
                    caster.x + forward_x * distance,
                    caster.y + forward_y * distance,
                )
            }

        cells = set()
        for distance in range(1, radius_tiles + 1):
            for lateral in range(-distance, distance + 1):
                if forward_x:
                    x = caster.x + forward_x * distance
                    y = caster.y + lateral
                else:
                    x = caster.x + lateral
                    y = caster.y + forward_y * distance
                if self.tilemap.in_bounds(x, y):
                    cells.add((x, y))
        return cells

    def _cast_spell_in_area(self, spell, target_x, target_y):
        """Validate and cast an area spell centered on or aimed at a cell."""
        player = self.current_combatant.entity
        caster = self.current_combatant
        target_distance_tiles = abs(target_x - caster.x) + abs(target_y - caster.y)
        range_tiles = spell.range_ft // FEET_PER_TILE
        if (
            spell.area_shape != "cone"
            and spell.area_shape != "line"
            and spell.range_ft > 0
            and target_distance_tiles > range_tiles
        ):
            return (
                f"Alvo fora do alcance da magia "
                f"({target_distance_tiles * FEET_PER_TILE} ft > "
                f"{spell.range_ft} ft)."
            )

        cells = self.spell_area_cells(spell, target_x, target_y)
        if not cells:
            return "Escolha uma direção válida para o cone."
        if not self._can_cast_selected_spell(spell):
            return None

        targets = [
            combatant.entity
            for combatant in self.combatants
            if combatant.entity.is_alive()
            and (combatant.x, combatant.y) in cells
        ]
        previous_breath = player.active_effects.get("dragons_breath")
        scroll = self._find_scroll_for_spell(spell)
        if scroll is not None:
            try:
                result_msg = scroll.use(player, targets, spell)
            except (TypeError, ValueError) as exc:
                self.log.append(f"Falha ao usar {scroll.name}: {exc}")
                return None
            player.remove_item(scroll)
            success = True
        else:
            success, result_msg = player.cast_spell(spell, targets)
        if success:
            if (previous_breath is not None
                    and player.active_effects.get("dragons_breath") is previous_breath):
                player.remove_temporary_effect("dragons_breath")
            self._end_invisibility(player)
            self.log.append(f"{player.name} lança {spell.name}: {result_msg}")
            self.current_combatant.has_acted = True
            self.spell_selection_active = False
            self.selected_spell = None
            self._spell_area_preview.clear()
        else:
            self.log.append(f"Falha ao lançar {spell.name}: {result_msg}")
        return None

    def _exhale_dragons_breath(self, target_x, target_y):
        source = self.current_combatant.entity
        if (self.current_combatant.has_acted
                or not source.has_temporary_effect("dragons_breath")):
            self.log.append("O sopro não está disponível.")
            self.breath_aiming = False
            self._spell_area_preview.clear()
            return
        cells = self.spell_area_cells(self.breath_area, target_x, target_y)
        if not cells:
            self.log.append("Escolha uma direção válida para o cone.")
            return
        targets = [
            c.entity for c in self.combatants
            if c.entity.is_alive() and (c.x, c.y) in cells
        ]
        result = SPELL_LIBRARY["dragons_breath"].exhale(source, targets)
        self._end_invisibility(source)
        self.log.append(f"{source.name} exala: {result}")
        self.current_combatant.has_acted = True
        self.breath_aiming = False
        self._spell_area_preview.clear()

    def _can_cast_selected_spell(self, spell):
        player = self.current_combatant.entity
        if not self._validate_spell_materials(spell):
            return False
        scroll = self._find_scroll_for_spell(spell)
        if scroll is not None:
            if self._has_adjacent_enemy():
                self.log.append("Você não pode usar um pergaminho com inimigos adjacentes.")
                return False
        elif spell.level == 0:
            if spell not in player.known_spells:
                self.log.append("Você não conhece essa magia!")
                return False
        elif not player.can_cast_spell(spell):
            self.log.append("Não é possível lançar essa magia!")
            return False
        return True

    def _cancel_spell_selection(self):
        """Cancel spell selection mode"""
        self.spell_selection_active = False
        self.selected_spell = None
        self.spell_buttons = []
        self.breath_choosing_type = False
        self.breath_damage_type = None
        self._spell_area_preview.clear()

    @staticmethod
    def _end_invisibility(entity):
        if not entity.conditions & Condition.INVISIBLE:
            return
        for name, effect in tuple(entity.active_effects.items()):
            if not effect["added_conditions"] & Condition.INVISIBLE:
                continue
            effect["added_conditions"] &= ~Condition.INVISIBLE
            if (not effect["added_conditions"] and not effect["modifiers"]
                    and not effect["tags"] and not effect["temporary_hp_granted"]):
                entity.remove_temporary_effect(name)
        entity.remove_condition(Condition.INVISIBLE)

    def _draw_zones_of_control(self):
        zone_surface = pygame.Surface(
            (self.tile_size, self.tile_size), pygame.SRCALPHA)
        for combatant in self.combatants:
            if not combatant.entity.is_alive():
                continue
            color = (80, 150, 255) if combatant.is_player else (255, 90, 90)
            zone_surface.fill((*color, 35))
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                x, y = combatant.x + dx, combatant.y + dy
                if not self.tilemap.in_bounds(x, y):
                    continue
                rect = pygame.Rect(
                    self.offset_x + x * self.tile_size,
                    self.offset_y + y * self.tile_size,
                    self.tile_size,
                    self.tile_size,
                )
                self.window.blit(zone_surface, rect)
                pygame.draw.rect(self.window, color, rect, 2)

    def _wrap_log_message(self, message, max_width):
        lines = []
        for paragraph in message.split("\n"):
            line = ""
            words = paragraph.split()
            for word in words:
                candidate = f"{line} {word}" if line else word
                if self.small_font.size(candidate)[0] <= max_width:
                    line = candidate
                    continue
                if line:
                    if line or not words:
                        lines.append(line)
                    line = ""
                while word and self.small_font.size(word)[0] > max_width:
                    length = 1
                    while (length < len(word)
                           and self.small_font.size(word[:length + 1])[0] <= max_width):
                        length += 1
                    lines.append(word[:length])
                    word = word[length:]
                line = word
            lines.append(line)
        return lines

    def _draw_combat_log(self, log_rect):
        pygame.draw.rect(self.window, (20, 20, 30), log_rect)
        pygame.draw.rect(self.window, GOLD, log_rect, 2)

        line_height = 22
        available_height = log_rect.height - 20
        line_count = max(
            0, (available_height - self.small_font.get_height()) // line_height + 1
        )
        lines = []
        for message in reversed(self.log):
            if len(lines) >= line_count:
                break
            lines[0:0] = self._wrap_log_message(message, log_rect.width - 20)
        if line_count:
            for index, line in enumerate(lines[-line_count:]):
                text = self.small_font.render(line, True, TEXT)
                self.window.blit(
                    text, (log_rect.x + 10, log_rect.y + 10 + index * line_height))

    def draw(self):
        self.window.blit(self.background, (0, 0))
        
        # Desenha o mapa
        self.tilemap.draw(self.window, -self.offset_x, -self.offset_y)
        
        # Desenha a grade
        for x in range(self.tilemap.cols + 1):
            sx = self.offset_x + x * self.tile_size
            pygame.draw.line(self.window, (60,60,60), (sx, self.offset_y), (sx, self.offset_y + self.tilemap.rows * self.tile_size))
        for y in range(self.tilemap.rows + 1):
            sy = self.offset_y + y * self.tile_size
            pygame.draw.line(self.window, (60,60,60), (self.offset_x, sy), (self.offset_x + self.tilemap.cols * self.tile_size, sy))

        if self.state == "player_turn":
            reachable_surface = pygame.Surface(
                (self.tile_size, self.tile_size), pygame.SRCALPHA)
            reachable_surface.fill((70, 220, 130, 75))
            for x, y in self._get_reachable_paths(self.current_combatant):
                rect = pygame.Rect(
                    self.offset_x + x * self.tile_size,
                    self.offset_y + y * self.tile_size,
                    self.tile_size,
                    self.tile_size,
                )
                self.window.blit(reachable_surface, rect)

        self._draw_zones_of_control()

        if self._spell_area_preview:
            area = pygame.Surface(
                (self.tile_size, self.tile_size), pygame.SRCALPHA)
            area.fill((255, 90, 30, 70))
            for x, y in self._spell_area_preview:
                rect = pygame.Rect(
                    self.offset_x + x * self.tile_size,
                    self.offset_y + y * self.tile_size,
                    self.tile_size,
                    self.tile_size,
                )
                self.window.blit(area, rect)
                pygame.draw.rect(self.window, (255, 110, 50), rect, 1)

        # Hover
        if self.hover_cell and self.state == "player_turn":
            hx, hy = self.hover_cell
            rect = pygame.Rect(self.offset_x + hx * self.tile_size, self.offset_y + hy * self.tile_size, self.tile_size, self.tile_size)
            pygame.draw.rect(self.window, (255, 255, 255), rect, 2)

        # Desenha combatentes
        for c in self.combatants:
            if c.entity.conditions & Condition.INVISIBLE:
                continue
            if c.is_player:
                if c.entity.is_dead:
                    # Desenha o ícone do herói morto no tile onde ele morreu
                    sx = self.offset_x + round(c.x * self.tile_size)
                    sy = self.offset_y + round(c.y * self.tile_size)
                    if self.dead_hero_icon:
                        self.window.blit(self.dead_hero_icon, (sx, sy))
                    else:
                        # Fallback: desenha um X vermelho
                        pygame.draw.line(self.window, (255, 0, 0), (sx, sy), (sx + self.tile_size, sy + self.tile_size), 3)
                        pygame.draw.line(self.window, (255, 0, 0), (sx + self.tile_size, sy), (sx, sy + self.tile_size), 3)
                    continue
                if not c.entity.is_alive():
                    # desenhar jogador incapacitado (funcionalidade futura)
                    # Desenha o ícone do herói caído no tile onde ele caiu
                    sx = self.offset_x + round(c.x * self.tile_size)
                    sy = self.offset_y + round(c.y * self.tile_size)
                    if self.critical_hero_icon:
                        self.window.blit(self.critical_hero_icon, (sx, sy))
                    else:
                        # Fallback: desenha um X vermelho
                        pygame.draw.line(self.window, (255, 0, 0), (sx, sy), (sx + self.tile_size, sy + self.tile_size), 3)
                        pygame.draw.line(self.window, (255, 0, 0), (sx + self.tile_size, sy), (sx, sy + self.tile_size), 3)
                    continue
            else:
                if not c.entity.is_alive():
                    # desenhar inimigo incapacitado (funcionalidade futura)
                    continue

            draw_x, draw_y = c.x, c.y
            if self._movement_animation and self._movement_animation[0] is c:
                _, start, end, progress = self._movement_animation
                draw_x = start[0] + (end[0] - start[0]) * progress
                draw_y = start[1] + (end[1] - start[1]) * progress

            sx = self.offset_x + round(draw_x * self.tile_size)
            sy = self.offset_y + round(draw_y * self.tile_size)
            
            if c.sprite:
                margin = (self.tile_size - c.sprite.get_width()) // 2
                self.window.blit(c.sprite, (sx + margin, sy + margin))
            else:
                color = (80, 160, 255) if c.is_player else (220, 80, 80)
                pygame.draw.rect(self.window, color, (sx, sy, self.tile_size, self.tile_size))
                letter = self.font.render(c.entity.name[0].upper(), True, (255, 255, 255))
                # Centraliza a letra também
                lx = sx + (self.tile_size - letter.get_width()) // 2
                ly = sy + (self.tile_size - letter.get_height()) // 2
                self.window.blit(letter, (lx, ly))
            
            # Borda indicando quem é o atual
            if c == self.current_combatant:
                pygame.draw.rect(self.window, (255, 255, 0), (sx, sy, self.tile_size, self.tile_size), 3)
            
            # Barra de vida
            hp_ratio = max(0, c.entity.current_hp / c.entity.max_hp)
            pygame.draw.rect(self.window, (200, 0, 0), (sx, sy + self.tile_size - 6, self.tile_size, 6))
            pygame.draw.rect(self.window, (0, 200, 0), (sx, sy + self.tile_size - 6, int(self.tile_size * hp_ratio), 6))

        # HUD Superior
        pygame.draw.rect(self.window, (20, 20, 30), (0, 0, self.screen_w, 60))
        hud_text = f"Rodada {self.round} | Turno: {self.current_combatant.entity.name} | Fase: {self.state}"
        if self.state == "player_turn":
            hud_text += f" | Movimento restante: {self.current_combatant.move_left} células"
        if self.current_combatant.is_player and self.current_combatant.entity.dying:
            extra=(f" | Death saves:{self.current_combatant.entity.death_successes}/{self.current_combatant.entity.death_failures}")
            hud_text += extra
        text = self.font.render(hud_text, True, GOLD)
        self.window.blit(text, (20, 20))

        # Scroll hint
        hint = self.small_font.render("Setas: rolar mapa", True, (150, 150, 160))
        self.window.blit(hint, (self.screen_w - 140, 30))

        # Botão Terminar Turno
        if self.state == "player_turn":
            self.breath_action_button = None
            pygame.draw.rect(self.window, BUTTON, self.end_turn_button, border_radius=6)
            pygame.draw.rect(self.window, GOLD, self.end_turn_button, 2, border_radius=6)
            btn_text = self.small_font.render("Terminar Turno (Espaço)", True, TEXT)
            self.window.blit(btn_text, btn_text.get_rect(center=self.end_turn_button.center))

            if (self.current_combatant.entity.has_temporary_effect("dragons_breath")
                    and not self.current_combatant.has_acted):
                self.breath_action_button = pygame.Rect(
                    self.log_x + 155, self.screen_h - 60, 125, 40)
                pygame.draw.rect(
                    self.window, BUTTON, self.breath_action_button, border_radius=6)
                pygame.draw.rect(
                    self.window, GOLD, self.breath_action_button, 2, border_radius=6)
                btn_text = self.small_font.render("Exalar sopro", True, TEXT)
                self.window.blit(
                    btn_text, btn_text.get_rect(center=self.breath_action_button.center))
            
            # Spell button
            if self.current_combatant.entity.prepared_spells:
                self.spell_button = pygame.Rect(
                    self.log_x, self.screen_h - 110, 150, 40)
                btn_color = BUTTON if not self.current_combatant.has_acted else BUTTON_DISABLED
                pygame.draw.rect(self.window, btn_color, self.spell_button, border_radius=6)
                pygame.draw.rect(self.window, GOLD, self.spell_button, 2, border_radius=6)
                btn_text = self.small_font.render("Magia (S)", True, TEXT)
                self.window.blit(btn_text, btn_text.get_rect(center=self.spell_button.center))

        # Log de Combate
        log_rect = pygame.Rect(self.log_x, 70, LOG_WIDTH, self.screen_h - 150)
        self._draw_combat_log(log_rect)

        # Desenha o seletor de magias sobre o log, sem cobrir o mapa de combate.
        if self.spell_selection_active:
            overlay = pygame.Surface(log_rect.size, pygame.SRCALPHA)
            overlay.fill((30, 30, 40, 235))
            self.window.blit(overlay, log_rect)

            title_text = (
                "Escolha o tipo de dano:" if self.breath_choosing_type
                else "Selecione uma Magia:"
            )
            title = self.small_font.render(title_text, True, GOLD)
            self.window.blit(title, (log_rect.x + 10, log_rect.y + 8))

            for damage_type, button_rect in (
                    self.breath_type_buttons if self.breath_choosing_type else ()):
                labels = {
                    "acid": "Ácido", "cold": "Frio", "fire": "Fogo",
                    "lightning": "Elétrico", "poison": "Veneno",
                }
                pygame.draw.rect(self.window, BUTTON, button_rect, border_radius=4)
                pygame.draw.rect(self.window, GOLD, button_rect, 2, border_radius=4)
                text = self.small_font.render(labels[damage_type], True, TEXT)
                self.window.blit(text, text.get_rect(center=button_rect.center))

            for spell, button_rect in (
                    () if self.breath_choosing_type else self.spell_buttons):
                slot_text = (
                    "cantrip"
                    if spell.level == 0
                    else f"slot {self.current_combatant.entity.spell_slots.get(spell.level, 0)}"
                )
                btn_color = (
                    BUTTON
                    if not self.selected_spell or self.selected_spell != spell
                    else (100, 150, 255)
                )
                pygame.draw.rect(
                    self.window, btn_color, button_rect, border_radius=4)
                pygame.draw.rect(
                    self.window, GOLD, button_rect, 2, border_radius=4)
                spell_text = self.small_font.render(
                    f"{spell.name} ({slot_text})", True, TEXT)
                self.window.blit(
                    spell_text, spell_text.get_rect(center=button_rect.center))

            instruction = (
                "ESC para cancelar"
                if not self.selected_spell
                else "Escolha um alvo (ESC voltar)"
            )
            color = (150, 150, 150) if not self.selected_spell else (150, 200, 150)
            instr = self.small_font.render(instruction, True, color)
            self.window.blit(
                instr, (log_rect.x + 10, log_rect.bottom - 25))

        # Tela de Fim
        if self.state in ("victory", "defeat"):
            overlay = pygame.Surface((self.screen_w, self.screen_h), pygame.SRCALPHA)
            overlay.fill((0, 0, 0, 180))
            self.window.blit(overlay, (0, 0))
            msg = "VITÓRIA!" if self.state == "victory" else "GAME OVER"
            color = (0, 255, 0) if self.state == "victory" else (255, 0, 0)
            text = self.title_font.render(msg, True, color)
            self.window.blit(text, (self.screen_w // 2 - text.get_width() // 2, self.screen_h // 2 - 50))
            
            if self.state == "victory":
                sub = self.font.render("Clique para voltar ao diálogo", True, TEXT)
            else:
                sub = self.font.render("Clique para encerrar o jogo", True, TEXT)
            self.window.blit(sub, (self.screen_w // 2 - sub.get_width() // 2, self.screen_h // 2 + 20))

        if self.pending_divine_smite_target is not None:
            overlay = pygame.Surface(
                (self.screen_w, self.screen_h), pygame.SRCALPHA)
            overlay.fill((0, 0, 0, 150))
            self.window.blit(overlay, (0, 0))
            pygame.draw.rect(
                self.window, (30, 24, 20), self.divine_smite_prompt_rect,
                border_radius=8)
            pygame.draw.rect(
                self.window, GOLD, self.divine_smite_prompt_rect, 2,
                border_radius=8)
            prompt = self.font.render(
                f"Acerto em {self.pending_divine_smite_target.entity.name}. "
                "Lançar Divine Smite?",
                True,
                TEXT,
            )
            self.window.blit(
                prompt,
                prompt.get_rect(center=(
                    self.divine_smite_prompt_rect.centerx,
                    self.divine_smite_prompt_rect.y + 55,
                )),
            )
            for rect, label in (
                (self.divine_smite_yes_button, "Lançar"),
                (self.divine_smite_no_button, "Não lançar"),
            ):
                pygame.draw.rect(
                    self.window, BUTTON, rect, border_radius=6)
                pygame.draw.rect(
                    self.window, GOLD, rect, 2, border_radius=6)
                text = self.small_font.render(label, True, TEXT)
                self.window.blit(text, text.get_rect(center=rect.center))

    def run(self, ctx):
        """Run combat and request the appropriate screen on defeat or quit."""
        # Enable key repeat so holding an arrow scrolls continuously.
        # 300ms initial delay, 80ms repeat interval.
        pygame.key.set_repeat(300, 80)
        clock = pygame.time.Clock()
        running = True
        while running:
            if self.result == "defeat":
                break
            self.draw()
            pygame.display.flip()
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.result = "quit"
                    running = False
                    break
                res = self.handle_event(event)
                if res == "exit" or self.result == "defeat":
                    running = False
                    break
            clock.tick(60)
        pygame.key.set_repeat(0)  # disable key repeat after combat
        if self.result == "defeat":
            from main import GameOverScreen
            from screens import Transition
            ctx.manager.request_transition(Transition.reset(GameOverScreen(ctx)))
        elif self.result == "quit":
            from screens import Transition
            ctx.manager.request_transition(Transition.quit())
        return self.result