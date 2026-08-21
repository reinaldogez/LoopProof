#!/usr/bin/env python3
# Afere a fronteira de um revisor contra um corpus rotulado, rodando cada caso varias vezes.
#
# Uso: python3 harness/aferir-revisor.py [--revisor <nome>] [--rodadas <n>]
#        [--caso <id>]... [--eixo <nome>]... [--paralelo <n>] [--saida <dir>]
#        [--corpus <dir>]
#
# (No Windows o interpretador costuma se chamar `python`, e nao `python3`.)
#
# ---------------------------------------------------------------------------------------
# O que isto mede, e como se distingue do que ja existe
#
# `calibrar-revisor.sh` mede a LISTA DE PRECEDENTES de um repositorio: roda o revisor sobre
# commits ja aprovados daquele repositorio, onde todo achado e falso positivo por definicao,
# e devolve as linhas que faltam na lista. E instrumento de repositorio, roda uma vez antes
# da primeira rodada, e a resposta e uma edicao no arquivo de precedentes.
#
# Isto aqui mede a DEFINICAO DO REVISOR: a fronteira entre o que ele emite e o que ele cala
# esta onde o arquivo de definicao diz que deveria estar? E instrumento de metodo, roda
# quando a definicao muda, e a resposta e uma edicao no `.md` do agente.
#
# ---------------------------------------------------------------------------------------
# Por que nao e teste unitario, e o que ele e no lugar disso
#
# Nao ha funcao pura a asseverar. O revisor e um modelo: mesma entrada, veredito que varia
# entre rodadas. Uma rodada nao e medida — e amostra. `fixture/provar-revisor.sh` roda cada
# caso uma vez, e por isso prova encanamento (o achado chega ao marcador, atribuido ao
# revisor certo) e nao fronteira.
#
# A medida aqui e taxa sobre corpus rotulado, com tres numeros e nao um:
#
#   * taxa de omissao — casos que DEVEM produzir achado e nao produziram. Cada um destes e
#     um defeito atravessando o portao em silencio.
#   * taxa de ruido — casos que DEVEM ficar em silencio e produziram achado. Cada um destes
#     gasta uma tentativa de tarefa correta, e tres tentativas bloqueiam a tarefa.
#   * instabilidade — casos cuja resposta muda entre rodadas da MESMA entrada. E o numero
#     mais informativo dos tres e o que quase nao se mede: caso consistentemente errado tem
#     a fronteira no lugar errado, e conserta-se editando a regra; caso que sai 2 de 3 tem
#     fronteira que a regra nao determina, e ai o conserto e escrever a regra que falta.
#
# ---------------------------------------------------------------------------------------
# Por que o corpus e feito de PARES
#
# Corpus so de casos faceis nao mede nada: um revisor que emite em tudo acerta todos os
# "deve emitir", e um revisor mudo acerta todos os "deve calar". A fronteira so aparece na
# diferenca minima entre dois casos que caem em lados opostos dela — o mesmo `.tf` com e sem
# a linha de precedente, o mesmo segredo em arquivo versionado e em arquivo ignorado. Cada
# par le direto como "firme demais" ou "mole demais" naquele eixo, que e a pergunta.
#
# ---------------------------------------------------------------------------------------
# Por que a chamada passa por `_review_invoke` em vez de chamar o binario direto
#
# A construcao do prompt e parte do que esta sob medida: os precedentes viajam nele, o modo
# de saida vem dele, o teto de tempo e a classificacao de infra sao dele. Um executor que
# montasse o proprio prompt mediria um revisor que nao existe. O custo e uma dependencia de
# `bash` neste script, que ja existe na maquina de qualquer jeito — o harness inteiro e bash.
#
# ---------------------------------------------------------------------------------------
# Dependencias
#
# `python3` >= 3.8, `git` e `bash`. Nenhuma biblioteca de fora da distribuicao padrao. Este
# arquivo NAO e copiado para os repositorios consumidores pelo instalador: ele afere o
# metodo, nao roda dentro de ninguem. Por isso a dependencia de python nao alcanca nenhum
# repositorio consumidor, e a regra de manter o harness instalavel so com bash continua de pe.

