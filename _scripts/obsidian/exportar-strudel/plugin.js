// Exportar Strudel: el plugin de Obsidian de tres scripts de _scripts/.
//
//   exportar-strudel.py   un strudel → .mid, partitura de MuseScore y sesión de SoundCraft
//   sync-partituras.py    los .mscz de 7. Partituras/ → su .musicxml, el que leen los bloques verovio
//   cambios-obra.py       qué cambió en la fuente de una obra desde tu último commit, y su historial
//
// En las notas de una obra con fuente pone un botón en la cabecera con lo que se puede hacer con ella.
// No hace nada que los scripts no hagan: los corre en un shell de login (para que encuentren python3,
// node y MuseScore como en la terminal) y muestra lo que dicen. Lo carga main.js, el cargador instalado
// en .obsidian/plugins/exportar-strudel/. Cómo se usa: 4. Instrumento/2. Strudel/README.md, sección
// «Exportar a MIDI, MuseScore y SoundCraft», y 7. Partituras/Cómo usar las partituras.md.
'use strict';

const { Modal, FuzzySuggestModal, Menu, Notice, Platform } = require('obsidian');
const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');

const OBRA = /^3\. Composiciones\/([^/]+)\//;
const FICHA = /^3\. Composiciones\/([^/]+)\/0\. Obra\.md$/;
const PARTITURAS = '7. Partituras';

// Las líneas del informe de exportar-strudel.py que nombran un archivo:
// «  nuevo    4. Instrumento/…/render/Nocturno.mid».
const LINEA_ARCHIVO = /^ {2}(nuevo|cambia|igual|escrito) +(\S.*?)\s*$/;
// Las de sync-partituras.py, relativas a 7. Partituras/: «  → 2. Composiciones/Nocturno.musicxml».
const LINEA_PARTITURA = /^ {2}→ (\S.*?)\s*$/;
// La de cambios-obra.py: «  fuente   4. Instrumento/…/1. Nocturno.strudel.js».
const LINEA_FUENTE = /^ {2}fuente +(\S.*?)\s*$/;

/** Los archivos que el informe dice que escribió (o que ya estaban iguales) y que existen. */
function archivosDelInforme(base, salida) {
	const vistos = new Map();
	for (const linea of salida.split('\n')) {
		const m = LINEA_ARCHIVO.exec(linea);
		if (m && fs.existsSync(path.join(base, m[2]))) vistos.set(m[2], m[1]);
	}
	return [...vistos].map(([ruta, estado]) => ({ ruta, estado }));
}

/** Los .musicxml que sync-partituras convirtió y que existen; «Abrir» abre su .mscz, no el derivado. */
function partiturasDelInforme(base, salida) {
	const vistas = new Map();
	for (const linea of salida.split('\n')) {
		const m = LINEA_PARTITURA.exec(linea);
		if (!m) continue;
		const ruta = `${PARTITURAS}/${m[1]}`;
		if (!fs.existsSync(path.join(base, ruta))) continue;
		const mscz = ruta.replace(/\.musicxml$/, '.mscz');
		vistas.set(ruta, { ruta, estado: 'convertida', abrir: mscz, abrirTexto: 'Abrir el .mscz' });
	}
	return [...vistas.values()];
}

/** La fuente que miró cambios-obra.py, para abrirla desde la ventana. */
function fuenteDelInforme(base, salida) {
	const m = salida.split('\n').map((l) => LINEA_FUENTE.exec(l)).find(Boolean);
	return m && fs.existsSync(path.join(base, m[1])) ? [{ ruta: m[1], estado: 'fuente' }] : [];
}

/** sync-partituras sale con 0 aunque MuseScore falle en alguna: lo dice en «Listo: 3 convertidos, 1 fallaron». */
function fallosDePartituras(salida) {
	const m = /^Listo: .*, (\d+) fallaron\s*$/m.exec(salida);
	if (!m) return null;
	return m[1] === '1'
		? 'Terminó, pero una no se convirtió: está al final de la salida.'
		: `Terminó, pero ${m[1]} no se convirtieron: están al final de la salida.`;
}

