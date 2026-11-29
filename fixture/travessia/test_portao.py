"""As decisoes do portao: o `[X]`, as reprovacoes, o bloqueio, as suites e o commit."""

from __future__ import annotations

import re

import pytest

from apoio import (
    FILA_FORA_DO_TEMPLATE,
    RAIZ,
    SESSAO_PROPRIA,
    Prova,
    acrescenta_texto,
    grava_bruto,
    le_bruto,
    roda_bash,
    troca_por_linha,
)

CALCULADORA = "src/Prova.Nucleo/Calculadora.cs"


def test_portao_verde_sem_o_x_cobra_o_checkbox(prova: Prova) -> None:
    # O implement do Spec Kit marca o `[X]` da tarefa que concluiu. Portao verde com a linha da
    # tarefa ainda aberta e turno que nao terminou: o portao retem e diz qual linha falta, sem
    # contar tentativa — nao houve reprovacao, houve trabalho por fechar.
    prova.usa_dotnet("duble")
    t = prova.p.codigo
    prova.acrescenta("Aberta")
    st = prova.roda(t, CALCULADORA)
    prova.espera_saida(2, st, "verde com a tarefa sem [X] retem o turno")
    prova.espera_texto(
        prova.saida,
        rf"{t}.*\[X\]|\[X\].*{t}",
        "o portao cobra o [X] da tarefa do turno",
    )
    prova.espera_estado(t, "tentativas", "0", "cobrar o [X] nao conta tentativa")

    # O lembrete vale uma vez por turno. O agente que ouviu e parou de novo sem o `[X]` decidiu
    # nao fechar a tarefa, e isso conta como reprovacao: sem a contagem, a recusa so terminava
    # no teto de reentradas, sem bloquear.
    st = prova.roda(t, CALCULADORA, reentrada=True)
    prova.espera_saida(2, st, "a segunda parada sem [X] continua retendo")
    prova.espera_texto(
        prova.saida, r"lembrado do \[X\]", "o portao diz que o lembrete ja foi dado"
    )
    prova.espera_estado(t, "tentativas", "1", "parar de novo sem [X] conta tentativa")


@pytest.mark.dotnet_real
def test_build_vermelho_conta_tentativa_fora_da_fila(prova: Prova) -> None:
    t = prova.p.codigo
    prova.rearma("build")
    st = prova.roda(t, CALCULADORA)
    prova.espera_saida(2, st, "build vermelho retem o turno")
    prova.espera_texto(prova.saida, "error CS", "a saida traz o erro de compilacao")
    prova.espera_estado(
        t, "tentativas", "1", "build vermelho contou a primeira tentativa no estado"
    )
    mudou = prova.git("diff", "--", f"{prova.feature}/tasks.md")
    prova.confere(
        not mudou, "a tentativa nao escreve nada no tasks.md", "o tasks.md mudou"
    )
    prova.nega_texto(
        prova.fila, "^(Estado|Tentativas|Bloqueio):", "a fila nao ganha campo de estado"
    )


@pytest.mark.dotnet_real
def test_o_perfil_decide_onde_o_estilo_reprova(prova: Prova) -> None:
    prova.rearma("estilo")
    st = prova.roda(prova.p.codigo, CALCULADORA)
    prova.espera_saida(2, st, "violacao de estilo retem o turno")
    if prova.perfil == "speckit":
        prova.espera_texto(
            prova.saida,
            "dotnet build .* FALHOU",
            "com aviso como erro, a violacao derruba o build",
        )
    else:
        prova.espera_texto(
            prova.saida,
            "format style .* FALHOU",
            "sem aviso como erro, quem reprova e a etapa de estilo",
        )


@pytest.mark.dotnet_real
def test_teste_vermelho_pre_existente(prova: Prova) -> None:
    prova.rearma("corrigivel")
    prova.acrescenta("Corrigivel")
    st = prova.roda(prova.p.codigo, CALCULADORA)
    if prova.perfil == "speckit":
        prova.espera_saida(2, st, "teste vermelho retem o turno")
        prova.espera_texto(
            prova.saida, "dotnet test", "a etapa de teste e nomeada na reprovacao"
        )
    else:
        # A suite unica deste perfil nao cobre o teste armado; o portao fica verde e a cobranca
        # do [X] aparece. Suite declarada e o que o portao roda, e o que ela nao cobre nao e
        # verificado.
        prova.espera_saida(2, st, "portao verde com a tarefa sem [X] retem o turno")
        prova.espera_texto(
            prova.saida, r"\[X\]", "e o que retem e a falta do [X], nao o teste"
        )


