import assert from "node:assert/strict";
import test from "node:test";
import {
  compararCapitulos,
  fases,
  periodos,
  rastroPorContrato,
  vigente,
} from "../src/components/cuentasModelo.js";

test("la anualidad vigente respeta los huecos y las previsiones", () => {
  assert.equal(vigente([2035, 2033, 2031], 2034), 2033);
  assert.equal(vigente([2033, 2034, 2035], 2031), 2033);
  assert.equal(vigente([2034, 2032, 2033], 2037), 2034);
  assert.equal(vigente([], 2031), null);
});

test("cada fase conserva su año, perímetro, precedencia y valores a cero", () => {
  const filas = [
    { anio: 2033, ine: "03001", nombre: "A", presupuesto: "Hacienda", consolidado_inicial: 0, aprobado: 500 },
    { anio: 2033, ine: "46001", nombre: "B", control_bop: "Total discrepante" },
    { anio: 2031, ine: "03001", nombre: "A", liquidacion: "Sindicatura", obligaciones_cuenta: 300 },
    { anio: 2031, ine: "46001", nombre: "B", liquidacion: "Hacienda individual", ayto_obligaciones: 250 },
  ];
  assert.deepEqual(periodos(filas, "presupuesto"), [2033]);
  assert.deepEqual(periodos(filas, "liquidacion"), [2031]);
  const [a, b] = fases(filas, 2033, 2031);
  assert.equal(a.inicial, 0);
  assert.equal(a.obligaciones, 300);
  assert.equal(a.alcance_inicial, "Consolidado");
  assert.equal(a.alcance_cierre, "Ayuntamiento");
  assert.equal(b.falta, "Falta presupuesto");
  assert.equal(b.control, "Total discrepante");
  assert.equal(b.obligaciones, 250);
  assert.equal(fases(filas, 2033, 2032)[1].falta, "Faltan ambas");
});

test("el cotejo conserva el detalle al céntimo y las celdas vacías", () => {
  const r = compararCapitulos(
    [{ capitulo: "2", definitivo: 10, pagos: 0, obligaciones: 9.11 }],
    [{ capitulo: "2", definitivo: 10, pagos: null, obligaciones: 9.12 }],
    [{ capitulo: "1", inicial: 20 }],
  );
  assert.deepEqual(
    r.map((x) => x.capitulo),
    ["1", "2"],
  );
  assert.equal(r[0].d_inicial, 20);
  assert.equal(r[1].h_pagos, 0);
  assert.equal(r[1].s_pagos, undefined);
  assert.equal(r[1].diferencias, "obligaciones");
});

test("dos apuntes son un contrato y se suman sin errores binarios", () => {
  const datos = [0.1, 0.2].map((importe) => ({ registro_id: "2030-1", importe, con_iva: 0.31 }));
  const [r] = rastroPorContrato(datos);
  assert.equal(r.apuntes, 2);
  assert.equal(r.importe, 0.3);
  assert.equal(r.con_iva, 0.31);
});
