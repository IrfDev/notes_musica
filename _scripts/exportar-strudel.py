#!/usr/bin/env python3
"""
Exporta un Strudel a MIDI, a partitura de MuseScore y a sesión de SoundCraft, capa por capa.

El archivo se evalúa con el mismo Strudel que suena (_scripts/strudel/exportar.mjs, con las versiones
del package-lock de 4. Instrumento/2. Strudel/), así que las notas son las que suenan: con voicing(),
chord(), arrange() y velocidades. Cada capa (lo que suena con un mismo sonido, o un mismo canal MIDI)
es una pista, con el nombre de la variable que la produce (`arpegio`, `anchorBass`…). Toda la percusión
va junta, en el canal 10, con las notas de General MIDI.

Un ciclo es un compás. La métrica sale, en este orden, de --compas, de `metrica` de la obra (si el
strudel es la `fuente` de una obra de 3. Composiciones/) o es 4/4. El tempo sale de setcpm. El largo es
lo que tarda el patrón en repetirse (hasta 256 compases; con arrange(), la pieza entera), o --ciclos.

Qué sale (el nombre es el `titulo` de la obra, o el del archivo sin número):

    .mid        <carpeta del strudel>/render/<nombre>.mid           lo que suena, tal cual (git no)
    MuseScore   7. Partituras/2. Composiciones/<nombre> - strudel.mscz  (+ su .musicxml al lado)
    SoundCraft  <carpeta del strudel>/render/<nombre>.scraft        una pista de instrumento por capa (git no)

La partitura sale de un MIDI aparte, con el azar en el tiempo quitado (.late(rand…), .nudge(rand…)), y
solo se escribe para la fuente de una obra, o con --destino (una carpeta de 7. Partituras/).

La partitura y la sesión llevan una huella (un metaTag del .mscz, el comentario de la primera pista de la
sesión). Si cambiaron desde que se exportaron (tus ediciones en MuseScore o en SoundCraft), no se pisan:
se dice, y --forzar las pisa. Para seguir trabajando sobre ellas, guárdalas con otro nombre.

Uso:
    ./_scripts/exportar-strudel.py <archivo.strudel.js>     # todo lo que se pueda en esta máquina
    ./_scripts/exportar-strudel.py --obra nocturno          # la fuente de la obra (0. Obra.md)
    ./_scripts/exportar-strudel.py <archivo> --mid          # solo lo que digas: --mid, --musescore, --soundcraft
    ./_scripts/exportar-strudel.py <archivo> --compas 3/4 --ciclos 42
    ./_scripts/exportar-strudel.py <archivo> --musescore --destino "7. Partituras/4. Cursos/Dream pop"
    ./_scripts/exportar-strudel.py <archivo> --comprobar    # dice qué escribiría, sin escribir nada
    ./_scripts/exportar-strudel.py --instalar-obsidian      # el plugin «Exportar Strudel» en esta bóveda

Desde Obsidian lo corre el plugin «Exportar Strudel» (_scripts/obsidian/exportar-strudel/): comandos en
la paleta, un bloque ```exportar-strudel``` con botones, y una ventana con lo que dice este script.

Necesita Node (en fry viene de nvm; se busca solo aunque el shell no lo cargue). La primera vez instala
los paquetes de Strudel en ~/.cache/musica-strudel/, fuera de la bóveda. MuseScore y soundcraft-cli se
buscan como en sync-partituras.py; lo que no esté en esta máquina se salta y se dice.
"""

import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unicodedata
import zipfile
from fractions import Fraction
from xml.sax.saxutils import escape
from pathlib import Path

BOVEDA = Path(__file__).resolve().parent.parent
SCRIPTS = BOVEDA / '_scripts'
EVALUADOR = SCRIPTS / 'strudel'
STRUDEL = BOVEDA / '4. Instrumento' / '2. Strudel'
OBRAS = BOVEDA / '3. Composiciones'
PARTITURAS = BOVEDA / '7. Partituras'
DESTINO_OBRAS = PARTITURAS / '2. Composiciones'
CACHE = Path(os.environ.get('XDG_CACHE_HOME') or Path.home() / '.cache') / 'musica-strudel'

PPQ = 480                   # ticks por negra
CICLOS_CONSULTA = 512       # se busca la repetición en los primeros 512 ciclos
PERIODO_MAX = 256           # una pieza entera con arrange() cabe de sobra