const HERRAMIENTAS = {
	strudel: {
		titulo: 'Exportar Strudel',
		script: '_scripts/exportar-strudel.py',
		modos: {
			todo: { nombre: 'Exportar', args: [] },
			mid: { nombre: 'Solo MIDI', args: ['--mid'] },
			musescore: { nombre: 'Solo MuseScore', args: ['--musescore'], pideDestino: true },
			comprobar: { nombre: 'Comprobar', args: ['--comprobar'], soloLee: true },
			forzar: { nombre: 'Forzar…', args: ['--forzar'], confirmar: true },
		},
		archivos: archivosDelInforme,
		fallos: () => null,
	},
	partituras: {
		titulo: 'Partituras',
		script: '_scripts/sync-partituras.py',
		modos: {
			sincronizar: { nombre: 'Sincronizar', args: [] },
			ver: { nombre: 'Ver qué haría', args: ['--dry-run'], soloLee: true },
			reconvertir: { nombre: 'Reconvertir todas', args: ['--force'] },
		},
		archivos: partiturasDelInforme,
		fallos: fallosDePartituras,
	},
	obra: {
		titulo: 'Obra',
		script: '_scripts/cambios-obra.py',
		modos: {
			cambios: { nombre: 'Qué cambió', args: [] },
			historial: { nombre: 'Historial', args: ['--historial'] },
		},
		archivos: fuenteDelInforme,
		fallos: () => null,
	},
};
const MODOS = HERRAMIENTAS.strudel.modos;
// sync-partituras recorre la carpeta entera: no hay que elegir nada.
const TODAS_LAS_PARTITURAS = { etiqueta: PARTITURAS, args: [] };

// ------------------------------------------------------------------ qué exportar

function nombreDe(ruta) {
	return path.posix.basename(ruta).replace(/(\.strudel)?\.js$/, '');
}

function fuenteDeObra(carpeta, fm) {
	const fuente = String((fm && fm.fuente) || '');
	if (!/\.js$/.test(fuente)) {
		return { error: `${carpeta} no tiene un strudel como fuente (formato: ${(fm && fm.formato) || 'sin formato'})` };
	}
	return { etiqueta: (fm && fm.titulo) || carpeta, args: [fuente] };
}

function fichaDe(app, carpeta) {
	const ficha = app.vault.getAbstractFileByPath(`3. Composiciones/${carpeta}/0. Obra.md`);
	const cache = ficha && app.metadataCache.getFileCache(ficha);
	return (cache && cache.frontmatter) || {};
}

/** Lo que se exporta desde una nota: el strudel mismo, o la fuente de la obra en cuya carpeta está. */
function objetivoDeNota(app, ruta) {
	if (/\.js$/.test(ruta)) return { etiqueta: nombreDe(ruta), args: [ruta] };
	const m = OBRA.exec(ruta);
	return m ? fuenteDeObra(m[1], fichaDe(app, m[1])) : null;
}