# ---- tarefa de teste: o vermelho dos testes que ela acrescentou e o esperado -----------------
# O Spec Kit manda escrever os testes de uma historia primeiro e ve-los falhar antes da
# implementacao. Na tarefa que fica sob `### Tests for User Story N`, o portao aceita o vermelho
# dos testes que ela acrescentou, com o resto da suite verde. Na tarefa de implementacao, esses
# mesmos testes tem de passar como qualquer outro.
#
# O teste escolhido compila contra o codigo que ja existe — `Triplicar` existe e multiplica pelo
# fator errado —, entao o vermelho e de assercao e nao de compilacao.

TESTES_UNIT = "tests/Prova.Tests.Unit/CalculadoraTests.cs"


def _teste_triplicar(prova: Prova) -> None:
    arquivo = prova.destino / TESTES_UNIT
    linhas = []
    for linha in le_bruto(arquivo).split("\n"):
        linhas.append(linha)
        if re.search(r"public void DeveDobrar\(\)", linha):
            linhas += [
                "",
                "    [Fact]",
                "    public void DeveTriplicar() => Assert.Equal(9, Calculadora.Triplicar(3));",
            ]
    grava_bruto(arquivo, "\n".join(linhas))


def _so_speckit(prova: Prova) -> None:
    if prova.perfil != "speckit":
        pytest.skip("cenario so do perfil speckit")


@pytest.mark.dotnet_real
def test_tarefa_de_teste_aceita_o_vermelho_dos_testes_novos(prova: Prova) -> None:
    _so_speckit(prova)
    _teste_triplicar(prova)
    prova.marca("T003")
    antes = prova.head()
    st = prova.roda("T003", TESTES_UNIT)
    prova.espera_saida(0, st, "tarefa de teste com o teste novo vermelho fecha o turno")
    prova.head_andou(antes, "o teste vermelho de proposito vira commit")
    prova.commit_contem(antes, TESTES_UNIT, "o commit leva o teste novo")
    prova.espera_estado(
        "T003", "tentativas", "0", "o vermelho esperado nao conta tentativa"
    )

    # A implementacao vem depois do teste commitado. Sem a correcao, o mesmo teste continua
    # vermelho, e agora ele e vermelho de verdade.
    prova.marca("T004")
    prova.acrescenta("SemCorrecao")
    antes = prova.head()
    st = prova.roda("T004", CALCULADORA)
    prova.espera_saida(
        2, st, "na implementacao o teste da historia vermelho retem o turno"
    )
    prova.espera_estado(
        "T004", "tentativas", "1", "o vermelho na implementacao conta tentativa"
    )
    prova.head_igual(antes, "implementacao com o teste vermelho nao vira commit")

    troca_por_linha(
        prova.destino / CALCULADORA,
        re.escape("public static int Triplicar(int valor) => valor * 2;"),
        "public static int Triplicar(int valor) => valor * 3;",
    )
    st = prova.roda("T004", CALCULADORA)
    prova.espera_saida(
        0, st, "com a correcao o teste da historia passa e o turno fecha"
    )
    prova.head_andou(antes, "a implementacao corrigida vira commit")


@pytest.mark.dotnet_real
def test_tarefa_de_teste_retem_o_vermelho_que_nao_acrescentou(prova: Prova) -> None:
    # Vermelho que a tarefa de teste nao acrescentou continua sendo vermelho: um teste que ja
    # existia, armado pela injecao, falha pela mesma razao que o novo, e mesmo assim retem.
    _so_speckit(prova)
    prova.rearma("corrigivel")
    _teste_triplicar(prova)
    prova.marca("T003")
    antes = prova.head()
    st = prova.roda("T003", TESTES_UNIT)
    prova.espera_saida(
        2, st, "tarefa de teste com um teste pre-existente vermelho retem o turno"
    )
    prova.espera_texto(
        prova.saida,
        "DeveTriplicarQuandoArmado",
        "a reprovacao nomeia o teste que nao era da tarefa",
    )
    prova.espera_estado(
        "T003", "tentativas", "1", "o vermelho alheio a tarefa de teste conta tentativa"
    )
    prova.head_igual(antes, "o vermelho alheio impede o commit")


