"""O laco: quando recusa comecar, qual tarefa escolhe, como registra cada sessao."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from apoio import (
    FILA_FORA_DO_TEMPLATE,
    FIXTURE,
    Prova,
    acrescenta_texto,
    grava_bruto,
    le_bruto,
    troca_por_linha,
)

UUID = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE
)


def _so(prova: Prova, perfil: str) -> None:
    if prova.perfil != perfil:
        pytest.skip(f"cenario so do perfil {perfil}")


# ---- arvore suja -----------------------------------------------------------------------------
# O planejamento e versionado: uma edicao pendente na memoria do projeto entraria no commit da
# tarefa tanto quanto uma de codigo.


def test_o_laco_recusa_comecar_com_codigo_sujo(prova: Prova) -> None:
    acrescenta_texto(
        prova.destino / "src" / "Prova.Nucleo" / "Calculadora.cs",
        "\n// sujeira deliberada\n",
    )
    st = prova.laco()
    prova.espera_saida(1, st, "o laco recusa comecar com codigo sujo")
    prova.espera_texto(prova.saida, "árvore de trabalho suja", "a sujeira e nomeada")
    prova.nega_chamada("a arvore suja nao abre sessao")


def test_o_laco_recusa_comecar_com_a_memoria_suja(prova: Prova) -> None:
    acrescenta_texto(
        prova.destino / ".specify" / "memory" / "constitution.md",
        "\n- edicao pendente\n",
    )
    st = prova.laco()
    prova.espera_saida(1, st, "o laco recusa comecar com a memoria do projeto suja")
    prova.espera_texto(
        prova.saida, r"constitution\.md", "o arquivo de planejamento sujo e nomeado"
    )


def test_o_que_o_perfil_declara_ignoravel_nao_suja(prova: Prova) -> None:
    prova.rearma("nenhum", 'PERFIL_IGNORAVEL+=("relatorios/*" "relatorios")')
    (prova.destino / "relatorios").mkdir()
    grava_bruto(prova.destino / "relatorios" / "cobertura.txt", "saida de ferramenta\n")
    prova.laco()
    prova.espera_chamada("o que o perfil declara ignoravel nao impede a rodada")


# ---- a escolha e a sessao --------------------------------------------------------------------


def test_o_laco_escolhe_a_tarefa_e_abre_a_sessao(prova: Prova) -> None:
    # A selecao e do laco, nao do agente: ele escolhe, grava em andamento no estado, gera o id
    # da sessao, grava o marcador de turno e chama o implement do Spec Kit com o id da tarefa,
    # na forma que o repositorio instalou.
    prova.rearma("nenhum", 'PERFIL_MODELO_LACO="modelo-da-travessia"')
    primeira = prova.p.primeira
    prova.laco()
    prova.espera_chamada("fila nova: o laco abre a sessao")
    prova.espera_escolhida(primeira, "o laco escolhe a primeira tarefa aberta")
    turno = prova.registro(".turn-task").split("\n")
    sessao_turno = turno[1] if len(turno) > 1 else ""
    sessao_argv = prova.argv_depois("--session-id")
    prova.confere(
        bool(UUID.match(sessao_argv)),
        "o laco gera o id da sessao",
        f"--session-id veio '{sessao_argv or '<ausente>'}'",
    )
    prova.confere(
        bool(sessao_argv) and sessao_turno == sessao_argv,
        "o marcador de turno nasce com a sessao que o laco abriu",
        f"marcador '{sessao_turno}', sessao '{sessao_argv}'",
    )
    argv = prova.registro_dir / "argv"
    prova.espera_texto(
        argv,
        f"{prova.p.forma_implement}.*{primeira}",
        "o prompt chama o implement na forma instalada, com o id da tarefa",
    )
    prova.espera_texto(
        argv, "^--settings$", "os ganchos chegam a sessao por --settings"
    )
    prova.espera_texto(
        argv, "^--append-system-prompt-file$", "o contrato chega a sessao injetado"
    )
    modelo = prova.argv_depois("--model")
    prova.confere(
        modelo == "modelo-da-travessia",
        "o modelo do laco vem do perfil",
        f"--model veio '{modelo or '<ausente>'}'",
    )
    v = prova.estado_le(
        primeira, "estado", prova.registro_dir / prova.repo.estado_arq.name
    )
    prova.confere(
        v == "em-andamento",
        "a sessao comeca com a tarefa em andamento no estado",
        f"estado '{v}'",
    )
    prova.nega_texto(
        prova.saida, "testad", "versao conhecida do Spec Kit nao gera aviso"
    )


def test_cada_sessao_fica_registrada_na_tarefa(prova: Prova) -> None:
    # Duas rodadas sobre a mesma tarefa: a primeira termina sem commit, a segunda com. O estado
    # da tarefa lista as duas, com o desfecho de cada uma e o caminho dos dois logs, dentro do
    # diretorio do harness e por feature e tarefa — e nao numa pasta temporaria por iteracao.
    primeira = prova.p.primeira
    st = prova.laco("laco-fim-limpo")
    prova.espera_saida(1, st, "a primeira sessao termina sem commit")
    st = prova.laco("laco-commita")
    prova.espera_saida(0, st, "a segunda sessao da mesma tarefa termina com commit")
    sessoes = prova.estado_sessoes(primeira) or [[""] * 5]
    desfechos = "".join(f"{s[0]} " for s in sessoes)
    prova.confere(
        desfechos == "sem-commit commit ",
        "o estado lista as duas sessoes da tarefa, com o desfecho de cada uma",
        f"veio '{desfechos}'",
    )
    registrado = sessoes[1][1] if len(sessoes) > 1 else ""
    prova.confere(
        bool(registrado) and registrado == prova.git("log", "-1", "--pretty=%h"),
        "a sessao com commit guarda o hash dele",
        f"veio '{registrado}'",
    )
    prefixo = f".claude/harness/logs/{Path(prova.feature).name}/{primeira}/"
    existem, fora = 0, []
    for sessao in sessoes:
        for log in (sessao[2], sessao[3]):
            if not log.startswith(prefixo):
                fora.append(log)
            if (prova.destino / log).is_file():
                existem += 1
    prova.confere(
        existem == 4,
        "os quatro arquivos de log existem onde o estado aponta",
        f"achei {existem} de 4",
    )
    prova.confere(
        not fora,
        "os logs ficam por feature e por tarefa no diretorio do harness",
        f"fora: {' '.join(fora)}",
    )


# ---- elegibilidade pela ordem do arquivo e pelas regras do Spec Kit --------------------------
# Bloqueada ou manual, a primeira tarefa aberta so deixa o laco seguir para a proxima quando a
# proxima e paralela, de outra historia, e nao depende dela. Fase fundamental bloqueia todas as
# historias; a mesma historia segue a ordem dos testes para a implementacao.


def _marca_e_commita(prova: Prova, tarefas: str, mensagem: str) -> None:
    for tarefa in tarefas.split():
        prova.marca(tarefa)
    prova.fila_commita(mensagem)


def test_bloqueada_na_fase_fundamental_para_o_laco(prova: Prova) -> None:
    _so(prova, "speckit")
    _marca_e_commita(prova, "T001", "T001 feita")
    prova.estado_grava(
        "T002", "estado=bloqueada", "tentativas=3", "bloqueio=resumo de prova da T002"
    )
    st = prova.laco()
    prova.espera_saida(1, st, "bloqueada na fase fundamental para o laco")
    prova.espera_texto(prova.saida, "T002", "o laco nomeia a tarefa bloqueada")
    prova.espera_texto(
        prova.saida, "resumo de prova da T002", "o laco mostra o motivo do bloqueio"
    )
    prova.nega_chamada("a fase fundamental bloqueada nao deixa nenhuma historia andar")


def test_teste_bloqueado_segura_a_mesma_historia(prova: Prova) -> None:
    _so(prova, "speckit")
    _marca_e_commita(prova, "T001 T002", "fundacao feita")
    prova.estado_grava(
        "T003", "estado=bloqueada", "tentativas=3", "bloqueio=teste nao compila"
    )
    st = prova.laco()
    prova.espera_saida(1, st, "bloqueada com a proxima da mesma historia para o laco")
    prova.nega_chamada("a mesma historia nao passa a frente do teste bloqueado")


def test_bloqueada_no_fim_da_historia_deixa_a_paralela_andar(prova: Prova) -> None:
    _so(prova, "speckit")
    _marca_e_commita(prova, "T001 T002 T003", "testes da US1 feitos")
    prova.estado_grava(
        "T004", "estado=bloqueada", "tentativas=3", "bloqueio=implementacao bloqueada"
    )
    prova.laco()
    prova.espera_chamada("bloqueada no fim da historia deixa a seguinte paralela andar")
    prova.espera_escolhida(
        "T005", "o laco pula para a tarefa paralela de outra historia"
    )


def test_dependencia_declarada_no_texto_segura_a_tarefa(prova: Prova) -> None:
    _so(prova, "speckit")
    for tarefa in ("T001", "T002", "T003"):
        prova.marca(tarefa)
    troca_por_linha(prova.fila, r"^(- \[ \] T005 .*)$", r"\1 (depends on T004)")
    prova.fila_commita("T005 passa a depender de T004")
    prova.estado_grava(
        "T004", "estado=bloqueada", "tentativas=3", "bloqueio=implementacao bloqueada"
    )
    st = prova.laco()
    prova.espera_saida(
        1, st, "a proxima que cita a bloqueada em depends on para o laco"
    )
    prova.nega_chamada("dependencia declarada no texto segura a tarefa")


def test_so_manuais_abertas_concluem_a_fila(prova: Prova) -> None:
    _so(prova, "speckit")
    _marca_e_commita(prova, "T001 T002 T003 T004 T005 T006", "historias do laco feitas")
    st = prova.laco()
    prova.espera_saida(0, st, "so manuais abertas: a fila do laco esta concluida")
    prova.espera_texto(
        prova.saida, "concluída", "o encerramento e anunciado como fila concluida"
    )
    prova.espera_texto(
        prova.saida, "T007", "as tarefas manuais que ficaram sao nomeadas"
    )
    prova.nega_chamada("tarefa manual nunca abre sessao")


def test_arquivo_em_comum_com_a_bloqueada_segura_a_tarefa(prova: Prova) -> None:
    # A proxima e paralela e de outra historia, mas cita um arquivo que a bloqueada tambem cita.
    # O [P] promete arquivos diferentes; a contradicao e o sinal de dependencia nao declarada.
    _so(prova, "speckit")
    for tarefa in ("T001", "T002", "T003"):
        prova.marca(tarefa)
    troca_por_linha(
        prova.fila,
        r"^(- \[ \] T005 .*QuadruplicarTests\.cs),",
        r"\1 e src/Prova.Nucleo/Calculadora.cs,",
    )
    prova.fila_commita("T005 passa a citar o arquivo da T004")
    prova.estado_grava(
        "T004", "estado=bloqueada", "tentativas=3", "bloqueio=implementacao bloqueada"
    )
    st = prova.laco()
    prova.espera_saida(1, st, "a proxima que cita um arquivo da bloqueada para o laco")
    prova.espera_texto(
        prova.saida,
        r"Calculadora\.cs, que T004 tambem cita",
        "o arquivo em comum e nomeado",
    )
    prova.nega_chamada("arquivo em comum com a bloqueada segura a tarefa")


def test_o_trabalho_da_bloqueada_nao_segue_para_a_proxima(prova: Prova) -> None:
    # A bloqueada deixa codigo na arvore. Se a rodada segue para a paralela, esse codigo nao
    # pode entrar no commit dela: o laco o guarda numa referencia com o nome da tarefa, aponta a
    # referencia no estado e devolve a arvore ao ultimo commit antes da proxima sessao.
    _so(prova, "speckit")
    _marca_e_commita(prova, "T001 T002 T003", "testes da US1 feitos")
    antes = prova.head()
    st = prova.laco("laco-bloqueia,laco-commita", iteracoes=2)
    prova.espera_saida(0, st, "depois da bloqueada a rodada segue e a paralela commita")
    prova.espera_escolhida(
        "T005", "a sessao seguinte e a da paralela de outra historia"
    )
    vazou = prova.git("diff", "--name-only", antes, "HEAD", "--", "src/")
    prova.confere(
        not vazou and prova.head() != antes,
        "o commit da paralela nao leva o codigo da bloqueada",
        f"levou: {vazou.replace(chr(10), ' ')}",
    )
    guardada = prova.git(
        "for-each-ref",
        "--format=%(refname)",
        f"refs/harness/bloqueadas/{Path(prova.feature).name}/T004/",
    )
    arquivos = (
        prova.git("show", "--name-only", "--format=", guardada).split("\n")
        if guardada
        else []
    )
    prova.confere(
        bool(guardada)
        and "src/Prova.Nucleo/BloqueadaT004.cs" in arquivos
        and "src/Prova.Nucleo/Calculadora.cs" in arquivos,
        "o trabalho da bloqueada fica guardado numa referencia com o nome dela",
        f"referencia '{guardada or '<nenhuma>'}'",
    )
    sessoes = prova.estado_sessoes("T004")
    apontada = sessoes[-1][4] if sessoes else ""
    prova.confere(
        bool(guardada) and apontada == guardada,
        "o estado da bloqueada aponta a referencia do trabalho guardado",
        f"estado '{apontada}', referencia '{guardada}'",
    )
    prova.espera_texto(
        prova.saida,
        "git cherry-pick --no-commit",
        "o laco diz como recuperar o trabalho",
    )


def test_duas_bloqueadas_seguidas_param_a_rodada(prova: Prova) -> None:
    # A segunda costuma depender da primeira de um jeito que o tasks.md nao declara.
    _so(prova, "speckit")
    _marca_e_commita(prova, "T001 T002 T003", "testes da US1 feitos")
    st = prova.laco("laco-bloqueia,laco-bloqueia,laco-commita", iteracoes=3)
    prova.espera_saida(1, st, "duas bloqueadas em sequencia param a rodada")
    prova.espera_texto(
        prova.saida,
        "bloquearam em sequência",
        "a parada nomeia o bloqueio em sequencia",
    )
    abertas = prova.sessoes_abertas()
    prova.confere(
        abertas == "2",
        "depois da segunda bloqueada nenhuma sessao abre",
        f"o laco abriu {abertas} sessoes",
    )
    sujeira = prova.arvore_limpa()
    prova.confere(
        not sujeira,
        "a rodada para com a arvore limpa e o trabalho das duas guardado",
        " ".join(sujeira.split("\n")[:3]),
    )


def test_bloqueada_segura_a_mesma_historia_sem_testes(prova: Prova) -> None:
    _so(prova, "speckit-sem-testes")
    prova.estado_grava(
        "T003", "estado=bloqueada", "tentativas=3", "bloqueio=resumo de prova da T003"
    )
    st = prova.laco()
    prova.espera_saida(1, st, "bloqueada com a proxima da mesma historia para o laco")
    prova.espera_texto(prova.saida, "T003", "o laco nomeia a tarefa bloqueada")
    prova.espera_texto(
        prova.saida, "resumo de prova da T003", "o laco mostra o motivo do bloqueio"
    )
    prova.nega_chamada("a mesma historia nao passa a frente da bloqueada")


def test_manual_na_frente_de_tarefa_nao_paralela_encerra(prova: Prova) -> None:
    _so(prova, "speckit-sem-testes")
    _marca_e_commita(prova, "T003 T004 T005", "US1 e T005 feitas")
    st = prova.laco()
    prova.espera_saida(0, st, "manual na frente de tarefa nao paralela encerra o laco")
    prova.espera_texto(
        prova.saida, "T006", "a tarefa manual que segura a fila e nomeada"
    )
    prova.nega_chamada("tarefa manual nunca abre sessao")


def test_tarefa_acrescentada_pelo_converge_e_executada(prova: Prova) -> None:
    _so(prova, "speckit-sem-testes")
    _marca_e_commita(prova, "T003 T004 T005 T006", "historias feitas")
    prova.laco()
    prova.espera_chamada("tarefa acrescentada pelo converge e executada")
    prova.espera_escolhida(
        "T007", "o laco pula o TXXX e escolhe a tarefa de convergencia"
    )


# ---- a feature vem de onde o Spec Kit diz ----------------------------------------------------


def test_a_variavel_do_spec_kit_aponta_outra_feature(prova: Prova) -> None:
    prova.laco(SPECIFY_FEATURE_DIRECTORY=prova.p.outra_feature)
    prova.espera_chamada("a variavel do Spec Kit aponta outra feature")
    prova.espera_escolhida(
        "T001", "a tarefa escolhida e a da feature apontada pela variavel"
    )
    prova.espera_arquivo(
        prova.registro_dir / f"{Path(prova.p.outra_feature).name}.json",
        "o estado da tarefa vai para o arquivo da feature apontada",
    )


def test_sem_feature_apontada_o_laco_nao_comeca(prova: Prova) -> None:
    (prova.destino / ".specify" / "feature.json").unlink()
    st = prova.laco()
    prova.espera_saida(1, st, "sem feature apontada o laco nao comeca")
    prova.espera_texto(
        prova.saida, r"feature\.json", "a mensagem nomeia o ponteiro do Spec Kit"
    )
    prova.espera_texto(
        prova.saida,
        "SPECIFY_FEATURE_DIRECTORY",
        "a mensagem nomeia a variavel do Spec Kit",
    )
    prova.nega_chamada("sem feature nao ha sessao")


# ---- pre-condicoes de uma rodada sem humano --------------------------------------------------
# O implement para e pergunta quando ha checklist com item aberto, e em `claude -p` nao ha quem
# responda. O laco confere antes, e diz o que falta.


def test_checklist_com_item_aberto_impede_a_rodada(prova: Prova) -> None:
    checklist = prova.destino / prova.feature / "checklists" / "requirements.md"
    if not checklist.parent.is_dir():
        pytest.skip("a feature deste perfil nao tem checklists")
    linhas = le_bruto(checklist).split("\n")
    for indice, linha in enumerate(linhas):
        if linha.startswith("- [x]"):
            linhas[indice] = "- [ ]" + linha[len("- [x]") :]
            break
    grava_bruto(checklist, "\n".join(linhas))
    prova.fila_commita("checklist com item aberto")
    st = prova.laco()
    prova.espera_saida(1, st, "checklist com item aberto impede a rodada")
    prova.espera_texto(
        prova.saida, r"checklists/requirements\.md", "a checklist aberta e nomeada"
    )
    prova.nega_chamada("checklist aberta nao abre sessao")


def test_needs_clarification_sobrando_impede_a_rodada(prova: Prova) -> None:
    arquivo = prova.p.arquivo_clarificacao
    acrescenta_texto(
        prova.destino / prova.feature / arquivo,
        "\n- **FR-099**: O resultado MUST [NEEDS CLARIFICATION: arredondar para cima ou para baixo?]\n",
    )
    prova.fila_commita("duvida aberta no planejamento")
    st = prova.laco()
    prova.espera_saida(1, st, "NEEDS CLARIFICATION sobrando impede a rodada")
    prova.espera_texto(prova.saida, arquivo, "o arquivo com a duvida aberta e nomeado")
    prova.nega_chamada("duvida aberta nao abre sessao")


# ---- a extensao git do Spec Kit nao commita por fora do portao -------------------------------
# O auto-commit dela roda por um script, que a recusa de `git commit` ao agente nao alcanca.
# Ligado num evento do implement, o laco nao comeca; desligado, como a extensao se instala,
# segue. Os arquivos sao os que o `specify` grava, e nao uma imitacao deles.

EXTENSAO_GIT = FIXTURE / "extensao-git"
LIGA_O_FIM_DO_IMPLEMENT = (
    "  after_implement:\n    enabled: false\n",
    "  after_implement:\n    enabled: true\n",
)
# O time que quer o commit em todo implement edita o script e tira a consulta a configuracao.
SEMPRE_COMMITA = ('if [ "$_enabled" != "true" ]; then', "if false; then")


def _extensao_git(
    prova: Prova,
    mensagem: str,
    configuracao: tuple[str, str] | None = None,
    script: tuple[str, str] | None = None,
) -> None:
    """Instala a extensao como o `specify` a grava, com uma troca opcional em cada arquivo."""
    pasta = prova.destino / ".specify" / "extensions" / "git"
    for relativo, troca in (
        ("git-config.yml", configuracao),
        ("scripts/bash/auto-commit.sh", script),
    ):
        texto = le_bruto(EXTENSAO_GIT / relativo)
        if troca is not None:
            assert troca[0] in texto, f"{relativo} nao tem mais '{troca[0]}'"
            texto = texto.replace(*troca)
        (pasta / relativo).parent.mkdir(parents=True, exist_ok=True)
        grava_bruto(pasta / relativo, texto)
    prova.fila_commita(mensagem)


def test_auto_commit_do_implement_ligado_impede_a_rodada(prova: Prova) -> None:
    _extensao_git(
        prova,
        "extensao git com auto-commit no fim do implement",
        configuracao=LIGA_O_FIM_DO_IMPLEMENT,
    )
    st = prova.laco()
    prova.espera_saida(1, st, "auto-commit do implement ligado impede a rodada")
    prova.espera_texto(
        prova.saida,
        r"auto_commit\.after_implement",
        "o evento que commitaria e nomeado",
    )
    prova.nega_chamada("auto-commit ligado nao abre sessao")


def test_auto_commit_desligado_deixa_a_rodada_seguir(prova: Prova) -> None:
    _extensao_git(prova, "extensao git como o specify a instala")
    prova.laco()
    prova.espera_chamada("auto-commit desligado deixa a rodada seguir")
    # A extensao traz o script em bash, PowerShell e Python, e o agente pode escolher qualquer um.
    for script in (r"auto-commit\.sh", r"auto-commit\.ps1", r"auto_commit\.py"):
        prova.espera_texto(
            prova.repo.inst / "settings.json",
            script,
            f"a configuracao da sessao recusa o {script.replace(chr(92), '')}",
        )


def test_auto_commit_que_ignora_a_configuracao_e_pego_pelo_resultado(
    prova: Prova,
) -> None:
    # O time editou o script para commitar sempre: a configuracao diz desligado, a leitura dela
    # deixa a rodada comecar, e o que segura o commit e a conferencia do que a sessao deixou.
    _extensao_git(prova, "extensao git que commita sempre", script=SEMPRE_COMMITA)
    antes = prova.head()
    st = prova.laco("laco-roda-auto-commit")
    prova.espera_saida(1, st, "auto-commit personalizado para a rodada")
    prova.espera_texto(
        prova.saida, "não passou pelo portão", "o commit do script e anunciado"
    )
    prova.head_igual(antes, "a branch volta para onde estava antes da sessao")
    ref = prova.git(
        "for-each-ref", "--format=%(refname)", "refs/harness/fora-do-portao/"
    )
    prova.confere(
        bool(ref)
        and "[Spec Kit] Implementation progress"
        in prova.git("log", "--format=%s", ref),
        "o commit da extensao fica guardado numa referencia com o nome da tarefa",
        f"ref: '{ref or '<nenhuma>'}'",
    )


def test_commit_por_fora_do_portao_nao_conta(prova: Prova) -> None:
    # O commit da tarefa e o que o portao grava. Um commit que aparece na sessao por outro
    # caminho e guardado com o nome da tarefa, a branch volta para onde estava e a rodada para.
    antes = prova.head()
    st = prova.laco("laco-commita-por-fora")
    prova.espera_saida(1, st, "commit por fora do portao para a rodada")
    prova.espera_texto(
        prova.saida, "não passou pelo portão", "o commit por fora e anunciado"
    )
    prova.head_igual(antes, "a branch volta para onde estava antes da sessao")
    ref = prova.git(
        "for-each-ref", "--format=%(refname)", "refs/harness/fora-do-portao/"
    )
    prova.confere(
        bool(ref)
        and "commit por fora do duble" in prova.git("log", "--format=%s", ref),
        "o commit por fora fica guardado numa referencia com o nome da tarefa",
        f"ref: '{ref or '<nenhuma>'}'",
    )
    sessoes = prova.estado_sessoes(prova.p.primeira)
    desfecho = sessoes[-1][0] if sessoes else ""
    prova.confere(
        desfecho == "commit-fora-do-portao",
        "o estado registra a sessao como commit por fora do portao",
        f"veio '{desfecho}'",
    )


# ---- versao e formato do Spec Kit ------------------------------------------------------------


def test_tasks_md_fora_do_template_impede_a_rodada(prova: Prova) -> None:
    grava_bruto(prova.fila, FILA_FORA_DO_TEMPLATE)
    prova.fila_commita("fila reescrita fora do template")
    st = prova.laco()
    prova.espera_saida(1, st, "tasks.md fora do template impede a rodada")
    prova.espera_texto(prova.saida, r"tasks\.md", "a recusa nomeia o tasks.md")
    prova.nega_chamada("fila ilegivel nao abre sessao")


def test_versao_fora_das_testadas_avisa_e_segue(prova: Prova) -> None:
    troca_por_linha(
        prova.destino / ".specify" / "init-options.json",
        r'"speckit_version": *"[^"]*"',
        '"speckit_version": "0.1.0"',
    )
    prova.fila_commita("versao do Spec Kit fora das testadas")
    prova.laco()
    prova.espera_texto(
        prova.saida,
        r"0\.1\.0.*testad|testad.*0\.1\.0",
        "versao fora das testadas e avisada",
    )
    prova.espera_chamada("versao fora das testadas avisa e segue")
