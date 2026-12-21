# Fase 5: pulido

Qué se añadió sobre la fase 4:
- src/blindblock/engine/anticheat.py: detector de herramientas de trampas (procesos y títulos de ventana) con la protección contra falsos positivos.
- src/blindblock/core/game.py: puntaje ofuscado y verificado con una segunda copia (propiedad score).
- src/blindblock/game/play.py: reacción a las trampas y pausa automática al perder el foco, esta última solo con main.py --dev.
- src/blindblock/engine/quickhelp.py: ayuda rápida con Ctrl+F1, por secciones.
- src/blindblock/engine/app.py: registro de errores en userdata/crash.log con aviso hablado, y cierre diferido.
- main.py: opción --dev (modo desarrollo: sin anticheat y con pausa al perder el foco).
- README.md y LEEME.md: documentación para quien juega.
- tests/test_anticheat.py: pruebas del detector, del puntaje protegido, del cierre por trampas, de la pausa y del registro de errores.

Cómo jugar (desde esta carpeta):

    ..\..\.venv\Scripts\python.exe main.py

Cómo probar:

    ..\..\.venv\Scripts\python.exe -m unittest discover -s tests

Conceptos para estudiar: propiedades de Python (getter y setter) para proteger un valor, ofuscación con XOR y por qué no es seguridad real, expresiones regulares para evitar falsos positivos, manejo de excepciones en el bucle principal, inyección de dependencias (el escáner se puede sustituir en las pruebas).