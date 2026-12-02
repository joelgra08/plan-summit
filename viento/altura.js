// Lee el plan de llenado (index.html) y devuelve en qué losa trabaja la grúa en una fecha.
// Uso: node viento/altura.js index.html 2026-12-02
// Salida JSON: {"fecha":"2026-12-02","losa":111,"cota":32.64,"sectores":[...contornos S1-S3...]}
const fs = require("fs"), vm = require("vm");
const [, , archivo, fecha] = process.argv;
const html = fs.readFileSync(archivo, "utf8");
const ini = html.indexOf("<script>") + 8;
const fin = html.indexOf("function css(");   // antes de esto el plan solo arma datos (sin tocar la página)
const code = html.slice(ini, fin) +
  "\n;globalThis.__D = DAYS.map(d => ({ d: d.d, fl: d.fl })); globalThis.__NCI = NCI; globalThis.__LAST = LAST; globalThis.__SL = DATA.sl.map(s => s.p);";
const ctx = {}; vm.createContext(ctx); vm.runInContext(code, ctx);
const dias = ctx.__D.filter(x => x.fl).sort((a, b) => a.d.localeCompare(b.d));
// último día del plan que no pasa de la fecha pedida (fines de semana y feriados toman el día hábil anterior)
let losa = dias[0].fl;
for (const x of dias) { if (x.d <= fecha) losa = x.fl; else break; }
if (fecha > dias[dias.length - 1].d) losa = ctx.__LAST;
// la losa N se apoya en la cota de arranque de los verticales de N-1 (columna "Cota de arranque" del plan)
const cota = Math.round(ctx.__NCI(losa - 1) * 100) / 100;
process.stdout.write(JSON.stringify({ fecha, losa, cota, sectores: ctx.__SL }));