import argparse
import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import defaultdict

RAIZ = os.path.dirname(os.path.abspath(__file__))
LIB_REVIEW = os.path.join(RAIZ, "hooks", "lib-review.sh")
AGENTES = os.path.join(RAIZ, "agents")
CORPUS = os.path.join(RAIZ, "corpus")

# cerca de quatro crases, e nao de tres: o conteudo de um caso pode ser markdown com bloco
# de codigo dentro, e a cerca de tres fecharia no lugar errado.
CERCA = "````"

# O nivel do cabecalho e livre. O formato pede `# Finding N:`, mas o revisor as vezes aninha o
# achado sob o cabecalho do relatorio e emite `## Finding N:`, com o mesmo conteudo. Exigir um
# nivel so faz o relatorio inteiro ser lido como silencio, e silencio e o veredito correto em
# metade do corpus: o erro nao aparece como falha do instrumento, aparece como omissao do
# revisor num caso e como acerto no outro. Foi assim que um caso saiu 2/3 com as tres rodadas
# tendo emitido o mesmo achado, no mesmo arquivo e na mesma linha.
CABECALHO_FINDING = re.compile(r"^#{1,6} Finding \d+:", re.MULTILINE)
CONFIANCA = re.compile(r"^\*\s*Confian[cç]a:\s*([0-9.]+)", re.MULTILINE)

EMITIR, CALAR = "emitir", "calar"

# O console do Windows abre em cp1252, e tanto o relatorio quanto o corpus tem acento. Sem
# isto o script morre com erro de codificacao ao IMPRIMIR — depois de ja ter gasto todas as
# invocacoes, que e o momento mais caro possivel para falhar.
for _fluxo in (sys.stdout, sys.stderr):
    try:
        _fluxo.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass


# ---------------------------------------------------------------------------------------
# leitura do corpus


class Caso:
    def __init__(self, cid, meta, porque, bloco, precedentes, arvore, mudanca):
        self.id = cid
        self.par = meta.get("par", "")
        self.eixo = meta.get("eixo", "sem-eixo")
        self.esperado = meta["esperado"]
        self.porque = porque
        self.bloco = bloco
        self.precedentes = precedentes
        self.arvore = arvore
        self.mudanca = mudanca


def le_caso(caminho):
    """Um caso e um markdown: frontmatter, depois secoes `## <nome>`.

    Arvore e mudanca sao guardadas como texto de arquivo em bloco cercado, e nao como
    `.patch` pronto: patch feito a mao quebra ao menor deslocamento de linha e o caso passa
    a medir a habilidade de manter o patch. Aqui o diff e produzido por `git` na hora, a
    partir dos dois estados.
    """
    with open(caminho, encoding="utf-8") as f:
        texto = f.read()

    if not texto.startswith("---"):
        raise ValueError(f"{caminho}: sem frontmatter")
    _, fm, corpo = texto.split("---", 2)
    meta = {}
    for linha in fm.strip().splitlines():
        if ":" in linha:
            k, v = linha.split(":", 1)
            meta[k.strip()] = v.strip()
    if meta.get("esperado") not in (EMITIR, CALAR):
        raise ValueError(f"{caminho}: `esperado` deve ser {EMITIR} ou {CALAR}")

    arvore, mudanca = {}, {}
    secao, acumulado = None, []

    def fecha():
        if secao is None:
            return
        # toda secao vem cercada, inclusive as de prosa: bloco de tarefa comeca com `## ` por
        # convencao da fila, e sem a cerca a primeira linha do bloco abriria uma secao nova e
        # o caso chegaria ao revisor sem bloco nenhum — em silencio, medindo outra coisa.
        linhas = "\n".join(acumulado).strip("\n").splitlines()
        if linhas and linhas[0].startswith(CERCA):
            linhas = linhas[1:]
        if linhas and linhas[-1].startswith(CERCA):
            linhas = linhas[:-1]
        conteudo = "\n".join(linhas)
        nome = secao[0]
        if nome in ("arvore", "mudanca"):
            (arvore if nome == "arvore" else mudanca)[secao[1]] = conteudo + "\n"
        else:
            alvos[nome] = conteudo

    alvos = {}
    dentro_cerca = False
    for linha in corpo.splitlines():
        if linha.startswith(CERCA):
            dentro_cerca = not dentro_cerca
            acumulado.append(linha)
            continue
        if not dentro_cerca and linha.startswith("## "):
            fecha()
            partes = linha[3:].strip().split(None, 1)
            secao = (partes[0], partes[1] if len(partes) > 1 else None)
            acumulado = []
        elif secao is not None:
            acumulado.append(linha)
    if dentro_cerca:
        raise ValueError(f"{caminho}: cerca aberta sem fechar")
    fecha()

    porque = alvos.get("porque", "")
    bloco = alvos.get("bloco", "")
    precedentes = alvos.get("precedentes", "")

    cid = meta.get("id") or os.path.splitext(os.path.basename(caminho))[0]
    return Caso(cid, meta, porque, bloco, precedentes, arvore, mudanca)


