# Dead Hero Icon Feature

## Overview
Added visual indication of dead player characters during combat. When a hero dies, their Dead Hero icon is displayed on the tile where they fell.

## Implementation Details

### Files Modified
- **combat.py**: Added dead hero icon rendering

### Key Changes

#### 1. Icon Loading (Lines 84-88)
In the `Combat.__init__()` method, the Dead Hero icon is loaded and scaled to match the tile size:

```python
# Carrega ícone de herói morto
try:
    self.dead_hero_icon = pygame.image.load(Path("Resources/Portraits/Heroes/Dead_Hero.png"))
    self.dead_hero_icon = pygame.transform.scale(self.dead_hero_icon, (self.tile_size, self.tile_size))
except (pygame.error, FileNotFoundError):
    self.dead_hero_icon = None
```

**Key points:**
- Uses try/except to handle missing or corrupted images gracefully
- Scales icon to tile_size (96x96 pixels) for proper rendering
- Stores as None if loading fails (fallback to X display)

#### 2. Dead Hero Icon Rendering (Lines 695-707)
In the `draw()` method, after line 685, dead heroes display their icon:

```python
if c.entity.is_dead:
    # Desenha o ícone do herói morto no tile onde ele morreu
    sx = GRID_OFFSET_X + round(c.x * self.tile_size)
    sy = GRID_OFFSET_Y + round(c.y * self.tile_size)
    if self.dead_hero_icon:
        self.window.blit(self.dead_hero_icon, (sx, sy))
    else:
        # Fallback: desenha um X vermelho
        pygame.draw.line(self.window, (255, 0, 0), (sx, sy), (sx + self.tile_size, sy + self.tile_size), 3)
        pygame.draw.line(self.window, (255, 0, 0), (sx + self.tile_size, sy), (sx, sy + self.tile_size), 3)
    continue
```

**Key points:**
- Checks `c.entity.is_dead` property (uses DEAD condition flag)
- Renders at the exact position where the character died (c.x, c.y)
- Provides fallback X indicator if image loading fails
- Uses `continue` to skip normal character rendering (no duplicate drawing)

### Visual Behavior

**When a hero dies:**
1. Their character portrait disappears
2. The Dead Hero icon appears on the tile where they fell
3. The tile allows passage (no collision) - other characters/monsters can share the space
4. The icon persists until combat ends or the character is somehow revived

**Fallback behavior:**
- If Dead_Hero.png cannot be loaded, a red X is drawn instead
- This ensures visual indication even if resources are missing

### Technical Notes

- The dead hero icon is NOT a collision obstacle (it's purely visual)
- The tile coordinates (c.x, c.y) remain fixed - no animation
- Icon is rendered at standard grid position with GRID_OFFSET applied
- Icon placement uses the same coordinate system as live characters

### Resource Used
- **Path**: `Resources/Portraits/Heroes/Dead_Hero.png`
- **Size**: Automatically scaled to tile_size (96x96 pixels)
- **Format**: PNG with transparency (recommended)

### Future Enhancements
- Add semi-transparent effect to dead icon
- Add animation (pulse, fade) for visual feedback
- Add tooltip showing cause of death
- Add revival spell interaction with dead hero markers
