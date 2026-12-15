#!/usr/bin/env python3
"""
Hook pre-commit: no deja que un commit borre de git un archivo oculto.

Oculto es toda ruta con una parte que empieza con punto: .motor/main.js, .fuentes/…, .gitkeep,
.vscode/settings.json, .obsidian/…

Por qué: LiveSync no lleva carpetas ni archivos que empiezan con punto. En una máquina cuyo árbol
escribe LiveSync (fry), los ocultos versionados pueden faltar en el disco, y `git status` los da por
borrados. Un `git add .` o un «Stage All Changes» de VS Code confirma ese borrado. Así pasó en
7f0bf4f (2026-12-13): 43 archivos, entre ellos todo el motor de Strudel.

Mover un oculto, ya sea renombrarlo o mandarlo a _legacy/, sí se permite: no es un borrado.

Si de verdad quieres borrarlo:   PERMITIR_BORRAR_OCULTOS=1 git commit …

Lo instala _scripts/configurar-git.sh (una vez por clon), que deja en .git/hooks/pre-commit una
llamada a este archivo con python3: LiveSync no conserva el bit de ejecución.
"""

import os
import subprocess
import sys

MOSTRAR = 20


def oculta(ruta: str) -> bool:
    return any(parte.startswith(".") for parte in ruta.split("/"))


def borrados_ocultos() -> list[str]:
    """Rutas ocultas que el commit borra. Un renombrado (R) o una copia (C) no cuentan."""
    salida = subprocess.run(
        ["git", "diff", "--cached", "--name-status", "-z", "-M", "--no-ext-diff"],
        capture_output=True,
        check=True,
    ).stdout
    campos = salida.split(b"\0")
    rutas = []
    i = 0
    while i < len(campos) and campos[i]:
        estado = campos[i].decode()
        if estado[0] in "RC":  # estado, ruta de antes, ruta de después
            i += 3
            continue
        ruta = campos[i + 1].decode("utf-8", "replace")
        i += 2
        if estado == "D" and oculta(ruta):
            rutas.append(ruta)
    return rutas


def main() -> int:
    if os.environ.get("PERMITIR_BORRAR_OCULTOS") == "1":
        return 0
    rutas = borrados_ocultos()
    if not rutas:
        return 0

    err = sys.stderr
    print(f"pre-commit: este commit borra {len(rutas)} archivo(s) oculto(s) de git:", file=err)
    for ruta in rutas[:MOSTRAR]:
        print(f"    D  {ruta}", file=err)
    if len(rutas) > MOSTRAR:
        print(f"    … y {len(rutas) - MOSTRAR} más", file=err)
    print(
        "\nCasi siempre es que faltan en el disco, no que quieras borrarlos: LiveSync no lleva rutas"
        "\ncon punto (así pasó en 7f0bf4f, desde fry). No se hizo el commit."
        "\n"
        "\n  Para traerlos de vuelta al disco y sacarlos del commit:"
        '\n      git checkout HEAD -- "<ruta>"'
        "\n  Si de verdad quieres borrarlos:"
        "\n      PERMITIR_BORRAR_OCULTOS=1 git commit …",
        file=err,
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
