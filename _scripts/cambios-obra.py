#!/usr/bin/env python3
"""
Qué cambió en la fuente de una obra desde tu último commit, y su historial, sin los commits de la Pi.

    ./_scripts/cambios-obra.py nocturno                  # qué cambió desde tu último commit
    ./_scripts/cambios-obra.py nocturno --historial      # tus commits de la fuente y qué cambió en cada uno
    ./_scripts/cambios-obra.py nocturno --historial -n 20
    ./_scripts/cambios-obra.py "7. Partituras/2. Composiciones/Louise-melancolica.mscz"

La obra se nombra como en exportar-strudel.py --obra: la carpeta de 3. Composiciones/ (o parte de ella)
o su `titulo`. La fuente es la de `fuente` en su 0. Obra.md. También vale una ruta a un .mscz, un
.musicxml o un .strudel.js.

«Tu último commit» es el último que tocó la fuente y no es de la Pi. La Pi commitea lo que trae LiveSync
cada ~5 minutos («Pi: cambios de LiveSync/ANCLA…»), así que «desde el último commit» a secas sería
«desde hace 5 minutos». Esos commits se cuentan, pero no cortan nada.

Cómo se dice qué cambió:

    partitura   en lenguaje musical, con diff-musical.py, entre el .musicxml de tu commit y el de hoy.
                Si el .mscz es más nuevo que su .musicxml, primero lo regenera con MuseScore, como
                sync-partituras.py (solo ese).
    strudel     el diff de git del .strudel.js.

Lo usa el plugin de Obsidian «Exportar Strudel» (_scripts/obsidian/exportar-strudel/).
"""

import argparse
import importlib.util
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
BOVEDA = SCRIPTS.parent
OBRAS = BOVEDA / '3. Composiciones'
DIFF_MUSICAL = SCRIPTS / 'diff-musical.py'
DE_LA_PI = '^Pi: '
POR_COMMIT = 15  # líneas de diff musical por commit en el historial


def nfc(s):
    return unicodedata.normalize('NFC', str(s))


def relativa(ruta):
    ruta = Path(ruta).resolve()
    return ruta.relative_to(BOVEDA).as_posix() if ruta.is_relative_to(BOVEDA) else str(ruta)


def git(*args):
    r = subprocess.run(['git', '-C', str(BOVEDA), '-c', 'core.quotePath=false', *args],
                       capture_output=True, text=True, encoding='utf-8')
    return r.stdout.rstrip('\n') if r.returncode == 0 else ''


def frontmatter(ruta):
    """Lo mismo que lee exportar-strudel.py: «clave: valor» entre los dos ---, sin comillas."""
    m = re.match(r'---\n(.*?)\n---', ruta.read_text(encoding='utf-8'), re.S)
    campos = {}
    for linea in (m.group(1).splitlines() if m else []):
        c = re.match(r'([\w_]+):\s*(.*)$', linea)
        if c:
            campos[c.group(1)] = c.group(2).strip().strip('"\'')
    return campos


def obra_y_fuente(nombre):
    """(titulo, ruta de la fuente) de una obra o de una ruta."""
    ruta = Path(nombre)
    if ruta.suffix in ('.mscz', '.musicxml', '.js') and (BOVEDA / ruta).exists():
        return ruta.stem.replace('.strudel', ''), (BOVEDA / ruta).resolve()
    clave = nfc(nombre).lower()
    obras = [(f, frontmatter(f)) for f in sorted(OBRAS.glob('*/0. Obra.md'))]
    exactas = [(f, c) for f, c in obras if clave in (nfc(f.parent.name).lower(), nfc(c.get('titulo', '')).lower())]
    halladas = exactas or [(f, c) for f, c in obras if clave in nfc(f.parent.name).lower()]
    if len(halladas) != 1:
        sin_ficha = [d.name for d in OBRAS.iterdir() if d.is_dir() and clave in nfc(d.name).lower()
                     and not (d / '0. Obra.md').exists()]
        sys.exit(f'{nombre}: ' + ('hay varias: ' + ', '.join(f.parent.name for f, _ in halladas) if halladas else
                                  f'{sin_ficha[0]} no tiene 0. Obra.md, así que no sé cuál es su fuente' if sin_ficha else
                                  'ninguna obra se llama así'))
    ficha, campos = halladas[0]
    if not campos.get('fuente'):
        sys.exit(f'{relativa(ficha)} no tiene `fuente`: no sé qué archivo mirar')
    fuente = BOVEDA / campos['fuente']
    if not fuente.exists():
        sys.exit(f'la fuente de {ficha.parent.name} no existe: {campos["fuente"]}')
    return campos.get('titulo') or ficha.parent.name, fuente


