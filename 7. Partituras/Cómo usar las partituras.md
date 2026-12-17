# Cómo usar las partituras

Guía del día a día. Para la arquitectura, las decisiones y las trampas
conocidas, ve a [[Sistema de partituras]].

Las partituras viven aquí, dentro de la bóveda, versionadas en git junto a las
notas que las comentan. Cada una son dos archivos hermanos:

```
7. Partituras/2. Composiciones/Nocturno primer intento.mscz      ← editas esto en MuseScore
7. Partituras/2. Composiciones/Nocturno primer intento.musicxml  ← esto lo lee Obsidian
```

El `.mscz` es la **única fuente de verdad**. El `.musicxml` es derivado: se
puede borrar entero y regenerar. Nunca lo edites a mano.

## El ciclo de trabajo

```
1. Editas y guardas en MuseScore
2. ./_scripts/sync-partituras.py        ← regenera el .musicxml
3. git commit -am "qué cambiaste y por qué"   ← guarda la versión
```

El paso 3 es el que crea una versión. Guardar en MuseScore **sobrescribe**;
solo el commit deja un punto al que volver.

### Desde Obsidian

El paso 2 también se hace sin terminal. El plugin **Exportar Strudel** corre
el mismo `sync-partituras.py` y muestra lo que dice en una ventana. Debajo
lista los `.musicxml` que convirtió, con *Abrir el .mscz* (abre MuseScore) y
*Mostrar* (la carpeta).

| Desde | Qué hace |
|---|---|
| la paleta (`Cmd/Ctrl+P`) → *Exportar Strudel: Sincronizar partituras* | el paso 2: convierte lo que cambió |
| … *Ver qué partituras sincronizaría* | `--dry-run`: lista lo pendiente y los huérfanos, sin convertir |
| … *Reconvertir todas las partituras* | `--force`: las convierte todas otra vez |
| el icono de la partitura en la barra izquierda | lo mismo que *Sincronizar partituras* |
| un bloque `sincronizar-partituras` en una nota | los tres, como botones |

El bloque va vacío, porque el script recorre toda la carpeta:

````markdown
```sincronizar-partituras
```
````

- **Si una partitura falla**, el script sigue con las demás y la ventana lo
  marca en rojo: *Terminó, pero una no se convirtió*. El nombre está al final
  de la salida.
