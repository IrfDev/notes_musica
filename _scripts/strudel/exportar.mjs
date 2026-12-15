// Evalúa un archivo de Strudel con el mismo Strudel que suena y devuelve sus notas, capa por capa,
// como JSON. Lo usa _scripts/exportar-strudel.py; no hace falta llamarlo a mano.
//
//   node exportar.mjs <archivo.js> [--ciclos N] [--partitura]
//
// No vive en 4. Instrumento/2. Strudel/.motor/ a propósito: LiveSync no lleva carpetas con punto, y
// este archivo tiene que llegar a fry. El .py lo copia a una caché fuera de la bóveda
// (~/.cache/musica-strudel/), junto a los node_modules del package-lock de 2. Strudel, y lo corre ahí.
//
// Qué toca el archivo: sus bloques `$:` juntos, o si no tiene, su última expresión (como el REPL).
// Las capas se separan por lo que suena: el canal MIDI si usa .midi(…, {midichan}), el sonido (.s)
// si no, y toda la percusión junta. A cada capa se le busca el nombre de la variable que la produce.
//
// --partitura quita lo que mueve las notas fuera de la rejilla con azar (.late(rand…), .nudge(rand…)):
// en la partitura un rasgueo humanizado es un acorde, no seis notas sueltas.
//
// Salida: { cpm, ciclos, partes: [{ clave, nombre, variables, sonido, banco, bateria, canal,
//           eventos: [{ t, dur, nota, vel }] }], sin_nota, avisos }
//   t y dur en ciclos; nota MIDI entera; vel 0–1 como la manda .midi(): gain × velocity (0.9 por omisión).
import fs from 'node:fs'
import { register } from 'node:module'
import path from 'node:path'

// stdout es solo para el JSON: lo que Strudel imprime al cargar va a stderr.
const imprimir = console.log.bind(console)
console.log = console.error

// @kabelsalat/web (lo importa @strudel/core) solo declara `module` para Vite; Node tomaría su `main`.
// register() en vez de registerHooks(): fry tiene Node 20 y la Mac 22.14, y ninguno trae registerHooks.
register('./cargador.mjs', import.meta.url)
const { Pattern, evalScope, evaluate, noteToMidi, freqToMidi, silence, stack } = await import('@strudel/core')
const { miniAllStrings } = await import('@strudel/mini')
const { transpiler } = await import('@strudel/transpiler')

const args = process.argv.slice(2)
const opcion = (nombre) => {
  const i = args.indexOf(nombre)
  return i >= 0 ? args.splice(i, 2)[1] : undefined
}
const bandera = (nombre) => {
  const i = args.indexOf(nombre)
  return i >= 0 && Boolean(args.splice(i, 1))
}
const ciclos = Number(opcion('--ciclos') ?? 128)
const partitura = bandera('--partitura')
const [archivo, carpetaStrudel] = args
if (!archivo) {
  console.error('uso: node exportar.mjs <archivo.js> [carpeta de 2. Strudel] [--ciclos N] [--partitura]')
  process.exit(1)
}
const fuente = fs.readFileSync(archivo, 'utf8')
const avisos = []

// Como el motor: a un acompañamiento se le antepone el vocabulario, en el mismo bloque.
const relativa = carpetaStrudel
  ? path.relative(carpetaStrudel, path.resolve(archivo)).split(path.sep).join('/').normalize('NFC')
  : ''
const VOCABULARIO = carpetaStrudel ? path.join(carpetaStrudel, '2. Vocabulario') : ''
const vocabulario = relativa.startsWith('1. Acompañamientos/') && fs.existsSync(VOCABULARIO)
  ? fs.readdirSync(VOCABULARIO)
      .filter((n) => n.endsWith('.js'))
      .sort((a, b) => a.localeCompare(b, 'es', { numeric: true }))
      .map((n) => fs.readFileSync(path.join(VOCABULARIO, n), 'utf8'))
  : []

// ── Lo que pone el navegador y aquí no existe ───────────────
// Visualizaciones, MIDI y audio no cambian las notas: devuelven el patrón tal cual.
const igual = function () {
  return this
}
for (const m of ['pianoroll', 'punchcard', 'scope', 'spiral', 'pitchwheel', 'spectrum', 'wordfall', 'markcss', 'midi', 'osc', 'color', 'colour']) {
  for (const nombre of [m, `_${m}`]) Pattern.prototype[nombre] = igual
}
// `$:` se convierte en `.p('$')`: se guardan en orden. Los que empiezan o terminan en _ están apagados.
const bloques = []
Pattern.prototype.p = function (id) {
  if (typeof id === 'string' && (id.startsWith('_') || id.endsWith('_'))) return silence
  bloques.push(this)
  return this
}
// Azar en el tiempo: en la partitura se quita. Un patrón de azar (rand, perlin…) es continuo: sus
// eventos no tienen `whole`.
const continuo = (x) => x instanceof Pattern && x.queryArc(0, 1).some((h) => !h.whole)
if (partitura) {
  for (const m of ['late', 'early', 'nudge']) {
    const original = Pattern.prototype[m]
    if (!original) continue
    Pattern.prototype[m] = function (...xs) {
      if (xs.some(continuo)) {
        avisos.push(`.${m}() con azar: en la partitura se quitó`)
        return this
      }
      return original.apply(this, xs)
    }
  }
}
let cpm = 30
const setcpm = (x) => (cpm = Number(x))
const setcps = (x) => (cpm = Number(x) * 60)

