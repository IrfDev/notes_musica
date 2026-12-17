---
tipo: mapa
estado: vigente
area: 4. Instrumento
---

# Strudel local

> [!abstract] Qué es esta carpeta
> Strudel corriendo **en tu máquina**: escribes el patrón en VS Code, guardas, y
> una pestaña de Chrome lo toca y manda **MIDI** a Sonar. El sonido lo pone
> Analog Lab; Strudel solo decide qué notas y cuándo.
>
> Qué es Strudel y cuándo usarlo frente a MuseScore: [[0. Qué es y cómo se usa]].

```text
VS Code  ──guardar──▶  motor (localhost:5173, Chrome)  ──Web MIDI──▶  loopMIDI / IAC
                                                                          │
                                                   Sonar ◀────────────────┘
                                                     └─▶ Analog Lab ─▶ audio
```

## Estructura

```text
4. Instrumento/2. Strudel/
├── README.md                  ← esta nota
├── 0. Qué es y cómo se usa.md ← el concepto: qué es Strudel y cuándo usarlo
├── 1. Beats desde cero.md     ← cómo se arma un beat, con bloques para tocar
├── package.json               ← dependencias y scripts (npm)
├── package-lock.json          ← versiones exactas            git: sí
├── .nvmrc                     ← Node: lts/*
├── vite.config.js             ← servidor local del motor
├── .gitignore                 ← node_modules
├── node_modules/              ←                               git: no
│
├── 1. Acompañamientos/        ← lo que pones a sonar en una sesión
│   ├── 1. Sparse.js              (Fase 1: los escribes tú)
│   ├── 2. Groove.js
│   └── 3. Open.js
│
├── 2. Vocabulario/            ← solo lo que pasó las 4 pruebas
│   └── …                         cada archivo nace con su primera entrada
│
├── 6. Arpegiadores/           ← lo que se convierte en .ARP (Sonar) y .mid
│   ├── README.md                 cómo se usa
│   └── <n>. <estilo>/            cada strudel con sus frase/ritmo .ARP y .mid al lado
│
├── 7. House/                  ← el género entero, capa por capa
│   ├── 0. House desde cero.md    la guía, con bloques para tocar
│   └── _lessons/                 una sesión por bloque de la guía (0–8)
│
├── 8. Dream pop/              ← al estilo de Beach House: del órgano a la coda
│   ├── 0. Dream pop desde cero.md
│   ├── 1. Nocturno.strudel.js    la partitura del Nocturno, con perillas de la guía
│   └── _lessons/                 una sesión por bloque de la guía (0–7)
│
├── .motor/                    ← el motor; no se toca para tocar
│   ├── index.html · main.js      la página que evalúa y toca
│   ├── exportar.js               las notas de un patrón, para el arpegiador de Sonar
│   ├── patrones.js               vigila las carpetas y avisa al guardar
│   ├── puertos.js                nombre del puerto MIDI (OUT)
│   └── prueba-midi.js            la prueba de la Fase 2
│
└── .vscode/                   ← extensiones recomendadas y tareas
```

### Por qué así

- **`.motor/` lleva punto.** Obsidian no indexa carpetas que empiezan con punto,
  y el motor no es algo que leas: es la herramienta.
- **Los patrones nunca escriben el nombre del puerto.** Usan `OUT`, que define
  `.motor/puertos.js`. El mismo `.js` suena en Windows y en Mac.
- **Acompañamientos y vocabulario van separados** porque una idea entra al
  vocabulario solo después de haber sido **tocada, escuchada, usada en una
  improvisación y grabada**. Los acompañamientos son donde se prueba; el
  vocabulario, lo que ya se ganó el sitio.
- **El vocabulario se carga antes de cada patrón**, en el mismo bloque: lo que
  un archivo de `2. Vocabulario/` define, cualquier acompañamiento lo puede usar.
  Por eso el vocabulario **define** cosas (`const`) pero **no toca** (`$:`).

> [!warning] Obsidian no muestra archivos `.js`
> Los patrones se ven y se editan en VS Code. En Obsidian solo están las notas `.md`.

## Arrancar

### Una vez por máquina

**Windows**