def con_extension(ruta, ext):
    """El hermano con otra extensión. Sin with_suffix(): los nombres llevan puntos."""
    nombre = ruta.name
    for vieja in ('.mscz', '.musicxml'):
        if nombre.endswith(vieja):
            nombre = nombre[:-len(vieja)]
    return ruta.with_name(nombre + ext)


def tu_ultimo_commit(ruta):
    """(hash, fecha, asunto) del último commit que tocó ruta y no es de la Pi, o None."""
    linea = git('log', '-1', '--invert-grep', f'--grep={DE_LA_PI}', '--date=format:%Y-%m-%d %H:%M',
                '--format=%h%x1f%ad%x1f%s', '--', ruta)
    return tuple(linea.split('\x1f')) if linea else None


def de_la_pi_desde(commit, ruta):
    return int(git('rev-list', '--count', f'--grep={DE_LA_PI}', f'{commit}..HEAD', '--', ruta) or 0)


def version_en(commit, ruta, destino):
    r = subprocess.run(['git', '-C', str(BOVEDA), 'show', f'{commit}:{ruta}'], capture_output=True)
    if r.returncode != 0:
        return False
    destino.write_bytes(r.stdout)
    return True


def diff_musical(a, b):
    r = subprocess.run([sys.executable, str(DIFF_MUSICAL), str(a), str(b)], capture_output=True, text=True,
                       encoding='utf-8', env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})
    return [l for l in (r.stdout + r.stderr).splitlines() if l.strip()]


def regenerar_si_hace_falta(mscz, xml):
    """El .musicxml al día con su .mscz, con el mismo MuseScore que sync-partituras."""
    if xml.exists() and xml.stat().st_mtime >= mscz.stat().st_mtime:
        return
    print('  el .musicxml es más viejo que el .mscz: lo regenero con MuseScore…', flush=True)
    spec = importlib.util.spec_from_file_location('sync_partituras', SCRIPTS / 'sync-partituras.py')
    sync = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sync)
    if not sync.MSCORE.exists():
        sys.exit(f'no encuentro MuseScore en {sync.MSCORE}: sin él no puedo leer lo que guardaste')
    if sync.convertir([(mscz, xml)], False) or not xml.exists() or xml.stat().st_mtime < mscz.stat().st_mtime:
        sys.exit(f'MuseScore no pudo convertir {mscz.name}')


def encabezado(titulo, fuente, tipo):
    print(f'{titulo}')
    print(f'  fuente   {relativa(fuente)}')
    print(f'  formato  {tipo}')


def cambios(titulo, fuente):
    partitura = fuente.suffix in ('.mscz', '.musicxml')
    encabezado(titulo, fuente, 'partitura (MuseScore)' if partitura else 'strudel')
    if partitura:
        mscz, xml = con_extension(fuente, '.mscz'), con_extension(fuente, '.musicxml')
        if mscz.exists():
            regenerar_si_hace_falta(mscz, xml)
        mirado = relativa(xml)
    else:
        mirado = relativa(fuente)

    base = tu_ultimo_commit(mirado)
    if not base:
        print(f'\nNunca has hecho commit de {Path(mirado).name}: no hay con qué comparar.')
        return
    sha, fecha, asunto = base
    pi = de_la_pi_desde(sha, mirado)
    sin_commit = bool(git('status', '--porcelain', '--', mirado))
    print(f'\nDesde tu último commit: {fecha}  {sha}  {asunto}')
    detalle = [f'{pi} commit(s) de la Pi después'] if pi else []
    detalle.append('con cambios sin commit' if sin_commit else 'sin cambios sin commit')
    print('  ' + ' · '.join(detalle))
    print()

    if git('rev-parse', f'{sha}:{mirado}') == git('hash-object', mirado):
        print('  sin cambios: es el mismo archivo')
        return
    if partitura:
        with tempfile.TemporaryDirectory() as tmp:
            antes = Path(tmp) / 'antes.musicxml'
            if not version_en(sha, mirado, antes):
                sys.exit(f'no pude sacar {mirado} de {sha}')
            for linea in diff_musical(antes, BOVEDA / mirado):
                print(linea)
    else:
        diff = git('diff', '--no-color', sha, '--', mirado)
        if not diff:
            print('  sin cambios')
            return
        print(git('diff', '--no-color', '--stat=100', sha, '--', mirado))
        print()
        # Sin las cabeceras de git (diff --git, index, ---, +++): la ruta ya está arriba.
        print('\n'.join(l for l in diff.splitlines() if not l.startswith(('diff --git', 'index ', '--- ', '+++ '))))


