#!/usr/bin/env bash
# Dublê do `sleep`, instalado pela travessia ao lado do dublê do agente.
#
# O laço espera no próprio processo — o horário de início e a reabertura do limite de uso —, e
# a travessia não pode dormir horas. O dublê registra quantos segundos o laço pediu, uma linha
# por espera, e volta na hora: o que se mede é a conta da espera, não o relógio.
set -uo pipefail
if [ -n "${PROVA_DUBLE_REGISTRO:-}" ]; then
  mkdir -p "$PROVA_DUBLE_REGISTRO"
  printf '%s\n' "${1:-}" >> "$PROVA_DUBLE_REGISTRO/sleep"
fi
exit 0
