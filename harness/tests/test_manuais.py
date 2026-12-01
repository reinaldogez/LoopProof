"""As manuais que a proposta do clique sugere: separar, guardar, aceitar e recusar."""

from __future__ import annotations

from pathlib import Path

import pytest

import perfil as perfil_do_repositorio
from operacao import manuais, preparo, proposta
from operacao.instalacao import DIRETORIO
from operacao.manuais import Sugestao

CABECALHO = (
    '#!/usr/bin/env bash\nPERFIL_NOME="Loja"\n# Tarefas que o laco nunca executa.\n'
)
MULTILINHA = (
    "PERFIL_MANUAL=(\n"
    '  "001-loja/T009"  # o endereco do broker so o time sabe\n'
    "  # a chave do ambiente real nao esta no repositorio\n"
    '  "002-relatorio/T003"\n'
    ")\n"
)


def _local(raiz: Path) -> Path:
    return preparo.pasta_do_perfil(raiz, preparo.Lugar.LOCAL) / "perfil.sh"


def _declaradas(tmp_path: Path, texto: str) -> tuple[str, ...]:
    arquivo = tmp_path / "lido.sh"
    arquivo.write_text(texto, encoding="utf-8", newline="\n")
    return perfil_do_repositorio.carrega(arquivo).manual


# ---- o texto do perfil ----------------------------------------------------------------------


def test_separa_a_lista_com_a_razao_ao_lado_e_acima(tmp_path: Path) -> None:
    texto, sugeridas = manuais.separa(CABECALHO + MULTILINHA + 'PERFIL_ALVO="x"\n')
    assert sugeridas == (
        Sugestao("001-loja/T009", "o endereco do broker so o time sabe"),
        Sugestao(
            "002-relatorio/T003", "a chave do ambiente real nao esta no repositorio"
        ),
    )
    assert texto == CABECALHO + 'PERFIL_MANUAL=()\nPERFIL_ALVO="x"\n'
    assert _declaradas(tmp_path, texto) == ()


def test_separa_a_lista_de_uma_linha() -> None:
    texto, sugeridas = manuais.separa(
        CABECALHO + 'PERFIL_MANUAL=("001-loja/T009" "001-loja/T010")  # segredo\n'
    )
    assert [s.tarefa for s in sugeridas] == ["001-loja/T009", "001-loja/T010"]
    assert all(s.razao == "segredo" for s in sugeridas)
    assert texto.endswith("PERFIL_MANUAL=()\n")


@pytest.mark.parametrize(
    "lista",
    [
        "",
        "PERFIL_MANUAL=()\n",
        # O fecho na linha do item: a separacao nao alcanca, e quem chama confere pelo bash.
        'PERFIL_MANUAL=(\n  "001-loja/T009")\n',
        'PERFIL_MANUAL=(\n  "001-loja/$(id)"\n)\n',
    ],
)
def test_sem_lista_legivel_o_perfil_fica_como_esta(lista: str) -> None:
    perfil = CABECALHO + lista
    assert manuais.separa(perfil) == (perfil, ())


def test_acrescenta_na_lista_vazia_e_na_que_ja_tem_item(tmp_path: Path) -> None:
    nova = Sugestao("001-loja/T009", "segredo\nem duas linhas")
    vazia = manuais.acrescenta(CABECALHO + "PERFIL_MANUAL=()\n", nova)
    assert '  "001-loja/T009"  # segredo em duas linhas\n' in vazia
    assert _declaradas(tmp_path, vazia) == ("001-loja/T009",)
    cheia = manuais.acrescenta(CABECALHO + MULTILINHA, Sugestao("003-x/T001"))
    assert _declaradas(tmp_path, cheia) == (
        "001-loja/T009",
        "002-relatorio/T003",
        "003-x/T001",
    )
    sem_lista = manuais.acrescenta(CABECALHO, Sugestao("003-x/T001"))
    assert _declaradas(tmp_path, sem_lista) == ("003-x/T001",)


def test_acrescenta_recusa_id_que_o_bash_expandiria() -> None:
    with pytest.raises(ValueError):
        manuais.acrescenta(CABECALHO, Sugestao('001-loja/"$(id)"'))


# ---- as sugestoes guardadas -----------------------------------------------------------------


def _com_perfil_local(raiz: Path, perfil: str) -> None:
    arquivos = proposta.Arquivos(perfil, "# Contrato\n", "# Precedentes\n")
    arquivos.grava(preparo.pasta_do_perfil(raiz, preparo.Lugar.LOCAL))