1. Node LTS con nvm: `nvm install lts` y `nvm use lts`.
   nvm-windows **no lee** `.nvmrc` solo; el archivo documenta qué versión se usa.
2. En la carpeta: `npm install`.
3. **loopMIDI** (ya instalado, arranca con Windows): crea un puerto llamado
   exactamente `Improviser - Strudel Out`. El `loopMIDI Port` que ya existe
   se puede borrar o dejar; el motor busca por nombre.

**macOS**

1. Node LTS con nvm: `nvm install` y `nvm use` (en Mac sí lee `.nvmrc`).
2. En la carpeta: `npm install`.
3. **IAC Driver**: *Configuración de Audio MIDI → Ventana → Mostrar estudio MIDI →
   IAC Driver* → marca *El dispositivo está conectado* y renombra `Bus 1` a
   `Improviser - Strudel Out`.

### Cada sesión

```bash
code "4. Instrumento/2. Strudel"   # abre la carpeta en VS Code
npm run dev                        # o Ctrl+Shift+B: arranca el motor y abre el navegador
```

1. La pestaña tiene que ser **Chrome o Edge**. Safari no tiene Web MIDI y Firefox
   pide un complemento. Si el navegador por defecto es otro, copia
   `http://localhost:5173` en Chrome, o arranca con `BROWSER=chrome`.
2. Chrome pide permiso para **controlar dispositivos MIDI**: acéptalo.
3. La página dice `✓ Puerto encontrado`. Si dice `✗`, mira *Problemas*.
4. Elige el patrón y pulsa **Tocar** una vez (el navegador exige un clic antes de
   arrancar el reloj de audio).
5. Desde ahí: **editas en VS Code, guardas, y cambia lo que suena**, sin recargar
   y sin cortar. En la página, `Ctrl+Enter` toca y `Ctrl+.` para.

`npm run prueba` abre directo la prueba de la Fase 2.

## Configurar Sonar

Detalle del proyecto en [[0. Cakewalk Sonar]]. Para cada pista de Strudel:

| Pista | Entrada | Canal | Instrumento |
|---|---|---:|---|
| `STR - Bass` | Improviser - Strudel Out | 2 | Analog Lab |
| `STR - Pad` | Improviser - Strudel Out | 3 | Analog Lab |
| `STR - Arp` | Improviser - Strudel Out | 4 | Analog Lab |
| `HUM - Lead` | KeyStep mk2 | — | Analog Lab |

1. `Edit → Preferences → MIDI → Devices` → activa `Improviser - Strudel Out` en *Inputs*.
2. Pista **de instrumento** (no de audio) con Analog Lab.
3. Entrada `Improviser - Strudel Out`, canal según la tabla, **Input Echo** encendido.
4. En Analog Lab, *MIDI Channel* en **All**: Sonar ya filtra por canal.

### Sin el motor: tus arpegios como presets de Sonar y MIDI

Lo que pongas en **`6. Arpegiadores/`** se convierte en un preset del **arpegiador de Sonar**
(`.ARP`) y en un **MIDI** (`.mid`), al lado del strudel, para tocarlo desde el KeyStep sin el
motor corriendo. Cómo se organiza: [[6. Arpegiadores/README|Arpegiadores]].

```bash
./_scripts/strudel-a-arp.py --instalar    # desde la raíz de la bóveda
```