# ================================================================ argumentos

args = sys.argv[1:]


def opcion(nombre):
    if nombre not in args:
        return None
    i = args.index(nombre)
    if i + 1 >= len(args):
        sys.exit('%s necesita un valor' % nombre)
    valor = args[i + 1]
    del args[i:i + 2]
    return valor


def bandera(nombre):
    if nombre in args:
        args.remove(nombre)
        return True
    return False


OBRA = opcion('--obra')
CICLOS = opcion('--ciclos')
COMPAS = opcion('--compas')
DESTINO = opcion('--destino')
COMPROBAR = bandera('--comprobar')
FORZAR = bandera('--forzar')
PEDIDOS = {s for s in ('mid', 'musescore', 'soundcraft') if bandera('--' + s)}
INSTALAR = bandera('--instalar-obsidian')
if any(a.startswith('--') for a in args):
    sys.exit('opción desconocida: %s (ver --help)' % next(a for a in args if a.startswith('--')))
if bandera('-h') or not (args or OBRA or INSTALAR):
    sys.exit(__doc__)


class Fallo(Exception):
    pass


def nfc(s):
    return unicodedata.normalize('NFC', str(s))


def relativa(ruta):
    ruta = Path(ruta)
    return ruta.relative_to(BOVEDA).as_posix() if ruta.is_relative_to(BOVEDA) else str(ruta)

# ================================================================ la obra


def frontmatter(ruta):
    texto = ruta.read_text(encoding='utf-8')
    m = re.match(r'---\n(.*?)\n---', texto, re.S)
    campos = {}
    for linea in (m.group(1).splitlines() if m else []):
        c = re.match(r'([\w_]+):\s*(.*)$', linea)
        if c:
            campos[c.group(1)] = c.group(2).strip().strip('"\'')
    return campos


def obras():
    for ficha in sorted(OBRAS.glob('*/0. Obra.md')):
        yield ficha, frontmatter(ficha)


def obra_de(strudel):
    """La ficha de la obra cuya `fuente` es este strudel, o None."""
    rel = nfc(relativa(strudel))
    for ficha, campos in obras():
        if nfc(campos.get('fuente', '')) == rel:
            return ficha, campos
    return None


def elegir():
    if OBRA:
        clave = nfc(OBRA).lower()
        halladas = [(f, c) for f, c in obras() if clave in nfc(f.parent.name).lower()
                    or clave == nfc(c.get('titulo', '')).lower()]
        if len(halladas) != 1:
            sys.exit('--obra %s: %s' % (OBRA, 'ninguna obra se llama así' if not halladas else
                                        'hay varias: ' + ', '.join(f.parent.name for f, _ in halladas)))
        ficha, campos = halladas[0]
        if campos.get('formato') not in ('strudel', 'ambos') or not campos.get('fuente', '').endswith('.js'):
            sys.exit('%s no tiene un strudel como fuente (formato: %s)' % (relativa(ficha), campos.get('formato')))
        return BOVEDA / campos['fuente']
    if len(args) != 1:
        sys.exit('un archivo a la vez')
    ruta = Path(args[0]).resolve()
    if not ruta.exists():
        sys.exit('no existe: %s' % args[0])
    return ruta

# ================================================================ métrica y tonalidad


def compas(texto):
    m = re.fullmatch(r'\s*(\d+)\s*/\s*(\d+)\s*', texto or '')
    if not m or int(m.group(2)) not in (1, 2, 4, 8, 16, 32):
        raise Fallo('métrica que no entiendo: %r (se espera 12/8, 3/4…)' % texto)
    return int(m.group(1)), int(m.group(2))


NOTAS_ES = {'do': 'C', 're': 'D', 'mi': 'E', 'fa': 'F', 'sol': 'G', 'la': 'A', 'si': 'B'}
QUINTAS_MAYOR = ['Cb', 'Gb', 'Db', 'Ab', 'Eb', 'Bb', 'F', 'C', 'G', 'D', 'A', 'E', 'B', 'F#', 'C#']
QUINTAS_MENOR = ['Ab', 'Eb', 'Bb', 'F', 'C', 'G', 'D', 'A', 'E', 'B', 'F#', 'C#', 'G#', 'D#', 'A#']