def historial(titulo, fuente, limite):
    partitura = fuente.suffix in ('.mscz', '.musicxml')
    encabezado(titulo, fuente, 'partitura (MuseScore)' if partitura else 'strudel')
    mirado = relativa(con_extension(fuente, '.musicxml')) if partitura else relativa(fuente)
    log = git('log', f'-n{limite + 1}', '--invert-grep', f'--grep={DE_LA_PI}', '--date=format:%Y-%m-%d %H:%M',
              '--format=%h%x1f%ad%x1f%s', '--', mirado)
    commits = [l.split('\x1f') for l in log.splitlines()]
    if not commits:
        print(f'\nNunca has hecho commit de {Path(mirado).name}.')
        return
    cuantos = min(limite, len(commits))
    cabeza = f'Tus últimos {cuantos} commits' if cuantos > 1 else 'Tu último commit' if len(commits) > 1 else 'Tu único commit'
    print(f'\n{cabeza} de {Path(mirado).name} (sin los de la Pi):')
    with tempfile.TemporaryDirectory() as tmp:
        a, b = Path(tmp) / 'a.musicxml', Path(tmp) / 'b.musicxml'
        for i, (sha, fecha, asunto) in enumerate(commits[:limite]):
            previo = commits[i + 1][0] if i + 1 < len(commits) else None
            pi = int(git('rev-list', '--count', f'--grep={DE_LA_PI}', f'{previo}..{sha}', '--', mirado) or 0) if previo else 0
            print(f'\n  {fecha}  {sha}  {asunto}')
            if pi:
                print(f'     (incluye {pi} commit(s) de la Pi desde tu commit anterior)')
            if not previo:
                print('     (tu primer commit de este archivo)')
                continue
            if partitura:
                if version_en(previo, mirado, a) and version_en(sha, mirado, b):
                    lineas = diff_musical(a, b)
                    cuenta = lineas.pop() if len(lineas) > 1 and lineas[-1].strip().endswith('cambio(s)') else None
                    for linea in lineas[:POR_COMMIT]:
                        print(f'   {linea}')
                    if len(lineas) > POR_COMMIT:
                        print(f'     … y {len(lineas) - POR_COMMIT} más: cambios-obra.py los da todos desde tu último commit')
                    if cuenta:
                        print(f'   {cuenta}')
            else:
                numeros = git('diff', '--numstat', previo, sha, '--', mirado).split('\t')
                if len(numeros) >= 2:
                    print(f'     +{numeros[0]} −{numeros[1]} líneas')


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser(description='Qué cambió en la fuente de una obra desde tu último commit')
    ap.add_argument('obra', help='carpeta o título de la obra, o la ruta de un .mscz, .musicxml o .strudel.js')
    ap.add_argument('--historial', action='store_true', help='tus commits de la fuente, sin los de la Pi')
    ap.add_argument('-n', type=int, default=10, help='cuántos commits en el historial (10)')
    args = ap.parse_args()
    titulo, fuente = obra_y_fuente(args.obra)
    if args.historial:
        historial(titulo, fuente, args.n)
    else:
        cambios(titulo, fuente)


if __name__ == '__main__':
    main()
