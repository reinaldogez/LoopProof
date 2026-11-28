# Implementation Plan: Calculadora ampliada

**Branch**: `001-calculadora` | **Date**: 2026-11-28 | **Spec**: [spec.md](spec.md)

## Summary

Ampliar `Prova.Nucleo.Calculadora` e acrescentar utilitários independentes ao núcleo, sem
tocar em `Prova.Api`.

## Technical Context

**Language/Version**: C# sobre .NET 10
**Primary Dependencies**: nenhuma além do SDK
**Testing**: xUnit, em `tests/Prova.Tests.Unit/` e `tests/Prova.Tests.Api/`
**Project Type**: biblioteca com um projeto de entrada

## Constitution Check

Sem violação: as mudanças são locais ao núcleo e chegam com teste.

## Project Structure

### Source Code (repository root)

```text
src/Prova.Nucleo/
src/Prova.Api/
tests/Prova.Tests.Unit/
tests/Prova.Tests.Api/
tests/Prova.Nucleo.Tests/
```

## Complexity Tracking

Nenhuma complexidade a justificar.
