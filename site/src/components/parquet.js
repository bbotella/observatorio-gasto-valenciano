// Las lecturas de una página arrancan en paralelo. Compartir la promesa evita
// descargar y compilar el mismo módulo WebAssembly para cada fichero.
let lector;

async function iniciar() {
  const [arrow, parquet] = await Promise.all([
    import("npm:apache-arrow@21.2.0"),
    import("npm:parquet-wasm@0.9.0"),
  ]);
  await parquet.default(import.meta.resolve("npm:parquet-wasm@0.9.0/esm/parquet_wasm_bg.wasm"));
  return (buffer) => arrow.tableFromIPC(parquet.readParquet(new Uint8Array(buffer)).intoIPCStream());
}

export async function leerParquet(archivo) {
  lector ??= iniciar().catch((error) => {
    lector = undefined;
    throw error;
  });
  const [leer, buffer] = await Promise.all([lector, archivo.arrayBuffer()]);
  return leer(buffer);
}
