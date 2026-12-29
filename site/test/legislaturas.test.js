import test from "node:test";
import assert from "node:assert/strict";
import { ultimaAlcaldia, mandatos, sigla } from "../src/components/legislaturas.js";

test("nueva legislatura sin atribuirle el acta anterior ni sustituir otro municipio", () => {
  const uno = { ine: "46001", municipio: "A", familia: "Grupo A", anio: 2031 };
  const dos = { ...uno, anio: 2035, familia: "Grupo B" };
  const tres = { ...uno, ine: "46002", municipio: "B" };
  const filas = [dos, tres, uno];
  const actas = [{ anio: 2031, ine: "46001", electos: 7, escala: 9, pagina: 42 }];
  const salida = mandatos(filas, actas);
  assert.equal(ultimaAlcaldia(filas, "46001"), dos);
  assert.equal(ultimaAlcaldia(filas, "46002"), tres);
  assert.equal(salida[0].cambio, "Cambia");
  assert.equal(salida[0].pagina, undefined);
  assert.equal(salida[1].pagina, 42);
  assert.equal(salida[1].revision, "Difiere");
  assert.equal(salida[2].revision, null);
});

test("distingue códigos desconocidos y candidaturas locales sin identificar", () => {
  const f = { ine: "46001", familia: "Otros/locales", anio: 2031 };
  assert.equal(mandatos([f, { ...f, anio: 2035 }], [])[0].cambio, "Sin identificar");
  assert.equal(sigla({ codigo_icv: "66" }), "Código ICV 66");
  assert.equal(sigla({ partido: "A", inferido: true }), "A (inferido)");
});
