"""O perfil do repositorio, lido pelo `bash` como o laco e os ganchos em bash o leem.

O perfil e um arquivo de `bash` — atribuicoes, listas, `+=` sobre o padrao — e quem o
interpreta e o proprio `bash`, carregando `lib-profile.sh` e o perfil, nessa ordem, e
devolvendo cada variavel. Interpretar o arquivo aqui seria um segundo leitor de um formato que
ja tem um, e o perfil que funcionasse num e nao no outro faria o laco e o portao discordarem.
"""

from __future__ import annotations

import re
import shlex
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

import casca
import mensagem
import ramo

NOME = "perfil.sh"
BIBLIOTECA = Path(__file__).resolve().with_name("lib-profile.sh")

# Sem declaracao no perfil, o portao roda as duas etapas que valem para qualquer repositorio
# .NET, e a revisao roda todos os revisores que o harness traz: revisar de menos por omissao e
# a direcao errada de errar, e quem quiser menos declara menos.
ETAPAS_PADRAO = (
    "dotnet build {alvo}",
    "dotnet format style {alvo} --verify-no-changes",
)
REVISORES_PADRAO = ("task-reviewer", "security-reviewer")
# Os agentes da auditoria de seguranca: um por eixo, e o que junta os tres relatorios.
EIXOS_DA_AUDITORIA = ("audit-authz", "audit-input-flow", "audit-secrets-iac")
CONSOLIDADOR_DA_AUDITORIA = "audit-consolidator"
# Quando o laco audita, o que a auditoria le e o que o laco faz com um achado; o primeiro de
# cada um e o padrao.
QUANDO_AUDITAR = ("sob-demanda", "checkpoint", "fim-da-feature", "a-cada")
ESCOPOS_DA_AUDITORIA = ("acumulado", "repositorio")
ACHADO_DA_AUDITORIA = ("para", "segue")
# Quem commita a tarefa no modo so o laco.
QUEM_COMMITA_SO_LACO = ("laco", "extensao-git")

_ESCALARES = (
    "PERFIL_NOME",
    "PERFIL_FATOS",
    "PERFIL_ALVO",
    "PERFIL_SUITES_MODO",
    "PERFIL_NAO_VAZAMENTO",
    "PERFIL_GITLEAKS",
    "PERFIL_PRECEDENTES",
    "PERFIL_TENTATIVAS_TETO",
    "PERFIL_REENTRADA_TETO",
    "PERFIL_MODELO_LACO",
    "PERFIL_MODELO_REVISOR_SEGURANCA",
    "PERFIL_MODELO_REVISOR_TAREFA",
    "PERFIL_MODELO_AUDITORIA",
    "PERFIL_AUDITORIA",
    "PERFIL_AUDITORIA_A_CADA",
    "PERFIL_AUDITORIA_ESCOPO",
    "PERFIL_AUDITORIA_ACHADO",
    "PERFIL_SO_LACO",
    "PERFIL_SO_LACO_COMMIT",
    "PERFIL_COMMIT_FORMATO",
    "PERFIL_COMMIT_MODELO",
    "PERFIL_COMMIT_ID",
    "PERFIL_COMMIT_AUTOR_NOME",
    "PERFIL_COMMIT_AUTOR_EMAIL",
    "PERFIL_COMMIT_ASSINATURA",
    "PERFIL_COMMIT_BRANCH",
    "PERFIL_PUSH",
    "PERFIL_PUSH_REMOTO",
    "PERFIL_COMMIT_MAX_ARQUIVOS",
    "PERFIL_COMMIT_MAX_LINHAS",
)
_LISTAS = (
    "PERFIL_PORTAO",
    "PERFIL_SUITES",
    "PERFIL_ENV",
    "PERFIL_REVISORES",
    "PERFIL_MANUAL",
    "PERFIL_IGNORAVEL",
    "PERFIL_EXCLUIR",
    "PERFIL_NOMES_PLANEJAMENTO",
    "PERFIL_COMMIT_TIPOS",
    "PERFIL_COMMIT_RODAPES",
    "PERFIL_BRANCHES_PROTEGIDAS",
)

# Cada valor sai separado por NUL, que nenhuma variavel de `bash` consegue conter. As listas
# saem com a contagem na frente, para que a lista vazia e a lista de um item vazio nao se
# confundam. Nada de `declare -n`, que o `bash` do macOS nao tem.
_DESPEJO = (
    '. "$1" >/dev/null 2>&1 || exit 3\n'
    '. "$2" >/dev/null || exit 3\n'
    f"for v in {' '.join(_ESCALARES)}; do\n"
    '  printf \'E\\0%s\\0%s\\0\' "$v" "${!v}"\n'
    "done\n"
    f"for v in {' '.join(_LISTAS)}; do\n"
    '  eval "n=\\${#$v[@]}"\n'
    '  printf \'L\\0%s\\0%s\\0\' "$v" "$n"\n'
    "  i=0\n"
    '  while [ "$i" -lt "$n" ]; do\n'
    '    eval "printf \'%s\\0\' \\"\\${$v[$i]}\\""\n'
    "    i=$((i + 1))\n"
    "  done\n"
    "done\n"
)


