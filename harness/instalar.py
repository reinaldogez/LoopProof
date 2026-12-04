"""Instala o harness num repositorio consumidor.

Uso, pela casca `instalar.sh`:
    uv run --no-project --quiet instalar.py <perfil> <caminho-do-repositorio>
    uv run --no-project --quiet instalar.py --do-repositorio <caminho-do-repositorio>
    uv run --no-project --quiet instalar.py --listar

O que a instalacao faz, e por que cada parte:
  * copia os ganchos, o laco, o perfil e a configuracao de sessao para `<repo>/.claude/harness/`;
  * copia os revisores para `<repo>/.claude/agents/`, que e onde o agente os acha pelo nome,
    com o modelo que o perfil declara para cada um;
  * monta o contrato do laco em `<repo>/.claude/harness/contrato.md`, juntando o contrato de
    metodo, identico em todo repositorio, ao contrato daquele repositorio;
  * instala o gancho nativo de pre-commit so quando o perfil liga a regra de nao-vazamento;
  * exclui do controle de versao, localmente, exatamente os arquivos que gravou.

O que ela nao faz e tao importante quanto: nao escreve no `CLAUDE.md` nem no
`.claude/settings.json`. Os dois sao do time, versionados, e lidos por toda sessao aberta no
repositorio. Contrato e ganchos chegam so as sessoes do laco, pela linha de comando que o
`ralph.sh` monta.

A exclusao e sempre local, nunca por arquivo de ignore rastreado: o time nao precisa saber que o
laco existe. E ela e por arquivo, e nao por diretorio: `.claude/` e `.specify/` guardam o que o
time versiona, e excluir o diretorio inteiro esconderia do `git status` o arquivo novo que
alguem do time criasse ali.

O criterio de aceite da portabilidade e que este instalador baste: instalar num repositorio
novo sem editar nenhum arquivo do harness. Se algum precisar de edicao, o que forcou a edicao
ainda e perfil disfarcado de metodo.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI / "hooks"))

import casca
import perfil as perfil_do_repositorio
import segredo

GANCHOS_EM_BASH = (
    "build-gate.sh",
    "lib-tasks.sh",
    "lib-profile.sh",
    "mark-build-pending.sh",
)
INICIO_DO_BLOCO = (
    "# >>> harness: arquivos gravados pelo instalador (reinstalar reescreve este bloco)"
)
FIM_DO_BLOCO = "# <<< harness"
# Versoes anteriores excluiam diretorios inteiros, soltos no arquivo. Os dois primeiros escondem
# o planejamento versionado e saem; quem os quiser de volta os declara no perfil.
LEGADO = re.compile(r"^(\.claude/|\.specify/|CLAUDE\.md|CLAUDE\.md\.anterior)$")
MARCA_DO_PRE_COMMIT = "guarda de nao-vazamento"
# A linha de modelo do cabecalho da definicao de agente, e so a primeira: o corpo pode citar
# `model:` num exemplo.
MODELO_DO_AGENTE = re.compile(r"^model: .*$", re.MULTILINE)
# O resumo de cada agente que o instalador escreveu, e onde fica a copia editada a mao que uma
# reinstalacao encontrou.
REGISTRO_DOS_AGENTES = "agentes-instalados.json"
AGENTES_EDITADOS = "agentes-editados"
# Onde o repositorio guarda o proprio perfil: versionado, para o time revisar e todos rodarem o
# mesmo, ou so dentro da instalacao, que ja fica fora do controle de versao.
PERFIL_VERSIONADO = Path(".loopproof")
PERFIL_LOCAL = Path(".claude") / "harness" / "perfil-local"
ARQUIVO_DO_PERFIL = "perfil.sh"
ARQUIVO_DO_CONTRATO = "contrato.md"
ARQUIVO_DOS_PRECEDENTES = "precedentes.md"
DO_REPOSITORIO = "--do-repositorio"
VERSAO_INSTALADA = "versao.json"

INSTRUCAO_GITLEAKS = """\
instalar: AVISO — gitleaks nao esta na instalacao nem no caminho de busca desta maquina.
instalar: o portao exige a varredura de segredo e e fail-closed: enquanto o binario
instalar: faltar na maquina que roda o laco, nenhum turno fecha com commit.
instalar: instale-o antes da primeira rodada —
instalar:   sem instalar  a janela (loopproof) baixa a versao conferida para .claude/harness/bin/
instalar:   macOS ....... brew install gitleaks
instalar:   Linux ....... pacote da distribuicao, ou o binario das releases
instalar:   Windows ..... winget install gitleaks   (ou scoop install gitleaks)
instalar:   releases .... https://github.com/gitleaks/gitleaks/releases
instalar: se este repositorio realmente nao deve exigi-lo, declare PERFIL_GITLEAKS=0
instalar: no perfil, com a razao escrita."""


class Recusa(Exception):
    """A instalacao para, com a mensagem dita a quem instala."""


@dataclass(frozen=True)
class Origens:
    """De onde vem o perfil, o contrato do repositorio e os precedentes.

    O repositorio de prova tem os seus, fora da arvore do harness; apontar para eles por
    variavel evita misturar perfil de teste com perfil de repositorio real.
    """

    perfis: Path
    contratos: Path

    @classmethod
    def do_ambiente(cls, ambiente: dict[str, str]) -> Origens:
        return cls(
            perfis=Path(
                casca.caminho_nativo(ambiente.get("HARNESS_PERFIS_DIR", ""))
                or AQUI / "perfis"
            ),
            contratos=Path(
                casca.caminho_nativo(ambiente.get("HARNESS_CONTRATOS_DIR", ""))
                or AQUI / "contratos"
            ),
        )

    def perfis_disponiveis(self) -> list[str]:
        return sorted(
            p.name.removesuffix(".perfil.sh") for p in self.perfis.glob("*.perfil.sh")
        )


@dataclass(frozen=True)
class OrigemDoPerfil:
    """Os tres arquivos que descrevem um repositorio ao harness: perfil, contrato e precedentes.

    Vem de uma pasta de perfis nomeados, como a do repositorio de prova, ou do proprio
    repositorio consumidor, que nao precisa de nada gravado no harness para ser instalado.
    """

    descricao: str
    perfil: Path
    contrato: Path
    precedentes: Path
    prefixo_das_skills: str | None = None

    @classmethod
    def nomeada(cls, nome: str, origens: Origens) -> OrigemDoPerfil:
        return cls(
            descricao=nome,
            perfil=origens.perfis / f"{nome}.perfil.sh",
            contrato=origens.contratos / f"contrato-{nome}.md",
            precedentes=origens.perfis / f"precedentes-{nome}.md",
            prefixo_das_skills=f"{nome}-",
        )

    @classmethod
    def na_pasta(cls, pasta: Path, descricao: str) -> OrigemDoPerfil:
        return cls(
            descricao=descricao,
            perfil=pasta / ARQUIVO_DO_PERFIL,
            contrato=pasta / ARQUIVO_DO_CONTRATO,
            precedentes=pasta / ARQUIVO_DOS_PRECEDENTES,
        )


def origem_do_repositorio(destino: Path) -> OrigemDoPerfil:
    """O perfil que o proprio repositorio traz: versionado ou so na instalacao, nunca os dois.

    Com os dois presentes, qual vale seria uma regra escondida, e quem edita um deles veria o
    laco seguir o outro sem aviso.
    """
    versionado = destino / PERFIL_VERSIONADO
    local = destino / PERFIL_LOCAL
    tem_versionado = (versionado / ARQUIVO_DO_PERFIL).is_file()
    tem_local = (local / ARQUIVO_DO_PERFIL).is_file()
    if tem_versionado and tem_local:
        raise Recusa(
            f"instalar: ha dois perfis neste repositorio, {PERFIL_VERSIONADO.as_posix()}/ "
            f"e {PERFIL_LOCAL.as_posix()}/ — apague o que nao vale."
        )
    if tem_versionado:
        return OrigemDoPerfil.na_pasta(versionado, f"{PERFIL_VERSIONADO.as_posix()}/")
    if tem_local:
        return OrigemDoPerfil.na_pasta(local, f"{PERFIL_LOCAL.as_posix()}/")
    raise Recusa(
        "instalar: este repositorio nao tem perfil — gere um pela janela (loopproof), ou grave "
        f"{ARQUIVO_DO_PERFIL}, {ARQUIVO_DO_CONTRATO} e {ARQUIVO_DOS_PRECEDENTES} em "
        f"{PERFIL_VERSIONADO.as_posix()}/ (versionado) ou em {PERFIL_LOCAL.as_posix()}/ "
        "(so nesta maquina)."
    )


def versao_do_harness() -> str:
    """A versao deste harness: a do `pyproject.toml` do clone, ou a do pacote instalado."""
    projeto = AQUI.parent / "pyproject.toml"
    if projeto.is_file():
        try:
            dados = tomllib.loads(projeto.read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError:
            dados = {}
        declarado = dados.get("project", {})
        if declarado.get("name") == "loopproof":
            return str(declarado.get("version", ""))
    try:
        return importlib.metadata.version("loopproof")
    except importlib.metadata.PackageNotFoundError:
        return ""


def _avisa(texto: str) -> None:
    print(texto, file=sys.stderr)


def _git(destino: Path, *argumentos: str) -> str:
    concluido = subprocess.run(
        ["git", "-C", str(destino), *argumentos], capture_output=True, check=False
    )
    return concluido.stdout.decode("utf-8", errors="replace").strip()


def _caminho_do_git(destino: Path, relativo: str) -> Path:
    caminho = Path(
        casca.caminho_nativo(_git(destino, "rev-parse", "--git-path", relativo))
    )
    return caminho if caminho.is_absolute() else destino / caminho


def _copia(origem: Path, destino: Path) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(origem, destino)


def _resumo(arquivo: Path) -> str:
    return hashlib.sha256(arquivo.read_bytes()).hexdigest()


def _executavel(arquivo: Path) -> None:
    arquivo.chmod(arquivo.stat().st_mode | 0o111)


@dataclass
class Instalacao:
    origem: OrigemDoPerfil
    destino: Path
    excluir: list[str] = field(
        default_factory=lambda: [".claude/harness/", ".claude/settings.local.json"]
    )

    @property
    def alvo(self) -> Path:
        return self.destino / ".claude" / "harness"

    @property
    def perfil_de_origem(self) -> Path:
        return self.origem.perfil

    @property
    def contrato_de_origem(self) -> Path:
        return self.origem.contrato

    @property
    def precedentes_de_origem(self) -> Path:
        return self.origem.precedentes

    def confere(self) -> None:
        if not self.perfil_de_origem.is_file():
            raise Recusa(f"instalar: perfil desconhecido: {self.origem.descricao}")
        if not self.contrato_de_origem.is_file():
            raise Recusa(
                f"instalar: falta o contrato do repositorio: {self.contrato_de_origem}"
            )
        if not (self.destino / ".git").is_dir():
            raise Recusa(
                f"instalar: {self.destino} nao e a raiz de um repositorio git."
            )
        # A instalacao antiga, direto em `.claude/`, registrou o portao no `settings.json` e
        # escreveu o contrato no `CLAUDE.md`: instalar por cima deixaria o portao rodando duas
        # vezes em cada sessao do laco e uma vez em toda conversa do time. Os arquivos dela nao
        # sao apagados daqui, porque dois deles podem ser do time.
        antiga = self.destino / ".claude"
        if (antiga / "hooks" / "build-gate.sh").is_file() or (
            antiga / "ralph.sh"
        ).is_file():
            raise Recusa(
                "instalar: ha uma instalacao antiga do harness direto em .claude/ — remova-a antes:\n"
                "  .claude/hooks/, .claude/ralph.sh, .claude/perfil.sh, .claude/precedentes.md e\n"
                "  .claude/ralph-como-achar-a-conversa.md;\n"
                "  o .claude/settings.json, se foi o harness que o criou (git checkout dele, se e do time);\n"
                "  o CLAUDE.md, se foi o harness que o criou (o original pode estar em CLAUDE.md.anterior)."
            )

    def copia_o_harness(self) -> None:
        ganchos = self.alvo / "hooks"
        ganchos.mkdir(parents=True, exist_ok=True)
        # O gancho de pre-commit nao vai para ca: quando o perfil o pede, ele vai para o
        # diretorio de ganchos do controle de versao.
        for nome in GANCHOS_EM_BASH:
            _copia(AQUI / "hooks" / nome, ganchos / nome)
            _executavel(ganchos / nome)
        # Os modulos Python vao todos, ao lado da casca que os chama: eles se importam pelo
        # diretorio em que estao.
        for modulo in sorted((AQUI / "hooks").glob("*.py")):
            _copia(modulo, ganchos / modulo.name)
        _copia(AQUI / "ralph.sh", self.alvo / "ralph.sh")
        _executavel(self.alvo / "ralph.sh")
        # A tela de quem opera vai junto, para ser aberta de dentro do repositorio consumidor.
        # O PySide6 que ela declara nao e instalado aqui: o `uv` o resolve na primeira abertura.
        _copia(AQUI / "tela.py", self.alvo / "tela.py")
        for modulo in sorted((AQUI / "operacao").glob("*.py")):
            _copia(modulo, self.alvo / "operacao" / modulo.name)
        icone = AQUI / "operacao" / "icone.svg"
        if icone.is_file():
            _copia(icone, self.alvo / "operacao" / icone.name)
        _copia(
            AQUI / "ralph-como-achar-a-conversa.md",
            self.alvo / "ralph-como-achar-a-conversa.md",
        )
        # Os ganchos e a recusa de `git commit` das sessoes do laco: o `ralph.sh` a passa por
        # `--settings`, e ela se soma a do projeto so nas sessoes que ele abre.
        _copia(AQUI / "settings.json", self.alvo / "settings.json")
        # A mesma recusa sem os ganchos, para o perfil que escolhe rodar so o laco.
        _copia(AQUI / "settings-so-laco.json", self.alvo / "settings-so-laco.json")
        # O perfil instalado e copia do declarado, mais as escolhas que quem opera gravou pela
        # tela. Reinstalar traz o declarado de novo e conserva as escolhas: elas sao da maquina
        # que roda o laco, e perde-las em silencio trocaria o modelo de uma rodada sem aviso.
        instalado = self.alvo / "perfil.sh"
        anteriores = (
            perfil_do_repositorio.escolhas(instalado.read_text(encoding="utf-8"))
            if instalado.is_file()
            else {}
        )
        _copia(self.perfil_de_origem, instalado)
        if anteriores:
            perfil_do_repositorio.grava_escolhas(instalado, anteriores)
        if self.precedentes_de_origem.is_file():
            _copia(self.precedentes_de_origem, self.alvo / "precedentes.md")
        else:
            _avisa(
                f"instalar: aviso — nao ha arquivo de precedentes para {self.origem.descricao}; "
                "o revisor rodara sem."
            )

    def copia_as_skills(self, skills: Path = AQUI / "skills") -> None:
        """As skills de referencia do perfil, quando existirem.

        O destino e removido antes de copiar: copiar um diretorio por cima de um de mesmo nome
        aninharia a origem dentro dele, e a copia de fora — a que o agente le — envelheceria
        para sempre enquanto a de dentro recebe o texto novo.
        """
        prefixo = self.origem.prefixo_das_skills
        if prefixo is None or not skills.is_dir():
            return
        for skill in sorted(skills.iterdir()):
            if not skill.is_dir() or not skill.name.startswith(prefixo):
                continue
            destino = self.destino / ".claude" / "skills" / skill.name
            if destino.exists():
                shutil.rmtree(destino)
            shutil.copytree(skill, destino)
            self.excluir.append(f".claude/skills/{skill.name}/")

    def monta_o_contrato(self) -> None:
        """Metodo + repositorio. O `CLAUDE.md` do time, se houver, continua lido como sempre."""
        metodo = (AQUI / "contratos" / "contrato-metodo.md").read_bytes()
        repositorio = self.contrato_de_origem.read_bytes()
        (self.alvo / "contrato.md").write_bytes(metodo + b"\n\n---\n\n" + repositorio)

    def instala_o_pre_commit(self, perfil: perfil_do_repositorio.Perfil) -> None:
        """So com a regra de nao-vazamento ligada, e nunca por cima de gancho alheio nem num
        diretorio de ganchos configurado pelo repositorio, que costuma ser versionado."""
        if not perfil.nao_vazamento:
            return
        if _git(self.destino, "config", "--get", "core.hooksPath"):
            raise Recusa(
                "instalar: o repositorio aponta core.hooksPath; o gancho de nao-vazamento nao "
                "foi instalado.\n"
                "instalar: encadeie harness/hooks/pre-commit-nao-vazamento.sh no pre-commit de la."
            )
        gancho = _caminho_do_git(self.destino, "hooks") / "pre-commit"
        if gancho.is_file() and MARCA_DO_PRE_COMMIT not in gancho.read_text(
            encoding="utf-8", errors="replace"
        ):
            raise Recusa(
                "instalar: ja existe um gancho de pre-commit que nao e do harness — nao foi "
                "sobrescrito.\n"
                "instalar: encadeie harness/hooks/pre-commit-nao-vazamento.sh nele, ou desligue "
                "a regra no perfil."
            )
        _copia(AQUI / "hooks" / "pre-commit-nao-vazamento.sh", gancho)
        _executavel(gancho)

    def exclui_localmente(self, perfil: perfil_do_repositorio.Perfil) -> None:
        """Um bloco proprio no `info/exclude`, reescrito inteiro a cada instalacao.

        Reescrever, e nao so acrescentar, e o que deixa a exclusao acompanhar o que o instalador
        grava: o arquivo que ele deixou de gravar sai da exclusao em vez de ficar escondido para
        sempre. Fora do bloco nada e tocado, alem das linhas de instalacao antiga.
        """
        exclude = _caminho_do_git(self.destino, "info/exclude")
        exclude.parent.mkdir(parents=True, exist_ok=True)
        linhas = (
            exclude.read_text(encoding="utf-8").splitlines()
            if exclude.is_file()
            else []
        )
        legadas = [linha for linha in linhas if LEGADO.match(linha)]
        if legadas:
            _avisa(
                "instalar: removidas da exclusao local as linhas de instalacao antiga: "
                + " ".join(legadas)
                + " "
            )
        restante: list[str] = []
        dentro = False
        for linha in linhas:
            if linha == INICIO_DO_BLOCO:
                dentro = True
            elif linha == FIM_DO_BLOCO:
                dentro = False
            elif not dentro and not LEGADO.match(linha):
                restante.append(linha)
        bloco = list(dict.fromkeys([*self.excluir, *(e for e in perfil.excluir if e)]))
        novo = [*restante, INICIO_DO_BLOCO, *bloco, FIM_DO_BLOCO]
        temporario = exclude.with_name(exclude.name + ".novo")
        temporario.write_text("\n".join(novo) + "\n", encoding="utf-8", newline="\n")
        temporario.replace(exclude)

    def confere_os_revisores(self, perfil: perfil_do_repositorio.Perfil) -> None:
        """Todo revisor que o perfil nomeia tem definicao: a do harness ou uma do time.

        O portao nao commita sem o veredito de todos; um nome errado faria cada tarefa parar
        por um motivo que nao e do codigo, e e aqui que ele ainda e barato de corrigir.
        """
        conhecidos = {agente.stem for agente in (AQUI / "agents").glob("*.md")}
        conhecidos |= {
            agente.stem for agente in (self.destino / ".claude" / "agents").glob("*.md")
        }
        faltam = [
            nome for nome in perfil.revisores_da_passada() if nome not in conhecidos
        ]
        if faltam:
            raise Recusa(
                f"instalar: PERFIL_REVISORES nomeia revisor sem definicao: {' '.join(faltam)}"
                f" (conhecidos: {' '.join(sorted(conhecidos))})"
            )

    def instala_os_agentes(self, perfil: perfil_do_repositorio.Perfil) -> None:
        """As definicoes de agente do harness, com o `model:` que o perfil declara.

        Vao todas, e nao so as que o perfil invoca: definicao instalada e nao usada nao custa
        nada, e definicao ausente que o perfil nomeia deixaria todo commit de tarefa sem o
        veredito daquele revisor. Ficam fora de `.claude/harness/` porque o agente so acha
        subagente pelo nome em `.claude/agents/`, e sao excluidas uma a uma: o diretorio pode
        guardar agentes do time.

        O modelo vale para o revisor que alguem do time chama a mao; o portao passa o dele na
        linha de comando. Sem isto, o veredito manual rodaria num modelo e o do portao em outro.

        A copia que o harness instalou e editada a mao nao e sobrescrita em silencio: o
        resumo do que foi instalado fica registrado, e o arquivo que nao bate com ele e guardado
        antes, com um aviso. O revisor proprio do time e um agente com outro nome.
        """
        registro_arquivo = self.alvo / REGISTRO_DOS_AGENTES
        registro: dict[str, str] = (
            json.loads(registro_arquivo.read_text(encoding="utf-8"))
            if registro_arquivo.is_file()
            else {}
        )
        modelos = perfil.modelos_dos_agentes()
        instalados: dict[str, str] = {}
        for origem in sorted((AQUI / "agents").glob("*.md")):
            texto = origem.read_text(encoding="utf-8")
            if modelos.get(origem.stem):
                texto = MODELO_DO_AGENTE.sub(
                    f"model: {modelos[origem.stem]}", texto, count=1
                )
            destino = self.destino / ".claude" / "agents" / origem.name
            if destino.is_file():
                self._guarda_se_editado(destino, texto, registro.get(origem.name))
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_text(texto, encoding="utf-8", newline="\n")
            instalados[origem.name] = _resumo(destino)
            self.excluir.append(f".claude/agents/{origem.name}")
        registro_arquivo.write_text(
            json.dumps(instalados, indent=2) + "\n", encoding="utf-8", newline="\n"
        )

    def _guarda_se_editado(
        self, destino: Path, novo: str, instalado: str | None
    ) -> None:
        atual = destino.read_text(encoding="utf-8")
        if atual == novo or _resumo(destino) == instalado:
            return
        carimbo = datetime.now().strftime("%Y%m%d-%H%M%S")
        guardado = self.alvo / AGENTES_EDITADOS / f"{destino.stem}-{carimbo}.md"
        _copia(destino, guardado)
        _avisa(
            f"instalar: aviso — {destino.name} foi editado depois da instalacao; a versao "
            f"editada ficou em {guardado.relative_to(self.destino).as_posix()}.\n"
            "instalar: o revisor proprio do time e um agente com outro nome em .claude/agents/, "
            "apontado em PERFIL_REVISORES; a copia do harness volta a cada instalacao."
        )

    def executa(self) -> None:
        self.confere()
        perfil = perfil_do_repositorio.carrega(self.perfil_de_origem)
        self.confere_os_revisores(perfil)
        self.copia_o_harness()
        self.instala_os_agentes(perfil_do_repositorio.carrega(self.alvo / "perfil.sh"))
        self.copia_as_skills()
        self.monta_o_contrato()
        self.instala_o_pre_commit(perfil)
        self.exclui_localmente(perfil)
        self.registra_a_versao()

    def registra_a_versao(self) -> None:
        """Qual harness esta instalado, para a janela mostrar a versao instalada e a oferecida."""
        (self.alvo / VERSAO_INSTALADA).write_text(
            json.dumps({"versao": versao_do_harness()}) + "\n",
            encoding="utf-8",
            newline="\n",
        )


def _lista(origens: Origens) -> str:
    return "Perfis disponiveis:\n" + "".join(
        f"  {nome}\n" for nome in origens.perfis_disponiveis()
    )


def _instalacao(origem: str, repositorio: str, origens: Origens) -> Instalacao:
    destino = Path(casca.caminho_nativo(repositorio))
    if origem == DO_REPOSITORIO:
        return Instalacao(origem_do_repositorio(destino), destino)
    return Instalacao(OrigemDoPerfil.nomeada(origem, origens), destino)


def main(argv: list[str]) -> int:
    origens = Origens.do_ambiente(dict(os.environ))
    if argv == ["--listar"]:
        print(_lista(origens), end="")
        return 0
    if len(argv) != 2 or not all(argv):
        _avisa("uso: instalar.sh <perfil> <caminho-do-repositorio>")
        _avisa(f"     instalar.sh {DO_REPOSITORIO} <caminho-do-repositorio>")
        _avisa(_lista(origens).rstrip("\n"))
        return 1
    try:
        instalacao = _instalacao(argv[0], argv[1], origens)
        instalacao.executa()
    except Recusa as recusa:
        _avisa(str(recusa))
        if str(recusa).startswith("instalar: perfil desconhecido"):
            _avisa(_lista(origens).rstrip("\n"))
        return 1
    except perfil_do_repositorio.PerfilInvalido as erro:
        _avisa(f"instalar: {erro}")
        return 1
    print(f"instalar: perfil {instalacao.origem.descricao} instalado em {argv[1]}")
    print("instalar: escrito e excluido do git so nesta copia (.git/info/exclude):")
    for excluido in dict.fromkeys(instalacao.excluir):
        print(f"instalar:   {excluido}")
    # A conferencia do HEAD so tem objeto com a regra de nao-vazamento ligada, que e desligada
    # em todo consumidor Spec Kit; e rodado pelo pacote, o caminho do script e o do cache.
    if perfil_do_repositorio.carrega(instalacao.alvo / "perfil.sh").nao_vazamento:
        print(
            "instalar: verifique o HEAD antes da primeira rodada — "
            f"{(AQUI / 'verificar-nao-vazamento.sh').as_posix()} {argv[1]}"
        )
    # Dependencia de ambiente, verificada por ultimo e sem abortar: a instalacao nao tem
    # desfazer, e a pergunta que importa e se o binario existe na maquina onde o portao vai
    # rodar, que pode ser outra. Quem cobra e o portao, a cada turno, e ele e fail-closed.
    if segredo.binario(instalacao.destino) is None:
        _avisa(INSTRUCAO_GITLEAKS)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
