"""A proposta de perfil, contrato e precedentes por uma sessao do agente que so le.

A sessao recebe o que a descoberta achou como fato e o modelo de cada arquivo, le o resto no
repositorio e devolve os tres como texto. Ela nao grava nada: quem grava e a janela, depois de
quem instala ler a proposta. Sem o binario, no limite de uso ou com resposta fora do formato, a
proposta nao vem, e o motivo diz por que; a janela cai para os modelos com o descoberto.

O perfil e `bash` que o portao carrega com `source`. Por isso, alem de carregar, o texto
proposto so passa se for feito de atribuicoes e comentarios, sem substituicao de comando: um
perfil escrito por modelo nunca roda nada ao ser lido, nem antes de alguem o revisar.

E nenhum dos tres cita o planejamento — id de tarefa, requisito, historia, documento —, porque
o agente do laco os le como regras do repositorio, e uma regra amarrada a fila de agora
envelhece com ela e decide pelo time o que e de cada tarefa.
"""

from __future__ import annotations

import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

import casca
import perfil as perfil_do_repositorio
import procedencia
import revisao

from operacao.descoberta import (
    Descoberta,
    modelo_de_contrato,
    modelo_de_perfil,
    modelo_de_precedentes,
)

ARQUIVOS = ("perfil.sh", "contrato.md", "precedentes.md")
TETO_DE_TEMPO = 900
FIM = "<<<fim"
_BLOCO = re.compile(
    r"^<<<(perfil\.sh|contrato\.md|precedentes\.md)[ \t]*\n(.*?)\n<<<fim[ \t]*$",
    re.MULTILINE | re.DOTALL,
)
# O que pode haver numa linha do perfil proposto: comentario, linha vazia, atribuicao de um
# valor entre aspas ou de uma palavra, abertura de lista com itens entre aspas, item de lista e
# o fecho dela. Entre aspas nao entra `$`, crase nem barra invertida, e fora delas nao entra
# separador de comando: nada ali expande, substitui ou encadeia.
_ASPAS = r'"[^"$`\\]*"'
_PALAVRA = r"[A-Za-z0-9_./:@%+-]*"
_LINHA_DO_PERFIL = re.compile(
    rf"""^\s*(?:
        [A-Z][A-Z0-9_]*\+?=(?:{_ASPAS}|{_PALAVRA}|\((?:\s*{_ASPAS})*\s*\)?)
      | {_ASPAS}
      | \)
    )?\s*(?:\#.*)?$""",
    re.VERBOSE,
)

# A sessao so le: as ferramentas de arquivo sem escrita, nenhuma configuracao do time nem do
# usuario (os ganchos dele nao rodam aqui), nenhum servidor MCP e nada gravado como sessao.
_INVOCACAO = """\
modelo=()
[ -n "$2" ] && modelo=(--model "$2")
opcoes=(--print --restricted --strict-mcp-config --tools Read,Grep,Glob
  --no-session-persistence --output-format stream-json --verbose)
if command -v timeout >/dev/null 2>&1; then
  exec timeout "$1" claude "${opcoes[@]}" ${modelo[@]+"${modelo[@]}"}
fi
exec claude "${opcoes[@]}" ${modelo[@]+"${modelo[@]}"}
"""

