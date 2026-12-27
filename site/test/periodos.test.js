import assert from "node:assert/strict";
import test from "node:test";
import {aniosDisponibles, periodoAnual} from "../src/components/fmt.js";

test("selector y etiqueta conservan los huecos de la serie", () => {
  const filas = [2026, 2031n, null, 2025, 2026, 2029, 2030, 2035].map((anio) => ({anio}));
  assert.deepEqual(aniosDisponibles(filas), [2035, 2031, 2030, 2029, 2026, 2025]);
  assert.equal(periodoAnual(filas), "2025–2026, 2029–2031, 2035");
});

test("un único ejercicio, años sin datos y nombres alternativos de columna", () => {
  assert.equal(periodoAnual([{ejercicio: "2031"}], "ejercicio"), "2031");
  assert.equal(periodoAnual([]), "sin datos");
  assert.deepEqual(aniosDisponibles([{}, {anio: null}, {anio: ""}]), []);
});