@pytest.mark.dotnet_real
def test_tres_reprovacoes_seguidas_bloqueiam(prova: Prova) -> None:
    # O resumo do bloqueio e a linha de erro da compilacao, e no Windows ela traz caminho
    # absoluto com barra invertida, espaco e dois-pontos. O estado em JSON tem de devolver a
    # linha exata.
    t = prova.p.codigo
    prova.rearma("build")
    prova.roda(t, CALCULADORA)
    prova.espera_estado(t, "tentativas", "1", "primeira reprovacao contou tentativa")
    prova.roda(t, CALCULADORA)
    prova.espera_estado(t, "tentativas", "2", "segunda reprovacao contou tentativa")
    st3 = prova.roda(t, CALCULADORA)
    prova.espera_saida(0, st3, "a terceira reprovacao libera o turno")
    prova.espera_estado(
        t, "estado", "bloqueada", "a terceira reprovacao bloqueia a tarefa no estado"
    )
    esperado = next(
        (
            linha.replace("\r", "")
            for linha in prova.saida.split("\n")
            if re.search(r"error CS[0-9]", linha)
        ),
        "",
    )
    gravado = prova.estado_le(t, "bloqueio")
    prova.confere(
        bool(esperado) and gravado == esperado,
        "o bloqueio guarda a linha de erro exata, com as barras do caminho",
        f"gravado '{gravado}'",
    )
    prova.espera_aberta(t, "a tarefa bloqueada continua aberta no tasks.md")


@pytest.mark.dotnet_real
def test_falha_de_infraestrutura_nao_e_culpa_do_agente(prova: Prova) -> None:
    _so_speckit(prova)
    t = prova.p.codigo
    prova.rearma("infra")
    prova.acrescenta("Infra")
    st = prova.roda(t, CALCULADORA)
    prova.espera_saida(1, st, "falha de ambiente libera o turno")
    prova.espera_texto(
        prova.saida, "INFRAESTRUTURA", "a falha de ambiente e anunciada como tal"
    )
    prova.espera_estado(t, "tentativas", "0", "falha de ambiente nao conta tentativa")


@pytest.mark.dotnet_real
def test_segunda_parada_reverifica_ate_o_teto(prova: Prova) -> None:
    t = prova.p.codigo
    prova.rearma("build")
    st = prova.roda(t, CALCULADORA, reentrada=True)
    prova.espera_saida(2, st, "a segunda parada do turno reverifica o portao")
    prova.espera_texto(
        prova.saida, "reverificando o portao", "a reverificacao e anunciada"
    )
    prova.espera_texto(
        prova.saida,
        r"\.build-pending: presente, \.turn-task: presente",
        "os dois marcadores sobreviveram",
    )
    prova.espera_texto(
        prova.saida, "error CS", "a reverificacao roda o portao de verdade"
    )

    grava_bruto(prova.hooks / ".stop-reentradas", "9")
    st = prova.roda(t, CALCULADORA, reentrada=True)
    prova.espera_saida(0, st, "o teto de reverificacoes libera o turno")
    prova.espera_texto(
        prova.saida, "teto atingido", "o teto de reverificacoes e anunciado"
    )


# ---- o marcador de turno e de uma sessao -----------------------------------------------------


def _marcadores_vivos(prova: Prova) -> bool:
    return (prova.hooks / ".turn-task").is_file() and (
        prova.hooks / ".build-pending"
    ).is_file()


def test_marcador_de_outra_sessao_libera_sem_destruir(prova: Prova) -> None:
    prova.usa_dotnet("duble")
    t = prova.p.codigo
    prova.acrescenta("Alheia")
    st = prova.roda(
        t, CALCULADORA, busca=prova.ambiente.so_gitleaks, sessao="sessao-alheia"
    )
    prova.espera_saida(0, st, "marcador de outra sessao LIBERA o turno, nao prende")
    prova.espera_texto(
        prova.saida,
        "marcador de turno e da sessao sessao-alheia",
        "o aviso nomeia a sessao de onde o marcador veio",
    )
    prova.nega_texto(
        prova.saida, r"\[X\]", "nao cobra o [X] de tarefa que nao e deste turno"
    )
    prova.nega_texto(
        prova.saida,
        "build-gate: portao —",
        "nenhuma etapa do portao roda para marcador alheio",
    )
    prova.espera_estado(t, "tentativas", "0", "marcador alheio nao conta tentativa")
    prova.confere(
        _marcadores_vivos(prova),
        "liberar por marcador alheio nao apaga o marcador da outra sessao",
        "o turno vivo de outra sessao foi destruido",
    )


