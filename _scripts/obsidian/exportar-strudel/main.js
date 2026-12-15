// Exportar Strudel: el cargador.
//
// `./_scripts/exportar-strudel.py --instalar-obsidian` copia este archivo y manifest.json a
// .obsidian/plugins/exportar-strudel/. El plugin de verdad es plugin.js, al lado de este archivo en
// _scripts/obsidian/exportar-strudel/: llega con git y con LiveSync, y este cargador lo lee cada vez que
// Obsidian carga el plugin. Así un cambio en plugin.js no pide reinstalar nada en ninguna máquina:
// basta con el comando «Exportar Strudel: recargar el plugin».
const { Plugin, Notice } = require('obsidian');
const fs = require('fs');
const path = require('path');

const PLUGIN = ['_scripts', 'obsidian', 'exportar-strudel', 'plugin.js'];

module.exports = class ExportarStrudel extends Plugin {
	async onload() {
		const archivo = path.join(this.app.vault.adapter.getBasePath(), ...PLUGIN);
		let codigo;
		try {
			codigo = fs.readFileSync(archivo, 'utf8');
		} catch (e) {
			new Notice('Exportar Strudel: no está ' + PLUGIN.join('/') + ' en esta bóveda. ' +
				'Si acabas de instalarlo, espera a que llegue por LiveSync y recarga el plugin.', 15000);
			return;
		}
		const modulo = { exports: {} };
		new Function('module', 'exports', 'require', codigo + '\n//# sourceURL=exportar-strudel/plugin.js')(
			modulo, modulo.exports, require);
		modulo.exports.cargar(this);
	}
};
