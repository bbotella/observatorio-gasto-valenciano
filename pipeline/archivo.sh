#!/usr/bin/env bash
# Transporte de los ficheros de trabajo entre ejecutores. Nunca se guarda la clave en disco.
set -euo pipefail
umask 077

clave="${OGV_CACHE_KEY:?Se necesita OGV_CACHE_KEY en los secretos del repositorio}"
unset OGV_CACHE_KEY
operacion="${1:?Uso: bash pipeline/archivo.sh guardar|abrir fichero.gpg}"
archivo="${2:?Se necesita el fichero cifrado}"
if [[ $archivo != *.gpg || ${#clave} -lt 32 ]]; then
  echo "El nombre de archivo o la clave no son válidos." >&2
  exit 1
fi

temporal=$(mktemp -d "${RUNNER_TEMP:-${TMPDIR:-/tmp}}/ogv.XXXXXXXX")
trap 'rm -rf -- "$temporal"' EXIT
export GNUPGHOME="$temporal"
gpg_opts=(--no-options --batch --quiet --pinentry-mode loopback --passphrase-fd 3 --no-symkey-cache)

case "$operacion" in
  guardar)
    mkdir -p "$(dirname "$archivo")"
    tar --exclude='./placsp/*.zip' --exclude='*.part' --exclude='*.tmp' \
      -C data/raw -cf - . | zstd -q -T2 -3 | \
      gpg "${gpg_opts[@]}" --cipher-algo AES256 --compress-algo none \
          --symmetric --output "$temporal/salida.gpg" 3<<<"$clave"
    mv "$temporal/salida.gpg" "$archivo"
    ;;
  abrir)
    # No extraer el contenido hasta que GnuPG haya verificado el mensaje entero.
    gpg "${gpg_opts[@]}" --decrypt --output "$temporal/archivo.zst" "$archivo" 3<<<"$clave"
    mkdir -p data/raw
    zstd -qd -c "$temporal/archivo.zst" | tar -xf - -C data/raw
    ;;
  *)
    exit 2
    ;;
esac