def test_marcador_da_propria_sessao_mantem_o_portao(prova: Prova) -> None:
    prova.usa_dotnet("duble")
    prova.acrescenta("Propria")
    st = prova.roda(prova.p.codigo, CALCULADORA)
    prova.espera_saida(2, st, "marcador da propria sessao mantem o portao no comando")
    prova.espera_texto(
        prova.saida, r"\[X\]", "o turno proprio ainda cobra o [X] da tarefa"
    )


def test_teto_de_reentradas_nao_destroi_marcador_alheio(prova: Prova) -> None:
    prova.usa_dotnet("duble")
    grava_bruto(prova.hooks / ".stop-reentradas", "9")
    st = prova.roda(
        prova.p.codigo,
        CALCULADORA,
        reentrada=True,
        busca=prova.ambiente.so_gitleaks,
        sessao="sessao-alheia",
    )
    prova.espera_saida(0, st, "reentrada com marcador alheio libera o turno")
    prova.confere(
        _marcadores_vivos(prova),
        "o teto de reentradas nao destroi marcador de outra sessao",
        "a sessao presa se libertou destruindo o turno alheio",
    )


@pytest.mark.dotnet_real
def test_o_orcamento_de_reverificacao_e_do_turno(prova: Prova) -> None:
    # Portao vermelho de proposito, para que a saida 2 venha da reprovacao e nao dependa de
    # nenhuma outra regra.
    prova.rearma("build")
    grava_bruto(prova.hooks / ".stop-reentradas", "9")
    st = prova.roda(prova.p.codigo, CALCULADORA)
    prova.espera_saida(
        2, st, "primeira parada do turno roda o portao mesmo com contador herdado"
    )
    prova.nega_texto(
        prova.saida, "teto atingido", "o contador herdado nao libera o turno novo"
    )
    contador = prova.hooks / ".stop-reentradas"
    prova.confere(
        not contador.exists(),
        "a primeira parada do turno zera o contador de reverificacoes",
        f"o contador sobreviveu: {le_bruto(contador)}",
    )


def test_a_valvula_de_escape_libera_o_turno(prova: Prova) -> None:
    st = prova.roda(prova.p.codigo, CALCULADORA, RALPH_SEM_PORTAO="1")
    prova.espera_saida(0, st, "a valvula de escape libera o turno")
    prova.espera_texto(
        prova.saida, "RALPH_SEM_PORTAO declarado", "a valvula de escape se anuncia"
    )
    prova.nega_texto(
        prova.saida, "build-gate: portao —", "nenhuma etapa roda com a valvula ligada"
    )


@pytest.mark.dotnet_real
def test_perfil_sem_suite_declarada_falha(prova: Prova) -> None:
    prova.rearma("nenhum", "PERFIL_SUITES=()")
    st = prova.roda(prova.p.codigo, CALCULADORA)
    prova.espera_saida(1, st, "perfil sem suite declarada faz o portao falhar")
    prova.espera_texto(
        prova.saida, "nao declara nenhuma suite", "a ausencia de suite e anunciada"
    )


def _suites_rodadas(saida: str) -> str:
    """As linhas indentadas logo abaixo de "rodando testes em:"."""
    rodadas, lendo = [], False
    for linha in saida.split("\n"):
        if "rodando testes em:" in linha:
            lendo = True
            continue
        if lendo and linha.startswith("  "):
            rodadas.append(linha)
            continue
        lendo = False
    return "\n".join(rodadas)


@pytest.mark.dotnet_real
def test_a_suite_do_projeto_de_entrada_e_selecionada(prova: Prova) -> None:
    _so_speckit(prova)
    prova.roda(prova.p.codigo, "src/Prova.Api/Servico.cs")
    prova.espera_texto(
        prova.saida,
        "Prova.Tests.Api",
        "editar o projeto de entrada seleciona a suite dele",
    )
    rodadas = _suites_rodadas(prova.saida)
    prova.confere(
        "Prova.Tests.Api" in rodadas,
        "a suite do projeto de entrada esta entre as rodadas",
        f"rodadas: {rodadas}",
    )
    prova.confere(
        "Prova.Tests.Unit" not in rodadas,
        "e nao seleciona a suite que nao o alcanca",
        f"rodadas: {rodadas}",
    )
    prova.nega_texto(
        prova.saida,
        "nenhuma suite declarada alcanca",
        "o fecho casa o projeto editado com a suite",
    )