Los `.js` de fuera de esa carpeta que usan `.arp(` también se convierten, pero solo en `.ARP`,
en `8. Setup/3. Configuraciones/Cakewalk Sonar/`. Evalúa cada archivo con este mismo Strudel
(`.motor/exportar.js`), así que las notas son las que suenan aquí, con `voicing()`, swing y
velocidades incluidos. Qué sale y cómo se usa en Sonar: [[0. Cakewalk Sonar#Arpegiador]].

## Exportar a MIDI, MuseScore y SoundCraft

Un strudel entero, capa por capa, a tres sitios. Cada capa (lo que suena con un mismo `.s()`, o un mismo
canal de `.midi()`) es una pista con el nombre de la variable que la produce: `arpegio`, `anchorBass`…
Toda la percusión va junta, en el canal 10.

```bash
./_scripts/exportar-strudel.py --obra nocturno              # la fuente de la obra, a los tres
./_scripts/exportar-strudel.py "<archivo>.strudel.js"       # cualquier strudel
./_scripts/exportar-strudel.py <archivo> --mid              # solo uno: --mid, --musescore, --soundcraft
./_scripts/exportar-strudel.py <archivo> --comprobar        # qué escribiría, sin escribir
```

| Sale | Dónde | Git |
|---|---|---|
| `.mid`, lo que suena tal cual | `render/<nombre>.mid`, junto al strudel | no |
| partitura de MuseScore | `7. Partituras/2. Composiciones/<nombre> - strudel.mscz` y su `.musicxml` | sí |
| sesión de SoundCraft | `render/<nombre>.scraft`, junto al strudel | no |

- **Un ciclo es un compás.** La métrica sale de `--compas 12/8`, o de `metrica` de la obra si el strudel
  es su `fuente`, o es 4/4. El tempo sale de `setcpm`. El largo es lo que tarda el patrón en repetirse
  (con `arrange()`, la pieza entera), o `--ciclos N`.
- **La partitura** solo se escribe para la fuente de una obra, o con `--destino "7. Partituras/…"`. Sale
  sin el azar en el tiempo (`.late(rand…)`, `.nudge(rand…)`): un rasgueo humanizado es un acorde.
  MuseScore reparte las voces, las ligaduras y los instrumentos (por el programa de General MIDI).
- **SoundCraft** solo está en fry: una pista de instrumento por capa (el sinte sustractivo; la percusión,
  la caja de ritmos), con tempo, compás y tonalidad. En la Mac se salta y lo dice.
- **No pisa tus ediciones.** La partitura y la sesión llevan una *huella* (en las propiedades del
  `.mscz` y en el comentario de la primera pista). Si las cambiaste después de exportar, volver a
  exportar las salta y lo dice; para trabajar sobre ellas, guárdalas con otro nombre. `--forzar` las pisa.
- **Funciona igual en la Mac y en fry.** Evalúa con este Strudel (los paquetes del `package-lock.json`,
  instalados la primera vez en `~/.cache/musica-strudel/`, fuera de la bóveda). En fry, Node viene de
  nvm y MuseScore es el AppImage de `~/Applications`; el script los encuentra aunque el shell no los cargue.
- El evaluador vive en `_scripts/strudel/`, no en `.motor/`: LiveSync no lleva carpetas con punto, y
  tiene que llegar a fry.

### Desde Obsidian

El plugin **Exportar Strudel** corre el mismo script y muestra lo que dice en una ventana. Debajo pone lo
que escribió, con *Abrir* (el `.mscz` abre MuseScore) y *Mostrar* (la carpeta).

| Desde | Qué exporta |
|---|---|
| la paleta (`Cmd/Ctrl+P`) → *Exportar Strudel: …* | la fuente de la obra de la nota abierta: cualquier nota dentro de `3. Composiciones/<obra>/`. Si la nota no es de una obra, te deja elegir el strudel |
| la nota musical de la barra izquierda | lo mismo que *Exportar el strudel de esta nota* |
| un bloque `exportar-strudel` en una nota | lo que diga el bloque, con botones: *Exportar*, *Solo MIDI*, *Solo MuseScore*, *Comprobar*, *Forzar…* |
| el botón de la cabecera de una nota de obra (arriba a la derecha) | *Strudel → MuseScore* y *Exportar todo* de la fuente, más *Qué cambió*, *Historial* y *Abrir el strudel* ([[Cómo usar las partituras#Qué cambió en una obra desde tu último commit]]) |

Los comandos: exportar (los tres), solo el MIDI, Strudel → MuseScore (solo la partitura), comprobar sin
escribir, forzar (pregunta antes), elegir qué strudel, y recargar el plugin.

**Strudel → MuseScore** es `--musescore`: la partitura sola, sin MIDI ni SoundCraft. Si el strudel es la
fuente de una obra, va a `7. Partituras/2. Composiciones/`. Si no, el plugin pregunta en qué carpeta de
`7. Partituras/` ponerla (es el `--destino`). Un strudel suelto sale en 4/4 salvo que el bloque diga
`compas:`, porque la métrica la da la obra.

El bloque vacío exporta la obra de la nota en la que está. Si no, se le dice qué, una clave por línea:
`archivo` (ruta desde la bóveda o `[[enlace]]`), `obra`, `compas`, `ciclos`, `destino`.

````markdown
```exportar-strudel
```

```exportar-strudel
archivo: [[<archivo>.strudel.js]]
compas: 3/4
destino: 7. Partituras/4. Cursos/<curso>
```
````

**Instalarlo, una vez por máquina:**

```bash
./_scripts/exportar-strudel.py --instalar-obsidian
```

y en Obsidian: *Ajustes → Plugins de la comunidad →* recargar la lista *→* activar *Exportar Strudel*.

- Lo que se instala en `.obsidian/plugins/exportar-strudel/` es solo un cargador. El plugin de verdad es
  `_scripts/obsidian/exportar-strudel/plugin.js`, que viaja con git y con LiveSync. Si cambia, *Exportar
  Strudel: recargar el plugin* lo pone al día sin reinstalar.
- Corre el script en tu shell de login (`zsh -l`), así que encuentra `python3`, Node y MuseScore como la
  terminal, aunque Obsidian se haya abierto desde el Dock o el menú.
- Solo en escritorio, y una cosa a la vez: mientras corre una exportación no arranca otra, ni la
  sincronización de partituras.
- El mismo plugin corre `sync-partituras.py`: comandos *Sincronizar partituras*, un segundo icono y un
  bloque `sincronizar-partituras`. Está en [[Cómo usar las partituras#Desde Obsidian]].

## VS Code

`.vscode/` trae:

| Archivo | Qué hace |
|---|---|
| `extensions.json` | recomienda **Error Lens** (errores de sintaxis en la línea) |
| `tasks.json` | `Ctrl+Shift+B` arranca el motor; otra tarea abre la prueba MIDI |
| `settings.json` | oculta `node_modules` y **apaga el formato al guardar** |

Extensiones marcadas como **no recomendadas**, a propósito:

- **Strudel for VS Code** y **strudel-box**: tocan con su propio motor de audio y
  **no mandan MIDI**, así que nunca llegan a Sonar. Su `Ctrl+Enter` sonaría encima
  del motor local.
- **Prettier**: cambia comillas al formatear, y en Strudel **las comillas dobles son
  mini-notación y las simples no**. `.midi('…')` pasado a `.midi("…")` deja de funcionar.

## Problemas

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| `✗ No encuentro "Improviser - Strudel Out"` | loopMIDI cerrado o puerto con otro nombre | abre loopMIDI, revisa el nombre, **recarga la página** (el navegador solo ve los puertos que existían al cargar) |
| `Sin Web MIDI` | navegador sin Web MIDI, o permiso denegado | Chrome/Edge; candado de la barra → *Dispositivos MIDI* → Permitir |
| La página toca pero Sonar no recibe | puerto no activado en Sonar, o canal equivocado | *Preferences → MIDI → Devices*; entrada y canal de la pista |
| Sonar recibe pero no suena | pista de audio, sin sinte, o Input Echo apagado | pista de instrumento con Input Echo |
| Guardo y no cambia | el motor no está corriendo, o no le diste a Tocar | mira la terminal de `npm run dev`; pulsa Tocar una vez |
| Error con número de línea raro | el vocabulario se evalúa delante del patrón | resta las líneas de `2. Vocabulario/` |
| Notas dobles | dos rutas al mismo sonido (hardware → Sonar y hardware → Strudel → Sonar) | una sola ruta intencional por evento |

## Pendiente

- [ ] Crear el puerto `Improviser - Strudel Out` en loopMIDI
- [ ] Primera prueba real: `npm run prueba` → `STR - Bass` suena en Sonar
- [ ] Escribir los tres acompañamientos de la Fase 1
- [ ] Notas de setup: `8. Setup/1. Software/3. Strudel.md` y `4. loopMIDI.md` (ver [[8. Setup/0. Índice]])
- [ ] Comprobar que Obsidian no indexa `node_modules/`