- No hay commit desde Obsidian: el paso 3 sigue siendo tuyo.
- Cómo se instala el plugin, y por qué corre en tu shell de login:
  [[4. Instrumento/2. Strudel/README#Desde Obsidian]].

## Ver el historial

```
./_scripts/historial.py                 # lo último de todo
./_scripts/historial.py nocturno        # el historial de una partitura
```

Te dice, para cada versión, cuándo fue, qué escribiste como motivo, y **qué
cambió musicalmente**:

```
  2026-02-10  f5396f3  [enlaces-v1]
  Enlaces arpegios: el Sol# del c.12 suena forzado, lo subo a La
     c.9    Piano              Sol#4 -> La4
```

Detecta alturas, alteraciones, octavas, figuras rítmicas y puntillos, por
compás y por instrumento. **No** traduce dinámicas, articulaciones, ligaduras
ni textos — git sí los versiona y los restaura, pero no te los narra.

Para comparar dos archivos sueltos:

```
./_scripts/diff-musical.py vieja.musicxml nueva.musicxml
```

### Qué cambió en una obra desde tu último commit

```
./_scripts/cambios-obra.py louise               # qué cambió desde tu último commit
./_scripts/cambios-obra.py louise --historial   # tus commits, sin los de la Pi
```

Mira la `fuente` de la obra (la de su `0. Obra.md`) y se salta los commits
de la Pi. La Pi commitea lo que trae LiveSync cada ~5 minutos, así que
«desde el último commit» a secas sería «desde hace 5 minutos». Los cuenta
(«3 commits de la Pi después»), pero compara contra el último commit **tuyo**.
Si guardaste en MuseScore y el `.musicxml` quedó viejo, primero lo regenera,
y después te lo dice en lenguaje musical, como `historial.py`. Si la fuente
es un strudel, es el diff de git del `.strudel.js`. Viene bien antes del
commit de sesión (`<Obra> NN: qué cambió`).

En Obsidian, cada nota de una obra con `fuente` tiene un botón en la
cabecera (arriba a la derecha) con *Qué cambió*, *Historial*, *Abrir* la
fuente y *Sincronizar partituras*. Si la fuente es un strudel, también trae
*Strudel → MuseScore* y *Exportar todo*. Los mismos están en la paleta:
*Exportar Strudel: Qué cambió en la obra de esta nota…*

## Marcar un hito

```
git tag -a nocturno-v1 -m "La versión que le mostré a Fabs"
```

La etiqueta aparece luego en el historial junto al commit.

## Recuperar una versión vieja

```
git log --oneline -- "7. Partituras/2. Composiciones/Nocturno primer intento.mscz"
git show <hash>:"7. Partituras/2. Composiciones/Nocturno primer intento.mscz" > /tmp/vieja.mscz
```

Sale byte por byte idéntica al original. Abre en MuseScore tal cual estaba.

## Incrustar una partitura en una nota

Ruta **relativa a la raíz de la bóveda**, dentro de un bloque `verovio`.
No sirve una ruta absoluta (`/Users/...`) ni una relativa a la nota: Verovio
busca en el índice de Obsidian, no en el disco, y devuelve
*"file not found"*.

```verovio
7. Partituras/2. Composiciones/Dawn Chorus - arpegios.musicxml
scale: 40
adjustPageHeight: true
```

Las opciones van **después** de la ruta, una por línea.

| Opción | Qué hace |
|---|---|
| `scale: 40` | Tamaño del grabado (35–45 suele quedar bien dentro de una nota) |
| `measureRange: 12` | Muestra un solo compás |
| `adjustPageHeight: true` | Recorta el alto sobrante |
| `darkMode: true` | Invierte para tema oscuro |

Al hacer clic en el pentagrama se abre el editor de Verovio en el panel
lateral. El botón de play reproduce por MIDI resaltando las notas.

### Un solo compás

```verovio
7. Partituras/2. Composiciones/Nocturno primer intento.musicxml
measureRange: 3
scale: 50
```

### Notación corta, sin MuseScore

Para un ejemplo de dos compases, el mismo bloque acepta ABC directo:

```verovio
X:1
M:4/4
L:1/4
K:G
|: G2 B2 | d4 :|
```

## Tres cosas que se olvidan

- **Solo `.musicxml` sin comprimir.** Los `.mxl` son ZIP y no funcionan.
- **No uses MusicXML como formato de trabajo**, aunque MuseScore lo abra: cada
  ida y vuelta borra el mezclador y reescribe el estilo.
- **Sin `:` en los nombres**, rompe las rutas.

El resto de las trampas —normalización de acentos, cómo git escapa las tildes—
está en [[Sistema de partituras]].

## En otra máquina

El filtro de diff musical vive en `.git/config`, que no se versiona. Una vez
por clon:

```
./_scripts/configurar-git.sh
```

## Todos los comandos

```
./_scripts/sync-partituras.py            # regenera el MusicXML que cambió
./_scripts/sync-partituras.py --dry-run  # qué haría, sin tocar nada
./_scripts/sync-partituras.py --force    # reconvierte todo
./_scripts/historial.py [partitura]      # historial con cambios musicales
./_scripts/cambios-obra.py <obra>        # qué cambió desde tu último commit (--historial: tus commits)
./_scripts/diff-musical.py a.xml b.xml   # comparar dos archivos
./_scripts/ordenar-downloads.py          # ordena .mscz sueltos en ~/Downloads
./_scripts/verificar-bloques.py          # revisa que los bloques verovio resuelvan
./_scripts/configurar-git.sh             # activa el diff musical (una vez)
```