class PerfilAusente(LookupError):
    pass


class PerfilInvalido(ValueError):
    pass


@dataclass(frozen=True)
class Perfil:
    arquivo: Path | None = None
    nome: str = ""
    fatos: str = ""
    alvo: str = ""
    suites_modo: str = "todas"
    nao_vazamento: bool = False
    gitleaks: bool = True
    precedentes: str = ""
    tentativas_teto: int = 3
    reentrada_teto: int = 6
    # Vazio e "o modelo do arquivo do agente". O padrao de verdade esta em `lib-profile.sh`,
    # que vale para o laco e para o portao; o vazio so aparece num perfil montado a mao.
    modelo_laco: str = ""
    modelo_revisor_seguranca: str = ""
    modelo_revisor_tarefa: str = ""
    modelo_auditoria: str = ""
    auditoria: str = QUANDO_AUDITAR[0]
    auditoria_a_cada: int = 0
    auditoria_escopo: str = ESCOPOS_DA_AUDITORIA[0]
    auditoria_achado: str = ACHADO_DA_AUDITORIA[0]
    so_laco: bool = False
    so_laco_commit: str = "laco"
    commit: mensagem.Regras = field(default_factory=mensagem.Regras)
    branch: str = "atual"
    push: str = "nunca"
    push_remoto: str = "origin"
    branches_protegidas: tuple[str, ...] = ()
    commit_max_arquivos: int = 0
    commit_max_linhas: int = 0
    portao: tuple[str, ...] = ()
    suites: tuple[str, ...] = ()
    env: tuple[str, ...] = ()
    revisores: tuple[str, ...] = ()
    manual: tuple[str, ...] = ()
    ignoravel: tuple[str, ...] = ()
    excluir: tuple[str, ...] = ()
    nomes_planejamento: tuple[str, ...] = field(default=())

    def etapas(self) -> tuple[str, ...]:
        return self.portao or ETAPAS_PADRAO

    def revisores_da_passada(self) -> tuple[str, ...]:
        return self.revisores or REVISORES_PADRAO

    def modelos_dos_revisores(self) -> dict[str, str]:
        """O modelo de cada revisor que o harness traz.

        Revisor declarado pelo time fica fora: ele roda com o modelo do proprio arquivo.
        """
        return {
            "task-reviewer": self.modelo_revisor_tarefa,
            "security-reviewer": self.modelo_revisor_seguranca,
        }

    def modelos_da_auditoria(self) -> dict[str, str]:
        """O modelo de cada agente da auditoria: um so para os eixos e o consolidador."""
        agentes = (*EIXOS_DA_AUDITORIA, CONSOLIDADOR_DA_AUDITORIA)
        return dict.fromkeys(agentes, self.modelo_auditoria)

    def modelos_dos_agentes(self) -> dict[str, str]:
        """O modelo de toda definicao de agente que o harness traz."""
        return self.modelos_dos_revisores() | self.modelos_da_auditoria()

    def ambiente(self) -> dict[str, str]:
        """As variaveis de `PERFIL_ENV`, que os comandos do portao recebem."""
        variaveis = {}
        for atribuicao in self.env:
            nome, igual, valor = atribuicao.partition("=")
            if nome and igual:
                variaveis[nome] = valor
        return variaveis

    def arquivo_de_precedentes(self) -> Path | None:
        """Relativo ao diretorio do harness instalado, ou ao dos ganchos."""
        if not self.precedentes or self.arquivo is None:
            return None
        for base in (self.arquivo.parent, self.arquivo.parent / "hooks"):
            candidato = base / self.precedentes
            if candidato.is_file():
                return candidato
        return None


def acha(diretorio: Path) -> Path | None:
    """O perfil instalado ao lado de quem chama, ou um nivel acima."""
    for candidato in (diretorio / NOME, diretorio.parent / NOME):
        if candidato.is_file():
            return candidato
    return None


def _inteiro(valores: Mapping[str, str], nome: str) -> int:
    try:
        return int(valores[nome])
    except ValueError as erro:
        raise PerfilInvalido(f"{nome} nao e um numero: {valores[nome]!r}") from erro


