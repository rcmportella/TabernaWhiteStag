"""Hotspot Editor — a standalone pygame tool for marking clickable hotspots
on a game map image and exporting them as JSON or Python code.

Usage:
    python hotspot_editor.py [image_file]

If no image file is given as an argument, a file dialog opens.

Controls:
    Click + drag on image    Draw a new hotspot rectangle
    Type label + tag          Fill in the fields that appear
    Enter                     Confirm the hotspot
    Escape                    Cancel drawing / deselect
    Click a hotspot           Select it for editing
    Delete / Backspace        Delete the selected hotspot
    F2                        Save hotspots to JSON file
    F3                        Load hotspots from JSON file
    F4                        Export as Python code (.py file)
    F5                        Copy Python code to clipboard
    Tab                       Move between label and tag fields
"""

from __future__ import annotations

import json
import os
import sys
import tkinter as tk
from tkinter import filedialog
from pathlib import Path
from textwrap import dedent

import pygame

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
WIDTH, HEIGHT = 1280, 800
SIDEBAR_W = 340
CANVAS_W = WIDTH - SIDEBAR_W

BG_COLOR = (24, 24, 28)
SIDEBAR_BG = (32, 32, 38)
PANEL_BG = (40, 40, 48)
TEXT_COLOR = (220, 220, 225)
DIM_TEXT = (140, 140, 150)
GOLD = (240, 200, 80)
ACCENT = (100, 180, 255)
DANGER = (230, 90, 90)
RECT_COLORS = [
    (240, 180, 60), (230, 90, 90), (90, 200, 120), (100, 160, 240),
    (180, 120, 240), (240, 120, 180), (120, 220, 200), (250, 150, 60),
]


# ---------------------------------------------------------------------------
# Hotspot data model
# ---------------------------------------------------------------------------
class Hotspot:
    __slots__ = ("id", "label", "tag", "x", "y", "w", "h")

    def __init__(self, x, y, w, h, label="", tag="", id=None):
        self.id = id or str(id_counter())
        self.label = label
        self.tag = tag
        self.x = x
        self.y = y
        self.w = w
        self.h = h

    def to_dict(self):
        d = {"label": self.label, "rect": [self.x, self.y, self.w, self.h]}
        if self.tag:
            d["tag"] = self.tag
        return d

    @classmethod
    def from_dict(cls, d):
        rect = d["rect"]
        return cls(rect[0], rect[1], rect[2], rect[3],
                   label=d.get("label", ""), tag=d.get("tag", ""))


_id_counter = 0
def id_counter():
    global _id_counter
    _id_counter += 1
    return _id_counter


# ---------------------------------------------------------------------------
# Text input field (simple pygame text entry)
# ---------------------------------------------------------------------------
class TextInput:
    def __init__(self, x, y, w, label="", placeholder=""):
        self.rect = pygame.Rect(x, y, w, 30)
        self.label = label
        self.placeholder = placeholder
        self.text = ""
        self.focused = False
        self.cursor_blink = 0

    def set_text(self, text):
        self.text = text

    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.focused = self.rect.collidepoint(event.pos)
        elif event.type == pygame.KEYDOWN and self.focused:
            if event.key == pygame.K_BACKSPACE:
                self.text = self.text[:-1]
            elif event.key == pygame.K_TAB:
                return "tab"
            elif event.key == pygame.K_RETURN:
                return "enter"
            elif event.key == pygame.K_ESCAPE:
                return "escape"
            elif event.unicode and event.unicode.isprintable():
                self.text += event.unicode
        return None

    def update(self, dt):
        self.cursor_blink = (self.cursor_blink + dt) % 1.0

    def draw(self, screen, font):
        # Label
        if self.label:
            label_surf = font.render(self.label, True, DIM_TEXT)
            screen.blit(label_surf, (self.rect.x, self.rect.y - 18))
        # Field background
        color = ACCENT if self.focused else (60, 60, 68)
        pygame.draw.rect(screen, PANEL_BG, self.rect, border_radius=4)
        pygame.draw.rect(screen, color, self.rect, 2, border_radius=4)
        # Text or placeholder
        display = self.text if self.text else self.placeholder
        text_color = TEXT_COLOR if self.text else DIM_TEXT
        text_surf = font.render(display, True, text_color)
        screen.blit(text_surf, (self.rect.x + 8, self.rect.y + 6))
        # Cursor
        if self.focused and self.cursor_blink < 0.5:
            cx = self.rect.x + 8 + font.size(self.text)[0]
            pygame.draw.line(screen, TEXT_COLOR, (cx, self.rect.y + 6),
                             (cx, self.rect.bottom - 6), 1)