@pytest.mark.dotnet_real
def test_o_nucleo_seleciona_a_suite_direta_e_a_transitiva(prova: Prova) -> None:
    _so_speckit(prova)
    prova.roda(prova.p.codigo, CALCULADORA)
    prova.espera_texto(
        prova.saida, "Prova.Tests.Unit", "editar o nucleo seleciona a suite direta"
    )
    prova.espera_texto(
        prova.saida,
        "Prova.Tests.Api",
        "e tambem a suite que so o alcanca por transitividade",
    )


def test_turno_sem_nada_a_preparar(prova: Prova) -> None:
    t = prova.p.codigo
    st = prova.roda(t, "")
    prova.espera_saida(2, st, "turno sem nada a preparar retem o turno")
    prova.espera_texto(
        prova.saida,
        "sem marcador de codigo, sem alteracao preparavel",
        "a mensagem nomeia os dois fatos que compoem a condicao",
    )
    prova.nega_texto(
        prova.saida, "build-gate: portao —", "nenhuma etapa do portao foi executada"
    )
    prova.espera_estado(t, "tentativas", "1", "turno vazio conta tentativa")


def test_comentario_que_cita_procedencia_recusa_o_commit(prova: Prova) -> None:
    # O planejamento e versionado, entao nenhum arquivo de planejamento e vazamento. O que
    # continua proibido e o comentario de codigo que cita de onde a decisao veio — requisito,
    # criterio, tarefa, historia, documento — em vez da razao tecnica.
    prova.usa_dotnet("duble")
    t = prova.p.codigo
    grava_bruto(
        prova.destino / "src" / "Prova.Nucleo" / "Vaza.cs",
        "// per FR-003, a metade arredonda em direcao a zero\nnamespace Prova.Nucleo;\n\n"
        "public static class Vaza\n{\n    public static int Um() => 1;\n}\n",
    )
    prova.marca(t)
    antes = prova.head()
    st = prova.roda(t, "src/Prova.Nucleo/Vaza.cs")
    prova.espera_saida(2, st, "comentario citando requisito recusa o commit")
    prova.espera_texto(prova.saida, "FR-003", "a recusa aponta a referencia encontrada")
    prova.head_igual(antes, "o comentario com procedencia impede o commit")
    prova.espera_aberta(t, "o commit recusado devolve a tarefa para [ ]")
    prova.espera_estado(t, "tentativas", "1", "a procedencia conta tentativa")


def test_o_planejamento_versionado_entra_no_commit(prova: Prova) -> None:
    # E tambem a prova de que o diff do proprio tasks.md — cheio de ids de tarefa — nao dispara
    # a regra de procedencia: ela olha comentario de codigo, nao a fila.
    prova.usa_dotnet("duble")
    t = prova.p.codigo
    prova.acrescenta("Planejamento")
    acrescenta_texto(
        prova.destino / prova.feature / "spec.md",
        "\n- Acrescentado durante a tarefa: o arredondamento segue a divisao inteira.\n",
    )
    prova.marca(t)
    antes = prova.head()
    st = prova.roda(t, CALCULADORA)
    prova.espera_saida(0, st, "tarefa com o spec.md alterado fecha o turno")
    prova.head_andou(antes, "a tarefa com o spec.md alterado produziu commit")
    prova.commit_contem(
        antes, f"{prova.feature}/spec.md", "o spec.md alterado entra no commit"
    )


