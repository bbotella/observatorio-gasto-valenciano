import assert from "node:assert/strict";
import test from "node:test";
import { existsSync, readFileSync } from "node:fs";
import { DESTINOS } from "../src/components/estado.js";

import {
  coincidencias,
  cortes,
  csv,
  dinero,
  intervalo,
  mediana,
  normal,
  parteNif,
  parteRef,
  periodo,
  razon,
  referencia,
  suma,
  ultimo,
  valorCsv,
} from "../src/components/modelo.js";
import { escala, pintarValores, serieMunicipal, SIN_DATO } from "../src/components/geografia.js";

test("los totales distinguen un cero de una cifra sin publicar", () => {
  assert.equal(suma([], "importe"), null);
  assert.equal(suma([{ importe: null }, { importe: NaN }], "importe"), null);
  assert.equal(suma([{ importe: 0.1 }, { importe: 0.2 }], "importe"), 0.3);
  assert.equal(suma([{ importe: 100 }, { importe: -100 }], "importe"), 0);
  assert.equal(razon(null, 3), null);
  assert.equal(razon(3, 0), null);
  assert.equal(razon(0, 3), 0);
  assert.equal(dinero(null), "—");
  assert.notEqual(dinero(0), "—");
  assert.equal(mediana([null, -2, 0, 2, 4]), 1);
});

test("el último corte avanza y el periodo mensual conserva sus dos dígitos", () => {
  const filas = [{ anio: 2026 }, { anio: 2035 }, { anio: 2033 }, { anio: null }];
  assert.equal(ultimo(filas), 2035);
  assert.equal(periodo({ anio: 2035, mes: 2 }), "2035-02");
  assert.equal(periodo({ anio: 2036 }), "2036");
  assert.equal(periodo(null), "—");
});

test("los índices reproducen la clave numérica de las 16 particiones de SQL", () => {
  assert.equal(parteNif("Q4618002B"), 4618002 % 16);
  assert.equal(parteNif("B12345678"), 1234567 % 16);
  assert.equal(parteNif("12345678Z"), null);
  assert.equal(parteNif("X1234567A"), null);
  assert.equal(parteRef("DD/1234/2037"), 342037 % 16);
  assert.equal(parteRef("Sin cifras"), null);
  assert.equal(referencia("AC-1/23"), referencia(" Ac 1-23 "));
  assert.notEqual(referencia("AC-1/23"), referencia("AC-11/23"));
});

test("búsqueda de municipios sin acentos y con prioridad para códigos exactos", () => {
  const filas = [
    { nombre: "Universitat de València" },
    { nombre: "Valencia de prueba" },
    { nombre: "València", ine: "46250" },
  ];
  const clave = (d) => normal(d.nombre);
  assert.deepEqual(coincidencias(filas, "VALÈNCIA", clave), [filas[2], filas[1], filas[0]]);
  assert.deepEqual(coincidencias(filas, "46250", clave), [filas[2]]);
  assert.deepEqual(coincidencias(filas, "valencia universitat", clave), [filas[0]]);
  assert.deepEqual(coincidencias(filas, "", clave), []);
});

test("la exportación conserva céntimos negativos y neutraliza fórmulas en texto", () => {
  assert.equal(valorCsv(-10.34), "-10,34");
  assert.equal(valorCsv('a;b"c'), '"a;b""c"');
  for (const s of ["=A4", " +99", "-1", "@celda", "\t=2"]) assert.ok(valorCsv(s).startsWith("\"'"));
  assert.equal(csv([{ v: null }, { v: 1.75 }], [["v", "Valor"]]), '\uFEFF"Valor"\r\n\r\n1,75');
});

test("la cartografía distingue los municipios sin deuda de aquellos sin dato", () => {
  const filas = pintarValores(
    [{ ine: "1" }, { ine: "2" }, { ine: "3" }],
    [
      { ine: "1", valor: 0 },
      { ine: "2", valor: 100 },
    ],
  );
  const { tono } = escala(filas, "deuda");
  assert.equal(tono(filas[2].valor), SIN_DATO);
  assert.notEqual(tono(0), tono(100));
  assert.deepEqual(cortes([0, 0, null]), []);
  assert.equal(intervalo(0, [0, 100]), 0);
  assert.equal(intervalo(null, []), -1);
  assert.equal(escala([], "riesgo").leyenda.length, 1);
});

test("el mapa separa presupuesto y liquidación sin inventar ejercicios", () => {
  const capitulo = { codigo_ine: "10000", anio: 2032, poblacion: 20 };
  const filas = [
    { ...capitulo, inicial: 20, reconocido: 10 },
    { ...capitulo, inicial: 30, reconocido: 20 },
    { ...capitulo, anio: 2033, inicial: 120, reconocido: null },
  ];
  assert.deepEqual(serieMunicipal("gasto", filas), [{ ine: "10000", anio: 2032, valor: 1.5 }]);
  assert.deepEqual(
    serieMunicipal("presupuesto", filas).map((r) => r.valor),
    [2.5, 6],
  );
});

test("inversión y localización europea usan medidas y perímetros distintos", () => {
  const base = { ine: "46001", cci: "2014ES16RFOP013", coste: 2000 };
  assert.deepEqual(serieMunicipal("feder", [base, { ...base, ine: null }, { ...base, cci: "otro" }]), [
    { ine: "46001", valor: 2000 },
  ]);
  const punto = { ine: "46001", fondo: "FEDER", apuntes: 5 };
  assert.deepEqual(
    serieMunicipal("ue", [punto, punto, { ...punto, fondo: "FSE" }]).map((v) => v.valor),
    [10, 5],
  );
  assert.deepEqual(
    serieMunicipal("infodana", [{ adm: "DIP46" }, { adm: "46001", inversion: 40 }]).map((r) => r.valor),
    [40],
  );
});

test("cada año usa su población y no arrastra el tramo más reciente", async () => {
  const { porEjercicio } = await import("../src/components/geografia.js");
  const buscar = porEjercicio([
    { codigo_ine: "46001", anio: 2025, poblacion: 4997, tramo: "b" },
    { codigo_ine: "46001", anio: 2026, poblacion: 5010, tramo: "c" },
  ]);
  assert.equal(buscar(2025, "46001").tramo, "b");
  assert.equal(buscar(2026, "46001").tramo, "c");
  assert.equal(buscar(2027, "46001"), undefined);
});

test("cada grupo del panel tiene un análisis y sus ficheros están publicados", () => {
  const src = new URL("../src/", import.meta.url);
  const { fuentes } = JSON.parse(readFileSync(new URL("data/estado.json", src), "utf8"));
  assert.deepEqual(fuentes.map((f) => f.id).sort(), Object.keys(DESTINOS).sort());
  for (const { id, tablas } of fuentes) {
    const ruta = DESTINOS[id].split(/[?#]/)[0];
    assert.match(ruta, /^[a-z_]+$/);
    assert(existsSync(new URL(ruta + ".md", src)), id);
    for (const t of Object.keys(tablas ?? {})) {
      assert.match(t, /^[a-z0-9_]+$/);
      assert(existsSync(new URL("data/" + t + ".parquet", src)), t);
    }
  }
});
