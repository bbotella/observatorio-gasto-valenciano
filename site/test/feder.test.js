import assert from "node:assert/strict";
import test from "node:test";
import { contrasteFeder } from "../src/components/contraste-feder.js";

const regional = { ambito: "CV", corte: "2032-02-29", eje: "P2E", objetivo: "RSO2.10", coste: 7.01 };
const envio = {
  fondo: "FEDER",
  periodo: "2032-02",
  comunicacion: "203202",
  eje: "P2E",
  objetivo: "RSO2.10",
  seleccionado: 7,
};

test("el coste regional excluye operaciones estatales, compartidas y de otros cortes", () => {
  const ops = [regional, { ...regional, ambito: "PE" }, { ...regional, ambito: "Compartido" }];
  const ajenos = [
    { ...envio, fondo: "FSE+" },
    { ...envio, periodo: "2031-02" },
  ];
  const r = contrasteFeder(ops, [...ajenos, envio]);
  assert.equal(r.diferencia, 0.01);
  assert.equal(r.filas.length, 1);
  assert.equal(r.filas[0].n, 1);
  assert.equal(r.coste, 7.01);
  assert.equal(r.seleccionado, 7);
  assert.equal(contrasteFeder(ops, ajenos), null);
  assert.equal(contrasteFeder(ops, [envio, { ...envio, comunicacion: "otra" }]), null);
  assert.equal(contrasteFeder([{ ...regional, corte: "2032-02-28" }], [envio]), null);
  assert.equal(contrasteFeder(ops, [{ ...envio, seleccionado: null }]), null);
});

test("las diferencias de céntimos entre objetivos siguen visibles aunque el total coincida", () => {
  const r = contrasteFeder(
    [regional, { ...regional, coste: 2.99, objetivo: "RSO2.1" }],
    [envio, { ...envio, seleccionado: 3, objetivo: "RSO2.1" }],
  );
  assert.equal(r.diferencia, 0);
  assert.deepEqual(
    r.filas.map((f) => f.diferencia),
    [0.01, -0.01],
  );
  const sinOperacion = contrasteFeder([regional], [{ ...envio, objetivo: "RSO2.5" }]);
  assert.equal(sinOperacion.filas.length, 2);
  assert.deepEqual(
    sinOperacion.filas.map((f) => f.n),
    [1, 0],
  );
});