def test_a_regra_de_nao_vazamento_responde_ao_perfil(prova: Prova) -> None:
    # Desligada nos dois perfis, como em todo consumidor Spec Kit. Ligada, ela recusa o commit
    # pelo pre-commit, e o portao devolve a tarefa e conta a tentativa — o unico caminho em que
    # quem recusa e o gancho do git, e nao o proprio portao. Os nomes procurados vem do perfil.
    prova.usa_dotnet("duble")
    t = prova.p.codigo
    gancho = prova.repo.ganchos_do_git / "pre-commit"
    prova.rearma("nenhum", "PERFIL_NAO_VAZAMENTO=1")
    gancho.write_bytes(
        (RAIZ / "harness" / "hooks" / "pre-commit-nao-vazamento.sh").read_bytes()
    )
    gancho.chmod(0o755)
    prova.acrescenta("NaoVazamento")
    prova.marca(t)
    antes = prova.head()
    st = prova.roda(t, CALCULADORA)
    prova.espera_saida(2, st, "nao-vazamento ligado recusa o commit pelo pre-commit")
    prova.espera_texto(
        prova.saida,
        "leak: nomes rastreados citam caminhos de planejamento",
        "a recusa do pre-commit chega ao fluxo do portao",
    )
    prova.head_igual(antes, "o pre-commit impede o commit")
    prova.espera_aberta(
        t, "o commit recusado pelo pre-commit devolve a tarefa para [ ]"
    )
    prova.espera_estado(t, "tentativas", "1", "a recusa do pre-commit conta tentativa")

    prova.rearma(
        "nenhum",
        "PERFIL_NAO_VAZAMENTO=1",
        'PERFIL_NOMES_PLANEJAMENTO=("nome-que-nao-aparece")',
    )
    acrescenta_texto(prova.destino / CALCULADORA, "\n// prova\n")
    prova.git("add", "-A")
    feito = roda_bash(gancho, cwd=prova.destino, ambiente=prova.ambiente.com())
    prova.confere(
        feito.codigo == 0,
        "os nomes de planejamento vem do perfil",
        " ".join(feito.texto.split("\n")[:2]),
    )


@pytest.mark.dotnet_real
def test_tarefa_marcada_e_limpa_vira_commit(prova: Prova) -> None:
    # O commit de ponta a ponta: as etapas com o `dotnet` de verdade, sobre codigo honesto.
    t = prova.p.codigo
    prova.acrescenta("Extra")
    prova.marca(t)
    antes = prova.head()
    st = prova.roda(t, CALCULADORA)
    prova.espera_saida(0, st, "tarefa marcada com portao verde encerra o turno")
    prova.head_andou(antes, "a tarefa marcada produziu commit")
    prova.commit_contem(
        antes, f"{prova.feature}/tasks.md", "o [X] entra no mesmo commit do codigo"
    )
    prova.commit_contem(antes, CALCULADORA, "o codigo da tarefa entra no commit")
    # Exatamente duas linhas de diff no tasks.md: a da tarefa saindo de `[ ]` e entrando `[X]`.
    # O filtro tira so os cabecalhos `---`/`+++` do diff: a linha removida da tarefa comeca com
    # `-- [ ]`, e um filtro por "segundo caractere nao e sinal" a descartaria junto.
    diff = prova.git("show", "--format=", "HEAD", "--", f"{prova.feature}/tasks.md")
    mudadas = [
        linha
        for linha in diff.split("\n")
        if re.match(r"^[-+]", linha) and not re.match(r"^(---|\+\+\+) ", linha)
    ]
    prova.confere(
        len([m for m in mudadas if m]) == 2
        and any(re.search(rf"^-- \[ \] {t} ", m) for m in mudadas)
        and any(re.search(rf"^\+- \[X\] {t} ", m) for m in mudadas),
        "o commit muda so a linha da tarefa no tasks.md",
        "|".join(mudadas),
    )
    assunto = prova.git("log", "-1", "--pretty=%s")
    prova.confere(
        prova.p.desc_codigo in assunto,
        "a mensagem do commit vem da descricao da tarefa",
        f"veio '{assunto}'",
    )