miniAllStrings()
await evalScope(
  import('@strudel/core'),
  import('@strudel/mini'),
  import('@strudel/tonal'),
  {
    setcpm, setCpm: setcpm, setcps, setCps: setcps,
    hush: () => silence, all: () => silence, each: () => silence,
    samples: async () => {}, midikeys: async () => () => silence,
    window: globalThis, OUT: 'OUT',
  },
)

// ── Evaluar ─────────────────────────────────────────────────
const fallar = (error) => {
  imprimir(JSON.stringify({ error }))
  process.exit(2)
}
const codigo = [...vocabulario, fuente].join('\n\n')
let final
try {
  ;({ pattern: final } = await evaluate(codigo, transpiler))
} catch (err) {
  // El transpilador da este error cuando la última línea no es una expresión (comentada, o una const).
  if (/without body expression/.test(err.message)) fallar('el archivo no toca nada: no tiene bloques $: y su última línea no es un patrón')
  fallar(`Strudel no pudo evaluarlo: ${err.message}`)
}
const total = bloques.length ? stack(...bloques) : final
if (!(total instanceof Pattern)) fallar('el archivo no termina en un patrón ni tiene bloques $:')

// Las variables de primer nivel (columna 0), para poner nombre a cada capa. Se evalúa otra vez,
// ahora terminando en un objeto con ellas; `typeof` evita el error si alguna no existe.
const sinComentarios = fuente.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:])\/\/.*$/gm, '$1')
const nombres = [...new Set([...sinComentarios.matchAll(/^(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=/gm)].map((m) => m[1]))]
let variables = {}
if (nombres.length) {
  bloques.length = 0
  // Claves sin comillas: el transpilador convierte las comillas dobles en mini-notación.
  const objeto = nombres.map((n) => `${n}: typeof ${n} === 'undefined' ? undefined : ${n}`).join(', ')
  try {
    ;({ pattern: variables } = await evaluate(`${codigo}\n;({ ${objeto} })`, transpiler))
  } catch {
    variables = {}
  }
}

// ── Las notas ───────────────────────────────────────────────
// Nombres de percusión de Strudel (los de las cajas de ritmos), sin el banco.
const PERCUSION = new Set(['bd', 'sd', 'rim', 'cp', 'hh', 'oh', 'cr', 'rd', 'ht', 'mt', 'lt', 'sh', 'cb', 'tb', 'perc', 'misc', 'fx'])
const esPercusion = (v) => typeof v.s === 'string' && PERCUSION.has(v.s.split(':')[0])
const altura = (v) => {
  if (v.note !== undefined) return typeof v.note === 'number' ? v.note : noteToMidi(v.note)
  if (v.freq !== undefined) return freqToMidi(v.freq)
  return undefined
}
const clave = (v) => (v.midichan !== undefined ? `canal ${v.midichan}` : esPercusion(v) ? 'percusión' : String(v.s ?? v.sound ?? 'sin sonido'))

const consultar = (patron) => patron.queryArc(0, ciclos).filter((h) => h.hasOnset())
const partes = new Map()
let sinNota = 0
for (const h of consultar(total)) {
  const v = typeof h.value === 'object' && h.value !== null ? h.value : { note: h.value }
  const bateria = esPercusion(v)
  const nota = bateria ? undefined : altura(v)
  if (!bateria && (nota === undefined || Number.isNaN(nota))) {
    sinNota++
    continue
  }
  const k = clave(v)
  if (!partes.has(k)) {
    partes.set(k, {
      clave: k, nombre: null, variables: [], sonido: v.s ?? null, banco: v.bank ?? null,
      bateria, canal: v.midichan ?? null, eventos: [],
    })
  }
  partes.get(k).eventos.push({
    t: h.whole.begin.valueOf(),
    dur: h.duration.valueOf(),
    nota: bateria ? String(v.s).split(':')[0] : Math.round(nota),
    vel: (v.gain ?? 1) * (v.velocity ?? 0.9),
  })
}

// Qué variables producen cada capa: las que, solas, suenan a esa capa y nada más, con todas sus notas
// (`hats` no nombra a la batería si el bombo viene de otra variable). Gana la última definida: la que
// envuelve a las otras, `tremelody` sobre `melodia`.
for (const nombre of nombres) {
  const p = variables?.[nombre]
  if (!(p instanceof Pattern)) continue
  let haps
  try {
    haps = consultar(p)
  } catch {
    continue
  }
  const claves = new Set(haps.map((h) => clave(typeof h.value === 'object' && h.value !== null ? h.value : {})))
  const [k] = claves
  if (claves.size === 1 && partes.get(k)?.eventos.length === haps.length) partes.get(k).variables.push(nombre)
}
for (const p of partes.values()) {
  p.nombre = p.variables.at(-1) ?? (p.bateria ? 'batería' : p.clave)
  p.eventos.sort((a, b) => a.t - b.t || String(a.nota).localeCompare(String(b.nota), 'en', { numeric: true }))
}

imprimir(JSON.stringify({ cpm, ciclos, partes: [...partes.values()], sin_nota: sinNota, avisos: [...new Set(avisos)] }))
