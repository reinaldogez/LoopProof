"""O ambiente, o repositorio materializado e as assercoes da travessia.

A travessia dirige o portao e o laco diretamente, alimentando a entrada que o harness
alimentaria, e confere o codigo de saida, a mensagem, o `tasks.md` e o estado do laco depois de
cada cenario. Ela nao cobre a reacao do agente: o agente e dublado, e o ciclo completo exige uma
rodada de verdade com o laco.

Cada assercao tem um rotulo, e o rotulo e o que se le e o que se conta: um cenario nao para na
primeira assercao que falha, como uma travessia em shell tambem nao parava, e o teste falha no
fim listando todas as que falharam.

Os scripts do harness rodam pelo `bash`, como rodam num consumidor, com os caminhos no formato
dele. O caminho de busca vai no formato do sistema, que o `bash` converte ao nascer.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType

FIXTURE = Path(__file__).resolve().parents[1]
RAIZ = FIXTURE.parent
PERFIS = ("speckit", "speckit-sem-testes")
SESSAO_PROPRIA = "sessao-da-travessia"

# Fila fora do template: o formato que um time reescreveu, com checkbox sem id. O harness nao
# adivinha o que e tarefa ali; recusa.
FILA_FORA_DO_TEMPLATE = """# Plano de entrega

## Unit 1 / PR 1