def test_a_mensagem_do_commit_segue_as_regras_do_perfil(prova: Prova) -> None:
    # Um time com gancho `commit-msg` que exige um formato recusaria a descricao crua, e a
    # tarefa bloquearia sem defeito no codigo. O perfil escolhe o formato e os rodapes.
    prova.usa_dotnet("duble")
    t = prova.p.codigo
    prova.rearma(
        "nenhum",
        "PERFIL_COMMIT_FORMATO=conventional",
        "PERFIL_COMMIT_ID=1",
        "PERFIL_COMMIT_RODAPES=(tarefa sessao)",
        'PERFIL_COMMIT_AUTOR_NOME="Laco da travessia"',
        'PERFIL_COMMIT_AUTOR_EMAIL="laco@travessia"',
    )
    prova.acrescenta("Regras")
    prova.marca(t)
    st = prova.roda(t, CALCULADORA)
    prova.espera_saida(0, st, "com regras de mensagem, a tarefa marcada vira commit")
    assunto = prova.git("log", "-1", "--pretty=%s")
    prova.confere(
        assunto.startswith(f"feat: {t} ")
        and prova.p.desc_codigo in assunto[len(f"feat: {t} ") :],
        "o titulo segue o formato do perfil, com o id",
        f"veio '{assunto}'",
    )
    corpo = prova.git("log", "-1", "--pretty=%b")
    rodapes = "".join(f"{linha}|" for linha in corpo.split("\n") if linha)
    prova.confere(
        rodapes == f"Tarefa: {t}|Sessao: {SESSAO_PROPRIA}|",
        "os rodapes pedidos entram no commit",
        f"veio '{rodapes}'",
    )
    autor = prova.git("log", "-1", "--pretty=%an <%ae>|%cn <%ce>")
    prova.confere(
        autor
        == "Laco da travessia <laco@travessia>|Laco da travessia <laco@travessia>",
        "o commit sai com a identidade do laco declarada no perfil",
        f"veio '{autor}'",
    )


def test_commit_acima_do_tamanho_maximo(prova: Prova) -> None:
    # O codigo da tarefa e o [X] sao dois arquivos; com teto de um, o commit nao sai.
    prova.usa_dotnet("duble")
    t = prova.p.codigo
    prova.rearma("nenhum", "PERFIL_COMMIT_MAX_ARQUIVOS=1")
    prova.acrescenta("Grande")
    prova.marca(t)
    antes = prova.head()
    st = prova.roda(t, CALCULADORA)
    prova.espera_saida(2, st, "commit acima do tamanho maximo retem o turno")
    prova.espera_texto(
        prova.saida,
        "passa do tamanho maximo do perfil",
        "o portao diz que o commit e grande demais",
    )
    prova.head_igual(antes, "o commit grande demais nao sai")
    prova.espera_estado(t, "tentativas", "1", "o commit grande demais conta tentativa")


def test_x_em_outra_tarefa_recusa_o_turno(prova: Prova) -> None:
    # O implement foi restrito a uma tarefa. Se ele invadir a seguinte, o turno nao e o que o
    # laco pediu, e o commit levaria o checkbox de uma tarefa que ninguem conferiu.
    prova.usa_dotnet("duble")
    t = prova.p.codigo
    prova.acrescenta("Invasao")
    prova.marca(t)
    prova.marca(prova.p.outra)
    antes = prova.head()
    st = prova.roda(t, CALCULADORA)
    prova.espera_saida(2, st, "[X] em outra tarefa retem o turno")
    prova.espera_texto(prova.saida, prova.p.outra, "a recusa nomeia a tarefa invadida")
    prova.head_igual(antes, "a invasao impede o commit")
    prova.espera_estado(t, "tentativas", "1", "a invasao conta tentativa")


def test_nota_indentada_sob_a_propria_tarefa(prova: Prova) -> None:
    # O implement escreve notas sob a tarefa que concluiu; foi o que um tasks.md publico mostrou.
    prova.usa_dotnet("duble")
    t = prova.p.codigo
    prova.acrescenta("Nota")
    prova.marca(t)
    linhas = []
    for linha in le_bruto(prova.fila).split("\n"):
        linhas.append(linha)
        if re.search(rf"^- \[X\] {t} ", linha):
            linhas.append("  - nota do agente: nenhum ajuste extra foi preciso.")
    grava_bruto(prova.fila, "\n".join(linhas))
    antes = prova.head()
    st = prova.roda(t, CALCULADORA)
    prova.espera_saida(0, st, "nota indentada sob a propria tarefa nao retem o turno")
    prova.head_andou(antes, "a tarefa com nota produziu commit")


def test_tasks_md_ilegivel_retem(prova: Prova) -> None:
    # O laco commita sozinho; diante de uma fila fora do template ele nao adivinha qual linha e
    # a tarefa do turno.
    prova.usa_dotnet("duble")
    prova.acrescenta("Ilegivel")
    grava_bruto(prova.fila, FILA_FORA_DO_TEMPLATE)
    antes = prova.head()
    st = prova.roda(prova.p.codigo, CALCULADORA)
    prova.espera_saida(2, st, "tasks.md fora do template retem o turno")
    prova.espera_texto(prova.saida, r"tasks\.md", "a retencao nomeia o tasks.md")
    prova.head_igual(antes, "fila ilegivel impede o commit")