_PEDIDO = """\
Você vai preparar a descrição deste repositório para o harness do laço de implementação. O
harness executa as tarefas do `tasks.md` do Spec Kit uma por vez e só commita a tarefa que passa
pelo portão: os comandos de build e de estilo do perfil, as suítes de teste, a revisão do diff e
a varredura de segredo.

Você só lê. Não crie nem edite arquivo: quem grava é a janela, depois que a pessoa que instala
ler a sua proposta.

Leia o que precisar entre a constituição em `.specify/memory/`, o `plan.md` e o `tasks.md` das
features em `specs/`, os projetos, `Directory.Build.props`, `.editorconfig`, `global.json`, o
`CLAUDE.md` e o README.

## Fatos já verificados — não os contradiga

{fatos}

## O que entregar

Os três arquivos, cada um entre a marca de abertura com o nome dele e a marca `<<<fim`, cada
marca sozinha na linha, nesta ordem, e nada fora das marcas:

<<<perfil.sh
(conteúdo)
<<<fim
<<<contrato.md
(conteúdo)
<<<fim
<<<precedentes.md
(conteúdo)
<<<fim

1. `perfil.sh` — parta do modelo abaixo e mantenha a forma: só comentários e atribuições de
   variável, listas entre parênteses com um item entre aspas por linha, sem `$(`, sem crase e sem
   comando nenhum. Ajuste ao repositório:
   - `PERFIL_SUITES`: os projetos de teste que o portão roda a cada tarefa;
     `PERFIL_SUITES_MODO="referencia"` quando há mais de uma suíte e cada tarefa só alcança
     parte delas, `"todas"` quando não dá para separar;
   - `PERFIL_PORTAO`: os comandos que o repositório já usa para build e estilo;
   - `PERFIL_ENV`: só variáveis que o build ou o teste exigem e que o repositório declara;
   - `PERFIL_MANUAL`: tarefas que nenhum agente fecha sozinho (decisão do time, credencial,
     acesso a ambiente real), como `"<feature>/<id>"`, com a razão num comentário ao lado do
     item. Na dúvida, deixe de fora.
   Comente cada escolha com a razão técnica. Não acrescente variável que o modelo não traz.
2. `contrato.md` — o que o agente que executa uma tarefa precisa saber deste repositório e que
   a constituição não diz: como ele compila, o que não se afrouxa para o build passar, os
   arquivos que nenhuma tarefa altera. Parta do modelo abaixo; não repita a constituição.
3. `precedentes.md` — decisões deliberadas que um revisor de diff tomaria por defeito, uma por
   item, com a razão. Sem nenhuma, só o título e a frase do modelo.

Os três descrevem o repositório, e não a fila de agora: a fila avança, outras features chegam,
e o que vale para uma tarefa envelhece com ela. Não registre tensão entre tarefas nem como
resolver uma tarefa — isso é do time e da própria tarefa. Em nenhum dos três, fora dos itens de
`PERFIL_MANUAL`, cite id de tarefa (`T012`), requisito ou critério (`FR-003`, `SC-002`),
história (`US1`) ou documento do planejamento (`spec.md`, `plan.md`, `tasks.md`): diga a razão
técnica, que continua verdadeira quando o documento muda. Proposta que cita é recusada.

## Modelo do perfil

{perfil}
## Modelo do contrato

{contrato}
## Modelo dos precedentes

{precedentes}"""


@dataclass(frozen=True)
class Arquivos:
    """O perfil, o contrato e os precedentes de um repositorio, como texto."""

    perfil: str
    contrato: str
    precedentes: str

    def como_dicionario(self) -> dict[str, str]:
        return dict(zip(ARQUIVOS, (self.perfil, self.contrato, self.precedentes)))

    def grava(self, pasta: Path) -> None:
        pasta.mkdir(parents=True, exist_ok=True)
        for nome, texto in self.como_dicionario().items():
            (pasta / nome).write_bytes(texto.encode("utf-8"))


@dataclass(frozen=True)
class Proposta:
    """Os tres arquivos propostos, ou por que eles nao vieram.

    Com citacoes, os arquivos vem e ficam por limpar: quem instala apaga ou reescreve as linhas
    apontadas, e a instalacao so grava depois que nenhuma resta.
    """

    arquivos: Arquivos | None = None
    motivo: str = ""
    citacoes: tuple[str, ...] = ()


def modelos(descoberta: Descoberta) -> Arquivos:
    """O que fica quando nao ha proposta: os modelos com o que a descoberta achou."""
    return Arquivos(
        perfil=modelo_de_perfil(descoberta),
        contrato=modelo_de_contrato(descoberta),
        precedentes=modelo_de_precedentes(descoberta),
    )


def monta_pedido(descoberta: Descoberta) -> str:
    base = modelos(descoberta)
    return _PEDIDO.format(
        fatos="\n".join(f"- {fato}" for fato in descoberta.fatos()),
        perfil=f"```bash\n{base.perfil}```\n",
        contrato=f"```markdown\n{base.contrato}```\n",
        precedentes=f"```markdown\n{base.precedentes}```\n",
    )