/** El bloque ```exportar-strudel```: líneas «clave: valor», todas opcionales. */
function objetivoDeBloque(app, texto, rutaNota) {
	const campos = {};
	for (const linea of texto.split('\n')) {
		const limpia = linea.trim();
		if (!limpia || limpia.startsWith('#')) continue;
		const m = /^(archivo|obra|compas|ciclos|destino)\s*:\s*(.*)$/.exec(limpia);
		if (!m) return { error: `no entiendo «${limpia}». Claves: archivo, obra, compas, ciclos, destino` };
		campos[m[1]] = m[2].trim().replace(/^(["'])(.*)\1$/, '$2');
	}
	let objetivo;
	if (campos.archivo) {
		let ruta = campos.archivo;
		const enlace = /^\[\[([^|\]]+)(\|[^\]]*)?\]\]$/.exec(ruta);
		if (enlace) {
			const destino = app.metadataCache.getFirstLinkpathDest(enlace[1], rutaNota);
			if (!destino) return { error: `no encuentro ${ruta}` };
			ruta = destino.path;
		}
		objetivo = { etiqueta: nombreDe(ruta), args: [ruta] };
	} else if (campos.obra) {
		objetivo = { etiqueta: campos.obra, args: ['--obra', campos.obra] };
	} else {
		objetivo = objetivoDeNota(app, rutaNota) || {
			error: 'no sé qué strudel exportar: escribe «archivo: <ruta>» u «obra: <nombre>» en el bloque, ' +
				'o ponlo en una nota de 3. Composiciones/',
		};
	}
	if (objetivo.error) return objetivo;
	for (const clave of ['compas', 'ciclos', 'destino']) {
		if (campos[clave]) objetivo.args.push('--' + clave, campos[clave]);
	}
	return objetivo;
}

/** Para elegir a mano: primero las obras con strudel, después todos los .strudel.js, el más reciente arriba. */
function candidatos(app) {
	const obras = [];
	for (const archivo of app.vault.getMarkdownFiles()) {
		const m = FICHA.exec(archivo.path);
		if (!m) continue;
		const objetivo = fuenteDeObra(m[1], fichaDe(app, m[1]));
		if (!objetivo.error) obras.push(Object.assign(objetivo, { texto: `${objetivo.etiqueta} · obra · ${objetivo.args[0]}` }));
	}
	const strudels = app.vault.getFiles()
		.filter((f) => f.path.endsWith('.strudel.js') && !/(^|\/)(node_modules|render)\//.test(f.path))
		.sort((a, b) => b.stat.mtime - a.stat.mtime)
		.map((f) => ({ etiqueta: nombreDe(f.path), args: [f.path], texto: f.path }));
	return obras.sort((a, b) => a.etiqueta.localeCompare(b.etiqueta)).concat(strudels);
}

/** Las obras de 3. Composiciones/ con `fuente` en su 0. Obra.md, sea partitura o strudel. */
function obrasConFuente(app) {
	return app.vault.getMarkdownFiles()
		.map((f) => FICHA.exec(f.path))
		.filter(Boolean)
		.map((m) => objetivoDeObra(app, m[1]))
		.filter((o) => !o.error)
		.sort((a, b) => a.etiqueta.localeCompare(b.etiqueta));
}

/** Lo que cambios-obra.py necesita: la carpeta de la obra. Guarda la fuente para el menú de la cabecera. */
function objetivoDeObra(app, carpeta) {
	if (!app.vault.getAbstractFileByPath(`3. Composiciones/${carpeta}/0. Obra.md`)) {
		return { error: `${carpeta} no tiene 0. Obra.md, así que no sé cuál es su fuente` };
	}
	const fm = fichaDe(app, carpeta);
	const fuente = String(fm.fuente || '');
	if (!fuente) return { error: `${carpeta} no tiene \`fuente\` en 0. Obra.md` };
	return { etiqueta: fm.titulo || carpeta, args: [carpeta], carpeta, fuente, strudel: /\.js$/.test(fuente) };
}

/** ¿Es este strudel la fuente de alguna obra? Si no, exportar-strudel.py no sabe dónde poner la partitura. */
function esFuenteDeObra(app, ruta) {
	return obrasConFuente(app).some((o) => o.fuente === ruta);
}

/** Las carpetas de 7. Partituras/ donde puede ir una partitura (sync-partituras solo recorre esa). */
function carpetasDePartituras(app) {
	return app.vault.getAllLoadedFiles()
		.filter((f) => f.children && (f.path === PARTITURAS || f.path.startsWith(PARTITURAS + '/')))
		.map((f) => f.path)
		.filter((ruta) => !/(^|\/)(_legacy|\.mscbackup)(\/|$)/.test(ruta))
		.sort((a, b) => a.localeCompare(b));
}

// ------------------------------------------------------------------ correr un script

function cita(arg) {
	return /^[\w./=:-]+$/.test(arg) ? arg : `"${arg}"`;
}

function shellDeLogin() {
	return process.env.SHELL || (Platform.isMacOS ? '/bin/zsh' : '/bin/bash');
}

/** Corre un script de _scripts/ como en la terminal. Devuelve el proceso; al terminar llama fin(código, error). */
function correr(base, script, args, escribir, fin) {
	// «exec python3 "$@"»: los argumentos van tal cual, sin pasar por las comillas del shell.
	const nombre = path.posix.basename(script, '.py');
	const proceso = spawn(shellDeLogin(), ['-l', '-c', 'exec python3 "$@"', nombre, script, ...args], {
		cwd: base,
		env: Object.assign({}, process.env, { PYTHONUNBUFFERED: '1', PYTHONIOENCODING: 'utf-8' }),
		stdio: ['ignore', 'pipe', 'pipe'],
	});
	proceso.stdout.setEncoding('utf8');
	proceso.stderr.setEncoding('utf8');
	proceso.stdout.on('data', escribir);
	proceso.stderr.on('data', escribir);
	let terminado = false;
	const terminar = (codigo, error) => {
		if (!terminado) {
			terminado = true;
			fin(codigo, error);
		}
	};
	proceso.on('error', (error) => terminar(null, error));
	proceso.on('close', (codigo) => terminar(codigo, null));
	return proceso;
}

function electron() {
	try {
		return require('electron');
	} catch (e) {
		return null;
	}
}

// ------------------------------------------------------------------ ventanas

class Salida extends Modal {
	constructor(plugin, herramienta, objetivo, modo) {
		super(plugin.app);
		this.plugin = plugin;
		this.herramienta = herramienta;
		this.objetivo = objetivo;
		this.modo = modo;
		this.texto = '';
		this.construida = false;
		this.terminada = false;
	}

	onOpen() {
		if (this.construida) return; // se cerró mientras corría y se volvió a abrir
		this.construida = true;
		const base = this.app.vault.adapter.getBasePath();
		const { script } = this.herramienta;
		const args = [...this.objetivo.args, ...this.modo.args];
		this.titleEl.setText(`${this.modo.nombre.replace('…', '')} · ${this.objetivo.etiqueta}`);
		const c = this.contentEl;
		c.addClass('exportar-strudel-salida');
		c.createDiv({ cls: 'exportar-strudel-comando', text: ['./' + script, ...args].map(cita).join(' ') });
		this.pre = c.createEl('pre');
		this.estado = c.createDiv({ cls: 'exportar-strudel-estado', text: 'Corriendo…' });
		this.lista = c.createDiv({ cls: 'exportar-strudel-archivos' });
		const botones = c.createDiv({ cls: 'modal-button-container' });
		this.detener = botones.createEl('button', { text: 'Detener', cls: 'mod-warning' });
		this.detener.addEventListener('click', () => this.proceso && this.proceso.kill());
		botones.createEl('button', { text: 'Cerrar', cls: 'mod-cta' }).addEventListener('click', () => this.close());

		this.plugin.corriendo = this;
		this.proceso = correr(base, script, args, (trozo) => this.escribir(trozo), (codigo, error) => this.fin(base, codigo, error));
	}

	escribir(trozo) {
		this.texto += trozo;
		this.pre.setText(this.texto);
		this.pre.scrollTop = this.pre.scrollHeight;
	}

	fin(base, codigo, error) {
		this.terminada = true;
		this.plugin.corriendo = null;
		this.detener.remove();
		const fallos = codigo === 0 && !error ? this.herramienta.fallos(this.texto) : null;
		let resumen;
		if (error) resumen = `No pude correr el script: ${error.message}`;
		else if (fallos) resumen = fallos;
		else if (codigo === 0) resumen = this.modo.soloLee ? 'Listo: no se escribió nada.' : 'Listo.';
		else if (codigo === null) resumen = 'Detenido.';
		else resumen = `Falló (código ${codigo}): el error está al final de la salida.`;
		this.estado.setText(resumen);
		this.estado.toggleClass('mod-error', codigo !== 0 || !!fallos);
		if (codigo === 0 && !this.modo.soloLee) this.listar(base);
		if (!this.containerEl.isConnected) new Notice(`${this.herramienta.titulo} · ${this.objetivo.etiqueta}: ${resumen}`, 8000);
	}

	listar(base) {
		const shell = (electron() || {}).shell;
		for (const { ruta, estado, abrir, abrirTexto } of this.herramienta.archivos(base, this.texto)) {
			const fila = this.lista.createDiv({ cls: 'exportar-strudel-archivo' });
			fila.createSpan({ cls: 'exportar-strudel-marca', text: estado });
			fila.createSpan({ text: ruta });
			if (!shell) continue;
			const absoluta = path.join(base, ruta);
			const paraAbrir = abrir && fs.existsSync(path.join(base, abrir)) ? path.join(base, abrir) : absoluta;
			fila.createEl('button', { text: paraAbrir === absoluta ? 'Abrir' : abrirTexto }).addEventListener('click', () => shell.openPath(paraAbrir));
			fila.createEl('button', { text: 'Mostrar' }).addEventListener('click', () => shell.showItemInFolder(absoluta));
		}
	}
}

class Confirmar extends Modal {
	constructor(app, objetivo, seguir) {
		super(app);
		this.objetivo = objetivo;
		this.seguir = seguir;
	}

	onOpen() {
		this.titleEl.setText('¿Pisar tus ediciones?');
		this.contentEl.createEl('p', {
			text: `Con --forzar se reescriben la partitura y la sesión de ${this.objetivo.etiqueta} aunque las hayas ` +
				'cambiado en MuseScore o en SoundCraft. La sesión de SoundCraft no está en git: lo que hayas hecho ahí ' +
				'se pierde. La partitura solo se recupera si está en un commit.',
		});
		const botones = this.contentEl.createDiv({ cls: 'modal-button-container' });
		botones.createEl('button', { text: 'Cancelar' }).addEventListener('click', () => this.close());
		botones.createEl('button', { text: 'Forzar', cls: 'mod-warning' }).addEventListener('click', () => {
			this.close();
			this.seguir();
		});
	}
}

class Elegir extends FuzzySuggestModal {
	constructor(plugin, modo) {
		super(plugin.app);
		this.plugin = plugin;
		this.modo = modo;
		this.setPlaceholder(`${MODOS[modo].nombre.replace('…', '')}: ¿qué strudel?`);
	}

	getItems() {
		return candidatos(this.app);
	}

	getItemText(item) {
		return item.texto;
	}

	onChooseItem(item) {
		ejecutar(this.plugin, 'strudel', item, this.modo);
	}
}

class ElegirObra extends FuzzySuggestModal {
	constructor(plugin, modo) {
		super(plugin.app);
		this.plugin = plugin;
		this.modo = modo;
		this.setPlaceholder(`${HERRAMIENTAS.obra.modos[modo].nombre}: ¿qué obra?`);
	}

	getItems() {
		return obrasConFuente(this.app);
	}

	getItemText(item) {
		return `${item.etiqueta} · ${item.fuente}`;
	}

	onChooseItem(item) {
		ejecutar(this.plugin, 'obra', item, this.modo);
	}
}

/** Para un strudel que no es la fuente de una obra: en qué carpeta de 7. Partituras/ va su partitura. */
class ElegirCarpeta extends FuzzySuggestModal {
	constructor(plugin, objetivo, seguir) {
		super(plugin.app);
		this.objetivo = objetivo;
		this.seguir = seguir;
		this.setPlaceholder(`${objetivo.etiqueta} no es la fuente de ninguna obra: ¿en qué carpeta va la partitura?`);
	}

	getItems() {
		return carpetasDePartituras(this.app);
	}

	getItemText(item) {
		return item;
	}

	onChooseItem(item) {
		this.seguir(item);
	}
}

function ejecutar(plugin, clave, objetivo, modo) {
	const herramienta = HERRAMIENTAS[clave];
	if (objetivo.error) {
		new Notice(`${herramienta.titulo}: ${objetivo.error}`, 10000);
		return;
	}
	// Uno a la vez, aunque sean scripts distintos: los dos pueden lanzar MuseScore.
	if (plugin.corriendo) {
		new Notice(`${herramienta.titulo}: todavía corre ${plugin.corriendo.herramienta.script}`);
		plugin.corriendo.open();
		return;
	}
	const abrir = (extra = []) => new Salida(plugin, herramienta, { etiqueta: objetivo.etiqueta, args: [...objetivo.args, ...extra] }, herramienta.modos[modo]).open();
	const sinDestino = !objetivo.args.some((a) => a === '--destino' || a === '--obra');
	if (herramienta.modos[modo].pideDestino && sinDestino && !esFuenteDeObra(plugin.app, objetivo.args[0])) {
		new ElegirCarpeta(plugin, objetivo, (carpeta) => abrir(['--destino', carpeta])).open();
	} else if (herramienta.modos[modo].confirmar) new Confirmar(plugin.app, objetivo, () => abrir()).open();
	else abrir();
}

function desdeLaNota(plugin, modo) {
	const activa = plugin.app.workspace.getActiveFile();
	const objetivo = activa && objetivoDeNota(plugin.app, activa.path);
	if (objetivo && !objetivo.error) return ejecutar(plugin, 'strudel', objetivo, modo);
	if (objetivo) new Notice('Exportar Strudel: ' + objetivo.error, 8000);
	new Elegir(plugin, modo).open();
}

function partituras(plugin, modo) {
	ejecutar(plugin, 'partituras', TODAS_LAS_PARTITURAS, modo);
}

/** La obra de la nota abierta; si la nota no es de una obra con fuente, se elige. */
function obraDeLaNota(plugin, modo) {
	const activa = plugin.app.workspace.getActiveFile();
	const m = activa && OBRA.exec(activa.path);
	const objetivo = m && objetivoDeObra(plugin.app, m[1]);
	if (objetivo && !objetivo.error) return ejecutar(plugin, 'obra', objetivo, modo);
	if (objetivo) new Notice('Obra: ' + objetivo.error, 8000);
	new ElegirObra(plugin, modo).open();
}

// ------------------------------------------------------------------ el botón de la cabecera

function menuDeObra(plugin, obra, evento) {
	const menu = new Menu();
	const item = (titulo, icono, accion) => menu.addItem((i) => i.setTitle(titulo).setIcon(icono).onClick(accion));
	item('Qué cambió desde tu último commit', 'git-compare', () => ejecutar(plugin, 'obra', obra, 'cambios'));
	item('Historial (sin los commits de la Pi)', 'history', () => ejecutar(plugin, 'obra', obra, 'historial'));
	menu.addSeparator();
	if (obra.strudel) {
		const fuente = { etiqueta: obra.etiqueta, args: [obra.fuente] };
		item('Strudel → MuseScore', 'file-music', () => ejecutar(plugin, 'strudel', fuente, 'musescore'));
		item('Exportar todo (MIDI, MuseScore, SoundCraft)', 'music', () => ejecutar(plugin, 'strudel', fuente, 'todo'));
	}
	const shell = (electron() || {}).shell;
	if (shell) {
		const absoluta = path.join(plugin.app.vault.adapter.getBasePath(), obra.fuente);
		item(obra.strudel ? 'Abrir el strudel' : 'Abrir en MuseScore', 'external-link', () => shell.openPath(absoluta));
	}
	menu.addSeparator();
	item('Sincronizar partituras', 'refresh-cw', () => partituras(plugin, 'sincronizar'));
	menu.showAtMouseEvent(evento);
}

/** Un botón en la cabecera de cada nota de una obra con fuente; se quita si la pestaña pasa a otra nota. */
function ponerBotones(plugin) {
	const vistas = plugin.app.workspace.getLeavesOfType('markdown').map((hoja) => hoja.view);
	for (const vista of [...plugin.botones.keys()]) if (!vistas.includes(vista)) plugin.botones.delete(vista); // pestañas cerradas
	for (const vista of vistas) {
		const m = vista.file && OBRA.exec(vista.file.path);
		const obra = m && objetivoDeObra(plugin.app, m[1]);
		const clave = obra && !obra.error ? `${obra.carpeta}|${obra.fuente}` : null;
		const puesto = plugin.botones.get(vista);
		if (puesto && puesto.clave === clave) continue;
		if (puesto) {
			puesto.el.remove();
			plugin.botones.delete(vista);
		}
		if (!clave) continue;
		const el = vista.addAction('list-music', `${obra.etiqueta}: qué cambió, historial, exportar`, (evento) => menuDeObra(plugin, obra, evento));
		plugin.botones.set(vista, { clave, el });
	}
}

// ------------------------------------------------------------------ los bloques y los comandos

function botonesDe(plugin, clave, objetivo, el) {
	const botones = el.createDiv({ cls: 'exportar-strudel-botones' });
	for (const [id, modo] of Object.entries(HERRAMIENTAS[clave].modos)) {
		const primero = id === Object.keys(HERRAMIENTAS[clave].modos)[0];
		const boton = botones.createEl('button', { text: modo.nombre, cls: primero ? 'mod-cta' : modo.confirmar ? 'mod-warning' : '' });
		boton.addEventListener('click', () => ejecutar(plugin, clave, objetivo, id));
	}
}

function dibujarBloque(plugin, texto, el, ctx) {
	el.addClass('exportar-strudel-bloque');
	const objetivo = objetivoDeBloque(plugin.app, texto, ctx.sourcePath);
	if (objetivo.error) {
		el.createDiv({ cls: 'exportar-strudel-error', text: 'Exportar Strudel: ' + objetivo.error });
		return;
	}
	el.createDiv({ cls: 'exportar-strudel-objetivo', text: `${objetivo.etiqueta} · ${objetivo.args.map(cita).join(' ')}` });
	botonesDe(plugin, 'strudel', objetivo, el);
}

/** El bloque ```sincronizar-partituras```: va vacío, porque el script recorre toda la carpeta. */
function dibujarPartituras(plugin, texto, el) {
	el.addClass('exportar-strudel-bloque');
	const sobra = texto.split('\n').map((l) => l.trim()).find((l) => l && !l.startsWith('#'));
	if (sobra) {
		el.createDiv({
			cls: 'exportar-strudel-error',
			text: `Partituras: el bloque va vacío (sobra «${sobra}»). El script sincroniza toda la carpeta ${PARTITURAS}/.`,
		});
		return;
	}
	el.createDiv({ cls: 'exportar-strudel-objetivo', text: `${PARTITURAS}/ · ./${HERRAMIENTAS.partituras.script}` });
	botonesDe(plugin, 'partituras', TODAS_LAS_PARTITURAS, el);
}

const CSS = `
.exportar-strudel-salida pre { max-height: 50vh; overflow: auto; font-size: var(--font-smallest); white-space: pre; user-select: text; }
.exportar-strudel-comando { font-family: var(--font-monospace); font-size: var(--font-smallest); color: var(--text-muted); user-select: text; }
.exportar-strudel-estado { font-weight: var(--font-semibold); margin: .5em 0; }
.exportar-strudel-estado.mod-error, .exportar-strudel-error { color: var(--text-error); }
.exportar-strudel-archivo { display: flex; gap: .5em; align-items: center; font-size: var(--font-smaller); margin: .2em 0; }
.exportar-strudel-archivo span:nth-child(2) { flex: 1; font-family: var(--font-monospace); word-break: break-all; }
.exportar-strudel-marca { color: var(--text-muted); min-width: 4.5em; }
.exportar-strudel-bloque { border: 1px solid var(--background-modifier-border); border-radius: var(--radius-m); padding: .6em .8em; }
.exportar-strudel-objetivo { font-size: var(--font-smaller); color: var(--text-muted); margin-bottom: .5em; word-break: break-all; }
.exportar-strudel-botones { display: flex; flex-wrap: wrap; gap: .5em; }
`;

function cargar(plugin) {
	plugin.corriendo = null;
	if (typeof document !== 'undefined') {
		const estilo = document.createElement('style');
		estilo.textContent = CSS;
		document.head.appendChild(estilo);
		plugin.register(() => estilo.remove());
	}
	plugin.addCommand({ id: 'exportar', name: 'Exportar el strudel de esta nota (MIDI, MuseScore, SoundCraft)', callback: () => desdeLaNota(plugin, 'todo') });
	plugin.addCommand({ id: 'solo-mid', name: 'Exportar solo el MIDI', callback: () => desdeLaNota(plugin, 'mid') });
	plugin.addCommand({ id: 'solo-musescore', name: 'Strudel → MuseScore (solo la partitura)', callback: () => desdeLaNota(plugin, 'musescore') });
	plugin.addCommand({ id: 'comprobar', name: 'Comprobar qué exportaría, sin escribir nada', callback: () => desdeLaNota(plugin, 'comprobar') });
	plugin.addCommand({ id: 'forzar', name: 'Exportar pisando ediciones (--forzar)', callback: () => desdeLaNota(plugin, 'forzar') });
	plugin.addCommand({ id: 'elegir', name: 'Elegir qué strudel exportar', callback: () => new Elegir(plugin, 'todo').open() });
	plugin.addCommand({ id: 'partituras-sincronizar', name: 'Sincronizar partituras (MuseScore → MusicXML)', callback: () => partituras(plugin, 'sincronizar') });
	plugin.addCommand({ id: 'partituras-ver', name: 'Ver qué partituras sincronizaría, sin convertir nada', callback: () => partituras(plugin, 'ver') });
	plugin.addCommand({ id: 'partituras-reconvertir', name: 'Reconvertir todas las partituras (--force)', callback: () => partituras(plugin, 'reconvertir') });
	plugin.addCommand({ id: 'obra-cambios', name: 'Qué cambió en la obra de esta nota desde tu último commit', callback: () => obraDeLaNota(plugin, 'cambios') });
	plugin.addCommand({ id: 'obra-historial', name: 'Historial de la obra de esta nota (sin los commits de la Pi)', callback: () => obraDeLaNota(plugin, 'historial') });
	plugin.addCommand({
		id: 'recargar',
		name: 'Recargar el plugin (después de un cambio en plugin.js)',
		callback: async () => {
			const id = plugin.manifest.id;
			await plugin.app.plugins.disablePlugin(id);
			await plugin.app.plugins.enablePlugin(id);
			new Notice('Exportar Strudel: recargado');
		},
	});
	plugin.addRibbonIcon('music', 'Exportar Strudel', () => desdeLaNota(plugin, 'todo'));
	plugin.addRibbonIcon('file-music', 'Sincronizar partituras (MuseScore → MusicXML)', () => partituras(plugin, 'sincronizar'));
	plugin.registerMarkdownCodeBlockProcessor('exportar-strudel', (texto, el, ctx) => dibujarBloque(plugin, texto, el, ctx));
	plugin.registerMarkdownCodeBlockProcessor('sincronizar-partituras', (texto, el) => dibujarPartituras(plugin, texto, el));

	plugin.botones = new Map();
	const poner = () => ponerBotones(plugin);
	plugin.app.workspace.onLayoutReady(poner);
	plugin.registerEvent(plugin.app.workspace.on('layout-change', poner));
	plugin.registerEvent(plugin.app.workspace.on('file-open', poner));
	plugin.registerEvent(plugin.app.metadataCache.on('changed', poner)); // si cambia la fuente en 0. Obra.md
	plugin.register(() => {
		for (const { el } of plugin.botones.values()) el.remove();
		plugin.botones.clear();
	});
}

module.exports = {
	cargar, objetivoDeNota, objetivoDeBloque, candidatos, correr, archivosDelInforme, partiturasDelInforme,
	fallosDePartituras, HERRAMIENTAS, obrasConFuente, objetivoDeObra, carpetasDePartituras, ponerBotones,
};
