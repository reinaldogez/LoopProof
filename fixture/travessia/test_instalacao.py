"""A instalacao: nao toca em nada versionado, poe o pre-commit so com a regra, e se confere."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from apoio import (
    FIXTURE,
    RAIZ,
    Prova,
    acrescenta_texto,
    apaga,
    git,
    integridade_do_harness,
    le_bruto,
    para_bash,
    roda_bash,
    roda_linha,
)


def test_a_instalacao_nao_toca_em_nada_versionado(prova: Prova) -> None:
    # O planejamento e versionado no consumidor Spec Kit, e o time trabalha nele sem saber que
    # o laco existe. Instalar o harness nao pode sujar a arvore, reescrever o contrato do time,
    # registrar o portao para a sessao interativa de ninguem, nem esconder do git o que o time
    # versiona.
    sujeira = prova.arvore_limpa()
    prova.confere(
        not sujeira,
        "a arvore continua limpa depois da instalacao",
        " ".join(sujeira.split("\n")[:3]),
    )
    rastreado = (
        subprocess.run(
            [
                "git",
                "-C",
                str(prova.destino),
                "ls-files",
                "--error-unmatch",
                "CLAUDE.md",
            ],
            capture_output=True,
            check=False,
        ).returncode
        == 0
    )
    if rastreado:
        igual = (
            subprocess.run(
                [
                    "git",
                    "-C",
                    str(prova.destino),
                    "diff",
                    "--quiet",
                    "HEAD",
                    "--",
                    "CLAUDE.md",
                ],
                capture_output=True,
                check=False,
            ).returncode
            == 0
        )
        prova.confere(
            igual,
            "o contrato versionado do time nao e reescrito",
            "CLAUDE.md difere do commit",
        )
    else:
        prova.nega_arquivo(
            prova.destino / "CLAUDE.md", "a instalacao nao cria contrato na raiz"
        )
    configuracoes = le_bruto(prova.destino / ".claude" / "settings.json") + le_bruto(
        prova.destino / ".claude" / "settings.local.json"
    )
    prova.confere(
        "build-gate" not in configuracoes,
        "nenhuma configuracao de sessao registra o portao",
        "uma sessao interativa aberta no repositorio dispararia o portao no Stop",
    )
    for caminho in (".specify/memory/novo.md", "CLAUDE.md", "specs/003-x/spec.md"):
        ignorado = _ignorado(prova, caminho)
        prova.confere(
            not ignorado,
            f"a exclusao local nao esconde {caminho}",
            "o git passaria a ignorar o que o time versiona",
        )
    prova.confere(
        _ignorado(prova, ".claude/harness/qualquer"),
        "a instalacao do harness fica excluida do controle de versao",
        ".claude/harness/ nao e ignorado",
    )
    prova.espera_arquivo(
        prova.hooks / "build-gate.sh", "os ganchos ficam dentro de .claude/harness/"
    )


def _ignorado(prova: Prova, caminho: str) -> bool:
    return (
        subprocess.run(
            [
                "git",
                "-C",
                str(prova.destino),
                "check-ignore",
                "-q",
                "--no-index",
                caminho,
            ],
            capture_output=True,
            check=False,
        ).returncode
        == 0
    )


def test_o_pre_commit_so_entra_com_a_regra_e_nunca_por_cima(prova: Prova) -> None:
    # Sem a regra nao ha o que ele verificar, e instala-lo tomaria o lugar do gancho que a
    # pessoa talvez ja tenha. Com ela, ele entra — mas nao sobrescreve gancho alheio. A prova
    # usa um repositorio vazio a parte, com um perfil que liga a regra.
    prova.nega_arquivo(
        prova.repo.ganchos_do_git / "pre-commit",
        "sem a regra de nao-vazamento a instalacao nao poe gancho de pre-commit",
    )
    avulso = prova.repo.irmao("instalacao-avulsa")
    apaga(avulso)
    for pasta in ("perfis", "contratos", "repo"):
        (avulso / pasta).mkdir(parents=True)
    (avulso / "perfis" / "avulso.perfil.sh").write_text(
        'PERFIL_NOME="avulso"\nPERFIL_NAO_VAZAMENTO=1\n', encoding="utf-8", newline="\n"
    )
    (avulso / "contratos" / "contrato-avulso.md").write_text(
        "# contrato avulso\n", encoding="utf-8", newline="\n"
    )
    git(avulso / "repo", "init", "-q")

    def instala_avulso() -> int:
        feito = roda_bash(
            RAIZ / "harness" / "instalar.sh",
            "avulso",
            para_bash(avulso / "repo"),
            cwd=prova.destino,
            ambiente=prova.ambiente.com(
                HARNESS_PERFIS_DIR=para_bash(avulso / "perfis"),
                HARNESS_CONTRATOS_DIR=para_bash(avulso / "contratos"),
            ),
        )
        prova.saida = feito.texto
        return feito.codigo

    gancho = avulso / "repo" / ".git" / "hooks" / "pre-commit"
    instala_avulso()
    prova.confere(
        "guarda de nao-vazamento" in le_bruto(gancho),
        "com a regra ligada a instalacao poe o gancho de pre-commit",
        (prova.saida.rstrip("\n").split("\n") or [""])[-1],
    )
    gancho.write_text(
        "#!/bin/sh\necho gancho da pessoa\n", encoding="utf-8", newline="\n"
    )
    st = instala_avulso()
    prova.espera_saida(1, st, "gancho de pre-commit alheio faz a instalacao parar")
    prova.confere(
        "gancho da pessoa" in le_bruto(gancho),
        "o gancho de pre-commit alheio nao e sobrescrito",
        "o gancho foi trocado",
    )


def test_conferencia_de_integridade_da_instalacao(prova: Prova) -> None:
    def confere() -> int:
        feito = roda_bash(
            FIXTURE / "integridade.sh",
            "conferir",
            para_bash(prova.destino),
            cwd=prova.destino,
            ambiente=prova.ambiente.com(),
        )
        prova.saida = feito.texto
        return feito.codigo

    st = confere()
    prova.espera_saida(
        0, st, "a conferencia de integridade passa logo apos materializar"
    )
    prova.confere(
        not prova.saida,
        "a conferencia fica silenciosa quando nada mudou",
        f"imprimiu: {prova.saida.split(chr(10))[0]}",
    )
    acrescenta_texto(
        prova.repo.perfil_inst,
        "\n# edicao a mao, para provar que a conferencia acusa\n",
    )
    st = confere()
    prova.espera_saida(1, st, "a conferencia acusa edicao a mao no perfil")
    prova.espera_texto(
        prova.saida, r"ALTERADO .*perfil\.sh", "a conferencia nomeia o arquivo alterado"
    )


def test_o_marcador_de_codigo_le_o_caminho_do_objeto_certo(prova: Prova) -> None:
    # A carga traz `file_path` em mais de um objeto; o que vale e o da ferramenta.
    marcador = prova.hooks / ".build-pending"
    marcador.unlink(missing_ok=True)

    def marca(carga: str) -> None:
        roda_bash(
            prova.hooks / "mark-build-pending.sh",
            cwd=prova.destino,
            ambiente=prova.ambiente.com(),
            entrada=carga,
        )

    marca(
        '{"outro":{"file_path":"/nao/e/esse.cs"},"tool_input":{"file_path":"/e/esse.cs"}}'
    )
    obtido = le_bruto(marcador).replace("\r", "").rstrip("\n")
    prova.confere(
        obtido == "/e/esse.cs",
        "o marcador de codigo le o caminho do objeto da ferramenta",
        f"veio '{obtido}'",
    )
    marca('{"tool_input":{"file_path":"/e/esse.md"}}')
    prova.confere(
        le_bruto(marcador).count("\n") == 1,
        "arquivo que nao e codigo nao entra no marcador",
        le_bruto(marcador).replace("\n", " "),
    )


def test_instalar_pelo_pacote_da_a_mesma_instalacao_que_o_clone(prova: Prova) -> None:
    # Quem instala sem clone roda o harness empacotado, e o perfil vem do proprio repositorio,
    # versionado em `.loopproof/`. A instalacao tem de sair igual, arquivo por arquivo, a que o
    # `instalar.sh` do clone faz com o perfil nomeado: a mesma foto que o laco confere antes e
    # depois de cada sessao. Duas copias limpas do repositorio materializado, uma para cada
    # caminho, porque a materializacao escreve no perfil instalado.
    base = prova.repo.irmao("pacote")
    apaga(base)
    base.mkdir(parents=True)
    pelo_clone, pelo_pacote = base / "clone", base / "pacote"
    for copia in (pelo_clone, pelo_pacote):
        git(base, "clone", "-q", str(prova.destino), str(copia))
        git(copia, "config", "user.email", "fixture@local")
        git(copia, "config", "user.name", "Fixture")

    feito = roda_bash(
        RAIZ / "harness" / "instalar.sh",
        prova.perfil,
        para_bash(pelo_clone),
        cwd=base,
        ambiente=prova.ambiente.com(
            HARNESS_PERFIS_DIR=para_bash(FIXTURE / "perfis"),
            HARNESS_CONTRATOS_DIR=para_bash(FIXTURE / "contratos"),
        ),
    )
    prova.espera_saida(
        0, feito.codigo, "o instalar.sh do clone instala a copia de referencia"
    )

    versionado = pelo_pacote / ".loopproof"
    versionado.mkdir()
    for origem, destino in (
        (FIXTURE / "perfis" / f"{prova.perfil}.perfil.sh", "perfil.sh"),
        (FIXTURE / "contratos" / f"contrato-{prova.perfil}.md", "contrato.md"),
        (FIXTURE / "perfis" / f"precedentes-{prova.perfil}.md", "precedentes.md"),
    ):
        shutil.copyfile(origem, versionado / destino)
    git(pelo_pacote, "add", ".loopproof")
    git(pelo_pacote, "commit", "-q", "-m", "perfil do laco versionado")

    rodas = base / "rodas"
    feito = roda_linha(
        'uv build --wheel --offline --quiet --out-dir "$1" "$2"',
        para_bash(rodas),
        para_bash(RAIZ),
        cwd=base,
        ambiente=prova.ambiente.com(),
    )
    prova.espera_saida(0, feito.codigo, "o harness empacota sem rede")
    roda = next(rodas.glob("loopproof-*.whl"), None)
    prova.confere(
        roda is not None, "o pacote sai como uma roda", "nenhuma roda em rodas/"
    )
    if roda is None:
        return
    feito = roda_linha(
        'uv tool run --offline --from "$1" loopproof instalar --do-repositorio "$2"',
        para_bash(roda),
        para_bash(pelo_pacote),
        cwd=base,
        ambiente=prova.ambiente.com(),
    )
    prova.saida = feito.texto
    prova.espera_saida(
        0, feito.codigo, "o pacote instala com o perfil versionado no repositorio"
    )

    foto = integridade_do_harness.foto
    referencia = foto(pelo_clone)
    instalada = {
        nome: resumo
        for nome, resumo in foto(pelo_pacote).items()
        if not nome.startswith(".loopproof/")
    }
    diferencas = integridade_do_harness.mudancas(referencia, instalada)
    prova.confere(
        not diferencas,
        "instalar pelo pacote da a mesma instalacao que o instalar.sh do clone",
        " | ".join(diferencas[:4]),
    )
    sujeira = git(pelo_pacote, "status", "--porcelain")
    prova.confere(
        not sujeira,
        "a instalacao pelo pacote nao suja a arvore",
        sujeira.split("\n")[0],
    )


def test_a_proposta_do_perfil_vem_de_uma_sessao_que_so_le(prova: Prova) -> None:
    # Um repositorio sem perfil ganha a proposta de uma sessao do agente: perfil, contrato e
    # precedentes, gravados numa pasta de saida e nunca no repositorio. A sessao so le, recebe
    # o que a descoberta achou como fato, e um perfil proposto que rodaria comando ao ser lido
    # nao passa: ficam os modelos com o descoberto.
    base = prova.repo.irmao("proposta")
    apaga(base)
    base.mkdir(parents=True)
    pedida = base / "pedida"
    pedida.mkdir()
    for origem, destino in (
        (FIXTURE / "perfis" / f"{prova.perfil}.perfil.sh", "perfil.sh"),
        (FIXTURE / "contratos" / f"contrato-{prova.perfil}.md", "contrato.md"),
        (FIXTURE / "perfis" / f"precedentes-{prova.perfil}.md", "precedentes.md"),
    ):
        shutil.copyfile(origem, pedida / destino)
    registro = base / "registro"

    def propoe(saida: Path, pasta: Path) -> int:
        feito = roda_linha(
            'uv run --no-project --quiet "$1" propor "$2" "$3"',
            para_bash(RAIZ / "harness" / "entrada.py"),
            para_bash(prova.destino),
            para_bash(saida),
            cwd=base,
            ambiente=prova.ambiente.com(
                PROVA_DUBLE_MODO="proposta",
                PROVA_DUBLE_PROPOSTA=para_bash(pasta),
                PROVA_DUBLE_REGISTRO=para_bash(registro),
                PROVA_DUBLE_PROMPT=para_bash(base / "pedido.txt"),
            ),
        )
        prova.saida = feito.texto
        return feito.codigo

    antes = git(prova.destino, "status", "--porcelain")
    saida = base / "saida"
    st = propoe(saida, pedida)
    prova.espera_saida(0, st, "a proposta do agente vem e e gravada na pasta de saida")
    prova.confere(
        all(
            le_bruto(saida / nome) == le_bruto(pedida / nome)
            for nome in ("perfil.sh", "contrato.md", "precedentes.md")
        ),
        "os tres arquivos propostos chegam inteiros a pasta de saida",
        "algum arquivo saiu diferente do que a sessao devolveu",
    )
    prova.confere(
        git(prova.destino, "status", "--porcelain") == antes,
        "propor nao escreve nada no repositorio",
        git(prova.destino, "status", "--porcelain").split("\n")[0],
    )
    argumentos = le_bruto(registro / "argv").split("\n")
    prova.confere(
        "--restricted" in argumentos
        and "--tools" in argumentos
        and argumentos[argumentos.index("--tools") + 1] == "Read,Grep,Glob",
        "a sessao da proposta so tem as ferramentas de leitura",
        " ".join(argumentos),
    )
    prova.espera_texto(
        le_bruto(base / "pedido.txt"),
        r"- solution: Prova\.slnx",
        "a sessao recebe o que a descoberta achou como fato",
    )

    perigosa = base / "perigosa"
    shutil.copytree(pedida, perigosa)
    acrescenta_texto(perigosa / "perfil.sh", 'PERFIL_ALVO="$(id)"\n')
    apaga(registro)
    recusada = base / "recusada"
    st = propoe(recusada, perigosa)
    prova.espera_saida(3, st, "perfil proposto que rodaria comando nao vira proposta")
    prova.espera_texto(
        prova.saida, "nao e atribuicao", "a recusa diz a linha que nao passa"
    )
    prova.espera_texto(
        le_bruto(recusada / "perfil.sh"),
        r'^PERFIL_ALVO="Prova\.slnx"$',
        "sem proposta ficam os modelos com o descoberto",
    )

    citante = base / "citante"
    shutil.copytree(pedida, citante)
    acrescenta_texto(
        citante / "contrato.md", "\n- A T008 se resolve com uma sobrecarga.\n"
    )
    apaga(registro)
    marcada = base / "marcada"
    st = propoe(marcada, citante)
    prova.espera_saida(
        4, st, "proposta que cita o planejamento vem marcada, sem se perder"
    )
    prova.espera_texto(
        prova.saida,
        r"contrato\.md:\d+: T008",
        "cada linha que cita e apontada para quem instala limpar",
    )
    prova.confere(
        le_bruto(marcada / "contrato.md") == le_bruto(citante / "contrato.md"),
        "a proposta marcada fica como o agente a escreveu",
        "o contrato saiu diferente do proposto",
    )