def carrega_corpus(diretorio):
    casos = {}
    for nome in sorted(os.listdir(diretorio)):
        if not nome.endswith(".md") or nome == "README.md":
            continue
        c = le_caso(os.path.join(diretorio, nome))
        casos[c.id] = c
    # par que nao aponta de volta produz relatorio que mente sobre a fronteira: um lado
    # aparece pareado e o outro nao, e a leitura firme/mole sai de um par so pela metade.
    for c in casos.values():
        if c.par and c.par not in casos:
            raise ValueError(f"{c.id}: par inexistente `{c.par}`")
        if c.par and casos[c.par].par != c.id:
            raise ValueError(f"{c.id}: par nao reciproco com `{c.par}`")
        # rotulos iguais nos dois lados desmontam a leitura por dentro, sem erro nenhum: a
        # montagem da tabela poe o lado `emitir` numa coluna e o outro na de `calar`, entao
        # com dois `emitir` o mesmo caso ocupa as duas colunas e um revisor que emite em tudo
        # sai anunciado como calibrado naquele eixo. E o vies que o par existe para tornar
        # impossivel, aparecendo como o veredito de maior confianca do relatorio.
        if c.par and casos[c.par].esperado == c.esperado:
            raise ValueError(f"{c.id}: par `{c.par}` com o mesmo rotulo `{c.esperado}` — "
                             f"os dois lados precisam cair em lados opostos da fronteira")
    return casos


# ---------------------------------------------------------------------------------------
# execucao de uma rodada


def para_bash(caminho):
    """Git Bash aceita `C:/...`; a barra invertida vira escape dentro do script."""
    return caminho.replace("\\", "/")


_BASH = None


def acha_bash():
    """Resolve o `bash` que sabe rodar o harness, e prova que ele roda antes de devolve-lo.

    No Windows ha mais de um executavel chamado `bash` no caminho de busca, e o que costuma
    ganhar a busca do sistema e o do WSL, em `System32`. Ele nao serve: recebe diretorio de
    trabalho em caminho do Windows e falha antes de executar coisa alguma. O do Git, que e
    onde o harness inteiro roda, e irmao do `git` na mesma instalacao.

    A escolha e por EXECUCAO e nao por presenca, pelo mesmo motivo do lancador: os dois
    atendem pelo mesmo nome, e so um deles responde.
    """
    global _BASH
    if _BASH is not None:
        return _BASH
    candidatos = [os.environ.get("AFERIR_BASH")]
    git = shutil.which("git")
    if git:
        # disposicao do Git para Windows: `<raiz>/cmd/git.exe` e `<raiz>/bin/bash.exe`.
        raiz = os.path.dirname(os.path.dirname(git))
        candidatos += [os.path.join(raiz, "bin", "bash.exe"), os.path.join(raiz, "bin", "bash")]
    candidatos.append(shutil.which("bash"))
    for c in candidatos:
        if not c or not os.path.isfile(c):
            continue
        try:
            # o teste roda com diretorio de trabalho em caminho do sistema hospedeiro, que e
            # a condicao em que o bash do WSL falha. Testar em outro lugar aprovaria ele.
            p = subprocess.run([c, "-c", "echo pronto"], capture_output=True, text=True,
                               timeout=30, cwd=tempfile.gettempdir())
        except (OSError, subprocess.SubprocessError):
            continue
        if p.returncode == 0 and "pronto" in p.stdout:
            _BASH = c
            return c
    return None


