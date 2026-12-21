"""Dibujo procedural del modo visual. Todo se dibuja por código, sin imágenes.
Colores elegidos para contraste alto (WCAG): texto blanco sobre azul muy oscuro,
elemento seleccionado en negro sobre amarillo, y además marcado con ">" para no depender del color."""
import pygame

BG = (16, 24, 32)
TEXT = (255, 255, 255)
TITLE = (255, 213, 74)
SEL_BG = (255, 213, 74)
SEL_TEXT = (0, 0, 0)

_fonts = {}


def font(size):
    if size not in _fonts:
        _fonts[size] = pygame.font.SysFont("segoeui,arial,verdana", size)
    return _fonts[size]


def wrap(text, fnt, width):
    lines, line = [], ""
    for word in text.split():
        trial = (line + " " + word).strip()
        if fnt.size(trial)[0] <= width or not line:
            line = trial
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines or [""]


def draw_menu(app, surface, title, items, selected):
    w, h = surface.get_size()
    if not app.settings["visual_mode"]:
        surface.fill((0, 0, 0))
        f = font(max(18, h // 28))
        for i, line in enumerate(wrap(app.t("visual.off_text"), f, w - 40)):
            surface.blit(f.render(line, True, TEXT), (20, 20 + i * f.get_linesize()))
        return
    surface.fill(BG)
    margin = w // 20
    title_font = font(max(24, h // 14))
    y = margin // 2
    for line in wrap(title, title_font, w - 2 * margin):
        surface.blit(title_font.render(line, True, TITLE), (margin, y))
        y += title_font.get_linesize()
    y += margin // 3
    item_font = font(max(22, h // 18))
    row = int(item_font.get_linesize() * 1.35)
    visible = max(1, (h - y - margin) // row)
    first = max(0, min(selected - visible // 2, len(items) - visible))
    for i in range(first, min(len(items), first + visible)):
        rect = pygame.Rect(margin, y, w - 2 * margin, row - 4)
        if i == selected:
            pygame.draw.rect(surface, SEL_BG, rect, border_radius=6)
            color, label = SEL_TEXT, "> " + items[i]
        else:
            color, label = TEXT, "   " + items[i]
        surface.blit(item_font.render(label, True, color), (rect.x + 8, rect.y + (rect.h - item_font.get_height()) // 2))
        y += row
