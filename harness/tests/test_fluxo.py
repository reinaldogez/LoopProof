"""A traducao do fluxo de eventos do agente para texto legivel."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from fluxo import legivel, main, renderiza

AQUI = Path(__file__).resolve().parents[1] / "hooks" / "fluxo.py"


def _parcial(texto: str) -> dict[str, object]:
    return {
        "type": "stream_event",
        "event": {"delta": {"type": "text_delta", "text": texto}},
    }


def _ferramenta(nome: str, **entrada: str) -> dict[str, object]:
    uso = {"type": "tool_use", "name": nome, "input": entrada}
    return {"type": "assistant", "message": {"content": [uso]}}


def test_pedacos_de_texto_saem_colados() -> None:
    linhas = [json.dumps(_parcial("Leio ")), json.dumps(_parcial("o plano."))]
    assert "".join(legivel(linhas)) == "Leio o plano."


def test_ferramenta_mostra_o_alvo_pelo_primeiro_campo_presente() -> None:
    edicao = _ferramenta("Edit", file_path="src/A.cs", command="nao usado")
    assert renderiza(edicao) == "\n  → Edit  src/A.cs\n"
    assert renderiza(_ferramenta("Bash", command="dotnet build")) == (
        "\n  → Bash  dotnet build\n"
    )
    assert renderiza(_ferramenta("TodoWrite")) == "\n  → TodoWrite  \n"


def test_resultado_de_ferramenta_vira_uma_linha_curta() -> None:
    longo = "linha um\n\tlinha dois " + "x" * 300
    evento = {
        "type": "user",
        "message": {"content": [{"type": "tool_result", "content": longo}]},
    }
    texto = renderiza(evento)
    assert texto.startswith("      ← linha um linha dois x")
    assert texto.endswith("\n") and texto.count("\n") == 1
    assert len(texto) == len("      ← ") + 150 + 1


def test_resultado_em_partes_junta_o_texto_das_partes() -> None:
    partes = [
        {"type": "text", "text": "a"},
        {"type": "image"},
        {"type": "text", "text": "b"},
    ]
    evento = {
        "type": "user",
        "message": {"content": [{"type": "tool_result", "content": partes}]},
    }
    assert renderiza(evento) == "      ← a b\n"


def test_inicio_nova_tentativa_e_fim() -> None:
    assert renderiza({"type": "system", "subtype": "init", "model": "m"}) == (
        "  · sessão iniciada  (m)\n"
    )
    assert renderiza(
        {"type": "system", "subtype": "api_retry", "attempt": 2, "max_retries": 6}
    ) == ("\n  · nova tentativa de API (2/6)\n")
    fim = {
        "type": "result",
        "subtype": "success",
        "duration_ms": 119493,
        "total_cost_usd": 0.7,
    }
    assert renderiza(fim) == "\n  · fim: success  119s  US$ 0.7\n"


def test_o_que_nao_interessa_a_quem_le_some() -> None:
    linhas = [
        "nao e json",
        "[1, 2]",
        json.dumps({"type": "rate_limit_event"}),
        json.dumps(
            {"type": "stream_event", "event": {"delta": {"type": "input_json_delta"}}}
        ),
        json.dumps({"type": "assistant", "message": {"content": [{"type": "text"}]}}),
    ]
    assert list(legivel(linhas)) == []


def test_so_o_limite_estourado_aparece() -> None:
    def evento(status: str, **campos: object) -> dict[str, object]:
        info = {"status": status, "rateLimitType": "five_hour", **campos}
        return {"type": "rate_limit_event", "rate_limit_info": info}

    assert renderiza(evento("allowed", resetsAt=1_800_000_000)) == ""
    estourado = renderiza(evento("rejected", resetsAt=1_800_000_000))
    assert "limite de uso estourado (five_hour), reabre às" in estourado
    assert "sem dizer quando reabre" in renderiza(evento("rejected"))


def test_arquivo_de_sessao_e_lido_inteiro(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sessao = tmp_path / "sessao.jsonl"
    sessao.write_text(
        "\n".join(
            json.dumps(e) for e in (_parcial("oi"), _ferramenta("Read", path="x"))
        ),
        encoding="utf-8",
    )
    assert main([str(sessao)]) == 0
    assert capsys.readouterr().out == "oi\n  → Read  x\n"


def test_entrada_padrao_sai_traduzida_pelo_processo() -> None:
    entrada = json.dumps({"type": "system", "subtype": "init", "model": "m"}) + "\n"
    saida = subprocess.run(
        [sys.executable, str(AQUI)],
        input=entrada.encode("utf-8"),
        capture_output=True,
        check=True,
    ).stdout.decode("utf-8")
    assert saida == "  · sessão iniciada  (m)\n"