def armadura(texto):
    """'Si♭ mayor' → (-2, 0, 'Bb major'): alteraciones, menor y nombre en inglés; None si no se entiende."""
    m = re.fullmatch(r'\s*(do|re|mi|fa|sol|la|si)\s*([♭b♯#]?)\s+(mayor|menor)\s*', (texto or '').lower())
    if not m:
        return None
    raiz = NOTAS_ES[m.group(1)] + {'♭': 'b', 'b': 'b', '♯': '#', '#': '#'}.get(m.group(2), '')
    menor = m.group(3) == 'menor'
    tabla = QUINTAS_MENOR if menor else QUINTAS_MAYOR
    if raiz not in tabla:
        return None
    return tabla.index(raiz) - 7, int(menor), '%s %s' % (raiz, 'minor' if menor else 'major')

# ================================================================ Strudel


def buscar_node():
    """node y npm: los del PATH, los de Homebrew (Obsidian en la Mac arranca con un PATH corto) o los
    de nvm (en fry, nvm solo se carga en zsh interactivo)."""
    node = shutil.which('node') or next(
        (str(p) for p in (Path('/opt/homebrew/bin/node'), Path('/usr/local/bin/node')) if p.exists()), None)
    if node:
        return Path(node), Path(shutil.which('npm') or Path(node).with_name('npm'))
    versiones = sorted(Path.home().glob('.nvm/versions/node/v*/bin/node'),
                       key=lambda p: [int(x) for x in re.findall(r'\d+', p.parent.parent.name)])
    if not versiones:
        raise Fallo('no encuentro node: hace falta para evaluar Strudel (ver 4. Instrumento/2. Strudel/README)')
    return versiones[-1], versiones[-1].with_name('npm')


def preparar_evaluador(node, npm):
    """La caché fuera de la bóveda: los paquetes del package-lock y una copia del evaluador."""
    lock = (STRUDEL / 'package-lock.json').read_bytes()
    carpeta = CACHE / ('paquetes-' + hashlib.sha256(lock).hexdigest()[:12])
    if not (carpeta / 'node_modules' / '@strudel' / 'core').exists():
        print('Instalando los paquetes de Strudel en %s (una vez)…' % carpeta, file=sys.stderr)
        carpeta.mkdir(parents=True, exist_ok=True)
        for nombre in ('package.json', 'package-lock.json'):
            shutil.copyfile(STRUDEL / nombre, carpeta / nombre)
        entorno = dict(os.environ, PATH='%s%s%s' % (node.parent, os.pathsep, os.environ.get('PATH', '')))
        r = subprocess.run([str(npm), 'ci', '--omit=dev', '--ignore-scripts', '--no-audit', '--no-fund'],
                           cwd=carpeta, env=entorno, capture_output=True, text=True)
        if r.returncode:
            raise Fallo('npm ci falló:\n%s' % r.stderr.strip()[-2000:])
    for nombre in ('exportar.mjs', 'cargador.mjs'):
        shutil.copyfile(EVALUADOR / nombre, carpeta / nombre)
    return carpeta


def evaluar(node, carpeta, strudel, ciclos, partitura):
    cmd = [str(node), 'exportar.mjs', str(strudel), str(STRUDEL), '--ciclos', str(ciclos)]
    r = subprocess.run(cmd + (['--partitura'] if partitura else []), cwd=carpeta,
                       capture_output=True, text=True, encoding='utf-8')
    lineas = r.stdout.strip().splitlines()
    if not lineas:
        error = [l for l in r.stderr.strip().splitlines() if l.strip()]
        raise Fallo('Strudel no pudo evaluarlo: %s' % (error[-1] if error else 'sin salida'))
    datos = json.loads(lineas[-1])
    if 'error' in datos:
        raise Fallo(datos['error'])
    return datos