- [x] **1. Failing tests.** Testes da soma.
- [ ] **2. Implementation.** Soma com escala.
"""

MARCADORES = (
    ".build-pending",
    ".turn-task",
    ".stop-reentradas",
    ".review-pending",
    ".gitleaks-pending",
    ".commit-do-portao",
    ".lembrete-do-x",
    ".limite-de-uso",
)


# ---- caminhos e processos ------------------------------------------------------------------


def para_bash(caminho: Path | str) -> str:
    """O caminho como o `bash` do Windows o escreve (`/c/...`); nos outros sistemas, o mesmo."""
    texto = Path(caminho).as_posix()
    if os.name == "nt" and len(texto) > 1 and texto[1] == ":":
        return f"/{texto[0].lower()}{texto[2:]}"
    return texto


def interpretador_bash() -> str:
    """O `bash` da maquina, nunca o atalho do sistema que abre outro ambiente no Windows."""
    candidato = os.environ.get("TRAVESSIA_BASH") or shutil.which("bash")
    if not candidato:
        raise RuntimeError("travessia: bash nao esta no caminho de busca")
    if "system32" in candidato.lower():
        raise RuntimeError(
            f"travessia: o bash achado e {candidato}, o atalho do sistema; "
            "declare TRAVESSIA_BASH com o bash do Git"
        )
    return candidato


BASH = interpretador_bash()


@dataclass(frozen=True)
class Saida:
    codigo: int
    texto: str


def roda_bash(
    script: Path | str,
    *argumentos: str,
    cwd: Path,
    ambiente: dict[str, str],
    entrada: str | None = None,
) -> Saida:
    """Roda um script pelo `bash`, com saida e erro juntos, como `> arquivo 2>&1`."""
    concluido = subprocess.run(
        [BASH, para_bash(script), *argumentos],
        cwd=cwd,
        env=ambiente,
        input=entrada.encode("utf-8") if entrada is not None else None,
        stdin=subprocess.DEVNULL if entrada is None else None,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    return Saida(
        concluido.returncode, concluido.stdout.decode("utf-8", errors="replace")
    )


def roda_linha(
    linha: str, *argumentos: str, cwd: Path, ambiente: dict[str, str]
) -> Saida:
    """Uma linha de shell, com os argumentos em `$1`, `$2`..."""
    concluido = subprocess.run(
        [BASH, "-c", linha, "travessia", *argumentos],
        cwd=cwd,
        env=ambiente,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    return Saida(
        concluido.returncode, concluido.stdout.decode("utf-8", errors="replace")
    )


def _libera(funcao: Callable[[str], object], caminho: str, _erro: object) -> None:
    # O git grava os objetos so para leitura, e no Windows isso impede apagar.
    os.chmod(caminho, stat.S_IWRITE)
    funcao(caminho)


def apaga(caminho: Path) -> None:
    if caminho.is_symlink() or caminho.is_file():
        caminho.unlink()
    elif caminho.exists():
        shutil.rmtree(caminho, onexc=_libera)


def le_bruto(arquivo: Path) -> str:
    """O texto como esta no disco, com o fim de linha que tiver."""
    try:
        with arquivo.open(encoding="utf-8", errors="replace", newline="") as entrada:
            return entrada.read()
    except (FileNotFoundError, IsADirectoryError, NotADirectoryError):
        return ""


def grava_bruto(arquivo: Path, texto: str) -> None:
    with arquivo.open("w", encoding="utf-8", newline="") as saida:
        saida.write(texto)


def acrescenta_texto(arquivo: Path, texto: str) -> None:
    with arquivo.open("a", encoding="utf-8", newline="") as saida:
        saida.write(texto)


def troca_por_linha(arquivo: Path, padrao: str, troca: str) -> None:
    """O `sed -i s/padrao/troca/`: a primeira ocorrencia de cada linha."""
    regex = re.compile(padrao)
    linhas = le_bruto(arquivo).split("\n")
    grava_bruto(
        arquivo, "\n".join(regex.sub(troca, linha, count=1) for linha in linhas)
    )


def casa(texto: str, padrao: str) -> bool:
    """O `grep -qE`: alguma linha casa o padrao."""
    regex = re.compile(padrao)
    return any(regex.search(linha) for linha in texto.split("\n"))


def _carrega(nome: str, arquivo: Path) -> ModuleType:
    especificacao = importlib.util.spec_from_file_location(nome, arquivo)
    assert especificacao is not None and especificacao.loader is not None
    modulo = importlib.util.module_from_spec(especificacao)
    # A dataclass procura o proprio modulo em `sys.modules` enquanto e criada.
    sys.modules[nome] = modulo
    especificacao.loader.exec_module(modulo)
    return modulo


# O estado do laco e lido e semeado pelo mesmo auxiliar que o duble do agente usa.
estado_da_travessia = _carrega("estado_da_travessia", FIXTURE / "estado.py")
# A foto da instalacao, a mesma que o laco tira antes e depois de cada sessao.
integridade_do_harness = _carrega(
    "integridade_do_harness", RAIZ / "harness" / "hooks" / "integridade.py"
)


# ---- o ambiente: dubles e caminhos de busca --------------------------------------------------


def _sem_binarios(caminho: str, nomes: Iterable[str]) -> str:
    """O caminho de busca sem as entradas que tem algum dos binarios.

    O filtro e por presenca do executavel em cada entrada, e nao pelo diretorio que a busca
    devolve: a mesma maquina pode ter mais de uma instalacao, e remover so a primeira deixa a
    segunda respondendo.
    """
    ficam = []
    for entrada in caminho.split(os.pathsep):
        if not entrada:
            continue
        diretorio = Path(entrada)
        if any(
            (diretorio / f"{nome}{sufixo}").exists()
            for nome in nomes
            for sufixo in ("", ".exe", ".cmd", ".bat")
        ):
            continue
        ficam.append(entrada)
    return os.pathsep.join(ficam)


def _script(arquivo: Path, texto: str) -> None:
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text(texto, encoding="utf-8", newline="\n")
    arquivo.chmod(0o755)


def _copia_executavel(origem: Path, destino: Path) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(origem, destino)
    destino.chmod(0o755)


@dataclass(frozen=True)
class Ambiente:
    """Os dubles e os caminhos de busca de um processo da travessia.

    O portao e dirigido com o binario do agente e o da varredura fora do caminho de busca, de
    proposito: a revisao de verdade chama um modelo, custa dinheiro e varia entre rodadas, e a
    varredura de verdade muda de resultado conforme a maquina. Os dois voltam dublados so onde a
    assercao os quer.

    Tres caminhos de busca, e a diferenca entre eles e o que cada assercao quer medir:
    `sem_agente`, nenhum dos dois — so quem mede a ausencia passa este; `so_gitleaks`, a
    varredura dublada e o agente fora; `com_duble`, os dois dublados, o padrao do portao, com o
    revisor limpo.
    """

    base: Path
    uv_dir: Path
    duble_dir: Path
    agente_dir: Path
    dotnet_dir: Path
    sem_agente: str
    so_gitleaks: str
    com_duble: str
    gitleaks_real: str | None
    variaveis: dict[str, str]

    @classmethod
    def monta(cls, base: Path) -> Ambiente:
        apaga(base)
        base.mkdir(parents=True)
        caminho = os.environ.get("PATH", "")
        gitleaks_real = shutil.which("gitleaks")

        # O `uv` tem de continuar alcancavel em todo caminho de busca, inclusive no que simula a
        # maquina sem agente: o instalador de um e o do outro costumam usar o mesmo diretorio, e
        # o filtro por presenca levaria os dois juntos. Um lancador proprio separa os dois.
        uv_real = shutil.which("uv")
        if uv_real is None:
            raise RuntimeError("travessia: uv nao esta no caminho de busca")
        uv_dir = base / "uv"
        _script(
            uv_dir / "uv", f'#!/usr/bin/env bash\nexec "{para_bash(uv_real)}" "$@"\n'
        )

        duble_dir = base / "duble"
        _copia_executavel(FIXTURE / "duble-agente.sh", duble_dir / "claude")
        _copia_executavel(FIXTURE / "duble-gitleaks.sh", duble_dir / "gitleaks")
        _copia_executavel(FIXTURE / "duble-sleep.sh", duble_dir / "sleep")
        gitleaks_dir = base / "duble-gitleaks"
        _copia_executavel(FIXTURE / "duble-gitleaks.sh", gitleaks_dir / "gitleaks")
        # O agente dublado sozinho, para o cenario que usa a varredura de verdade e ainda
        # precisa do veredito dos revisores para commitar.
        agente_dir = base / "duble-agente"
        _copia_executavel(FIXTURE / "duble-agente.sh", agente_dir / "claude")
        dotnet_dir = base / "duble-dotnet"
        _copia_executavel(FIXTURE / "duble-dotnet.sh", dotnet_dir / "dotnet")

        sem_agente = os.pathsep.join(
            [_sem_binarios(caminho, ("claude", "gitleaks")), str(uv_dir)]
        )
        variaveis = {
            chave: valor
            for chave, valor in os.environ.items()
            if chave
            not in {"SPECIFY_FEATURE_DIRECTORY", "RALPH_SEM_PORTAO", "RALPH_IN_REVIEW"}
            and not chave.startswith("PROVA_")
        }
        variaveis["PROVA_GITLEAKS_MODO"] = "limpo"
        ambiente = cls(
            base=base,
            uv_dir=uv_dir,
            duble_dir=duble_dir,
            agente_dir=agente_dir,
            dotnet_dir=dotnet_dir,
            sem_agente=sem_agente,
            so_gitleaks=os.pathsep.join([str(gitleaks_dir), sem_agente]),
            com_duble=os.pathsep.join([str(duble_dir), sem_agente]),
            gitleaks_real=gitleaks_real,
            variaveis=variaveis,
        )
        for nome in ("claude", "gitleaks"):
            if ambiente.alcanca(nome, sem_agente):
                raise RuntimeError(
                    f"travessia: {nome} continua alcancavel sem os dubles — a travessia chamaria"
                    " o binario de verdade"
                )
        return ambiente

    def alcanca(self, nome: str, caminho: str) -> bool:
        """O `command -v` do `bash` com aquele caminho de busca."""
        ambiente = {**self.variaveis, "PATH": caminho}
        return (
            roda_linha('command -v "$1"', nome, cwd=self.base, ambiente=ambiente).codigo
            == 0
        )

    def com(self, caminho: str | None = None, **extras: str) -> dict[str, str]:
        return {**self.variaveis, "PATH": caminho or self.com_duble, **extras}


# ---- o repositorio materializado -------------------------------------------------------------


@dataclass(frozen=True)
class Papeis:
    """Os ids da fila de cada perfil e o papel de cada um — conhecimento do fixture."""

    codigo: str
    outra: str
    sem_caminho: str
    primeira: str
    desc_codigo: str
    outra_feature: str
    arquivo_clarificacao: str
    forma_implement: str


PAPEIS = {
    "speckit": Papeis(
        codigo="T002",  # Foundational, cita src/Prova.Nucleo/Calculadora.cs
        outra="T003",
        sem_caminho="T001",  # Setup, nenhum caminho na descricao
        primeira="T001",
        desc_codigo="Calculadora.Metade",
        outra_feature="specs/002-relatorio",
        arquivo_clarificacao="spec.md",
        forma_implement="/speckit-implement",
    ),
    "speckit-sem-testes": Papeis(
        codigo="T003",  # US1, cita src/Prova.Nucleo/Calculadora.cs
        outra="T005",
        sem_caminho="T004",
        primeira="T003",
        desc_codigo="Calculadora.Quadruplicar",
        outra_feature="specs/002-arredondamento",
        arquivo_clarificacao="plan.md",
        forma_implement=r"/speckit\.implement",
    ),
}


def git(raiz: Path, *argumentos: str, ambiente: dict[str, str] | None = None) -> str:
    concluido = subprocess.run(
        ["git", "-C", str(raiz), *argumentos],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        env=ambiente,
        check=False,
    )
    if concluido.returncode != 0:
        raise RuntimeError(
            f"git {' '.join(argumentos)}: {concluido.stderr.decode('utf-8', errors='replace')}"
        )
    return (
        concluido.stdout.decode("utf-8", errors="replace")
        .rstrip("\n")
        .replace("\r", "")
    )


def git_ok(raiz: Path, *argumentos: str) -> bool:
    return (
        subprocess.run(
            ["git", "-C", str(raiz), *argumentos],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            check=False,
        ).returncode
        == 0
    )


@dataclass
class Repositorio:
    """Uma copia materializada do repositorio de prova, sob um perfil.

    Cada processo da travessia materializa cada perfil uma vez e devolve a copia ao estado
    recem-instalado no comeco de cada cenario: o `.claude/` e os ganchos do git voltam da
    fotografia tirada depois da instalacao, e a arvore volta ao commit inicial. O `bin/` e o
    `obj/` do .NET ficam, e o build do cenario seguinte e incremental.
    """

    perfil: str
    destino: Path
    ambiente: Ambiente
    base: str = ""
    feature: str = ""
    feature_json: str = ""
    ramo_inicial: str = ""
    perfil_base: bytes = b""
    papeis: Papeis = field(init=False)

    def __post_init__(self) -> None:
        self.papeis = PAPEIS[self.perfil]

    # Os caminhos, todos derivados do destino.
    @property
    def inst(self) -> Path:
        return self.destino / ".claude" / "harness"

    @property
    def hooks(self) -> Path:
        return self.inst / "hooks"

    @property
    def perfil_inst(self) -> Path:
        return self.inst / "perfil.sh"

    @property
    def fila(self) -> Path:
        return self.destino / self.feature / "tasks.md"

    @property
    def estado_dir(self) -> Path:
        return self.inst / "estado"

    @property
    def estado_arq(self) -> Path:
        return self.estado_dir / f"{Path(self.feature).name}.json"

    def irmao(self, sufixo: str) -> Path:
        """Um caminho ao lado da copia, fora dela: `<destino>.<sufixo>`."""
        return self.destino.parent / f"{self.destino.name}.{sufixo}"

    def materializa(self) -> None:
        apaga(self.destino.parent)
        self.destino.parent.mkdir(parents=True)
        feito = roda_bash(
            FIXTURE / "materializar.sh",
            self.perfil,
            para_bash(self.destino),
            cwd=self.destino.parent,
            ambiente=self.ambiente.com(),
        )
        if feito.codigo != 0:
            raise RuntimeError(
                f"materializacao falhou para {self.perfil}:\n{feito.texto}"
            )
        self.base = git(self.destino, "rev-parse", "HEAD")
        self.ramo_inicial = git(self.destino, "symbolic-ref", "--short", "HEAD")
        self.feature_json = le_bruto(self.destino / ".specify" / "feature.json").rstrip(
            "\n"
        )
        self.feature = json.loads(self.feature_json)["feature_directory"]
        self.perfil_base = self.perfil_inst.read_bytes()
        shutil.copytree(self.destino / ".claude", self.irmao("foto-claude"))
        shutil.copytree(self.ganchos_do_git, self.irmao("foto-ganchos"))

    @property
    def ganchos_do_git(self) -> Path:
        return Path(git(self.destino, "rev-parse", "--absolute-git-dir")) / "hooks"

    def restaura(self) -> None:
        """De volta ao estado recem-instalado, seja o que for que o cenario anterior deixou."""
        if git(self.destino, "symbolic-ref", "--short", "HEAD") != self.ramo_inicial:
            git(self.destino, "switch", "-q", "-f", self.ramo_inicial)
        for ramo in git(
            self.destino, "for-each-ref", "--format=%(refname:short)", "refs/heads/"
        ).split("\n"):
            if ramo and ramo != self.ramo_inicial:
                git(self.destino, "branch", "-q", "-D", ramo)
        for ref in git(
            self.destino, "for-each-ref", "--format=%(refname)", "refs/harness/"
        ).split("\n"):
            if ref:
                git(self.destino, "update-ref", "-d", ref)
        for remoto in git(self.destino, "remote").split("\n"):
            if remoto:
                git(self.destino, "remote", "remove", remoto)
        if git_ok(self.destino, "config", "--get", "gpg.program"):
            git(self.destino, "config", "--unset", "gpg.program")
        apaga(self.ganchos_do_git)
        shutil.copytree(self.irmao("foto-ganchos"), self.ganchos_do_git)
        apaga(self.destino / ".claude")
        shutil.copytree(self.irmao("foto-claude"), self.destino / ".claude")
        self.rearma("nenhum")

    def rearma(self, modo: str, *extras: str) -> None:
        """Devolve a copia ao commit inicial e planta o modo pedido.

        A plantacao vive no perfil, fora do escopo de toda tarefa.
        """
        git(self.destino, "reset", "-q", "--hard", self.base)
        git(self.destino, "clean", "-fdq")
        grava_bruto(
            self.destino / ".specify" / "feature.json", self.feature_json + "\n"
        )
        self.perfil_inst.write_bytes(self.perfil_base)
        if modo != "nenhum":
            acrescenta_texto(
                self.perfil_inst, f'\nPERFIL_ENV+=("PROVA_INJETAR={modo}")\n'
            )
        for extra in extras:
            acrescenta_texto(self.perfil_inst, f"{extra}\n")
        if self.estado_dir.is_dir():
            for arquivo in self.estado_dir.glob("*.json"):
                arquivo.unlink()
        for marcador in MARCADORES:
            (self.hooks / marcador).unlink(missing_ok=True)


# ---- a prova: um cenario sobre a copia, com as assercoes rotuladas ---------------------------


@dataclass
class Rotulo:
    passou: bool
    texto: str
    detalhe: str = ""


@dataclass
class Prova:
    repo: Repositorio
    ambiente: Ambiente
    rotulos: list[Rotulo] = field(default_factory=list)
    saida: str = ""
    dotnet: str = "real"

    # Os atalhos que os cenarios usam a toda hora.
    @property
    def perfil(self) -> str:
        return self.repo.perfil

    @property
    def destino(self) -> Path:
        return self.repo.destino

    @property
    def p(self) -> Papeis:
        return self.repo.papeis

    @property
    def hooks(self) -> Path:
        return self.repo.hooks

    @property
    def fila(self) -> Path:
        return self.repo.fila

    @property
    def feature(self) -> str:
        return self.repo.feature

    @property
    def registro_dir(self) -> Path:
        return self.repo.irmao("registro-laco")

    @property
    def tmp_laco(self) -> Path:
        return self.repo.irmao("tmp-laco")

    @property
    def falhas(self) -> list[str]:
        return [f"{r.texto}: {r.detalhe}" for r in self.rotulos if not r.passou]

    def rearma(self, modo: str, *extras: str) -> None:
        self.repo.rearma(modo, *extras)

    # ---- assercoes ----

    def ok(self, rotulo: str) -> None:
        self.rotulos.append(Rotulo(True, rotulo))

    def nok(self, rotulo: str, detalhe: str) -> None:
        self.rotulos.append(Rotulo(False, rotulo, detalhe))

    def confere(self, condicao: bool, rotulo: str, detalhe: str) -> None:
        if condicao:
            self.ok(rotulo)
        else:
            self.nok(rotulo, detalhe)

    def espera_saida(self, esperado: int, obtido: int, rotulo: str) -> None:
        if esperado == obtido:
            self.ok(f"{rotulo} (saida {obtido})")
        else:
            self.nok(rotulo, f"esperava saida {esperado}, veio {obtido}")

    @staticmethod
    def _texto_de(fonte: str | Path) -> tuple[str, str]:
        if isinstance(fonte, Path):
            return le_bruto(fonte), fonte.name
        return fonte, "saida"

    def espera_texto(self, fonte: str | Path, padrao: str, rotulo: str) -> None:
        texto, nome = self._texto_de(fonte)
        self.confere(casa(texto, padrao), rotulo, f"nao achei /{padrao}/ em {nome}")

    def nega_texto(self, fonte: str | Path, padrao: str, rotulo: str) -> None:
        texto, _ = self._texto_de(fonte)
        self.confere(not casa(texto, padrao), rotulo, f"achei /{padrao}/ e nao devia")

    def espera_arquivo(self, arquivo: Path, rotulo: str) -> None:
        self.confere(arquivo.is_file(), rotulo, f"ausente: {arquivo}")

    def nega_arquivo(self, arquivo: Path, rotulo: str) -> None:
        self.confere(not arquivo.exists(), rotulo, f"presente: {arquivo}")

    # ---- estado do laco ----

    def estado_le(self, tarefa: str, campo: str, arquivo: Path | None = None) -> str:
        return estado_da_travessia.le(arquivo or self.repo.estado_arq, tarefa, campo)

    def estado_grava(self, tarefa: str, *atribuicoes: str) -> None:
        estado_da_travessia.grava(self.repo.estado_arq, tarefa, list(atribuicoes))

    def estado_sessoes(self, tarefa: str) -> list[list[str]]:
        linhas = estado_da_travessia.sessoes(self.repo.estado_arq, tarefa)
        return [linha.split("\t") for linha in linhas]

    def espera_estado(self, tarefa: str, campo: str, valor: str, rotulo: str) -> None:
        obtido = self.estado_le(tarefa, campo)
        self.confere(
            obtido == valor,
            rotulo,
            f"{campo} de {tarefa} = '{obtido}', esperava '{valor}'",
        )

    def sessao_do_estado(self, tarefa: str) -> tuple[str, str, str]:
        """Quantas sessoes a tarefa tem, e o id e o desfecho da ultima."""
        try:
            dados = json.loads(self.repo.estado_arq.read_text(encoding="utf-8"))
            sessoes = dados["tarefas"][tarefa]["sessoes"]
            return (
                str(len(sessoes)),
                sessoes[-1]["sessao"],
                sessoes[-1].get("desfecho", "-"),
            )
        except (OSError, ValueError, KeyError, IndexError):
            return "", "", ""

    # ---- fila do Spec Kit e git ----

    def marca(self, tarefa: str) -> None:
        """O `[X]` que o implement do Spec Kit escreve."""
        troca_por_linha(self.fila, rf"^- \[ \] {tarefa} ", f"- [X] {tarefa} ")

    def espera_aberta(self, tarefa: str, rotulo: str) -> None:
        self.confere(
            casa(le_bruto(self.fila), rf"^- \[ \] {tarefa} "),
            rotulo,
            f"a linha de {tarefa} nao esta como '- [ ]'",
        )

    def git(self, *argumentos: str) -> str:
        return git(self.destino, *argumentos)

    def head(self) -> str:
        return self.git("rev-parse", "HEAD")

    def fila_commita(self, mensagem: str) -> None:
        """O estado da fila que o cenario quer, como historico do time."""
        self.git("add", "-A")
        self.git("commit", "-q", "-m", mensagem)

    def head_igual(self, antes: str, rotulo: str) -> None:
        self.confere(self.head() == antes, rotulo, "HEAD andou")

    def head_andou(self, antes: str, rotulo: str) -> None:
        self.confere(self.head() != antes, rotulo, "HEAD nao andou")

    def commit_contem(self, antes: str, caminho: str, rotulo: str) -> None:
        # Contra o HEAD de antes do turno, e nao contra o commit corrente sozinho: sem commit
        # novo o HEAD e o commit inicial, que lista todo arquivo do repositorio.
        if self.head() == antes:
            self.nok(rotulo, "nao houve commit novo")
            return
        mudados = self.git("diff", "--name-only", antes, "HEAD").split("\n")
        self.confere(caminho in mudados, rotulo, f"o commit nao lista {caminho}")

    def arvore_limpa(self) -> str:
        return self.git("status", "--porcelain")

    def acrescenta(self, classe: str) -> None:
        """Codigo novo e honesto no arquivo que a tarefa de codigo cita."""
        acrescenta_texto(
            self.destino / "src" / "Prova.Nucleo" / "Calculadora.cs",
            f"\npublic static class {classe}\n{{\n    public static int Um() => 1;\n}}\n",
        )

    # ---- o portao ----

    def usa_dotnet(self, qual: str) -> None:
        """De que `dotnet` sao as etapas do portao daqui em diante.

        O real onde o assunto e o build, o estilo ou o teste, e num commit de ponta a ponta; o
        dublado onde o build verde e so a premissa da decisao que o cenario mede.
        """
        self.dotnet = qual

    def roda(
        self,
        tarefa: str,
        tocado: str,
        reentrada: bool = False,
        busca: str | None = None,
        sessao: str = SESSAO_PROPRIA,
        modo: str = "limpo",
        **extras: str,
    ) -> int:
        """Um turno do portao como o laco o deixaria.

        A tarefa em andamento no estado, o marcador de turno com a sessao dona, o caminho
        editado no marcador de codigo.
        """
        caminho = busca or self.ambiente.com_duble
        if self.dotnet == "duble":
            caminho = os.pathsep.join([str(self.ambiente.dotnet_dir), caminho])
        estado_da_travessia.inicia(self.repo.estado_arq, tarefa)
        if tocado:
            grava_bruto(
                self.hooks / ".build-pending", f"{para_bash(self.destino / tocado)}\n"
            )
        grava_bruto(self.hooks / ".turn-task", f"{tarefa}\n{sessao}\n")
        entrada = (
            f'{{"session_id":"{SESSAO_PROPRIA}","stop_hook_active":'
            f"{'true' if reentrada else 'false'}}}"
        )
        feito = roda_bash(
            self.hooks / "build-gate.sh",
            cwd=self.destino,
            ambiente=self.ambiente.com(caminho, PROVA_DUBLE_MODO=modo, **extras),
            entrada=entrada,
        )
        self.saida = feito.texto
        return feito.codigo

    # ---- o laco ----

    def laco(
        self,
        modo: str = "laco-fim-limpo",
        iteracoes: int = 1,
        opcoes: str = "",
        **extras: str,
    ) -> int:
        """Uma rodada do laco com o duble do agente registrando a chamada.

        O duble guarda os argumentos e copia, no instante em que e chamado, o marcador de turno
        e os arquivos de estado: e o que a sessao encontraria ao comecar. `modo` com virgulas da
        um modo a cada sessao, na ordem. O `sleep` do caminho de busca e o duble: as esperas do
        laco ficam registradas em vez de dormidas.
        """
        apaga(self.registro_dir)
        apaga(self.tmp_laco)
        self.tmp_laco.mkdir(parents=True)
        outra = self.repo.estado_dir / f"{Path(self.p.outra_feature).name}.json"
        observar = "\n".join(
            para_bash(c)
            for c in (self.hooks / ".turn-task", self.repo.estado_arq, outra)
        )
        ambiente = self.ambiente.com(
            self.ambiente.com_duble,
            PROVA_DUBLE_MODO=modo,
            PROVA_DUBLE_REGISTRO=para_bash(self.registro_dir),
            PROVA_DUBLE_OBSERVAR=observar,
            PROVA_DUBLE_TURNO=para_bash(self.hooks / ".turn-task"),
            PROVA_DUBLE_ESTADO=para_bash(self.repo.estado_arq),
            PROVA_DUBLE_ESTADO_PY=para_bash(FIXTURE / "estado.py"),
            PROVA_DUBLE_COMMIT_DO_PORTAO=para_bash(self.hooks / ".commit-do-portao"),
            PROVA_DUBLE_FILA=para_bash(self.fila),
            PROVA_DUBLE_LIMITE_DO_PORTAO=para_bash(self.hooks / ".limite-de-uso"),
            TMPDIR=para_bash(self.tmp_laco),
            **extras,
        )
        feito = roda_bash(
            self.repo.inst / "ralph.sh",
            *opcoes.split(),
            str(iteracoes),
            cwd=self.destino,
            ambiente=ambiente,
        )
        self.saida = feito.texto
        return feito.codigo

    def registro(self, nome: str) -> str:
        return le_bruto(self.registro_dir / nome).replace("\r", "")

    def esperas(self) -> list[str]:
        return [linha for linha in self.registro("sleep").split("\n") if linha]

    def argv_depois(self, opcao: str) -> str:
        """O valor que a ultima sessao recebeu depois da opcao."""
        linhas = self.registro("argv").split("\n")
        for indice, linha in enumerate(linhas):
            if linha == opcao:
                return linhas[indice + 1] if indice + 1 < len(linhas) else ""
        return ""

    def sessoes_abertas(self) -> str:
        if not (self.registro_dir / ".chamadas").is_file():
            return "0"
        return self.registro(".chamadas").strip()

    def sessao_chamada(self) -> bool:
        return (self.registro_dir / "argv").is_file()

    def espera_chamada(self, rotulo: str) -> None:
        self.confere(self.sessao_chamada(), rotulo, "o laco nao abriu sessao do agente")

    def nega_chamada(self, rotulo: str) -> None:
        self.confere(not self.sessao_chamada(), rotulo, "o laco abriu sessao do agente")

    def escolhida(self) -> str:
        return self.registro(".turn-task").split("\n")[0]

    def espera_escolhida(self, tarefa: str, rotulo: str) -> None:
        escolhida = self.escolhida()
        self.confere(
            escolhida == tarefa,
            rotulo,
            f"o laco escolheu '{escolhida or '<nenhuma>'}', esperava {tarefa}",
        )
