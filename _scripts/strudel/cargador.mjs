// Hook de carga para exportar.mjs: @kabelsalat/web declara su versión ESM solo en `module` (para
// Vite), y Node tomaría su `main`, que no exporta lo que @strudel/core pide. Se le redirige al .mjs.
const KABELSALAT = new URL('./node_modules/@kabelsalat/web/dist/index.mjs', import.meta.url).href

export async function resolve(especificador, contexto, siguiente) {
  if (especificador === '@kabelsalat/web') return { url: KABELSALAT, shortCircuit: true }
  return siguiente(especificador, contexto)
}