def test_guarda_le_recusa_e_some_quando_acaba(tmp_path: Path) -> None:
    _com_perfil_local(tmp_path, CABECALHO + "PERFIL_MANUAL=()\n")
    sugeridas = (Sugestao("001-loja/T009", "segredo"), Sugestao("001-loja/T010"))
    manuais.guarda(tmp_path, sugeridas)
    assert manuais.le(tmp_path) == sugeridas
    assert manuais.pendentes(tmp_path, ("001-loja/T010",)) == sugeridas[:1]
    manuais.recusa(tmp_path, sugeridas[0])
    assert manuais.le(tmp_path) == sugeridas[1:]
    manuais.recusa(tmp_path, sugeridas[1])
    assert not (_local(tmp_path).parent / preparo.SUGESTOES).exists()


def test_gravar_um_perfil_novo_tira_as_sugestoes_antigas(tmp_path: Path) -> None:
    _com_perfil_local(tmp_path, CABECALHO + "PERFIL_MANUAL=()\n")
    manuais.guarda(tmp_path, (Sugestao("001-loja/T009"),))
    arquivos = preparo.le_arquivos(_local(tmp_path).parent)
    assert preparo.grava(tmp_path, arquivos, preparo.Lugar.LOCAL) == ""
    assert manuais.le(tmp_path) == ()


def test_aceitar_poe_no_perfil_local_e_no_instalado_sem_perder_as_escolhas(
    tmp_path: Path,
) -> None:
    local = CABECALHO + "PERFIL_MANUAL=()\n"
    _com_perfil_local(tmp_path, local)
    instalado = tmp_path / DIRETORIO / "perfil.sh"
    instalado.write_text(
        perfil_do_repositorio.com_escolhas(local, {"PERFIL_TENTATIVAS_TETO": "5"}),
        encoding="utf-8",
    )
    sugestao = Sugestao("001-loja/T009", "segredo")
    manuais.guarda(tmp_path, (sugestao, Sugestao("001-loja/T010")))

    manuais.aceita(tmp_path, sugestao)

    assert '"001-loja/T009"  # segredo' in _local(tmp_path).read_text(encoding="utf-8")
    lido = perfil_do_repositorio.carrega(instalado)
    assert lido.manual == ("001-loja/T009",)
    assert lido.tentativas_teto == 5
    assert manuais.le(tmp_path) == (Sugestao("001-loja/T010"),)
    assert not list(_local(tmp_path).parent.glob("*.conferir"))


def test_aceitar_sem_perfil_local_diz_por_que(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="não está só nesta máquina"):
        manuais.aceita(tmp_path, Sugestao("001-loja/T009"))


# ---- no clique ------------------------------------------------------------------------------


def _proposta(perfil: str) -> proposta.Arquivos:
    return proposta.Arquivos(perfil, "# Contrato\n", "# Precedentes\n")


def test_no_clique_as_manuais_viram_sugestao(tmp_path: Path) -> None:
    gravado = manuais.grava_sem_as_manuais(tmp_path, _proposta(CABECALHO + MULTILINHA))
    assert gravado.motivo == ""
    assert [s.tarefa for s in gravado.sugeridas] == [
        "001-loja/T009",
        "002-relatorio/T003",
    ]
    assert perfil_do_repositorio.carrega(_local(tmp_path)).manual == ()
    assert manuais.le(tmp_path) == gravado.sugeridas
    assert manuais.nota(gravado) == (
        "O claude sugeriu 2 tarefas como manual; aceite ou recuse na aba Rodar. "
        "Até lá, o laço as executa."
    )


def test_manual_que_a_separacao_nao_alcanca_fica_e_e_dita(tmp_path: Path) -> None:
    perfil = CABECALHO + MULTILINHA + 'PERFIL_MANUAL+=("003-x/T001")\n'
    gravado = manuais.grava_sem_as_manuais(tmp_path, _proposta(perfil))
    assert gravado.sugeridas == ()
    assert gravado.declaradas == ("001-loja/T009", "002-relatorio/T003", "003-x/T001")
    assert perfil_do_repositorio.carrega(_local(tmp_path)).manual == gravado.declaradas
    assert manuais.le(tmp_path) == ()
    assert "sem passar por você: 001-loja/T009" in manuais.nota(gravado)


def test_proposta_sem_manual_nao_deixa_nota(tmp_path: Path) -> None:
    gravado = manuais.grava_sem_as_manuais(
        tmp_path, _proposta(CABECALHO + "PERFIL_MANUAL=()\n")
    )
    assert gravado == manuais.Gravado()
    assert manuais.nota(gravado) == ""
