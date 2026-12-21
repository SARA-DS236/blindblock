# Fase 0: preparación y motor de audio

Qué hay:
- src/blindblock/engine/openal.py: envoltorio de OpenAL Soft con ctypes.
- src/blindblock/engine/audio.py: carga de .ogg, efectos simultáneos y música.
- libs/openal: la DLL oficial de OpenAL Soft y su licencia LGPL.
- docs: documento de diseño y catálogo de sonidos.

Cómo probar (desde esta carpeta):

    ..\..\.venv\Scripts\python.exe tools\test_audio.py

Debe oírse un tono y NVDA dice una frase.