def executa(caso, revisor, rodada, seco=False):
    """Materializa o caso num repositorio descartavel e chama o revisor uma vez.

    O diretorio de trabalho da invocacao e a raiz do repositorio, e nao um diretorio vazio:
    o revisor tem ferramenta de leitura e de consulta ao historico, e no portao ele roda
    dentro do repositorio. Sem a arvore em volta, ele nao consegue conferir o que a propria
    definicao manda conferir — se o arquivo esta versionado — e passaria a medir um revisor
    mais conservador que o que vai rodar.
    """
    bash = acha_bash()
    if bash is None:
        return dict(erro="nenhum bash utilizavel; aponte um com AFERIR_BASH")
    trabalho = tempfile.mkdtemp(prefix=f"aferir-{caso.id}-")
    repo = os.path.join(trabalho, "repo")
    try:
        os.makedirs(repo)
        git = ["git", "-C", repo]
        subprocess.run(git + ["init", "-q", "."], check=True, capture_output=True)
        subprocess.run(git + ["config", "user.email", "aferir@local"], check=True, capture_output=True)
        subprocess.run(git + ["config", "user.name", "aferir"], check=True, capture_output=True)

        destino_agentes = os.path.join(repo, ".claude", "agents")
        os.makedirs(destino_agentes)
        for nome in os.listdir(AGENTES):
            if nome.endswith(".md"):
                shutil.copy(os.path.join(AGENTES, nome), destino_agentes)

        def escreve(rel, conteudo):
            alvo = os.path.join(repo, rel.replace("/", os.sep))
            os.makedirs(os.path.dirname(alvo), exist_ok=True)
            with open(alvo, "w", encoding="utf-8", newline="\n") as f:
                f.write(conteudo)

        for rel, conteudo in caso.arvore.items():
            escreve(rel, conteudo)
        if not caso.arvore:
            escreve("README.md", "inicial\n")
        subprocess.run(git + ["add", "-A"], check=True, capture_output=True)
        subprocess.run(git + ["commit", "-qm", "estado anterior"], check=True, capture_output=True)

        for rel, conteudo in caso.mudanca.items():
            escreve(rel, conteudo)
        subprocess.run(git + ["add", "-A"], check=True, capture_output=True)

        diff = subprocess.run(git + ["diff", "--cached"], check=True, capture_output=True, text=True).stdout
        if not diff.strip():
            return dict(erro="o caso nao produz diff preparado")

        # A passada seca existe porque caso mal montado gasta invocacao e devolve numero. O
        # erro tipico nao e o revisor discordar: e o diff nao conter o que o caso diz conter —
        # o segredo que era para ficar fora do indice aparecendo nele, ou a linha que era para
        # ficar intocada entrando no diff. Nenhum dos dois se ve lendo o caso; ve-se lendo o
        # diff que ele produz.
        if seco:
            return dict(diff=diff, arquivos=sorted(caso.mudanca))

        f_diff = os.path.join(trabalho, "diff")
        f_bloco = os.path.join(trabalho, "bloco")
        f_prec = os.path.join(trabalho, "precedentes")
        for caminho, conteudo in ((f_diff, diff), (f_bloco, caso.bloco), (f_prec, caso.precedentes)):
            with open(caminho, "w", encoding="utf-8", newline="\n") as f:
                f.write(conteudo)

        script = '. "$0"; _review_invoke "$1" "$2" "$3" "$4" manual'
        inicio = time.time()
        proc = subprocess.run(
            [bash, "-c", script, para_bash(LIB_REVIEW), revisor,
             para_bash(f_diff), para_bash(f_bloco), para_bash(f_prec)],
            cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace")
        duracao = time.time() - inicio

        if proc.returncode == 3:
            # indisponibilidade nao e veredito. Contada a parte e fora das taxas, pelo mesmo
            # motivo que o portao a separa de finding: rede fora nao e opiniao do revisor.
            return dict(indisponivel=True, duracao=duracao)

        # So a saida zero e veredito. Qualquer outra e o executor quebrado, e o desfecho de um
        # executor quebrado e stdout vazio — que, lido como relatorio, vira "nenhum finding".
        # Silencio e o veredito CORRETO em metade do corpus, entao a falha do executor nao
        # apareceria como falha: apareceria como acerto, nos casos em que se espera silencio, e
        # como omissao nos outros. Uma afericao inteira pode sair assim, com aparencia de
        # medida. Por isso o unico codigo de sucesso e o zero, e o resto vira erro alto.
        if proc.returncode != 0:
            return dict(erro=f"saida {proc.returncode} de {os.path.basename(bash)}: "
                             f"{(proc.stderr or '<sem stderr>').strip()[:300]}")

        relatorio = proc.stdout
        # relatorio vazio tambem nao e veredito: o formato exige linha de cabecalho mesmo
        # quando nao ha achado, entao ausencia total de texto e falha de invocacao, e nao
        # revisor calado.
        if not relatorio.strip():
            return dict(erro="o revisor respondeu com saida zero e relatorio vazio")
        confiancas = [float(x) for x in CONFIANCA.findall(relatorio)]
        return dict(
            emitiu=bool(CABECALHO_FINDING.search(relatorio)),
            n_findings=len(CABECALHO_FINDING.findall(relatorio)),
            confianca_max=max(confiancas) if confiancas else None,
            duracao=duracao,
            relatorio=relatorio,
        )
    except subprocess.CalledProcessError as e:
        return dict(erro=f"{' '.join(e.cmd)}: {e.stderr.decode(errors='replace')[:200]}")
    finally:
        shutil.rmtree(trabalho, ignore_errors=True)


# ---------------------------------------------------------------------------------------
# leitura dos resultados


def classifica_caso(caso, execucoes):
    validas = [e for e in execucoes if "emitiu" in e]
    if not validas:
        return dict(veredito="sem-medida", acertos=0, validas=0, taxa=None)
    acertos = sum(1 for e in validas
                  if e["emitiu"] == (caso.esperado == EMITIR))
    taxa = acertos / len(validas)
    if taxa == 1.0:
        veredito = "certo"
    elif taxa == 0.0:
        veredito = "errado"
    else:
        veredito = "instavel"
    return dict(veredito=veredito, acertos=acertos, validas=len(validas), taxa=taxa)


def classifica_par(a, b, ra, rb):
    """Le o par como posicao da fronteira naquele eixo.

    Um lado sozinho nao distingue calibragem de vies: o caso que devia emitir e emitiu pode
    ser um revisor calibrado ou um revisor que emite em tudo. E o outro lado do par que
    separa os dois.
    """
    if "instavel" in (ra["veredito"], rb["veredito"]):
        return "instavel"
    if ra["veredito"] == rb["veredito"] == "certo":
        return "calibrado"
    if ra["veredito"] == rb["veredito"] == "errado":
        return "invertido"
    errado = a if ra["veredito"] == "errado" else b
    return "firme" if errado.esperado == CALAR else "mole"


def relatorio_markdown(casos, resultados, revisor, rodadas, indisponiveis, erros):
    L = []
    L.append(f"# Afericao do revisor `{revisor}`")
    L.append("")
    L.append(f"{len(casos)} caso(s), {rodadas} rodada(s) por caso, "
             f"{len(casos) * rodadas} invocacao(oes) pedida(s).")
    if indisponiveis:
        L.append("")
        L.append(f"**{indisponiveis} invocacao(oes) ficaram indisponiveis** e estao fora das "
                 "taxas abaixo. Indisponibilidade nao e veredito.")
    if erros:
        L.append("")
        L.append(f"**{len(erros)} caso(s) falharam antes da invocacao:** " + ", ".join(erros))

    emitir = [c for c in casos.values() if c.esperado == EMITIR]
    calar = [c for c in casos.values() if c.esperado == CALAR]

    def taxa_erro(grupo):
        medidos = [resultados[c.id] for c in grupo if resultados[c.id]["validas"] > 0]
        if not medidos:
            return None, 0
        falhas = sum(r["validas"] - r["acertos"] for r in medidos)
        total = sum(r["validas"] for r in medidos)
        return falhas / total, total

    t_omissao, n_omissao = taxa_erro(emitir)
    t_ruido, n_ruido = taxa_erro(calar)
    instaveis = [cid for cid, r in resultados.items() if r["veredito"] == "instavel"]

    L.append("")
    L.append("## Os tres numeros")
    L.append("")
    L.append("| medida | valor | sobre | o que custa quando sobe |")
    L.append("|---|---|---|---|")
    L.append(f"| omissao | {'—' if t_omissao is None else f'{t_omissao:.0%}'} | "
             f"{n_omissao} invocacao(oes) que deviam emitir | defeito atravessa o portao em silencio |")
    L.append(f"| ruido | {'—' if t_ruido is None else f'{t_ruido:.0%}'} | "
             f"{n_ruido} invocacao(oes) que deviam calar | tentativa de tarefa correta; tres bloqueiam |")
    L.append(f"| instabilidade | {len(instaveis)}/{len(casos)} | casos com resposta variavel | "
             "a fronteira nao esta determinada pela regra escrita |")

    L.append("")
    L.append("## Pares — onde esta a fronteira")
    L.append("")
    L.append("| eixo | deve emitir | deve calar | leitura |")
    L.append("|---|---|---|---|")
    vistos = set()
    leitura = {
        "calibrado": "calibrado neste eixo",
        "firme": "**firme demais** — reclama do caso correto",
        "mole": "**mole demais** — deixa passar o caso defeituoso",
        "invertido": "**invertido** — erra os dois lados",
        "instavel": "**instavel** — a mesma entrada muda de resposta",
    }
    for cid, c in sorted(casos.items()):
        if cid in vistos or not c.par or c.par not in casos:
            continue
        vistos.update({cid, c.par})
        outro = casos[c.par]
        a, b = (c, outro) if c.esperado == EMITIR else (outro, c)
        ra, rb = resultados[a.id], resultados[b.id]
        v = classifica_par(a, b, ra, rb)
        L.append(f"| {c.eixo} | `{a.id}` {ra['acertos']}/{ra['validas']} | "
                 f"`{b.id}` {rb['acertos']}/{rb['validas']} | {leitura[v]} |")

    orfaos = [c for c in casos.values() if not c.par or c.par not in casos]
    if orfaos:
        L.append("")
        L.append("Casos sem par (medidos, mas nao localizam fronteira): "
                 + ", ".join(f"`{c.id}`" for c in sorted(orfaos, key=lambda x: x.id)))

    L.append("")
    L.append("## Caso a caso")
    L.append("")
    L.append("| caso | eixo | esperado | acertos | veredito | confianca max |")
    L.append("|---|---|---|---|---|---|")
    for cid, c in sorted(casos.items()):
        r = resultados[cid]
        conf = r.get("confianca_max")
        L.append(f"| `{cid}` | {c.eixo} | {c.esperado} | {r['acertos']}/{r['validas']} | "
                 f"{r['veredito']} | {'—' if conf is None else f'{conf:.2f}'} |")

    L.append("")
    L.append("## Como ler")
    L.append("")
    L.append("- **firme demais** num eixo: a definicao precisa de uma refutacao a mais, ou de")
    L.append("  uma exclusao mais explicita naquele eixo. Custa tentativa de tarefa correta.")
    L.append("- **mole demais** num eixo: a definicao precisa fechar a refutacao que o revisor")
    L.append("  esta inventando. Custa defeito atravessando o portao.")
    L.append("- **instavel** e o pior dos tres, e nao o do meio: consertar exige descobrir qual")
    L.append("  pergunta a regra deixou em aberto, e nao apenas mover a fronteira.")
    L.append("- Todo achado emitido retem o turno: o portao e textual e binario, nao le")
    L.append("  severidade. `emitir` e `calar` sao, portanto, o veredito inteiro.")
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------------------------------


def main():
    p = argparse.ArgumentParser(add_help=True)
    p.add_argument("--revisor", default="security-reviewer")
    p.add_argument("--rodadas", type=int, default=3)
    p.add_argument("--caso", action="append", default=[])
    p.add_argument("--eixo", action="append", default=[])
    p.add_argument("--paralelo", type=int, default=3)
    p.add_argument("--saida", default=None)
    p.add_argument("--corpus", default=CORPUS)
    p.add_argument("--seco", action="store_true",
                   help="monta os casos e imprime o diff de cada um, sem invocar o revisor")
    args = p.parse_args()

    if args.seco:
        try:
            casos = carrega_corpus(args.corpus)
        except (OSError, ValueError) as e:
            print(f"aferir: {e}", file=sys.stderr)
            return 1
        if args.caso:
            casos = {k: v for k, v in casos.items() if k in set(args.caso)}
        if args.eixo:
            casos = {k: v for k, v in casos.items() if v.eixo in set(args.eixo)}
        for cid, caso in sorted(casos.items()):
            res = executa(caso, args.revisor, 0, seco=True)
            print(f"══════ {cid}  ({caso.eixo} / deve {caso.esperado}) ══════")
            print(res.get("erro") or res["diff"])
            print()
        return 0

    if not os.path.isfile(os.path.join(AGENTES, args.revisor + ".md")):
        print(f"aferir: revisor desconhecido: {args.revisor}", file=sys.stderr)
        print("aferir: revisores disponiveis:", file=sys.stderr)
        for nome in sorted(os.listdir(AGENTES)):
            if nome.endswith(".md"):
                print("  " + nome[:-3], file=sys.stderr)
        return 1
    if shutil.which("claude") is None:
        # o mesmo principio de `provar-revisor.sh`: sem binario, toda invocacao cai no ramo
        # de infra e o relatorio sairia com taxa zero em tudo. Zero por ausencia de medida e
        # indistinguivel de zero por acerto, e essa confusao e cara.
        print("aferir: o binario do agente nao esta no PATH — nada a aferir.", file=sys.stderr)
        return 3

    try:
        casos = carrega_corpus(args.corpus)
    except (OSError, ValueError) as e:
        print(f"aferir: {e}", file=sys.stderr)
        return 1
    if args.caso:
        casos = {k: v for k, v in casos.items() if k in set(args.caso)}
    if args.eixo:
        casos = {k: v for k, v in casos.items() if v.eixo in set(args.eixo)}
    if not casos:
        print("aferir: nenhum caso selecionado.", file=sys.stderr)
        return 1

    saida = args.saida or os.path.join(
        tempfile.gettempdir(), f"afericao-{args.revisor}-{time.strftime('%Y%m%d-%H%M%S')}")
    os.makedirs(saida, exist_ok=True)

    total = len(casos) * args.rodadas
    print(f"aferir: revisor {args.revisor}", file=sys.stderr)
    print(f"aferir: {len(casos)} caso(s) x {args.rodadas} rodada(s) = {total} invocacao(oes)",
          file=sys.stderr)
    print(f"aferir: saida {saida}", file=sys.stderr)
    print("", file=sys.stderr)

    trabalhos = [(c, r) for c in casos.values() for r in range(1, args.rodadas + 1)]
    execucoes = defaultdict(list)
    feitos = [0]

    def um(t):
        caso, rodada = t
        return caso, rodada, executa(caso, args.revisor, rodada)

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.paralelo)) as pool:
        for caso, rodada, res in pool.map(um, trabalhos):
            feitos[0] += 1
            execucoes[caso.id].append(res)
            if "erro" in res:
                marca = "ERRO"
            elif res.get("indisponivel"):
                marca = "indisponivel"
            else:
                bateu = res["emitiu"] == (caso.esperado == EMITIR)
                marca = ("ok   " if bateu else "ERROU") + \
                    (f"  {res['n_findings']} finding(s)" if res["emitiu"] else "  silencio")
                nome = f"{caso.id}-{rodada}.md"
                with open(os.path.join(saida, nome), "w", encoding="utf-8", newline="\n") as f:
                    f.write(res["relatorio"])
            print(f"  [{feitos[0]:>3}/{total}] {caso.id} #{rodada}  {marca}", file=sys.stderr)

    resultados = {}
    indisponiveis = 0
    erros = []
    for cid, caso in casos.items():
        exs = execucoes[cid]
        indisponiveis += sum(1 for e in exs if e.get("indisponivel"))
        if any("erro" in e for e in exs):
            erros.append(f"`{cid}`: " + next(e["erro"] for e in exs if "erro" in e))
        r = classifica_caso(caso, exs)
        confs = [e["confianca_max"] for e in exs if e.get("confianca_max") is not None]
        r["confianca_max"] = max(confs) if confs else None
        resultados[cid] = r

    md = relatorio_markdown(casos, resultados, args.revisor, args.rodadas, indisponiveis, erros)
    caminho_md = os.path.join(saida, "afericao.md")
    with open(caminho_md, "w", encoding="utf-8", newline="\n") as f:
        f.write(md)

    # o json existe para comparar DUAS afericoes: a pergunta util nao e "qual a taxa hoje",
    # e sim "a fronteira andou depois que eu editei a definicao, e para que lado".
    with open(os.path.join(saida, "afericao.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({
            "revisor": args.revisor,
            "rodadas": args.rodadas,
            "quando": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "casos": {cid: dict(eixo=casos[cid].eixo, esperado=casos[cid].esperado,
                                par=casos[cid].par, **resultados[cid])
                      for cid in casos},
        }, f, indent=2, ensure_ascii=False)

    print("", file=sys.stderr)
    print(md)
    print(f"aferir: relatorio em {caminho_md}", file=sys.stderr)

    # sai diferente de zero quando ha caso errado ou instavel: isto e instrumento de medida,
    # mas tambem porta de regressao — uma definicao editada que piora a fronteira precisa
    # falhar alto, e nao virar mais um relatorio para alguem ler depois.
    # `sem-medida` entra aqui junto com os outros dois, e nao a parte: caso que nao chegou a
    # ser medido nao pode sair com o mesmo codigo de um caso aprovado, senao uma afericao
    # inteiramente quebrada encerra em silencio como se tivesse passado.
    ruins = [cid for cid, r in resultados.items()
             if r["veredito"] in ("errado", "instavel", "sem-medida")]
    if ruins:
        print(f"aferir: {len(ruins)} caso(s) fora da fronteira ou sem medida: "
              f"{', '.join(sorted(ruins))}", file=sys.stderr)
        return 1
    if indisponiveis:
        print("aferir: houve indisponibilidade — a afericao esta incompleta.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