def _escolha(valores: Mapping[str, str], nome: str, opcoes: tuple[str, ...]) -> str:
    """Um valor que precisa ser uma das opcoes; o desconhecido e erro de quem declarou."""
    valor = valores[nome] or opcoes[0]
    if valor not in opcoes:
        raise PerfilInvalido(f"{nome}={valor!r}: use {', '.join(opcoes)}")
    return valor


def de_valores(
    arquivo: Path | None,
    escalares: Mapping[str, str],
    listas: Mapping[str, tuple[str, ...]],
) -> Perfil:
    try:
        regras_de_commit = mensagem.de_valores(escalares, listas)
    except ValueError as erro:
        raise PerfilInvalido(str(erro)) from erro
    quando_auditar = _escolha(escalares, "PERFIL_AUDITORIA", QUANDO_AUDITAR)
    a_cada = _inteiro(escalares, "PERFIL_AUDITORIA_A_CADA")
    if quando_auditar == "a-cada" and a_cada < 1:
        raise PerfilInvalido(
            "PERFIL_AUDITORIA=a-cada pede PERFIL_AUDITORIA_A_CADA com o numero de tarefas, "
            f"maior que zero (veio {a_cada})"
        )
    return Perfil(
        arquivo=arquivo,
        nome=escalares["PERFIL_NOME"],
        fatos=escalares["PERFIL_FATOS"],
        alvo=escalares["PERFIL_ALVO"],
        suites_modo=escalares["PERFIL_SUITES_MODO"] or "todas",
        nao_vazamento=escalares["PERFIL_NAO_VAZAMENTO"] == "1",
        gitleaks=escalares["PERFIL_GITLEAKS"] == "1",
        precedentes=escalares["PERFIL_PRECEDENTES"],
        tentativas_teto=_inteiro(escalares, "PERFIL_TENTATIVAS_TETO"),
        reentrada_teto=_inteiro(escalares, "PERFIL_REENTRADA_TETO"),
        modelo_laco=escalares["PERFIL_MODELO_LACO"],
        modelo_revisor_seguranca=escalares["PERFIL_MODELO_REVISOR_SEGURANCA"],
        modelo_revisor_tarefa=escalares["PERFIL_MODELO_REVISOR_TAREFA"],
        modelo_auditoria=escalares["PERFIL_MODELO_AUDITORIA"],
        auditoria=quando_auditar,
        auditoria_a_cada=a_cada,
        auditoria_escopo=_escolha(
            escalares, "PERFIL_AUDITORIA_ESCOPO", ESCOPOS_DA_AUDITORIA
        ),
        auditoria_achado=_escolha(
            escalares, "PERFIL_AUDITORIA_ACHADO", ACHADO_DA_AUDITORIA
        ),
        so_laco=escalares["PERFIL_SO_LACO"] == "1",
        so_laco_commit=_escolha(
            escalares, "PERFIL_SO_LACO_COMMIT", QUEM_COMMITA_SO_LACO
        ),
        commit=regras_de_commit,
        branch=_escolha(escalares, "PERFIL_COMMIT_BRANCH", ramo.MODOS),
        push=_escolha(escalares, "PERFIL_PUSH", ramo.PUSHES),
        push_remoto=escalares["PERFIL_PUSH_REMOTO"] or "origin",
        branches_protegidas=listas["PERFIL_BRANCHES_PROTEGIDAS"],
        commit_max_arquivos=_inteiro(escalares, "PERFIL_COMMIT_MAX_ARQUIVOS"),
        commit_max_linhas=_inteiro(escalares, "PERFIL_COMMIT_MAX_LINHAS"),
        portao=listas["PERFIL_PORTAO"],
        suites=listas["PERFIL_SUITES"],
        env=listas["PERFIL_ENV"],
        revisores=listas["PERFIL_REVISORES"],
        manual=listas["PERFIL_MANUAL"],
        ignoravel=listas["PERFIL_IGNORAVEL"],
        excluir=listas["PERFIL_EXCLUIR"],
        nomes_planejamento=listas["PERFIL_NOMES_PLANEJAMENTO"],
    )


def _interpreta(bruto: bytes) -> tuple[dict[str, str], dict[str, tuple[str, ...]]]:
    partes = [p.decode("utf-8", errors="replace") for p in bruto.split(b"\0")]
    escalares: dict[str, str] = {}
    listas: dict[str, tuple[str, ...]] = {}
    i = 0
    while i + 2 < len(partes):
        tipo, nome, valor = partes[i], partes[i + 1], partes[i + 2]
        if tipo == "E":
            escalares[nome] = valor
            i += 3
        elif tipo == "L":
            n = int(valor)
            listas[nome] = tuple(partes[i + 3 : i + 3 + n])
            i += 3 + n
        else:
            raise PerfilInvalido(f"despejo do perfil ilegivel perto de {tipo!r}")
    return escalares, listas


