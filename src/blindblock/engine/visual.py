"""Dibujo procedural del modo visual. Todo se dibuja por código, sin imágenes.
Colores elegidos para contraste alto (WCAG): texto blanco sobre azul muy oscuro,
elemento seleccionado en negro sobre amarillo, y además marcado con ">" para no depender del color."""
import pygame

BG = (16, 24, 32)
TEXT = (255, 255, 255)
TITLE = (255, 213, 74)
SEL_BG = (255, 213, 74)
SEL_TEXT = (0, 0, 0)

BTN_BG = (38, 50, 64)
STRIP_BG = (8, 12, 18)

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


def strip_height(h):
    """Franja inferior reservada para los subtítulos. Todas las pantallas dejan ese espacio libre."""
    return max(64, h // 8)


def _begin(app):
    """Cada cuadro empieza sin zonas de clic: las vuelve a registrar lo que se dibuje."""
    if hasattr(app, "hot"):
        app.hot = []


def _hot(app, rect, callback):
    add = getattr(app, "add_hot", None)
    if add:
        add(rect, callback)


def draw_subtitles(app, surface):
    """Muestra los últimos mensajes hablados. Es lo que sustituye a la voz si nadie usa un lector de pantalla."""
    if not app.settings["visual_mode"]:
        return
    w, h = surface.get_size()
    sh = strip_height(h)
    rect = pygame.Rect(0, h - sh, w, sh)
    pygame.draw.rect(surface, STRIP_BG, rect)
    pygame.draw.line(surface, TITLE, rect.topleft, rect.topright, 2)
    f = font(max(16, h // 34))
    margin = max(10, w // 60)
    lines = []
    for message in app.subtitles:
        lines += wrap(message, f, w - 2 * margin)
    fit = max(1, (sh - 10) // f.get_linesize())
    y = rect.y + 6
    for line in lines[-fit:]:
        surface.blit(f.render(line, True, TEXT), (margin, y))
        y += f.get_linesize()


def draw_buttons(app, surface, buttons, rect, columns=1, hint_size=None):
    """Botones con texto; cada uno hace lo mismo que su tecla, que va escrita en la etiqueta.
    'buttons' es una lista de (texto, función). Todo el texto y el borde son de alto contraste."""
    if not buttons:
        return
    gap = 8
    rows = -(-len(buttons) // columns)
    bw = (rect.w - gap * (columns - 1)) // columns
    base = hint_size or max(15, surface.get_height() // 36)
    f = font(base)
    cap = f.get_linesize() * 2 + 16                      # un botón no necesita ser más alto que dos líneas
    bh = max(14, min(cap, (rect.h - gap * (rows - 1)) // rows))
    if bh < cap:                                         # ventana muy pequeña: letra más chica para que quepa
        f = font(max(11, min(base, (bh - 6) // 2)))
    for i, (label, callback) in enumerate(buttons):
        r = pygame.Rect(rect.x + (i % columns) * (bw + gap), rect.y + (i // columns) * (bh + gap), bw, bh)
        pygame.draw.rect(surface, BTN_BG, r, border_radius=8)
        pygame.draw.rect(surface, TITLE, r, 2, border_radius=8)
        lines = wrap(label, f, bw - 14)[:2]
        ty = r.y + (r.h - len(lines) * f.get_linesize()) // 2
        for line in lines:
            txt = f.render(line, True, TEXT)
            surface.blit(txt, (r.x + (r.w - txt.get_width()) // 2, ty))
            ty += f.get_linesize()
        _hot(app, r, callback)


def draw_menu(app, surface, title, items, selected, on_click=None, buttons=None):
    _begin(app)
    w, h = surface.get_size()
    if not app.settings["visual_mode"]:
        surface.fill((0, 0, 0))
        f = font(max(18, h // 28))
        for i, line in enumerate(wrap(app.t("visual.off_text"), f, w - 40)):
            surface.blit(f.render(line, True, TEXT), (20, 20 + i * f.get_linesize()))
        return
    surface.fill(BG)
    margin = w // 20
    bottom = h - strip_height(h) - margin // 2
    if buttons:
        bh = max(34, h // 12)
        draw_buttons(app, surface, buttons, pygame.Rect(margin, bottom - bh, w - 2 * margin, bh), columns=len(buttons))
        bottom -= bh + 10
    title_font = font(max(24, h // 14))
    y = margin // 2
    for line in wrap(title, title_font, w - 2 * margin):
        surface.blit(title_font.render(line, True, TITLE), (margin, y))
        y += title_font.get_linesize()
    y += margin // 3
    # La letra grande es lo ideal, pero si así no caben todas las opciones se achica un poco (hasta un mínimo legible).
    size = max(22, h // 18)
    floor = max(18, h // 30)
    while size > floor and len(items) * int(font(size).get_linesize() * 1.35) > bottom - y:
        size -= 2
    item_font = font(size)
    row = int(item_font.get_linesize() * 1.35)
    visible = max(1, (bottom - y) // row)
    first = max(0, min(selected - visible // 2, len(items) - visible))
    for i in range(first, min(len(items), first + visible)):
        rect = pygame.Rect(margin, y, w - 2 * margin, row - 4)
        if on_click:
            _hot(app, rect, lambda i=i: on_click(i))
        if i == selected:
            pygame.draw.rect(surface, SEL_BG, rect, border_radius=6)
            color, label = SEL_TEXT, "> " + items[i]
        else:
            color, label = TEXT, "   " + items[i]
        surface.blit(item_font.render(label, True, color), (rect.x + 8, rect.y + (rect.h - item_font.get_height()) // 2))
        y += row


# ---------- tablero ----------
CELL_BG = (38, 50, 64)
CELL_LINE = (110, 130, 150)
PIECE = (255, 190, 60)
PIECE_EDGE = (0, 0, 0)
CURSOR = (0, 229, 255)
SELECT_RING = (255, 255, 255)
MIN_CELL = 40            # casilla mínima: los tableros grandes muestran una porción que sigue al cursor


def _draw_plain_notice(app, surface):
    _begin(app)
    w, h = surface.get_size()
    surface.fill((0, 0, 0))
    f = font(max(18, h // 28))
    for i, line in enumerate(wrap(app.t("visual.off_text"), f, w - 40)):
        surface.blit(f.render(line, True, TEXT), (20, 20 + i * f.get_linesize()))


def _mmss(seconds):
    m, s = divmod(int(seconds), 60)
    return f"{m}:{s:02d}"


def _hud_lines(app, scr):
    g = scr.game
    lines = [" | ".join([
        app.t("difficulty." + scr.difficulty),
        app.t("hud.score", v=g.score),
        app.t("hud.time", v=_mmss(g.elapsed())),
        app.t("hud.pieces", v=g.pieces),
        app.t("hud.shift_cost", v=g.shift_cost),
    ])]
    status = [app.t("hud.position", x=scr.cursor[0], y=scr.cursor[1])]
    if g.selected:
        status.append(app.t("hud.selected", x=g.selected[0], y=g.selected[1]))
    if scr.shift_mode:
        status.append(app.t("hud.shift"))
    if scr.state == "paused":
        status.append(app.t("hud.paused"))
    lines.append(" | ".join(status))
    return lines


def draw_game(app, surface, scr):
    if not app.settings["visual_mode"]:
        _draw_plain_notice(app, surface)
        return
    _begin(app)
    w, h = surface.get_size()
    surface.fill(BG)
    margin = max(10, w // 60)
    strip = strip_height(h)
    hud_font = font(max(18, h // 30))
    if scr.game is None:
        surface.blit(hud_font.render(app.t("hud.loading"), True, TEXT), (margin, margin))
        return
    g, n = scr.game, scr.game.board.size
    y = margin
    for line in _hud_lines(app, scr):
        for part in wrap(line, hud_font, w - 2 * margin):
            surface.blit(hud_font.render(part, True, TITLE if scr.state == "paused" else TEXT), (margin, y))
            y += hud_font.get_linesize()
    label_font = font(max(12, h // 50))
    label_w, label_h = label_font.size("00")[0] + 6, label_font.get_linesize() + 4
    area_x, area_y = margin + label_w, y + margin // 2
    buttons = scr.mouse_buttons(app) if hasattr(scr, "mouse_buttons") else []
    side_w = max(180, w // 4) if buttons else 0
    area_w, area_h = w - side_w - area_x - margin, h - strip - area_y - margin - label_h
    if buttons:
        draw_buttons(app, surface, buttons,
                     pygame.Rect(w - side_w, area_y, side_w - margin, h - strip - area_y - margin))
    clickable = hasattr(scr, "click_cell") and scr.can_click_cells()
    cell = min(area_w // n, area_h // n, 90)
    if cell < MIN_CELL:
        cell = MIN_CELL
    cols, rows = min(n, max(1, area_w // cell)), min(n, max(1, area_h // cell))
    cx, cy = scr.cursor
    x0 = max(1, min(n - cols + 1, cx - cols // 2))
    y0 = max(1, min(n - rows + 1, cy - rows // 2))
    bottom = area_y + rows * cell
    for i in range(cols):
        for j in range(rows):
            gx, gy = x0 + i, y0 + j
            rect = pygame.Rect(area_x + i * cell, bottom - (j + 1) * cell, cell, cell)
            if clickable:
                _hot(app, rect, lambda gx=gx, gy=gy: scr.click_cell(app, gx, gy))
            pygame.draw.rect(surface, CELL_BG, rect.inflate(-2, -2))
            pygame.draw.rect(surface, CELL_LINE, rect.inflate(-2, -2), 1)
            center = rect.center
            if g.board.has_piece(gx, gy):
                pygame.draw.circle(surface, PIECE, center, int(cell * 0.34))
                pygame.draw.circle(surface, PIECE_EDGE, center, int(cell * 0.34), 2)
            else:
                pygame.draw.circle(surface, CELL_LINE, center, max(2, int(cell * 0.06)))
            if g.selected == (gx, gy):
                # Anillo grueso y rombo: se distingue por forma, no solo por color.
                pygame.draw.circle(surface, SELECT_RING, center, int(cell * 0.43), max(3, cell // 14))
                r = int(cell * 0.14)
                pygame.draw.polygon(surface, PIECE_EDGE, [(center[0], center[1] - r), (center[0] + r, center[1]),
                                                          (center[0], center[1] + r), (center[0] - r, center[1])])
            if (gx, gy) == scr.cursor:
                pygame.draw.rect(surface, CURSOR, rect.inflate(-2, -2), max(3, cell // 12))
    for i in range(cols):
        txt = label_font.render(str(x0 + i), True, TEXT)
        surface.blit(txt, (area_x + i * cell + (cell - txt.get_width()) // 2, bottom + 2))
    for j in range(rows):
        txt = label_font.render(str(y0 + j), True, TEXT)
        surface.blit(txt, (area_x - txt.get_width() - 4, bottom - (j + 1) * cell + (cell - txt.get_height()) // 2))

def draw_text_page(app, surface, title, body, footer="", buttons=None):
    """Título, un párrafo largo con salto de línea automático y un pie (por ejemplo, '2 / 8')."""
    if not app.settings["visual_mode"]:
        _draw_plain_notice(app, surface)
        return
    _begin(app)
    w, h = surface.get_size()
    surface.fill(BG)
    margin = max(16, w // 20)
    bottom = h - strip_height(h) - margin // 2
    if buttons:
        bh = max(34, h // 12)
        draw_buttons(app, surface, buttons, pygame.Rect(margin, bottom - bh, w - 2 * margin, bh), columns=len(buttons))
        bottom -= bh + 10
    y = margin // 2
    title_font = font(max(20, h // 26))
    footer_w = (font(max(16, h // 30)).size(footer)[0] + margin) if footer else 0
    for line in wrap(title, title_font, w - 2 * margin - footer_w):
        surface.blit(title_font.render(line, True, TITLE), (margin, y))
        y += title_font.get_linesize()
    y += margin // 2
    # Los textos largos (la ayuda) achican la letra, hasta un mínimo, para que todo quepa sobre los botones.
    size = max(22, h // 20)
    floor = max(16, h // 34)
    while size > floor and len(wrap(body, font(size), w - 2 * margin)) * font(size).get_linesize() > bottom - y:
        size -= 2
    body_font = font(size)
    for line in wrap(body, body_font, w - 2 * margin):
        if y + body_font.get_linesize() > bottom:
            break
        surface.blit(body_font.render(line, True, TEXT), (margin, y))
        y += body_font.get_linesize()
    if footer:
        small = font(max(16, h // 30))
        surface.blit(small.render(footer, True, TEXT), (w - margin - small.size(footer)[0], margin // 2))