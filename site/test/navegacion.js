// Solo se sirven archivos locales al navegador. No se toca el portal publicado.
import { chromium } from "playwright-core";
import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import path from "node:path";

const [carpeta, datos] = process.argv.slice(2);
const { anio, anterior, locales, regcon } = JSON.parse(datos);
const dist = path.resolve(import.meta.dirname, "../dist");
const raiz = "https://observatorio.test/observatorio-gasto-valenciano/";

async function probar(browser, width) {
  const page = await browser.newPage({
    locale: "es-ES",
    timezoneId: "Europe/Madrid",
    viewport: { width, height: 900 },
  });
  const errores = [];
  page.on("pageerror", (e) => errores.push(e.message));
  page.on("response", (r) => {
    if (r.status() >= 400) errores.push(r.url());
  });
  await page.clock.setFixedTime(new Date(anio + "-01-05T07:00:00+01:00"));
  await page.route("**/*", async (route) => {
    const url = route.request().url();
    if (!url.startsWith(raiz)) return route.fulfill({ status: 204 });
    let fichero = decodeURIComponent(new URL(url.slice(raiz.length), "https://observatorio.test/").pathname);
    if (!path.extname(fichero)) fichero += ".html";
    const original = path.resolve(dist, "." + fichero);
    if (!original.startsWith(dist + path.sep) || !existsSync(original)) return route.fulfill({ status: 404 });
    if (fichero.startsWith("/_file/data/")) {
      // Framework añade un hash entre el nombre y la extensión.
      const copia = path.join(carpeta, path.basename(fichero).replace(/\.[\da-f]+(?=\.[^.]+$)/i, ""));
      if (existsSync(copia)) return route.fulfill({ path: copia });
    }
    await route.fulfill({ path: original });
  });

  for (const [url, n] of [
    ["indicadores?anio=" + anio + "&ambito=local", 1],
    ["presupuestos?ine=46190&anio=" + anio + "&gva=" + anio, 2],
    ["mapa?ine=03031&medida=deuda&anio=" + anio, 1],
    ["inversiones?plan=dana&fase=concesiones&anioAyuda=" + anio, 1],
    ["mapa?medida=dana_estado&anio=" + anio, 1],
    ["subvenciones", 1],
    ["contratos?anio=" + anio, 1],
    ["partidos?institucion=46250&ejercicioCampana=" + anio, 3],
    ["estado?anioRevision=" + anio, 1],
    ["europa?vista=programas&corte=" + (anio - 1) + "-01", 0],
    ["fondos?vista=provincial&anio=" + anio, 1],
    ["tesoreria?serie=Caja+fija&anio=" + anio, 1],
  ]) {
    const paso = width + " px · " + url;
    await page.goto(raiz + url, { waitUntil: "networkidle" });
    await page
      .locator("observablehq-loading,.observablehq--loading,.pendiente")
      .first()
      .waitFor({ state: "hidden" });
    assert.deepEqual(errores, [], paso);
    assert.deepEqual(await page.locator(".observablehq--error").allTextContents(), [], paso);
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), paso);
    const selectores = page.locator("main select").filter({
      has: page.locator("option", { hasText: new RegExp("^" + anio + "$") }),
    });
    assert.equal(await selectores.count(), n, paso);
    for (const selector of await selectores.all()) {
      const opciones = await selector.locator("option").allTextContents();
      assert(!opciones.includes(String(anio - 1)), paso);
      const elegido = await selector.evaluate((s) => s.selectedOptions[0].textContent);
      assert.equal(elegido, String(url === "subvenciones" ? anterior : anio), paso);
    }
    if (url.startsWith("indicadores")) {
      const total = await page.locator(".card .big").first().innerText();
      assert(locales > 0 && Number(total.replace(/\D/g, "")) === locales, paso);
      const columnas = page.locator('form[class*="-table"]').first().locator("thead th[scope=col]");
      await columnas.first().focus();
      await page.keyboard.press("ArrowRight");
      assert(await columnas.nth(1).evaluate((celda) => document.activeElement === celda), paso);
      await page.keyboard.press("Enter");
      assert.equal(await columnas.nth(1).getAttribute("aria-sort"), "ascending", paso);
      await page.keyboard.press("Enter");
      assert.equal(await columnas.nth(1).getAttribute("aria-sort"), "descending", paso);
    } else if (url === "subvenciones") {
      const selector = selectores.first();
      await selector.selectOption({ label: String(anio) });
      const tarjeta = page.locator("main .card").filter({
        has: page.locator("select option", { hasText: new RegExp("^" + anio + "$") }),
      });
      await tarjeta.locator("tbody tr").first().waitFor({ state: "attached" });
    } else if (url.startsWith("contratos")) {
      const total = await page.locator(".card .big").first().innerText();
      assert(regcon > 0 && Number(total.replace(/\D/g, "")) === regcon, paso);
      const comprueba = async (encabezado, marca) => {
        const tarjeta = page.locator("main .card").filter({
          has: page.getByRole("heading", { name: encabezado }),
        });
        const fila = tarjeta.locator("tbody tr").first();
        await fila
          .getByText("Simulado " + marca, { exact: true })
          .first()
          .waitFor({ state: "attached" });
      };
      const principales = "Principales adjudicatarios";
      const grandes = "Contratos de un millón de euros o más";
      await comprueba(principales, "gva total");
      await comprueba(grandes, "gva autonomica");
      const fuentes = page.locator("main input[type=radio]");
      const administracion = page.getByLabel("Administración", { exact: true });
      assert(await administracion.isDisabled(), paso);
      await fuentes.nth(1).check();
      await page.waitForFunction(() => new URL(location.href).searchParams.get("fuente") === "placsp");
      assert(await administracion.isEnabled(), paso);
      await comprueba(principales, "placsp total");
      await administracion.selectOption({ label: "Entidades locales" });
      await page.waitForFunction(() => new URL(location.href).searchParams.get("ambito") === "local");
      await comprueba(principales, "placsp local");
      await comprueba(grandes, "placsp local");
      const vinculo = page.getByRole("link", { name: "Simulado placsp local", exact: true }).first();
      const destino = new URL(await vinculo.getAttribute("href"), page.url());
      assert.equal(destino.searchParams.get("anio"), String(anio), paso);
      assert.equal(destino.searchParams.get("fuente"), "PLACSP", paso);
      assert.equal(destino.searchParams.get("ambito"), "local", paso);
      assert(destino.searchParams.get("nif"), paso);
      await fuentes.first().check();
      await page.waitForFunction(() => !new URL(location.href).searchParams.has("ambito"));
      assert(await administracion.isDisabled(), paso);
      assert.equal(new URL(page.url()).searchParams.get("anio"), String(anio), paso);
    } else if (url.startsWith("europa")) {
      const corte = page.getByLabel("Corte acumulado", { exact: true });
      assert.equal(await corte.inputValue(), anio + "-01", paso);
      assert(!(await corte.innerText()).includes(String(anio - 1)), paso);
      await corte.selectOption({ index: 0 });
      await page.getByLabel("Programa", { exact: true }).selectOption("FSE+");
      const params = new URL(page.url()).searchParams;
      assert.equal(await corte.inputValue(), anio + "-01", paso);
      assert.equal(params.get("programa"), "FSE+", paso);
      assert.equal(params.get("corte"), anio + "-01", paso);
    } else if (url.startsWith("estado")) {
      const revisiones = page.getByLabel("Revisión", { exact: true });
      const cambios = page.locator('table[aria-label="Novedades de los datos"] tbody');
      assert.equal(await cambios.locator("tr").count(), 2, paso);
      await revisiones.selectOption("2");
      assert.match(await cambios.textContent(), /1 de 2/, paso);
      assert.equal(await cambios.locator("tr").count(), 1, paso);
      await selectores.first().selectOption(String(anio - 2));
      assert.equal(await revisiones.inputValue(), "", paso);
      assert.equal(new URL(page.url()).searchParams.get("anioRevision"), String(anio - 2), paso);
      assert((await cambios.textContent()).includes(String(anio - 2)), paso);
    } else if (url.startsWith("partidos")) {
      const ejercicio = page.getByLabel("Ejercicio del contrato", { exact: true });
      const tabla = page.locator('table[aria-label="Proveedores de campañas"]');
      const destino = async () => {
        const href = await tabla.locator("tbody tr a").first().getAttribute("href");
        return new URL(href, page.url()).searchParams;
      };
      assert.match(await tabla.textContent(), /Simulación PLACSP/, paso);
      const desdePlacsp = await destino();
      assert.equal(desdePlacsp.get("nif"), "B12345678", paso);
      assert.equal(desdePlacsp.get("fuente"), "PLACSP", paso);
      assert.equal(desdePlacsp.get("anio"), String(anio), paso);
      await page.getByLabel("Registro de contratación", { exact: true }).selectOption("REGCON");
      assert.equal(await ejercicio.inputValue(), "", paso);
      const params = new URL(page.url()).searchParams;
      assert.equal(params.get("registroCampana"), "REGCON", paso);
      assert.equal(params.has("ejercicioCampana"), false, paso);
      assert.match(await tabla.textContent(), /Simulación REGCON/, paso);
      const desdeRegcon = await destino();
      assert.equal(desdeRegcon.get("fuente"), "REGCON", paso);
      assert.equal(desdeRegcon.has("anio"), false, paso);
      const local = page.getByLabel("Ejercicio local", { exact: true });
      const corts = page.getByLabel("Ejercicio de Les Corts", { exact: true });
      const grupos = page.locator(".consulta").filter({ has: corts });
      assert(!(await grupos.textContent()).includes("Contraste documental"), paso);
      await local.selectOption({ index: 1 });
      assert.notEqual(await local.inputValue(), String(anio), paso);
      assert.equal(await corts.inputValue(), String(anio), paso);
      await page.getByLabel("Institución", { exact: true }).selectOption("DIP03");
      assert.equal(await local.inputValue(), String(anio), paso);
      assert.equal(new URL(page.url()).searchParams.get("institucion"), "DIP03", paso);
    } else if (url.startsWith("tesoreria")) {
      const plazo = page.getByLabel("Ejercicio del plazo", { exact: true });
      const primero = await plazo.locator("option").last().getAttribute("value");
      await plazo.selectOption(primero);
      assert.equal(new URL(page.url()).searchParams.get("anio"), String(anio), paso);
      await page.getByLabel("Serie", { exact: true }).selectOption("Movimientos");
      const disponible = await page.getByLabel("Ejercicio", { exact: true }).inputValue();
      assert.notEqual(disponible, String(anio), paso);
      const params = new URL(page.url()).searchParams;
      assert.equal(params.get("anio"), disponible, paso);
      assert.equal(params.get("anioPlazo"), primero, paso);
    } else if (url.startsWith("fondos")) {
      assert(
        (await page.locator(".fondos .resultados tbody").first().textContent()).includes(String(anio)),
        paso,
      );
    }
    console.log("OK", paso);
  }
  await page.goto(raiz + "explorar?nif=B12345678&fuente=PLACSP&ambito=local&anio=" + anio, {
    waitUntil: "networkidle",
  });
  const registro = page.getByLabel("Registro", { exact: true }).first();
  const ficha = page.locator("main .consulta").filter({ has: registro });
  const retorno = ficha.getByRole("link", { name: /Ver clasificación/ });
  await retorno.waitFor();
  assert.equal(await retorno.textContent(), "Ver clasificación · PLACSP · " + anio + " · Entidades locales →");
  const enlace = new URL(await retorno.getAttribute("href"), page.url());
  assert.equal(enlace.searchParams.get("anio"), String(anio));
  assert.equal(enlace.searchParams.get("ambito"), "local");
  assert.equal(enlace.searchParams.get("fuente"), "placsp");
  assert.equal(enlace.hash, "#principales-adjudicatarios");
  assert.equal(await ficha.locator("tbody tr").count(), 1);
  assert.match(await ficha.locator("tbody").textContent(), /REFERENCIA-1/);
  const admin = ficha.getByLabel("Administración", { exact: true });
  await admin.selectOption("autonomica");
  assert.match(await ficha.locator("tbody").textContent(), /REFERENCIA-2/);
  assert.match(await retorno.textContent(), /Autonómica/);
  await registro.selectOption("BDNS");
  assert.equal(await admin.count(), 0);
  assert.equal(await retorno.count(), 0);
  const actual = new URL(page.url()).searchParams;
  assert.equal(actual.has("ambito"), false);
  assert.equal(actual.has("anio"), false);
  assert.match(await ficha.locator("tbody").textContent(), /REFERENCIA-4/);
  assert.deepEqual(await page.locator(".observablehq--error").allTextContents(), []);
  console.log("OK", width, "px · ficha por ejercicio, ámbito y registro");
  await page.goto(raiz + "explorar", { waitUntil: "networkidle" });
  const entrada = page.locator("main input[type=search]").first();
  const panel = page.locator(".coincidencias");
  await entrada.fill("Paterna");
  await panel.locator(".resultado-breve").first().waitFor();
  await entrada.press("ArrowDown");
  assert.equal(await page.evaluate(() => document.activeElement.getAttribute("href")), "./entidad?ine=46190");
  await page.keyboard.press("Escape");
  assert(await panel.isHidden());
  assert(await entrada.evaluate((e) => e === document.activeElement));
  await entrada.fill("12.345.678-X");
  await entrada.press("Enter");
  await panel.getByText(/identificadores personales/).waitFor();
  assert.equal(page.url(), raiz + "explorar");
  assert.deepEqual(errores, []);
  await page.close();
}

const navegador = await chromium.launch({ channel: "chrome", headless: true });
try {
  for (const width of [390, 1430]) await probar(navegador, width);
} finally {
  await navegador.close();
}
