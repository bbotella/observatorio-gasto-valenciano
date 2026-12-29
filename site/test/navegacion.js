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
    ["cuentas?pre=" + anio + "&liq=" + anio, 2],
    ["cuentas?vista=entes&anio=" + anio, 1],
    ["cuentas?vista=liquidaciones&anio=" + anio, 1],
    ["cuentas?vista=sociedades&anio=" + anio, 1],
    ["medios?ejercicioPI=" + anio + "#acciones", 1],
    ["cargos?anioActividad=" + anio + "#viajes", 3],
    ["cargos?anioActividad=" + anio + "&eleccion=" + anio + "#alcaldias", 3],
    ["mapa?ine=03031&medida=deuda&anio=" + anio, 1],
    ["inversiones?plan=dana&fase=concesiones&anioAyuda=" + anio, 1],
    ["inversiones?plan=planifica&vistaPlan=bdns", 0],
    ["mapa?medida=dana_estado&anio=" + anio, 1],
    [
      "subvenciones?anioConvenio=" +
        anio +
        "&archivoConvenio=" +
        anio +
        "&anioAyudaConvenio=" +
        anio +
        "&libroFisabio=" +
        anio +
        "#sanidad",
      5,
    ],
    ["contratos?anio=" + anio + "&anioRecurso=" + anio + "&anioEncomienda=" + anio, 3],
    ["partidos?institucion=46250&ejercicioCampana=" + anio, 3],
    ["estado?anioRevision=" + anio, 1],
    ["europa?vista=programas&corte=" + (anio - 1) + "-01", 0],
    ["europa?vista=feder&anioFeder=" + anio, 1],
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
      const antigua =
        url.startsWith("subvenciones") && !(await selector.evaluate((s) => s.closest(".ogv") !== null));
      assert.equal(elegido, String(antigua ? anterior : anio), paso);
    }
    if (url.endsWith("#alcaldias")) {
      assert.equal(await page.getByLabel("Elección", { exact: true }).inputValue(), String(anio));
      assert((await page.locator("main").innerText()).includes("No se ha incorporado el escrutinio"));
    } else if (url.startsWith("indicadores")) {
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
    } else if (url.startsWith("subvenciones")) {
      const top = await page.locator("#sanidad").evaluate((n) => n.getBoundingClientRect().top);
      assert(top >= 0 && top < 180, paso + " · ancla de Sanidad a " + top);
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
      const atribucion = page.getByLabel("Criterio de atribución");
      await atribucion.selectOption("Suma distinta");
      assert.equal(new URL(page.url()).searchParams.get("criterio"), "Suma distinta", paso);
      assert.equal(await page.locator("#reparto-regcon tbody tr").count(), 1);
      const fuentes = page.locator("main input[type=radio]");
      const administracion = page.getByLabel("Administración", { exact: true });
      assert(await administracion.isDisabled(), paso);
      await fuentes.nth(1).check();
      await page.waitForFunction(() => new URL(location.href).searchParams.get("fuente") === "placsp");
      await atribucion.waitFor({ state: "detached" });
      assert(!new URL(page.url()).searchParams.has("criterio"), paso);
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
    } else if (url.startsWith("europa?vista=feder")) {
      const inicio = page.getByLabel("Año de inicio", { exact: true });
      assert.equal(await inicio.inputValue(), String(anio), paso);
      assert.equal(
        await page.locator('table[aria-label="Operaciones FEDER 2021–2027"] tbody tr').count(),
        1,
        paso,
      );
      await page.getByLabel("Ámbito del programa").selectOption("PE");
      assert.equal(await inicio.inputValue(), "", paso);
      assert(!new URL(page.url()).searchParams.has("anioFeder"), paso);
    } else if (url.startsWith("europa?vista=programas")) {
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
    } else if (url.startsWith("inversiones?plan=planifica")) {
      const contraste = page.getByRole("table", { name: "Planifica · contraste con la BDNS" });
      const busqueda = page.getByPlaceholder("Entidad, NIF o código de concesión…");
      await busqueda.fill("P0304900D");
      assert.equal(await contraste.locator("tbody tr").count(), 1, paso);
      assert.match(await contraste.textContent(), /Callosa de Segura/, paso);
      await page.getByRole("button", { name: "Obras aprobadas" }).click();
      await page.getByLabel("Asignación", { exact: true }).selectOption("Ampliación");
      const altas = page.getByRole("table", { name: "Planifica · obras" });
      assert.match(await altas.textContent(), /Elda/, paso);
      await page.getByLabel("Municipio", { exact: true }).selectOption("03028");
      assert.equal(await altas.locator("tbody tr").count(), 2, paso);
      await page.getByRole("button", { name: "Contraste con la BDNS" }).click();
      assert.equal(await contraste.locator("tbody tr").count(), 1, paso);
      assert.match(await contraste.textContent(), /Beniarrés/, paso);
    } else if (url.startsWith("partidos")) {
      const bancos = page.getByRole("table", { name: "Contratos con entidades financieras" });
      await page.getByLabel("Banco", { exact: true }).selectOption("Caixa Ontinyent");
      const registro = bancos.locator('a[href*="www.bde.es"]').first();
      assert.match(await registro.getAttribute("href"), /#page=27$/, paso);
      const entidad = bancos.locator('a[href*="explorar"]').first();
      const destinoBanco = new URL(await entidad.getAttribute("href"), page.url());
      assert.equal(destinoBanco.searchParams.get("nif"), "G46002796", paso);
      assert.equal(destinoBanco.searchParams.get("fuente"), "PLACSP", paso);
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
  assert.equal(
    await retorno.textContent(),
    "Ver clasificación · PLACSP · " + anio + " · Entidades locales →",
  );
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
  await registro.selectOption("REGCON");
  const ver = ficha.getByRole("link", { name: /Ver reparto/ }).first();
  const url = new URL(await ver.getAttribute("href"), page.url());
  assert.equal(url.searchParams.get("registro"), anio + "-33");
  assert.equal(url.searchParams.get("anio"), String(anio));
  assert.equal(url.hash, "#reparto-regcon");
  await ver.click();
  const detalle = page.locator("#reparto-regcon");
  await detalle.locator("tbody tr").first().waitFor();
  await page.waitForLoadState("networkidle");
  const y = (await detalle.boundingBox()).y;
  assert(y >= 65 && y <= 170, "El título del reparto debe quedar visible bajo la cabecera");
  assert.match(await detalle.textContent(), /16,01.*21,04/);
  assert.match(await detalle.textContent(), /37,05/);
  const nombre = detalle.getByRole("link", { name: "Simulación B12345678" });
  const aFicha = new URL(await nombre.getAttribute("href"), page.url());
  assert.equal(aFicha.searchParams.get("fuente"), "REGCON");
  assert.equal(aFicha.searchParams.get("anio"), String(anio));
  url.searchParams.set("registro", anio + 1 + "-34");
  await page.goto(url.href, { waitUntil: "networkidle" });
  assert.match(await detalle.textContent(), /-0,01/);
  const origen = detalle.getByRole("link", { name: "Registro de " + (anio + 1) });
  assert((await origen.getAttribute("href")).endsWith("eco-gvo-contratos-" + (anio + 1)));
  assert.equal(new URL(page.url()).searchParams.get("anio"), String(anio));
  assert.equal(await detalle.locator("tbody").getByText("Sin reparto", { exact: true }).count(), 2);
  assert.doesNotMatch(await detalle.textContent(), /37,05/);
  const ejercicioAnterior = page.getByLabel("Año", { exact: true }).first();
  await ejercicioAnterior.selectOption({ label: String(anio - 2) });
  const correcto = detalle.getByRole("link", { name: "Consultar el reparto de " + anio + " →" });
  assert.equal(new URL(await correcto.getAttribute("href"), page.url()).href, url.href);
  assert(!new URL(page.url()).searchParams.has("registro"));
  assert.deepEqual(await page.locator(".observablehq--error").allTextContents(), []);
  console.log("OK", width, "px · ejercicios y reparto por adjudicatario de REGCON");
  await page.goto(raiz + "entidad?ine=46190", { waitUntil: "networkidle" });
  const entidad = page.getByLabel("Entidad", { exact: true });
  const municipios = page.locator("main h3").filter({
    hasText:
      /Gasto ejecutado por capítulos|Lo que comunica su Intervención|Ayudas recibidas de la Generalitat/,
  });
  assert.equal(await municipios.count(), 3);
  const localidades = await entidad.locator("option").allTextContents();
  for (const [inicio, codigo] of [
    ["Diputación de Alicante", "DIP03"],
    ["Torrent (", "46244"],
  ]) {
    const index = localidades.findIndex((t) => t.startsWith(inicio));
    assert(index >= 0);
    await entidad.selectOption({ index });
    await page.waitForFunction((id) => new URL(location.href).searchParams.get("ine") === id, codigo);
    await municipios.first().waitFor({ state: codigo.startsWith("DIP") ? "detached" : "visible" });
    assert.equal(await municipios.count(), codigo.startsWith("DIP") ? 0 : 3);
  }
  assert.deepEqual(await page.locator(".observablehq--error").allTextContents(), []);
  console.log("OK", width, "px · municipio, diputación y otro municipio sin datos residuales");
  await page.goto(raiz + "cargos#retribuciones", { waitUntil: "networkidle" });
  const ley = page.getByLabel("Ejercicio de la ley", { exact: true });
  assert.equal(await ley.inputValue(), String(anio));
  assert.equal(await page.getByRole("link", { name: /Presupuesto simulado/ }).count(), 1);
  const tablaLey = page.getByRole("table", { name: /Retribución por categoría/ });
  assert.equal(await tablaLey.locator("tbody tr").count(), 6);
  const grafica = page.locator("main .viz-root").filter({
    has: page.getByRole("heading", { name: /Altos cargos: retribución anual/ }),
  });
  await grafica.locator("svg circle").first().waitFor({ state: "attached" });
  await ley.selectOption({ index: 1 });
  assert.equal(new URL(page.url()).searchParams.get("ejercicioLey"), await ley.inputValue());
  assert.equal(await page.getByRole("link", { name: /Presupuesto simulado/ }).count(), 0);
  assert.deepEqual(await page.locator(".observablehq--error").allTextContents(), []);
  console.log("OK", width, "px · retribuciones de la ley y cambios de ejercicio");
  await page.goto(raiz + "europa?vista=mrr", { waitUntil: "networkidle" });
  const cortes = page.getByLabel("Fecha del listado", { exact: true });
  const fechas = await cortes.locator("option").evaluateAll((opts) => opts.map((c) => c.value));
  assert.equal(await cortes.inputValue(), anio + "-01-02");
  const perceptor = page.getByLabel("Perceptor final", { exact: true });
  assert.equal(await perceptor.locator("option").count(), 101);
  await perceptor.selectOption("B12345678");
  assert.equal(new URL(page.url()).searchParams.get("nif"), "B12345678");
  assert(await page.getByRole("table", { name: /Desglose MRR/ }).isVisible());
  await cortes.selectOption(fechas[0]);
  const mrr = new URL(page.url()).searchParams;
  assert.equal(mrr.get("corte"), fechas[0]);
  assert(!mrr.has("nif"));
  assert.equal(await perceptor.inputValue(), "");
  assert.equal(await page.getByRole("table", { name: /Desglose MRR/ }).count(), 0);
  assert.deepEqual(await page.locator(".observablehq--error").allTextContents(), []);
  console.log("OK", width, "px · nueva edición del MRR y salida de una entidad");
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
