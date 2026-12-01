"""O clique que deixa o loop pronto para rodar: o que ele decide e o que ele diz no fim.

A ordem e a da aba Instalacao: o perfil sai do modelo com o que a arvore mostra e fica so nesta
maquina, o `gitleaks` conferido e baixado quando falta, e a instalacao acontece na hora. Depois
uma sessao do `claude` le o repositorio e propoe um perfil melhor; vindo limpa, a instalacao e
refeita com ela, menos as tarefas manuais, que ficam como sugestao para a aba Rodar. Repositorio que ja tem perfil instala com o dele, sem proposta: gerar de novo
sobrescreveria o que o time ou quem opera ajustou.

O fim so diz "pronto" quando o portao vai verificar alguma coisa e a maquina tem o que o laco
precisa; senao diz o que falta, porque instalado nao e o mesmo que pronto.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path

from operacao import preparo
from operacao.dependencias import Dependencia, Estado
from operacao.prontidao import Prontidao

ROTULO = "Deixar o loop pronto para rodar"
EXPLICA = (
    "Um clique no lugar do caminho detalhado abaixo. Ele escreve o perfil com o que a árvore "
    "do repositório mostra, baixa o gitleaks conferido se faltar, instala e abre a aba Rodar. "
    "No meio, uma sessão do claude (uns 3 minutos, gasta limite de uso do plano) lê o "
    "repositório e propõe um perfil melhor; se ela vier limpa, a instalação é refeita com "
    "ela. Sem claude, no limite de uso ou se a proposta for recusada, fica o perfil escrito "
    "a partir da árvore, e a tela diz por quê.\n\n"
    "Do que você abre mão em troca do clique: o perfil fica só nesta máquina, em "
    ".claude/harness/perfil-local/, fora do git, e o time não o revisa no pull request; você "
    "revisa o perfil depois de instalado, e não antes (pela aba Instalação, que o mostra e "
    "atualiza); e se a proposta citar o planejamento, as linhas aparecem para você limpar "
    "antes de ela valer. As tarefas que a sessão julgar manuais não valem sozinhas: a aba "
    "Rodar mostra cada uma, com a razão, para você aceitar ou recusar.\n\n"
    "Se o repositório já tem perfil, versionado em .loopproof/ ou desta máquina, o clique só "
    "instala com ele."
)
SEM_PROPOSTA = re.compile(r"propor: sem proposta do agente — (?P<motivo>.+)")


def perfil_existente(raiz: Path) -> str:
    """`versionado`, `local` ou vazio: de onde a instalacao tiraria o perfil sem o clique."""
    for lugar in (preparo.Lugar.VERSIONADO, preparo.Lugar.LOCAL):
        if (preparo.pasta_do_perfil(raiz, lugar) / "perfil.sh").is_file():
            return lugar.value
    return ""


def precisa_do_gitleaks(conferidas: Iterable[Dependencia]) -> bool:
    return any(d.nome == "gitleaks" and d.estado is Estado.FALTA for d in conferidas)


def motivo_sem_proposta(saida: str, codigo: int) -> str:
    """Por que a proposta nao veio, como o `propor` disse; o codigo quando ele nao disse."""
    casados = SEM_PROPOSTA.findall(saida)
    if casados:
        return casados[-1].strip()
    return f"a proposta terminou com a saída {codigo}"


def faltas_da_maquina(conferidas: Iterable[Dependencia]) -> list[str]:
    """O que falta na maquina para o laco rodar, depois do que o clique ja resolveu."""
    return [
        f"falta {d.nome}: {d.detalhe}" for d in conferidas if d.estado is Estado.FALTA
    ]


def conclusao(prontidao: Prontidao, faltas: list[str], nota: str) -> tuple[bool, str]:
    """Se ficou pronto, e a frase que a aba Rodar mostra ao abrir."""
    pendentes = [*prontidao.motivos, *faltas]
    if not pendentes:
        texto = "Pronto para rodar."
    else:
        texto = "Instalado, mas ainda não está pronto para rodar:\n" + "\n".join(
            f"• {pendente}" for pendente in pendentes
        )
    if nota:
        texto += f"\n{nota}"
    return not pendentes, texto