def carrega(arquivo: Path) -> Perfil:
    """Le o perfil pelo `bash`; o arquivo precisa existir."""
    concluido = subprocess.run(
        [
            casca.interpretador(),
            "-c",
            _DESPEJO,
            "bash",
            BIBLIOTECA.as_posix(),
            arquivo.as_posix(),
        ],
        capture_output=True,
        check=False,
    )
    if concluido.returncode != 0:
        detalhe = concluido.stderr.decode("utf-8", errors="replace").strip()
        raise PerfilInvalido(f"o bash nao conseguiu carregar {arquivo}: {detalhe}")
    escalares, listas = _interpreta(concluido.stdout)
    faltam = [
        n for n in (*_ESCALARES, *_LISTAS) if n not in escalares and n not in listas
    ]
    if faltam:
        raise PerfilInvalido(f"o despejo do perfil nao trouxe {', '.join(faltam)}")
    return de_valores(arquivo, escalares, listas)


def exige(diretorio: Path) -> Perfil:
    arquivo = acha(diretorio)
    if arquivo is None:
        raise PerfilAusente(diretorio)
    return carrega(arquivo)


# ---- Escolhas de quem opera -------------------------------------------------------------
#
# A tela de operacao grava o que muda num bloco proprio no fim do perfil instalado, e so nele.
# No fim, porque no `bash` a ultima atribuicao vale; num bloco, porque o resto do arquivo e do
# time ou do instalador e ninguem mais o reescreve. Quem edita o perfil a mao obtem o mesmo
# efeito escrevendo a mesma linha em qualquer lugar depois da declaracao.

INICIO_DAS_ESCOLHAS = "# >>> tela: escolhas de quem opera (a tela reescreve este bloco)"
FIM_DAS_ESCOLHAS = "# <<< tela"
_ATRIBUICAO = re.compile(r"^(PERFIL_[A-Z0-9_]+)=(.*)$")


def separa_escolhas(texto: str) -> tuple[list[str], list[str]]:
    """As linhas do perfil fora do bloco de escolhas, e as de dentro, sem os marcadores."""
    fora: list[str] = []
    dentro: list[str] = []
    no_bloco = False
    for linha in texto.splitlines():
        if linha == INICIO_DAS_ESCOLHAS:
            no_bloco = True
        elif linha == FIM_DAS_ESCOLHAS:
            no_bloco = False
        elif no_bloco:
            dentro.append(linha)
        else:
            fora.append(linha)
    return fora, dentro


Escolha = str | tuple[str, ...]


def escolhas(texto: str) -> dict[str, Escolha]:
    """O que o bloco atribui, lido no formato que `com_escolhas` escreve.

    Lista de `bash`, entre parenteses, volta como tupla; o resto, como texto.
    """
    lidas: dict[str, Escolha] = {}
    for linha in separa_escolhas(texto)[1]:
        casou = _ATRIBUICAO.match(linha)
        if not casou:
            continue
        valor = casou.group(2)
        if valor.startswith("(") and valor.endswith(")"):
            lidas[casou.group(1)] = tuple(shlex.split(valor[1:-1]))
        else:
            partes = shlex.split(valor)
            lidas[casou.group(1)] = partes[0] if partes else ""
    return lidas


def _atribuicao(nome: str, valor: Escolha) -> str:
    if isinstance(valor, tuple):
        return f"{nome}=(" + " ".join(shlex.quote(item) for item in valor) + ")"
    return f"{nome}={shlex.quote(valor)}"


def com_escolhas(texto: str, mudancas: Mapping[str, Escolha | None]) -> str:
    """O perfil com o bloco de escolhas reescrito; `None` tira a variavel do bloco."""
    fora, _ = separa_escolhas(texto)
    atuais = escolhas(texto)
    for nome, valor in mudancas.items():
        if valor is None:
            atuais.pop(nome, None)
        else:
            atuais[nome] = valor
    while fora and not fora[-1].strip():
        fora.pop()
    if not atuais:
        return "\n".join(fora) + "\n"
    bloco = [_atribuicao(nome, valor) for nome, valor in atuais.items()]
    return "\n".join([*fora, "", INICIO_DAS_ESCOLHAS, *bloco, FIM_DAS_ESCOLHAS]) + "\n"


def grava_escolhas(arquivo: Path, mudancas: Mapping[str, Escolha | None]) -> None:
    """Reescreve o bloco no arquivo, de uma vez: o laco pode ler o perfil a qualquer momento."""
    texto = arquivo.read_text(encoding="utf-8")
    temporario = arquivo.with_name(arquivo.name + ".novo")
    temporario.write_text(com_escolhas(texto, mudancas), encoding="utf-8", newline="\n")
    temporario.replace(arquivo)