def periodo(datos):
    """Cuántos ciclos tarda en repetirse todo. Se mide sobre la evaluación de partitura (sin azar en el
    tiempo) y sin la velocidad, que puede ser aleatoria."""
    consultados = datos['ciclos']
    ciclos = [[] for _ in range(consultados)]
    for i, p in enumerate(datos['partes']):
        for e in p['eventos']:
            t = Fraction(e['t']).limit_denominator(9600)
            c = int(t)
            if 0 <= c < consultados:
                ciclos[c].append((i, t - c, str(e['nota']), Fraction(e['dur']).limit_denominator(9600)))
    ciclos = [tuple(sorted(c)) for c in ciclos]
    for p in range(1, min(PERIODO_MAX, consultados // 2) + 1):
        if all(ciclos[c] == ciclos[c - p] for c in range(p, consultados)):
            return p
    raise Fallo('no se repite en %d compases (¿hay azar en las notas?): dale el largo con --ciclos'
                % min(PERIODO_MAX, consultados // 2))

# ================================================================ MIDI

# General MIDI, del 0 al 127, con los nombres de los gm_* de Strudel sin el prefijo (Strudel no trae
# los pianos 1–3; sus nombres aquí solo ocupan el lugar).
GM = '''piano bright_piano electric_grand honkytonk epiano1 epiano2 harpsichord clavinet celesta glockenspiel music_box vibraphone marimba
xylophone tubular_bells dulcimer drawbar_organ percussive_organ rock_organ church_organ reed_organ accordion
harmonica bandoneon acoustic_guitar_nylon acoustic_guitar_steel electric_guitar_jazz electric_guitar_clean
electric_guitar_muted overdriven_guitar distortion_guitar guitar_harmonics acoustic_bass electric_bass_finger
electric_bass_pick fretless_bass slap_bass_1 slap_bass_2 synth_bass_1 synth_bass_2 violin viola cello
contrabass tremolo_strings pizzicato_strings orchestral_harp timpani string_ensemble_1 string_ensemble_2
synth_strings_1 synth_strings_2 choir_aahs voice_oohs synth_choir orchestra_hit trumpet trombone tuba
muted_trumpet french_horn brass_section synth_brass_1 synth_brass_2 soprano_sax alto_sax tenor_sax
baritone_sax oboe english_horn bassoon clarinet piccolo flute recorder pan_flute blown_bottle shakuhachi
whistle ocarina lead_1_square lead_2_sawtooth lead_3_calliope lead_4_chiff lead_5_charang lead_6_voice
lead_7_fifths lead_8_bass_lead pad_new_age pad_warm pad_poly pad_choir pad_bowed pad_metallic pad_halo
pad_sweep fx_rain fx_soundtrack fx_crystal fx_atmosphere fx_brightness fx_goblins fx_echoes fx_sci_fi sitar
banjo shamisen koto kalimba bagpipe fiddle shanai tinkle_bell agogo steel_drums woodblock taiko_drum
melodic_tom synth_drum reverse_cymbal guitar_fret_noise breath_noise seashore bird_tweet telephone
helicopter applause gunshot'''.split()
assert len(GM) == 128
# Lo que no es gm_*: por palabra, en este orden.
PROGRAMA_POR_PALABRA = [('piano', 0), ('epiano', 4), ('organ', 16), ('vibra', 11), ('marimba', 12),
                        ('guitar', 24), ('bass', 33), ('string', 48), ('choir', 52), ('voice', 53),
                        ('pad', 88), ('saw', 81), ('square', 80), ('pulse', 80), ('triangle', 80),
                        ('sine', 80), ('flute', 73), ('bell', 14)]
# Percusión de Strudel → nota de General MIDI (canal 10).
PERCUSION = {'bd': 36, 'rim': 37, 'sd': 38, 'cp': 39, 'lt': 45, 'hh': 42, 'mt': 47, 'oh': 46, 'ht': 50,
             'cr': 49, 'rd': 51, 'tb': 54, 'cb': 56, 'sh': 82, 'perc': 75, 'misc': 76, 'fx': 55}
CANAL_PERCUSION = 9


def programa(sonido):
    s = (sonido or '').lower()
    if s.startswith('gm_') and s[3:] in GM:
        return GM.index(s[3:])
    return next((p for palabra, p in PROGRAMA_POR_PALABRA if palabra in s), 0)


def vlq(n):
    salida = [n & 0x7F]
    n >>= 7
    while n:
        salida.insert(0, 0x80 | (n & 0x7F))
        n >>= 7
    return bytes(salida)


def meta(tipo, data):
    return b'\xff' + bytes([tipo]) + vlq(len(data)) + data


def pista(eventos):
    """eventos: [(tick, orden, bytes)]; a un mismo tick, el orden menor va primero."""
    cuerpo, antes = b'', 0
    for tick, _, data in sorted(eventos, key=lambda e: (e[0], e[1])):
        cuerpo += vlq(tick - antes) + data
        antes = tick
    cuerpo += b'\x00' + meta(0x2F, b'')
    return b'MTrk' + struct.pack('>I', len(cuerpo)) + cuerpo


def notas_en_ticks(parte, ticks_ciclo, largo):
    """[(inicio, fin, nota, velocidad)] en ticks, dentro del largo. Una nota que se encima con otra igual
    en la misma pista se corta donde empieza la otra (si no, el note off de la primera apagaría la segunda)."""
    notas = []
    for e in parte['eventos']:
        inicio = round(Fraction(e['t']).limit_denominator(9600) * ticks_ciclo)
        fin = min(largo, inicio + max(1, round(Fraction(e['dur']).limit_denominator(9600) * ticks_ciclo)))
        nota = PERCUSION[e['nota']] if parte['bateria'] else e['nota']
        if 0 <= inicio < largo and 0 <= nota <= 127:
            notas.append([inicio, fin, nota, min(127, max(1, round(e['vel'] * 127)))])
    notas.sort()
    ultima = {}
    limpias = []
    for n in notas:
        previa = ultima.get(n[2])
        if previa is not None and previa[1] > n[0]:
            if previa[0] == n[0]:           # el mismo ataque dos veces: queda uno, con la velocidad mayor
                previa[3] = max(previa[3], n[3])
                continue
            previa[1] = n[0]
        ultima[n[2]] = n
        limpias.append(n)
    return limpias


def midi(datos, titulo, metrica, clave, ciclos):
    num, den = metrica
    negras_compas = Fraction(num * 4, den)
    ticks_ciclo = int(PPQ * negras_compas)
    largo = ciclos * ticks_ciclo
    bpm = datos['cpm'] * negras_compas                      # negras por minuto
    conductor = [(0, 0, meta(0x03, titulo.encode('utf-8'))),
                 (0, 1, meta(0x51, struct.pack('>I', round(60_000_000 / bpm))[1:])),
                 (0, 2, meta(0x58, bytes([num, den.bit_length() - 1, 36 if den == 8 and num % 3 == 0 else 24, 8])))]
    if clave:
        conductor.append((0, 3, meta(0x59, struct.pack('>bB', *clave[:2]))))
    conductor.append((largo, 9, meta(0x06, b'fin')))
    pistas = [pista(conductor)]
    resumen = []
    libres = [c for c in range(16) if c != CANAL_PERCUSION]
    melodicas = 0
    for parte in datos['partes']:
        canal = CANAL_PERCUSION if parte['bateria'] else libres[melodicas % len(libres)]
        melodicas += not parte['bateria']
        prog = None if parte['bateria'] else programa(parte['sonido'])
        eventos = [(0, 0, meta(0x03, parte['nombre'].encode('utf-8')))]
        if prog is not None:
            eventos.append((0, 1, bytes([0xC0 | canal, prog])))
        notas = notas_en_ticks(parte, ticks_ciclo, largo)
        for inicio, fin, nota, vel in notas:
            eventos.append((inicio, 3, bytes([0x90 | canal, nota, vel])))
            eventos.append((fin, 2, bytes([0x80 | canal, nota, 0])))
        pistas.append(pista(eventos))
        resumen.append((parte, canal, prog, len(notas)))
    data = b'MThd' + struct.pack('>IHHH', 6, 1, len(pistas), PPQ) + b''.join(pistas)
    return data, bpm, resumen

# ================================================================ salidas
# Lo que este script escribe lleva una huella: el sha256 de su contenido con la huella en blanco. Si al
# volver a exportar el archivo ya no coincide con su huella, alguien lo cambió (tus ediciones en
# MuseScore o en SoundCraft) y no se pisa sin --forzar. No depende de git ni de la máquina: la huella
# viaja dentro del archivo.

informe = []
MARCA = 'exportar-strudel:'
HUELLA = re.compile(r'exportar-strudel:[0-9a-f]*')


def huella(texto, normalizar=lambda t: t):
    return hashlib.sha256(normalizar(HUELLA.sub(MARCA, texto)).encode('utf-8')).hexdigest()[:16]


def poner_huella(texto, normalizar=lambda t: t):
    """El texto con su huella escrita en la marca (tiene que traer exactamente una) y la huella."""
    if len(HUELLA.findall(texto)) != 1:
        raise Fallo('no encuentro dónde poner la huella')
    h = huella(texto, normalizar)
    return HUELLA.sub(MARCA + h, texto), h


def colocar(destino, data, nueva, existente, normalizar=lambda t: t):
    """Escribe data en destino, salvo que sea igual o que el que ya está haya cambiado desde que se
    exportó. existente: el texto del archivo que ya está (None si no hay)."""
    etiqueta = relativa(destino)
    if existente is not None:
        m = HUELLA.search(existente)
        guardada = m.group(0)[len(MARCA):] if m else ''
        actual = huella(existente, normalizar)
        if guardada != actual and not FORZAR:
            motivo = 'no lo escribió este script' if not guardada else 'cambió desde que se exportó'
            informe.append(('salta', '%s: %s (¿tus ediciones?). Guárdalo con otro nombre, o --forzar '
                            'para pisarlo' % (etiqueta, motivo)))
            return False
        if actual == nueva:
            informe.append(('igual', etiqueta))
            return False
    informe.append(('nuevo' if existente is None else 'cambia', etiqueta))
    if not COMPROBAR:
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(data)
    return True


def guardar(ruta, data):
    """Para el .mid, que no se edita: se escribe si cambió."""
    viejo = ruta.read_bytes() if ruta.exists() else None
    if viejo == data:
        informe.append(('igual', relativa(ruta)))
        return
    informe.append(('nuevo' if viejo is None else 'cambia', relativa(ruta)))
    if not COMPROBAR:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_bytes(data)

# ---------------------------------------------------------------- MuseScore


def sync_partituras():
    spec = importlib.util.spec_from_file_location('sync_partituras', SCRIPTS / 'sync-partituras.py')
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


# MuseScore pone en cada importación ids nuevos (<eid>), la fecha y la máquina: no son música.
RUIDO_MSCX = re.compile(r'^\s*(<eid>.*</eid>|<metaTag name="(creationDate|platform)">.*</metaTag>|'
                        r'<programVersion>.*</programVersion>|<programRevision>.*</programRevision>)\s*\n',
                        re.M)


def normalizar_mscx(texto):
    return RUIDO_MSCX.sub('', texto)


def mscx(data):
    """(nombre, texto) del .mscx de un .mscz, o None si no se puede leer."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            nombre = next(n for n in z.namelist() if n.endswith('.mscx') and '/' not in n)
            return nombre, z.read(nombre).decode('utf-8')
    except (zipfile.BadZipFile, StopIteration, UnicodeDecodeError):
        return None


def mscz_con_huella(data, origen):
    """El .mscz con un metaTag exportarStrudel: de dónde salió y la huella."""
    nombre, texto = mscx(data)
    etiqueta = '<metaTag name="exportarStrudel">%s · %s</metaTag>' % (escape(origen), MARCA)
    texto = re.sub(r'(\n(\s*)<metaTag )', lambda m: '\n%s%s%s' % (m.group(2), etiqueta, m.group(1)), texto, count=1)
    texto, h = poner_huella(texto, normalizar_mscx)
    salida = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as z, zipfile.ZipFile(salida, 'w') as nuevo:
        for info in z.infolist():
            nuevo.writestr(info, texto.encode('utf-8') if info.filename == nombre else z.read(info))
    return salida.getvalue(), h


def musescore(data_partitura, destino, origen):
    sync = sync_partituras()
    mscore = sync.MSCORE
    if not Path(mscore).exists():
        informe.append(('salta', 'MuseScore: no lo encuentro en esta máquina (%s)' % mscore))
        return
    entorno = sync.entorno_musescore()
    with tempfile.TemporaryDirectory() as tmp:
        mid = Path(tmp) / 'partitura.mid'
        mid.write_bytes(data_partitura)
        salida = Path(tmp) / destino.name
        r = subprocess.run([str(mscore), '-o', str(salida), str(mid)], capture_output=True, text=True,
                           env=entorno, encoding='utf-8', errors='replace')
        if not salida.exists():
            raise Fallo('MuseScore no pudo importar el MIDI:\n%s' % r.stderr.strip()[-1500:])
        data, h = mscz_con_huella(salida.read_bytes(), origen)
    existente = None
    if destino.exists():
        leido = mscx(destino.read_bytes())
        existente = leido[1] if leido else ''
    if not colocar(destino, data, h, existente, normalizar_mscx) or COMPROBAR:
        return
    # El .musicxml al lado, como sync-partituras (que después lo verá al día), solo de este archivo.
    xml = destino.with_name(destino.name[:-len('.mscz')] + '.musicxml')
    subprocess.run([str(mscore), '-o', str(xml), str(destino)], capture_output=True, text=True,
                   env=entorno, encoding='utf-8', errors='replace')
    informe.append(('escrito' if xml.exists() and xml.stat().st_mtime >= destino.stat().st_mtime else 'falló',
                    relativa(xml)))

# ---------------------------------------------------------------- SoundCraft


def buscar_soundcraft():
    return shutil.which('soundcraft-cli') or next(
        (str(p) for p in (Path('/usr/bin/soundcraft-cli'), Path('/Applications/SoundCraft.app/Contents/MacOS/soundcraft-cli'))
         if p.exists()), None)


def soundcraft(data_mid, destino, bpm, metrica, clave, primera, origen):
    cli = buscar_soundcraft()
    if not cli:
        informe.append(('salta', 'SoundCraft: soundcraft-cli no está en esta máquina (está en fry)'))
        return
    num, den = metrica
    with tempfile.TemporaryDirectory() as tmp:
        mid = Path(tmp) / 'capas.mid'
        mid.write_bytes(data_mid)
        sesion = Path(tmp) / destino.name           # la sesión toma su nombre del archivo
        comandos = [('event.tempo', {'bpm': round(float(bpm), 3)}),
                    ('event.meter', {'numerator': num, 'denominator': den})]
        if clave:
            comandos.append(('event.add_key_change', {'key': clave[2]}))
        comandos += [('file.import_midi', {'path': str(mid)}),
                     ('track.comments', {'track': primera, 'comments': 'Exportada de %s con '
                                         '_scripts/exportar-strudel.py · %s' % (origen, MARCA)})]
        cmd = [cli, 'run']
        for nombre, params in comandos:
            cmd += ['--cmd', '%s=%s' % (nombre, json.dumps(params, ensure_ascii=False))]
        r = subprocess.run(cmd + ['--save', str(sesion)], capture_output=True, text=True, encoding='utf-8',
                           env=dict(os.environ, SOUNDCRAFT_NO_PREFS='1'))
        if r.returncode or not sesion.exists():
            raise Fallo('soundcraft-cli falló:\n%s' % (r.stderr or r.stdout).strip()[-1500:])
        texto, h = poner_huella(sesion.read_text(encoding='utf-8'))
    existente = destino.read_text(encoding='utf-8', errors='replace') if destino.exists() else None
    colocar(destino, texto.encode('utf-8'), h, existente)

# ================================================================ main


def nombre_base(strudel, obra):
    if obra and obra[1].get('titulo'):
        return obra[1]['titulo']
    return re.sub(r'^\d+\.\s*', '', re.sub(r'(\.strudel)?\.js$', '', strudel.name))


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    strudel = elegir()
    obra = obra_de(strudel)
    titulo = nombre_base(strudel, obra)
    metrica = compas(COMPAS or (obra[1].get('metrica') if obra else None) or '4/4')
    clave = armadura(obra[1].get('tonalidad')) if obra else None
    quiere = PEDIDOS or {'mid', 'musescore', 'soundcraft'}

    node, npm = buscar_node()
    carpeta = preparar_evaluador(node, npm)
    # Primero sin azar en el tiempo (sirve para medir el largo y para la partitura); después tal cual suena.
    partitura = evaluar(node, carpeta, strudel, int(CICLOS) if CICLOS else CICLOS_CONSULTA, partitura=True)
    if not partitura['partes']:
        raise Fallo('el archivo no toca ninguna nota')
    ciclos = int(CICLOS) if CICLOS else periodo(partitura)
    sonido = evaluar(node, carpeta, strudel, ciclos, partitura=False)

    render = strudel.parent / 'render'
    ruta_mid = render / (titulo + '.mid')
    data_mid, bpm, resumen = midi(sonido, titulo, metrica, clave, ciclos)

    print('%s' % relativa(strudel))
    if obra:
        print('  obra      %s' % relativa(obra[0].parent))
    print('  compás    %d/%d · %d compases · negra = %s · un ciclo = un compás'
          % (metrica[0], metrica[1], ciclos, ('%.2f' % bpm).rstrip('0').rstrip('.')))
    print('  capas')
    ancho = max(len(parte['nombre']) for parte, *_ in resumen)
    for parte, canal, prog, n in resumen:
        timbre = 'percusión' if prog is None else 'GM %d %s' % (prog, GM[prog])
        suena = (', '.join(sorted({e['nota'] for e in parte['eventos']})) if parte['bateria']
                 else parte['sonido'] or parte['clave'])
        print('    %-*s  canal %2d · %-28s · %4d notas · suena %s%s' % (
            ancho, parte['nombre'], canal + 1, timbre, n, suena, ' (%s)' % parte['banco'] if parte['banco'] else ''))
    if sonido['sin_nota']:
        print('  ojo: %d eventos sin altura (un sonido sin note/n con escala) no salen' % sonido['sin_nota'])

    if 'mid' in quiere:
        guardar(ruta_mid, data_mid)
    if 'musescore' in quiere:
        destino = (BOVEDA / DESTINO if DESTINO else DESTINO_OBRAS if obra else None)
        if destino is None:
            informe.append(('salta', 'MuseScore: este strudel no es la fuente de ninguna obra; dale --destino '
                            '(una carpeta de 7. Partituras/)'))
        elif not nfc(destino.resolve()).startswith(nfc(PARTITURAS.resolve())):
            raise Fallo('--destino tiene que estar dentro de 7. Partituras/ (sync-partituras solo recorre esa carpeta)')
        else:
            for aviso in partitura['avisos']:
                print('  partitura: %s' % aviso)
            data_partitura, _, _ = midi(partitura, titulo, metrica, clave, ciclos)
            musescore(data_partitura, destino / (titulo + ' - strudel.mscz'), relativa(strudel))
    if 'soundcraft' in quiere:
        soundcraft(data_mid, render / (titulo + '.scraft'), bpm, metrica, clave, resumen[0][0]['nombre'],
                   relativa(strudel))

    print()
    for estado, que in informe:
        print('  %-8s %s' % (estado, que))
    if COMPROBAR:
        print('\n(--comprobar: no se escribió nada)')


def instalar_obsidian():
    """El cargador del plugin en .obsidian/plugins/exportar-strudel/. El plugin de verdad
    (_scripts/obsidian/exportar-strudel/plugin.js) se queda en la bóveda, que es lo que viaja con git y
    LiveSync: el cargador lo lee de ahí cada vez que Obsidian carga el plugin."""
    origen = SCRIPTS / 'obsidian' / 'exportar-strudel'
    config = BOVEDA / '.obsidian'
    if not config.is_dir():
        raise Fallo('esta bóveda no tiene .obsidian/: ábrela una vez en Obsidian')
    destino = config / 'plugins' / 'exportar-strudel'
    for nombre in ('manifest.json', 'main.js'):
        nuevo = (origen / nombre).read_bytes()
        viejo = (destino / nombre).read_bytes() if (destino / nombre).exists() else None
        print('  %-8s %s' % ('igual' if viejo == nuevo else 'nuevo' if viejo is None else 'cambia',
                             relativa(destino / nombre)))
        if viejo != nuevo and not COMPROBAR:
            destino.mkdir(parents=True, exist_ok=True)
            (destino / nombre).write_bytes(nuevo)
    lista = config / 'community-plugins.json'
    activos = json.loads(lista.read_text(encoding='utf-8')) if lista.exists() else []
    if COMPROBAR:
        print('\n(--comprobar: no se escribió nada)')
    elif 'exportar-strudel' in activos:
        print('\nYa está activo. Con Obsidian abierto, «Exportar Strudel: recargar el plugin» lo pone al día.')
    else:
        print('\nFalta activarlo en Obsidian: Ajustes → Plugins de la comunidad → recargar la lista '
              '(el botón de flechas) → Exportar Strudel.')


if __name__ == '__main__':
    try:
        instalar_obsidian() if INSTALAR else main()
    except Fallo as e:
        sys.exit('ERROR: %s' % e)