def le_blocos(texto: str) -> Arquivos | None:
    """Os tres arquivos da resposta, cada um uma vez; faltando um, nenhum."""
    achados: dict[str, str] = {}
    for nome, conteudo in _BLOCO.findall(texto.replace("\r\n", "\n")):
        if nome in achados:
            return None
        achados[nome] = conteudo.rstrip("\n") + "\n"
    if set(achados) != set(ARQUIVOS):
        return None
    return Arquivos(*(achados[nome] for nome in ARQUIVOS))


def linhas_proibidas(perfil: str) -> list[str]:
    """As linhas do perfil que nao sao atribuicao nem comentario, ou que rodariam comando."""
    return [
        f"linha {numero}: {linha.strip()}"
        for numero, linha in enumerate(perfil.splitlines(), start=1)
        if not _LINHA_DO_PERFIL.match(linha)
    ]


def citacoes(arquivos: Arquivos) -> list[str]:
    """O que a proposta cita do planejamento em vez de dizer a razao.

    No perfil vale a regra do portao: so comentario conta, e o id entre aspas de
    `PERFIL_MANUAL` e dado. Contrato e precedentes sao lidos inteiros pelo agente do laco
    como regra do repositorio, e la qualquer citacao amarra a regra a uma fila que avanca.
    """
    achadas = [
        f"perfil.sh:{achado.linha}: {achado.referencia}"
        for achado in procedencia.achados_no_texto(arquivos.perfil, "perfil.sh")
    ]
    for nome, texto in (
        ("contrato.md", arquivos.contrato),
        ("precedentes.md", arquivos.precedentes),
    ):
        for numero, linha in enumerate(texto.splitlines(), start=1):
            achadas += [
                f"{nome}:{numero}: {referencia.group(0)}"
                for referencia in procedencia.REFERENCIA.finditer(linha)
            ]
    return achadas


def confere_a_forma(arquivos: Arquivos) -> str:
    """Vazio quando o perfil e so atribuicao e carrega; senao, o motivo.

    E a parte que recusa a proposta inteira: um perfil que rodaria comando ao ser lido nao e
    mostrado para ninguem editar.
    """
    proibidas = linhas_proibidas(arquivos.perfil)
    if proibidas:
        return "o perfil proposto tem linha que nao e atribuicao: " + "; ".join(
            proibidas[:3]
        )
    with tempfile.TemporaryDirectory() as pasta:
        arquivo = Path(pasta) / "perfil.sh"
        arquivo.write_bytes(arquivos.perfil.encode("utf-8"))
        try:
            perfil_do_repositorio.carrega(arquivo)
        except perfil_do_repositorio.PerfilInvalido as erro:
            return f"o perfil proposto nao carrega: {erro}"
    return ""


def confere(arquivos: Arquivos) -> str:
    """Vazio quando os tres podem ser gravados: forma certa e nenhuma citacao."""
    motivo = confere_a_forma(arquivos)
    if motivo:
        return motivo
    citadas = citacoes(arquivos)
    if citadas:
        return "a proposta cita o planejamento em vez da razao tecnica: " + "; ".join(
            citadas[:4]
        )
    return ""


def propoe(raiz: Path, descoberta: Descoberta, modelo: str = "") -> Proposta:
    """Uma sessao do agente, so de leitura, na raiz do repositorio."""
    if not casca.existe("claude"):
        return Proposta(motivo="o binario `claude` nao esta no caminho de busca")
    resultado = casca.roda(
        _INVOCACAO,
        str(TETO_DE_TEMPO),
        modelo,
        cwd=raiz,
        entrada=monta_pedido(descoberta),
        junta_erro=False,
        descarta_erro=True,
        tempo=TETO_DE_TEMPO + 10,
    )
    resposta = revisao.le_resposta(resultado.saida, resultado.codigo)
    if resposta.relatorio is None:
        return Proposta(motivo=resposta.motivo)
    arquivos = le_blocos(resposta.relatorio)
    if arquivos is None:
        return Proposta(motivo="a resposta nao trouxe os tres arquivos entre as marcas")
    motivo = confere_a_forma(arquivos)
    if motivo:
        return Proposta(motivo=motivo)
    return Proposta(arquivos=arquivos, citacoes=tuple(citacoes(arquivos)))
