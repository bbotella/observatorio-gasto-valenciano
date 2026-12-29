import test from "node:test";
import assert from "node:assert/strict";
import { contrastarPrimaria } from "../src/components/primaria.js";

const linea = {
  nif: "P0000001A",
  nombre: "Ejemplo",
  periodo: "2030–2033",
  id: "1111",
  fila: 1,
  anexo: "https://example.org/1",
  identificacion: "Mismo NIF",
  vigencia: "Mismo fin",
  previsto: 8800,
  importe: 52680,
  contraste: "Importes distintos",
};
const m = {
  nif: linea.nif,
  anio: 2030,
  mes: 5,
  fecha: "2030-05-01",
  centimos: 55000,
  apuntes: 3,
};

test("la comparación es por apunte y por entidad, independiente del valor registrado", () => {
  const [a] = contrastarPrimaria([linea], [m]);
  assert.equal(a.apuntes, 3);
  assert.equal(a.unitario, 550);
  assert.equal(a.referencia, 550);
  assert.equal(a.resultado, "Igual a la referencia");
  assert.equal(a.contraste, "Importes distintos");
  assert.equal(a.id, undefined);
  const [b] = contrastarPrimaria([linea], [{ ...m, centimos: 55001 }]);
  assert.equal(b.resultado, "Otra cuantía");
});

test("la misma cantidad en dos centros del municipio no permite elegir centro ni duplicar el apunte", () => {
  const filas = contrastarPrimaria([linea, { ...linea, fila: 2, id: "22" }], [m]);
  assert.equal(filas.length, 1);
  assert.equal(filas[0].referencia, null);
  assert.equal(filas[0].anexo, null);
  assert.equal(filas[0].resultado, "Sin referencia única");
  for (const cambios of [
    { previsto: 10.01 },
    { identificacion: "NIF diferente" },
    { vigencia: "Fin diferente" },
    { id: null },
    { fila: null },
    { anexo: null },
    { previsto: null },
  ]) {
    assert.equal(contrastarPrimaria([{ ...linea, ...cambios }], [m])[0].referencia, null);
  }
});

test("la referencia sigue los años de vigencia y no asigna el ejercicio posterior al mismo modelo", () => {
  assert.deepEqual(
    contrastarPrimaria(
      [linea],
      [
        { ...m, anio: 2029 },
        { ...m, anio: 2034 },
      ],
    ),
    [],
  );
  assert.deepEqual(contrastarPrimaria([linea], [{ ...m, nif: "P0000002B" }]), []);
  const [fila] = contrastarPrimaria([linea, { ...linea, periodo: "2034–2035" }], [{ ...m, anio: 2034 }]);
  assert.equal(fila.referencia, 1100);
});