# ---------------------------------------------------------------------------
# File dialog helpers (using tkinter, which is built into Python)
# ---------------------------------------------------------------------------
def pick_image_file():
    root = tk.Tk()
    root.withdraw()
    path = filedialog.askopenfilename(
        title="Select a map image",
        filetypes=[("Image files", "*.png *.jpg *.jpeg *.bmp *.gif *.tga"),
                   ("All files", "*.*")],
    )
    root.destroy()
    return path if path else None


def save_dialog(title, default_ext, filetypes):
    root = tk.Tk()
    root.withdraw()
    path = filedialog.asksaveasfilename(
        title=title,
        defaultextension=default_ext,
        filetypes=filetypes,
    )
    root.destroy()
    return path if path else None


def open_dialog(title, filetypes):
    root = tk.Tk()
    root.withdraw()
    path = filedialog.askopenfilename(title=title, filetypes=filetypes)
    root.destroy()
    return path if path else None


# ---------------------------------------------------------------------------
# Export generators
# ---------------------------------------------------------------------------
def export_json(hotspots, map_w, map_h):
    data = {
        "map_size": [map_w, map_h],
        "hotspots": [h.to_dict() for h in hotspots],
    }
    return json.dumps(data, indent=2, ensure_ascii=False)


def export_python(hotspots):
    lines = []
    for h in hotspots:
        label = h.label.replace('"', '\\"')
        if h.tag:
            lines.append(
                f'        Hotspot("{label}", pygame.Rect({h.x}, {h.y}, {h.w}, {h.h}),\n'
                f'                on_click=_to("{h.tag}")),'
            )
        else:
            lines.append(
                f'        Hotspot("{label}", pygame.Rect({h.x}, {h.y}, {h.w}, {h.h}),\n'
                f'                message="{label}: disponível futuramente."),'
            )
    body = "\n".join(lines)
    return dedent(f"""\
        from guluvia import Hotspot, _to
        import pygame

        HOTSPOTS = [
        {body}
        ]
        """)


def copy_to_clipboard(text):
    try:
        import subprocess
        process = subprocess.Popen(["xclip", "-selection", "clipboard"],
                                   stdin=subprocess.PIPE)
        process.communicate(text.encode())
        if process.returncode == 0:
            return True
    except Exception:
        pass
    try:
        import subprocess
        process = subprocess.Popen(["xsel", "--clipboard", "--input"],
                                   stdin=subprocess.PIPE)
        process.communicate(text.encode())
        if process.returncode == 0:
            return True
    except Exception:
        pass
    return False


