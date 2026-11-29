"""O perfil do repositorio, lido pelo `bash` como o laco e os ganchos em bash o leem.

O perfil e um arquivo de `bash` — atribuicoes, listas, `+=` sobre o padrao — e quem o
interpreta e o proprio `bash`, carregando `lib-profile.sh` e o perfil, nessa ordem, e
devolvendo cada variavel. Interpretar o arquivo aqui seria um segundo leitor de um formato que
ja tem um, e o perfil que funcionasse num e nao no outro faria o laco e o portao discordarem.
"""

from __future__ import annotations

import subprocess
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

import casca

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


def de_valores(
    arquivo: Path | None,
    escalares: Mapping[str, str],
    listas: Mapping[str, tuple[str, ...]],
) -> Perfil:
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
