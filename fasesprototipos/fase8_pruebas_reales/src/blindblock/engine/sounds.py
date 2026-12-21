"""Mapa de eventos del juego a archivos de sonido (sin extensión) en assets/sounds.
Para cambiar un sonido basta con editar este mapa o reemplazar el archivo."""

EVENTS = {
    # Tablero
    "tile": "tile",                       # moverse sobre una pieza
    "empty": "emptysquare",               # moverse sobre un hueco
    "border": "boardborder",              # intentar salir del tablero
    "select": "selecttile",               # seleccionar una pieza
    "selected_step": "selectedtilestep",  # pasar sobre la pieza seleccionada
    "deselect": "cancelselection",        # quitar la selección
    "clear": "deletetile",                # pieza eliminada
    "invalid": "invalidmove",             # jugada inválida
    "shift_warn": "simplemovewarn",       # Enter sobre una pieza: aviso de desplazar
    "shift": "simplemove",                # pieza desplazada
    "shift_cancel": "cancelmove",         # desplazar cancelado
    "finish": "finish1",                  # alguien terminó (antes de victoria o derrota online)
    "win": "win1",
    "lose": "loose1",
    "no_moves": "nomoves",
    # Partida
    "save_ok": "savegame",
    "pause": "gamepaused",
    "resume": "gameresumed",
    "loading": "loadingboard",
    # Menús (procedurales, ver tools/gen_sounds.py)
    "menu_move": "menumove",
    "menu_select": "menuselect",
    "menu_back": "menuback",
    "help_next": "helpnext",              # ayuda rápida: pasar de sección
    # Online
    "join_lobby": "joinlobby",
    "leave_lobby": "leavelobby",
    "player_ready": "playerready",
    "countdown": "countdown",              # cada pulso de la cuenta regresiva (se repite 3 veces)
    "countdown_go": "countdowngo",
    "rival_progress": "rivalprogress",
}

# Ajuste de volumen por evento (1.0 = tal cual el archivo). Se aplica al reproducir, sin modificar
# los .ogg. Valores mayores que 1 amplifican (cuidado con saturar); menores que 1 atenúan.
GAIN = {
    "tile": 1.6,        # la casilla con pieza se oía baja frente a los demás sonidos (+4 dB)
    "shift": 0.55,      # la pieza desplazada sonaba más fuerte que el aviso de desplazar (-5 dB)
}

MUSIC = {
    "menu": "menumusic",
    "game": "gamemusic",
    "pause": "pausemusic",
}