# ---------------------------------------------------------------------------
# Main application
# ---------------------------------------------------------------------------
class HotspotEditor:
    def __init__(self, image_path=None):
        os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
        pygame.init()
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.RESIZABLE)
        pygame.display.set_caption("Hotspot Editor")
        self.clock = pygame.time.Clock()
        self.font = pygame.font.Font(None, 24)
        self.small_font = pygame.font.Font(None, 20)
        self.title_font = pygame.font.Font(None, 28)
        self.tiny_font = pygame.font.Font(None, 18)

        self.image_path = image_path
        self.image = None
        self.image_surf = None
        self.image_rect = pygame.Rect(0, 0, 0, 0)
        self.map_w = 0
        self.map_h = 0

        self.hotspots: list[Hotspot] = []
        self.selected_id = None
        self.drawing = None  # (start_x, start_y, end_x, end_y) in image coords
        self.pending = None  # Hotspot being labeled
        self.message = ""
        self.message_timer = 0

        # Text inputs for pending hotspot
        self.label_input = TextInput(SIDEBAR_W + 20, HEIGHT - 140, 280,
                                     label="Label", placeholder="e.g. Taverna")
        self.tag_input = TextInput(SIDEBAR_W + 20, HEIGHT - 80, 280,
                                   label="Tag (navigation target)",
                                   placeholder="e.g. tavern")
        self.inputs = [self.label_input, self.tag_input]
        self.active_input = 0

        if image_path:
            self.load_image(image_path)

    def load_image(self, path):
        try:
            self.image = pygame.image.load(path).convert()
            self.image_path = path
            self.map_w = self.image.get_width()
            self.map_h = self.image.get_height()
            self.image_surf = self.image
            self.fit_image()
            self.flash(f"Loaded: {Path(path).name} ({self.map_w}x{self.map_h})")
        except Exception as e:
            self.flash(f"Error loading image: {e}", error=True)

    def fit_image(self):
        if not self.image:
            return
        avail_w = CANVAS_W - 40
        avail_h = HEIGHT - 40
        scale = min(avail_w / self.map_w, avail_h / self.map_h, 1.0)
        w = int(self.map_w * scale)
        h = int(self.map_h * scale)
        self.image_surf = pygame.transform.smoothscale(self.image, (w, h))
        self.image_rect = self.image_surf.get_rect()
        self.image_rect.center = (CANVAS_W // 2, HEIGHT // 2)

    def screen_to_image(self, pos):
        """Convert screen pixel to image-native coordinates."""
        if not self.image_rect.collidepoint(pos):
            return None
        fx = (pos[0] - self.image_rect.x) / self.image_rect.width
        fy = (pos[1] - self.image_rect.y) / self.image_rect.height
        return (int(fx * self.map_w), int(fy * self.map_h))

    def image_to_screen_rect(self, x, y, w, h):
        """Convert image-native rect to screen rect."""
        sx = self.image_rect.x + (x / self.map_w) * self.image_rect.width
        sy = self.image_rect.y + (y / self.map_h) * self.image_rect.height
        sw = (w / self.map_w) * self.image_rect.width
        sh = (h / self.map_h) * self.image_rect.height
        return pygame.Rect(int(sx), int(sy), int(sw), int(sh))

    def flash(self, msg, error=False):
        self.message = msg
        self.message_timer = 3.0

    # --- drawing ---------------------------------------------------------
    def draw(self):
        self.screen.fill(BG_COLOR)

        # Canvas area
        if self.image_surf:
            self.screen.blit(self.image_surf, self.image_rect)
            pygame.draw.rect(self.screen, (80, 80, 80), self.image_rect, 1)

            # Draw existing hotspots
            for i, h in enumerate(self.hotspots):
                rect = self.image_to_screen_rect(h.x, h.y, h.w, h.h)
                color = RECT_COLORS[i % len(RECT_COLORS)]
                selected = h.id == self.selected_id
                alpha = 80 if selected else 30
                overlay = pygame.Surface(rect.size, pygame.SRCALPHA)
                overlay.fill((*color, alpha))
                self.screen.blit(overlay, rect)
                pygame.draw.rect(self.screen, color, rect, 2 if not selected else 3)

                # Label above the rect
                label = h.label or "(unlabeled)"
                label_surf = self.small_font.render(label, True, color)
                bg = pygame.Rect(rect.x, rect.y - 20, label_surf.get_width() + 8, 20)
                pygame.draw.rect(self.screen, color, bg)
                self.screen.blit(label_surf, (rect.x + 4, rect.y - 18))

                # Dimensions inside
                dim_surf = self.tiny_font.render(f"{h.w}x{h.h}", True, color)
                self.screen.blit(dim_surf, (rect.x + 4, rect.y + 4))

            # Draw in-progress rectangle
            if self.drawing:
                x = min(self.drawing[0], self.drawing[2])
                y = min(self.drawing[1], self.drawing[3])
                w = abs(self.drawing[2] - self.drawing[0])
                h = abs(self.drawing[3] - self.drawing[1])
                rect = self.image_to_screen_rect(x, y, w, h)
                pygame.draw.rect(self.screen, GOLD, rect, 2)
                overlay = pygame.Surface(rect.size, pygame.SRCALPHA)
                overlay.fill((*GOLD, 30))
                self.screen.blit(overlay, rect)
                dim_surf = self.small_font.render(f"{w}x{h}", True, GOLD)
                self.screen.blit(dim_surf, (rect.x + 4, rect.y - 18))
        else:
            # No image loaded
            prompt = self.title_font.render("No image loaded", True, DIM_TEXT)
            self.screen.blit(prompt, (CANVAS_W // 2 - prompt.get_width() // 2,
                                       HEIGHT // 2 - 20))
            hint = self.small_font.render("Press O to open an image file", True, DIM_TEXT)
            self.screen.blit(hint, (CANVAS_W // 2 - hint.get_width() // 2,
                                     HEIGHT // 2 + 10))

        # Sidebar
        self.draw_sidebar()

        # Pending hotspot editor
        if self.pending:
            self.draw_pending_editor()

        # Message bar
        if self.message and self.message_timer > 0:
            color = DANGER if "Error" in self.message else GOLD
            msg_surf = self.small_font.render(self.message, True, color)
            bg = pygame.Rect(10, HEIGHT - 30, msg_surf.get_width() + 12, 24)
            pygame.draw.rect(self.screen, (20, 20, 24), bg)
            pygame.draw.rect(self.screen, color, bg, 1)
            self.screen.blit(msg_surf, (16, HEIGHT - 26))

        pygame.display.flip()

    def draw_sidebar(self):
        sidebar_rect = pygame.Rect(CANVAS_W, 0, SIDEBAR_W, HEIGHT)
        pygame.draw.rect(self.screen, SIDEBAR_BG, sidebar_rect)
        pygame.draw.line(self.screen, (60, 60, 60), (CANVAS_W, 0), (CANVAS_W, HEIGHT), 1)

        x = CANVAS_W + 16
        y = 16

        # Title
        title = self.title_font.render("Hotspot Editor", True, GOLD)
        self.screen.blit(title, (x, y))
        y += 36

        # Image info
        if self.image:
            info = self.small_font.render(
                f"{Path(self.image_path).name} ({self.map_w}x{self.map_h})", True, DIM_TEXT)
            self.screen.blit(info, (x, y))
            y += 24

        # Map size
        size_label = self.small_font.render(f"Map size: {self.map_w} x {self.map_h}", True, TEXT_COLOR)
        self.screen.blit(size_label, (x, y))
        y += 30

        # Hotspot count
        count = self.small_font.render(f"Hotspots: {len(self.hotspots)}", True, ACCENT)
        self.screen.blit(count, (x, y))
        y += 28

        # Separator
        pygame.draw.line(self.screen, (60, 60, 60), (x, y), (x + SIDEBAR_W - 32, y), 1)
        y += 8

        # Hotspot list
        if not self.hotspots:
            empty = self.small_font.render("Click + drag on the image", True, DIM_TEXT)
            self.screen.blit(empty, (x, y))
            y += 20
            empty2 = self.small_font.render("to draw a hotspot.", True, DIM_TEXT)
            self.screen.blit(empty2, (x, y))
            y += 20
        else:
            for i, h in enumerate(self.hotspots):
                if y > HEIGHT - 200:
                    break
                color = RECT_COLORS[i % len(RECT_COLORS)]
                selected = h.id == self.selected_id
                # Row background
                row_rect = pygame.Rect(x - 4, y - 2, SIDEBAR_W - 24, 36)
                if selected:
                    pygame.draw.rect(self.screen, PANEL_BG, row_rect, border_radius=4)
                # Color dot
                pygame.draw.rect(self.screen, color, (x, y + 4, 8, 8))
                # Label
                label = h.label or "(unlabeled)"
                lbl_surf = self.small_font.render(label, True, TEXT_COLOR)
                self.screen.blit(lbl_surf, (x + 16, y))
                # Coords
                coord = f"{h.x},{h.y} — {h.w}x{h.h}"
                if h.tag:
                    coord += f"  -> {h.tag}"
                coord_surf = self.tiny_font.render(coord, True, DIM_TEXT)
                self.screen.blit(coord_surf, (x + 16, y + 16))
                y += 38

        # Key bindings
        y = HEIGHT - 200
        pygame.draw.line(self.screen, (60, 60, 60), (x, y), (x + SIDEBAR_W - 32, y), 1)
        y += 8
        keys = [
            ("O", "Open image"),
            ("F2", "Save JSON"),
            ("F3", "Load JSON"),
            ("F4", "Export Python"),
            ("F5", "Copy Python"),
            ("Del", "Delete selected"),
        ]
        for key, desc in keys:
            k_surf = self.tiny_font.render(key, True, GOLD)
            self.screen.blit(k_surf, (x, y))
            d_surf = self.tiny_font.render(desc, True, DIM_TEXT)
            self.screen.blit(d_surf, (x + 40, y))
            y += 18

    def draw_pending_editor(self):
        # Semi-transparent overlay over the canvas
        overlay = pygame.Surface((CANVAS_W, HEIGHT), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 100))
        self.screen.blit(overlay, (0, 0))

        # Draw the pending hotspot rect on the image
        rect = self.image_to_screen_rect(self.pending.x, self.pending.y,
                                          self.pending.w, self.pending.h)
        pygame.draw.rect(self.screen, GOLD, rect, 3)

        # Label inputs
        self.label_input.draw(self.screen, self.font)
        self.tag_input.draw(self.screen, self.font)

        # Hint
        hint = self.small_font.render(
            "Enter = confirm   Esc = cancel   Tab = next field",
            True, DIM_TEXT)
        self.screen.blit(hint, (SIDEBAR_W + 20, HEIGHT - 36))

    # --- input -----------------------------------------------------------
    def handle_event(self, event):
        # If a pending hotspot is being labeled, route keys to text inputs
        if self.pending:
            result = self.inputs[self.active_input].handle_event(event)
            if event.type == pygame.KEYDOWN:
                if result == "tab":
                    self.active_input = (self.active_input + 1) % len(self.inputs)
                elif result == "enter":
                    self.confirm_pending()
                elif result == "escape":
                    self.cancel_pending()
                elif event.key == pygame.K_F4:
                    self.export_python_file()
            return

        if event.type == pygame.QUIT:
            return False

        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                if self.drawing:
                    self.drawing = None
                else:
                    self.selected_id = None
            elif event.key == pygame.K_o:
                path = pick_image_file()
                if path:
                    self.load_image(path)
            elif event.key == pygame.K_F2:
                self.save_json_file()
            elif event.key == pygame.K_F3:
                self.load_json_file()
            elif event.key == pygame.K_F4:
                self.export_python_file()
            elif event.key == pygame.K_F5:
                self.copy_python()
            elif event.key in (pygame.K_DELETE, pygame.K_BACKSPACE):
                if self.selected_id:
                    self.hotspots = [h for h in self.hotspots if h.id != self.selected_id]
                    self.selected_id = None
                    self.flash("Hotspot deleted")

        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if not self.image:
                if event.key == pygame.K_o:
                    pass  # handled above
                return

            pos = event.pos
            # Check if click is on the image
            img_pos = self.screen_to_image(pos)
            if img_pos is None:
                # Click in sidebar — check for hotspot selection in list
                self.selected_id = None
                return

            # Check if clicking an existing hotspot
            clicked = None
            for h in self.hotspots:
                rect = self.image_to_screen_rect(h.x, h.y, h.w, h.h)
                if rect.collidepoint(pos):
                    clicked = h
                    break

            if clicked:
                self.selected_id = clicked.id
            else:
                # Start drawing
                self.drawing = (img_pos[0], img_pos[1], img_pos[0], img_pos[1])
                self.selected_id = None

        elif event.type == pygame.MOUSEMOTION:
            if self.drawing:
                img_pos = self.screen_to_image(event.pos)
                if img_pos:
                    self.drawing = (self.drawing[0], self.drawing[1],
                                    img_pos[0], img_pos[1])

        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self.drawing:
                x = min(self.drawing[0], self.drawing[2])
                y = min(self.drawing[1], self.drawing[3])
                w = abs(self.drawing[2] - self.drawing[0])
                h = abs(self.drawing[3] - self.drawing[1])
                self.drawing = None
                if w >= 5 and h >= 5:
                    self.pending = Hotspot(x, y, w, h)
                    self.label_input.set_text("")
                    self.tag_input.set_text("")
                    self.label_input.focused = True
                    self.tag_input.focused = False
                    self.active_input = 0

        return True

    def confirm_pending(self):
        if not self.pending:
            return
        label = self.label_input.text.strip()
        if not label:
            self.flash("Label is required", error=True)
            return
        self.pending.label = label
        self.pending.tag = self.tag_input.text.strip()
        self.hotspots.append(self.pending)
        self.selected_id = self.pending.id
        self.pending = None
        self.flash(f'Hotspot "{label}" added')

    def cancel_pending(self):
        self.pending = None
        self.label_input.focused = False
        self.tag_input.focused = False

    # --- save / load / export -------------------------------------------
    def save_json_file(self):
        if not self.hotspots:
            self.flash("No hotspots to save", error=True)
            return
        path = save_dialog("Save hotspots as JSON", ".json",
                           [("JSON files", "*.json"), ("All files", "*.*")])
        if not path:
            return
        try:
            data = export_json(self.hotspots, self.map_w, self.map_h)
            with open(path, "w", encoding="utf-8") as f:
                f.write(data)
            self.flash(f"Saved to {Path(path).name}")
        except Exception as e:
            self.flash(f"Error saving: {e}", error=True)

    def load_json_file(self):
        path = open_dialog("Load hotspots from JSON",
                           [("JSON files", "*.json"), ("All files", "*.*")])
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            if "map_size" in data:
                self.map_w = data["map_size"][0]
                self.map_h = data["map_size"][1]
            self.hotspots = [Hotspot.from_dict(h) for h in data.get("hotspots", [])]
            self.selected_id = None
            self.flash(f"Loaded {len(self.hotspots)} hotspots from {Path(path).name}")
        except Exception as e:
            self.flash(f"Error loading: {e}", error=True)

    def export_python_file(self):
        if not self.hotspots:
            self.flash("No hotspots to export", error=True)
            return
        path = save_dialog("Export as Python code", ".py",
                           [("Python files", "*.py"), ("All files", "*.*")])
        if not path:
            return
        try:
            code = export_python(self.hotspots)
            with open(path, "w", encoding="utf-8") as f:
                f.write(code)
            self.flash(f"Exported to {Path(path).name}")
        except Exception as e:
            self.flash(f"Error exporting: {e}", error=True)

    def copy_python(self):
        if not self.hotspots:
            self.flash("No hotspots to copy", error=True)
            return
        code = export_python(self.hotspots)
        if copy_to_clipboard(code):
            self.flash("Python code copied to clipboard")
        else:
            self.flash("Clipboard not available (use F4 to save to file)", error=True)

    # --- main loop -------------------------------------------------------
    def run(self):
        running = True
        while running:
            dt = self.clock.tick(60) / 1000.0
            for event in pygame.event.get():
                result = self.handle_event(event)
                if result is False:
                    running = False
                    break

            if self.message_timer > 0:
                self.message_timer -= dt

            for inp in self.inputs:
                inp.update(dt)

            self.draw()

        pygame.quit()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main():
    image_path = None
    if len(sys.argv) > 1:
        image_path = sys.argv[1]
        if not Path(image_path).exists():
            print(f"Image not found: {image_path}")
            image_path = None

    if not image_path:
        image_path = pick_image_file()
        if not image_path:
            print("No image selected. Exiting.")
            return

    editor = HotspotEditor(image_path)
    editor.run()


if __name__ == "__main__":
    main()
