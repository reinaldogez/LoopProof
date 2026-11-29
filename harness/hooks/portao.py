"""Stop — portao de fim de turno: build, estilo, teste, revisao e commit por tarefa.

Uso, pela casca `build-gate.sh`, com a carga do gancho na entrada padrao:
    uv run --no-project --quiet portao.py --ganchos <dir>

Sai com 0 para liberar o turno, com 1 para falha de ambiente — restore, DNS, contentor,
instalacao — que nao e culpa do agente, e com 2 para reter o turno ate o agente corrigir.

Ao fim do turno, nesta ordem:
  * reentrancia da revisao, ou sessao declarada conversacional → libera sem rodar.
  * marcador de outra sessao                  → libera e avisa, sem apagar nada.
  * nenhum marcador                           → sai em silencio.
  * marcador sem solution no repositorio      → remove o marcador de codigo e sai.
  * turno sem nada a preparar                 → conta tentativa sem executar etapa nenhuma.
  * marcador com solution                     → as etapas do perfil, as suites selecionadas,
                                                 e, com tarefa de laco, fechamento, procedencia,
                                                 segredo, revisao e commit.

Dois marcadores governam o turno. `.build-pending` lista os caminhos de codigo editados e
dirige a selecao de teste. `.turn-task` guarda a tarefa e a sessao, e dirige o fechamento e o
commit. Um turno pode ter um sem o outro: tarefa que so produz infraestrutura declarada nao
deixa caminho de codigo, mas ainda precisa fechar e commitar.

O portao so exerce autoridade sobre o turno que a sessao corrente reivindica. Diante de
marcador alheio ele libera e avisa, e nunca apaga o que nao e seu: prender uma conversa que nao
pediu nada e pior que soltar um turno sem commit, porque o turno sem commit deixa o trabalho
integro na arvore e diz por que.

Erro real de codigo nunca e mascarado como ambiente: marcador de compilador e de framework de
teste forcam o veredito "codigo". Estados intermediarios quebrados durante o turno sao
permitidos; o agente so nao encerra um turno que tocou codigo com o portao vermelho.
"""

from __future__ import annotations

import argparse
import io
import os
import re
import signal
import subprocess
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import arvore
import carga
import casca
import estado as estado_do_laco
import mensagem as mensagem_do_commit
import perfil as perfil_do_repositorio
import procedencia
import revisao
import segredo
import turno
from casca import caminho_nativo
from feature import FeatureNaoApontada
from fila import Contexto
from tarefas import ForaDoTemplate, desmarca, mudancas_fora_da_tarefa
from vermelho import vermelho_esperado

LIBERA = 0
AMBIENTE = 1
RETEM = 2

CODIGO = "code"
INFRA = "infra"

MARCADOR_DE_CODIGO = ".build-pending"
REENTRADAS = ".stop-reentradas"
LEMBRETE_DO_X = ".lembrete-do-x"
COMMIT_DO_PORTAO = ".commit-do-portao"
# O `git` do commit roda pelo `bash`, com o caminho de busca e as variaveis dos comandos do
# portao, e os argumentos vem inteiros das regras de commit do perfil.
COMMIT_PELO_BASH = 'exec git "$@"\n'

ERRO_DE_COMPILACAO = re.compile(r"error CS[0-9]")
ASSERCAO = re.compile(r"Assert\.|Xunit\.Sdk")
# Os padroes de contentor cobrem as duas frases: a do cliente de linha de comando em sistema
# Unix e a da biblioteca de contentores sobre canal nomeado no Windows.
AMBIENTE_QUEBRADO = re.compile(
    r"NU1301|NU1101|No such host is known|Temporary failure in name resolution"
    r"|Name or service not known|Cannot connect to the Docker daemon"
    r"|Is the docker daemon running|error during connect|Timed out waiting for container"
    r"|container .* (timed out|timeout)|DockerUnavailableException"
    r"|Docker is either not running|Failed to connect to Docker endpoint|docker_engine",
    re.IGNORECASE,
)
RESUMO_DA_FALHA = re.compile(r"error CS[0-9]|Assert\.|Failed!  -|\[FAIL\]")
REFERENCIA_DE_PROJETO = re.compile(r'<ProjectReference[^>]*Include="([^"]+)"')


class Saida(Exception):
    def __init__(self, codigo: int) -> None:
        super().__init__(codigo)
        self.codigo = codigo


def _diz(texto: str) -> None:
    print(f"build-gate: {texto}", file=sys.stderr)


def _despeja(texto: str) -> None:
    print(texto, file=sys.stderr)


def classifica_falha(saida: str) -> str:
    """`infra` ou `code`. Erro real de codigo — compilacao ou assercao — sempre vence.

    Os banners que qualquer teste vermelho imprime ficam de fora do teste de codigo de
    proposito: inclui-los tornava o ramo de ambiente inalcancavel para falha de teste e
    classificava banco local ausente como culpa do agente. O que distingue assercao real e o
    marcador do framework, nao o banner.
    """
    if ERRO_DE_COMPILACAO.search(saida) or ASSERCAO.search(saida):
        return CODIGO
    if AMBIENTE_QUEBRADO.search(saida):
        return INFRA
    return CODIGO


def resumo_da_falha(etapa: str, saida: str) -> str:
    for linha in saida.splitlines():
        if RESUMO_DA_FALHA.search(linha):
            return linha
    return f"{etapa} falhou repetidamente"


def canonico(caminho: str | Path) -> Path:
    """Normaliza separador e resolve `.` e `..` sem tocar no disco."""
    return Path(os.path.normpath(caminho_nativo(str(caminho))))


def acha_alvo(raiz: Path, alvo_declarado: str) -> Path | None:
    """A solution ou o projeto que o portao compila.

    Sem declaracao, procura entre os arquivos rastreados e depois no disco, caso o scaffold
    ainda nao esteja commitado; as duas passadas procuram solution antes de projeto isolado,
    porque construir o `.csproj` de uma subpasta sozinho deixaria o resto sem verificacao.
    """
    if alvo_declarado and (raiz / alvo_declarado).exists():
        return raiz / alvo_declarado
    rastreados = _git_linhas(raiz, "ls-files")
    for padrao in (r"\.(slnx|sln)$", r"\.csproj$"):
        achado = next((r for r in rastreados if re.search(padrao, r)), None)
        if achado:
            return raiz / achado
    for sufixos in ((".slnx", ".sln"), (".csproj",)):
        for candidato in sorted(raiz.rglob("*")):
            if (
                candidato.suffix in sufixos
                and candidato.is_file()
                and ".claude" not in candidato.relative_to(raiz).parts
            ):
                return candidato
    return None


def projetos_afetados(raiz: Path, editados: Iterable[str]) -> tuple[list[Path], bool]:
    """Os projetos que os caminhos editados tocam, e se algum caminho nao resolveu.

    Cada caminho sobe ate a raiz e toma o nivel de diretorio mais proximo que tenha algum
    `.csproj`. Caminho relativo e ancorado na raiz: sem isso o caminho afetado e o caminho da
    suite ficam em sistemas de coordenadas diferentes e a selecao por referencia nunca casa.
    """
    afetados: list[Path] = []
    desconhecido = False
    raiz_canonica = canonico(raiz)
    for bruto in editados:
        if not bruto.strip():
            continue
        caminho = Path(caminho_nativo(bruto.strip()))
        if not caminho.is_absolute():
            caminho = raiz / caminho
        diretorio = canonico(caminho).parent
        achou = False
        while True:
            projetos = sorted(diretorio.glob("*.csproj")) if diretorio.is_dir() else []
            for projeto in projetos:
                achou = True
                if canonico(projeto) not in afetados:
                    afetados.append(canonico(projeto))
            if achou or diretorio == raiz_canonica or diretorio.parent == diretorio:
                break
            diretorio = diretorio.parent
        desconhecido = desconhecido or not achou
    return afetados, desconhecido


def referencias_diretas(projeto: Path) -> list[Path]:
    try:
        texto = projeto.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    return [
        canonico(projeto.parent / inc) for inc in REFERENCIA_DE_PROJETO.findall(texto)
    ]


def fecho_de_referencias(projeto: Path) -> set[Path]:
    """O fecho transitivo de referencias do projeto, inclusive ele proprio.

    Uma suite de integracao costuma referenciar so o projeto de entrada; sem o fecho, editar o
    dominio nao selecionaria essa suite.
    """
    vistos: set[Path] = set()
    fila = [canonico(projeto)]
    while fila:
        atual = fila.pop(0)
        if atual in vistos:
            continue
        vistos.add(atual)
        if atual.is_file():
            fila.extend(referencias_diretas(atual))
    return vistos


def suites_a_rodar(
    declaradas: Sequence[Path],
    afetados: Sequence[Path],
    desconhecido: bool,
    modo: str,
) -> tuple[list[Path], bool]:
    """As suites que rodam, e se a selecao caiu para todas por nenhuma alcancar o afetado."""
    if desconhecido or not afetados or modo == "todas":
        return list(declaradas), False
    alvos = [s for s in declaradas if fecho_de_referencias(s) & set(afetados)]
    if not alvos:
        # O caso legitimo, projeto realmente sem cobertura, e indistinguivel de erro de
        # declaracao, e o desfecho seguro entre os dois e rodar tudo.
        return list(declaradas), True
    return alvos, False


def _git_linhas(raiz: Path, *argumentos: str) -> list[str]:
    concluido = subprocess.run(
        ["git", "-C", str(raiz), *argumentos], capture_output=True, check=False
    )
    texto = concluido.stdout.decode("utf-8", errors="replace").replace("\r\n", "\n")
    return [linha for linha in texto.splitlines() if linha]


def raiz_do_repositorio(reserva: Path) -> Path:
    concluido = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"], capture_output=True, check=False
    )
    texto = concluido.stdout.decode("utf-8", errors="replace").strip()
    return Path(texto) if concluido.returncode == 0 and texto else reserva


@dataclass
class Portao:
    """Um turno sob o portao: o que ele sabe e o que decide."""

    ganchos: Path
    perfil: perfil_do_repositorio.Perfil
    entrada: carga.Carga
    raiz: Path = Path()
    contexto: Contexto | None = None
    tarefa: str = ""
    de_laco: bool = False
    proprio: bool = True
    afetados: list[Path] = field(default_factory=list)
    desconhecido: bool = False
    comandos: dict[str, str] = field(default_factory=dict)

    @property
    def marcador_de_codigo(self) -> Path:
        return self.ganchos / MARCADOR_DE_CODIGO

    @property
    def marcador_de_turno(self) -> Path:
        return self.ganchos / turno.NOME

    @property
    def reentradas(self) -> Path:
        return self.ganchos / REENTRADAS

    @property
    def lembrete_do_x(self) -> Path:
        return self.ganchos / LEMBRETE_DO_X

    # ---- limpeza --------------------------------------------------------------------------

    def zera_orcamento_do_turno(self) -> None:
        """O contador de reverificacoes e o lembrete do `[X]` valem so para o turno corrente."""
        self.reentradas.unlink(missing_ok=True)
        self.lembrete_do_x.unlink(missing_ok=True)

    def limpa_marcadores(self) -> None:
        """Apaga o que pertence a este turno, e so isso.

        `.stop-reentradas` e `.lembrete-do-x` sao o orcamento deste processo e somem sempre; os
        outros dois sao do turno registrado. A sessao que estourasse o proprio teto de
        reentradas se libertaria destruindo o marcador de outra, e com ele a selecao de escopo e
        a contagem de tentativas da tarefa que aquela outra estava executando.
        """
        self.zera_orcamento_do_turno()
        if self.proprio:
            self.marcador_de_codigo.unlink(missing_ok=True)
            self.marcador_de_turno.unlink(missing_ok=True)

    def limpa_codigo(self) -> None:
        """Apaga so o marcador de codigo, e so se for deste turno, largando o de turno de
        proposito para o proximo `Stop` reencontrar a tarefa a fechar."""
        self.zera_orcamento_do_turno()
        if self.proprio:
            self.marcador_de_codigo.unlink(missing_ok=True)

    # ---- fila -----------------------------------------------------------------------------

    def _fila(self) -> Contexto:
        assert self.contexto is not None
        return self.contexto

    def estado_da_tarefa(self) -> str:
        tarefa = self._fila().fila().tarefa(self.tarefa)
        if tarefa is not None and tarefa.marcada:
            return estado_do_laco.CONCLUIDA
        return self._fila().estado.estado_de(self.tarefa) or "pendente"

    def devolve_tarefa(self) -> None:
        """A linha da tarefa volta para `[ ]`: o `[X]` so vale junto do commit."""
        arquivo = self._fila().feature.tasks
        with arquivo.open(encoding="utf-8", newline="") as entrada:
            texto = entrada.read()
        with arquivo.open("w", encoding="utf-8", newline="") as saida:
            saida.write(desmarca(texto, self.tarefa))
        self._fila().estado.grava(self.tarefa, estado=estado_do_laco.EM_ANDAMENTO)

    def reter_ou_bloquear(self, resumo: str) -> None:
        """Caminho unico de reprovacao com veredito de codigo.

        Build, estilo, teste, procedencia, segredo, revisao e commit recusado passam todos por
        aqui: um so lugar sabe o que a enesima falha significa.
        """
        if not self.de_laco:
            raise Saida(RETEM)
        teto = self.perfil.tentativas_teto
        if self._fila().estado.registra_tentativa(self.tarefa, resumo, teto):
            _diz(
                f"{self.tarefa} atingiu {teto} tentativas — marcada como bloqueada; "
                "liberando o turno."
            )
            self.limpa_marcadores()
            raise Saida(LIBERA)
        tentativas = self._fila().estado.tentativas_de(self.tarefa)
        _diz(f"{self.tarefa} tentativa {tentativas}/{teto}.")
        raise Saida(RETEM)

    def reprova(self, etapa: str, saida: str) -> None:
        if classifica_falha(saida) == INFRA:
            _diz(
                f"{etapa} FALHOU — INFRAESTRUTURA (não é código): restore/DNS/Docker/timeout."
            )
            _diz(
                "liberando o turno (exit 1) e largando o marcador; não é culpa do agente."
            )
            _despeja(saida)
            self.limpa_codigo()
            raise Saida(AMBIENTE)
        _diz(f"{etapa} FALHOU — turno retido até ficar verde.")
        _despeja(saida)
        self.reter_ou_bloquear(resumo_da_falha(etapa, saida))

    # ---- guardas --------------------------------------------------------------------------

    def guardas(self, ambiente: dict[str, str]) -> None:
        # A revisao invoca outro agente no mesmo diretorio, e a invocacao aninhada que
        # carregasse este gancho reentraria aqui ao terminar: cada nivel refaria portao e
        # revisao, sem fundo. Sai sem tocar nos marcadores: quem os consome e o portao de fora.
        if ambiente.get("RALPH_IN_REVIEW") == "1":
            _diz("invocacao aninhada pela revisao — liberando sem reexecutar o portao.")
            raise Saida(LIBERA)
        # Valvula declarada para a sessao reconhecidamente conversacional, que editou codigo e
        # ainda assim nao quer o portao.
        if ambiente.get("RALPH_SEM_PORTAO"):
            _diz(
                "RALPH_SEM_PORTAO declarado — sessao conversacional, liberando sem portao."
            )
            raise Saida(LIBERA)

        self.proprio = turno.e_meu(self.marcador_de_turno, self.entrada.sessao)
        if not self.proprio:
            registrado = turno.le(self.marcador_de_turno)
            dono = registrado.sessao if registrado else ""
            _diz(f"o marcador de turno e da sessao {dono},")
            _diz(
                f"e esta e a sessao {self.entrada.sessao or '<sem id>'} "
                "— liberando sem rodar o portao."
            )
            _diz("nada foi apagado; o turno da outra sessao continua intacto.")
            _diz("para adotar o turno, regrave o marcador com o id desta sessao em")
            _diz(
                f"{self.marcador_de_turno.as_posix()} "
                "(tarefa na primeira linha, sessao na segunda)."
            )
            self.zera_orcamento_do_turno()
            raise Saida(LIBERA)

        # A segunda parada do mesmo turno reverifica, em vez de liberar sem rodar nada: sem
        # isso a primeira reprovacao encerrava a rodada, a correcao nunca era verificada e o
        # teto de tentativas ficava inalcancavel. O que impede o laco dentro do turno e um teto
        # proprio de reentradas.
        if self.entrada.reentrada:
            vezes = 1 + _inteiro_do_arquivo(self.reentradas)
            self.reentradas.write_text(str(vezes), encoding="utf-8")
            if vezes > self.perfil.reentrada_teto:
                _diz(
                    f"{vezes} reverificacoes no mesmo turno — teto atingido, liberando."
                )
                _diz("nada foi commitado; a tarefa continua como esta na fila.")
                self.limpa_marcadores()
                raise Saida(LIBERA)
            _diz(f"segunda parada do turno — reverificando o portao ({vezes}).")
            _diz(
                "marcadores na reverificacao — "
                f".build-pending: {_presenca(self.marcador_de_codigo)}, "
                f".turn-task: {_presenca(self.marcador_de_turno)}."
            )
        else:
            # O contador e do turno, e o unico lugar que sabe que um turno comecou e este.
            self.zera_orcamento_do_turno()

        if not self.marcador_de_codigo.exists() and not self.marcador_de_turno.exists():
            self.zera_orcamento_do_turno()
            raise Saida(LIBERA)

    def le_fila(self) -> None:
        """A camada de fila: sem fila o portao age so como portao, sem tentativa nem commit."""
        try:
            self.contexto = Contexto(
                self.raiz, list(self.perfil.manual), self.perfil.tentativas_teto
            )
        except FeatureNaoApontada:
            self.contexto = None
            return
        # Fila fora do template com turno de tarefa registrado: fechar ou commitar a partir de
        # uma leitura chutada e pior que parar.
        if self.marcador_de_turno.exists():
            try:
                self.contexto.fila()
            except ForaDoTemplate as erro:
                _diz(f"o tasks.md da feature nao pode ser lido — {erro.args[0]}")
                _diz("turno retido; corrija o tasks.md para o formato do Spec Kit.")
                raise Saida(RETEM) from erro
        registrado = turno.le(self.marcador_de_turno)
        self.tarefa = registrado.tarefa if registrado else ""
        # A camada de fila so age sobre tarefa de laco; tarefa manual deixa o portao inerte.
        self.de_laco = bool(self.tarefa) and self.tarefa not in self.contexto.manuais

    # ---- etapas ---------------------------------------------------------------------------

    def nada_a_preparar(self) -> bool:
        return not arvore.sujeira(self.raiz, self.perfil.ignoravel)

    def resolve_afetados(self) -> None:
        editados: list[str] = []
        if self.marcador_de_codigo.exists():
            editados = self.marcador_de_codigo.read_text(
                encoding="utf-8", errors="replace"
            ).splitlines()
        else:
            self.desconhecido = True
        self.afetados, nao_resolveu = projetos_afetados(self.raiz, editados)
        self.desconhecido = self.desconhecido or nao_resolveu
        if self.desconhecido or not self.afetados:
            _diz("escopo afetado DESCONHECIDO — as suites declaradas rodam todas.")
        else:
            _diz("projetos afetados:")
            for projeto in self.afetados:
                _despeja(f"  {projeto.as_posix()}")

    def roda_etapas(self, alvo: Path) -> None:
        """As etapas do perfil, na ordem, parando na primeira vermelha.

        Daqui em diante os comandos recebem as variaveis de `PERFIL_ENV`: elas servem, por
        exemplo, para desligar um gancho de pre-commit do repositorio enquanto o laco roda, e
        o commit do portao tambem as recebe. As etapas sao variavel de repositorio: um repositorio que usa um formatador de terceiros no
        gancho de pre-commit precisa dele aqui tambem, senao o portao fecha verde e o commit
        falha depois, com uma causa que o portao nao anunciou.
        """
        self.comandos = self.perfil.ambiente()
        for etapa in self.perfil.etapas():
            if not etapa:
                continue
            comando = etapa.replace("{alvo}", f'"{alvo.as_posix()}"')
            _diz(f"portao — {comando}")
            resultado = casca.roda(comando, cwd=self.raiz, ambiente=self.comandos)
            if not resultado.ok:
                self.reprova(etapa, resultado.saida)

    def roda_testes(self) -> None:
        """As suites declaradas no perfil, selecionadas pelo modo dele.

        Perfil sem declaracao nem opt-out explicito e erro de instalacao, e nao um caminho
        silencioso: a convencao antiga de buscar suite por sufixo de nome casava por
        coincidencia num repositorio e em nenhum outro, e quando nao casava o portao seguia —
        verde com zero teste executado.
        """
        modo = self.perfil.suites_modo
        if modo == "nenhuma":
            _diz("perfil declara ausencia de suite de teste; nada a rodar.")
            return
        if not self.perfil.suites:
            _diz("o perfil nao declara nenhuma suite de teste.")
            _diz(
                "declare PERFIL_SUITES, ou PERFIL_SUITES_MODO=nenhuma se o repositorio"
            )
            _diz("realmente ainda nao tem suite. Seguir sem teste nao e uma opcao.")
            self.zera_orcamento_do_turno()
            raise Saida(AMBIENTE)
        declaradas = []
        for suite in self.perfil.suites:
            if not (self.raiz / suite).is_file():
                _diz(f"suite declarada no perfil nao existe no disco: {suite}")
                self.zera_orcamento_do_turno()
                raise Saida(AMBIENTE)
            declaradas.append(canonico(self.raiz / suite))

        alvos, caiu_para_todas = suites_a_rodar(
            declaradas, self.afetados, self.desconhecido, modo
        )
        if caiu_para_todas:
            _diz("nenhuma suite declarada alcanca os projetos afetados; rodando todas.")
        _diz("rodando testes em:")
        for suite in alvos:
            _despeja(f"  {suite.as_posix()}")
        for suite in alvos:
            resultado = casca.roda(
                'dotnet test "$1"',
                suite.as_posix(),
                cwd=self.raiz,
                ambiente=self.comandos,
            )
            if resultado.ok:
                continue
            if self.vermelho_da_tarefa_de_teste(suite, resultado.saida):
                continue
            self.reprova(f"dotnet test ({suite.as_posix()})", resultado.saida)

    def vermelho_da_tarefa_de_teste(self, suite: Path, saida: str) -> bool:
        """O vermelho e o que a tarefa de teste do Spec Kit deve deixar.

        A tarefa do turno fica sob `### Tests for User Story N` e todo teste que falhou foi
        acrescentado por este turno: o Spec Kit manda escrever esses testes primeiro e ve-los
        falhar, e reprova-los bloquearia a tarefa de teste em tres voltas. Teste que ja existia,
        teste que nao compila e o mesmo teste na tarefa de implementacao seguem o caminho normal.
        """
        if not self.de_laco:
            return False
        tarefa = self._fila().fila().tarefa(self.tarefa)
        if tarefa is None or not tarefa.de_teste:
            return False
        aceito, falhos = vermelho_esperado(saida, self.raiz)
        if not aceito:
            return False
        _diz(
            f"vermelho esperado em {suite.as_posix()} — {self.tarefa} e tarefa de teste, e so"
        )
        _diz(
            f"falharam testes que este turno acrescentou: {', '.join(sorted(falhos))}."
        )
        return True

    # ---- fechamento e commit --------------------------------------------------------------

    def confere_a_fila(self) -> None:
        """O turno so pode marcar o `[X]` da propria tarefa e escrever notas sob ela.

        Mudanca na fila fora dela nao e o turno que o laco pediu, e entraria no commit sem
        ninguem conferir. Conta tentativa como qualquer reprovacao.
        """
        antes = self._fila().fila_do_head()
        if antes is None:
            _diz(
                "nao consegui conferir o tasks.md contra o ultimo commit — "
                f"o {self._fila().feature.tasks.name} da feature nao esta no ultimo commit; "
                "nao ha com que comparar o que o turno mudou"
            )
            _diz("turno retido; commite o planejamento da feature antes da rodada.")
            raise Saida(RETEM)
        alheias = mudancas_fora_da_tarefa(antes, self._fila().fila(), self.tarefa)
        if alheias:
            _diz(f"o tasks.md mudou fora da tarefa {self.tarefa}:")
            for linha in alheias:
                _despeja(f"  {linha}")
            _diz(
                f"o turno so pode marcar o [X] de {self.tarefa} e escrever notas sob ela;"
            )
            _diz("desfaca o resto da mudanca no tasks.md antes de encerrar.")
            self.reter_ou_bloquear(
                f"o turno mudou o tasks.md fora de {self.tarefa}: {alheias[0]}"
            )

    def recusa_commit(self, *mensagens: str, resumo: str, limpa_revisao: bool) -> None:
        for mensagem in mensagens:
            _diz(mensagem)
        if limpa_revisao:
            # Reter aqui pula a revisao, e com ela a limpeza que ela faz do proprio marcador. Um
            # finding de um turno anterior sobreviveria, e o contrato manda o agente corrigir o
            # que estiver em `.review-pending`: ele gastaria o turno atras de um finding que
            # talvez ja nao exista. O marcador so vale para o indice que o produziu.
            (self.ganchos / revisao.PENDENTE).unlink(missing_ok=True)
        self.devolve_tarefa()
        self.reter_ou_bloquear(resumo)

    def sem_veredito(self, desfecho: revisao.Desfecho) -> None:
        """Revisor sem veredito segura o commit, e nao e culpa do agente.

        Nao conta tentativa e nao devolve a linha: o trabalho, o `[X]` e o indice preparado ficam
        como estao, e a proxima parada da mesma sessao revisa de novo. Libera o turno como
        ambiente em vez de rete-lo, porque reter mandaria o agente trabalhar contra um revisor
        que nao responde ate o teto de reentradas. No limite de uso, o laco espera a reabertura
        e retoma a sessao; em qualquer outra falta, a rodada para como ambiente.
        """
        if desfecho is revisao.Desfecho.LIMITE:
            _diz(
                f"revisao sem veredito pelo limite de uso — o commit de {self.tarefa} espera "
                "a reabertura; nenhuma tentativa contada."
            )
        else:
            _diz(
                "revisao FALHOU — INFRAESTRUTURA (não é código): revisor sem veredito, "
                "o motivo esta acima."
            )
            _diz(
                f"o commit de {self.tarefa} nao sai sem todos os revisores do perfil; "
                "nenhuma tentativa contada."
            )
        self.zera_orcamento_do_turno()
        raise Saida(AMBIENTE)

    def confere_o_tamanho(self, preparados: list[str]) -> None:
        """O commit de uma tarefa nao passa do tamanho que o perfil declara.

        E a trava contra o agente que sai reescrevendo o repositorio numa tarefa pequena: o
        build e os testes podem ficar verdes, e o revisor ve um diff grande demais para julgar.
        Conta tentativa como qualquer reprovacao, com a lista do que entrou logo acima.
        """
        teto_arquivos = self.perfil.commit_max_arquivos
        teto_linhas = self.perfil.commit_max_linhas
        if not teto_arquivos and not teto_linhas:
            return
        linhas = arvore.linhas_preparadas(self.raiz)
        passou_arquivos = bool(teto_arquivos) and len(preparados) > teto_arquivos
        passou_linhas = bool(teto_linhas) and linhas > teto_linhas
        if not passou_arquivos and not passou_linhas:
            return
        medida = (
            f"{len(preparados)} arquivos (teto {teto_arquivos or 'livre'}), "
            f"{linhas} linhas (teto {teto_linhas or 'livre'})"
        )
        self.recusa_commit(
            f"o commit de {self.tarefa} passa do tamanho maximo do perfil: {medida} — "
            "commit abortado, a linha da tarefa volta para [ ].",
            "reduza a mudanca ao que a tarefa pede; o que entrou esta listado acima.",
            resumo=f"commit acima do tamanho maximo: {medida}",
            limpa_revisao=True,
        )

    def fecha_e_commita(self) -> None:
        self.confere_a_fila()

        # Portao verde e a linha da tarefa sem o `[X]` que o implement escreve ao concluir. A
        # primeira vez no turno e lembrete e nao conta tentativa: o trabalho pode estar feito e
        # so faltar fechar. Parar de novo sem o `[X]` depois do lembrete e decisao de nao fechar
        # — a tarefa que o agente julga impossivel como escrita, com ou sem nota sob ela — e
        # conta como qualquer reprovacao. Sem a contagem, essa recusa so terminava no teto de
        # reentradas, sem bloquear e com a nota deixando a arvore suja para a rodada seguinte.
        if self.estado_da_tarefa() != estado_do_laco.CONCLUIDA:
            _diz(f"{self.tarefa} continua sem o [X] no tasks.md com o portao verde.")
            if self.lembrete_do_x.exists():
                _diz("o turno ja foi lembrado do [X] e parou de novo sem ele.")
                self.reter_ou_bloquear(
                    f"portao verde e {self.tarefa} sem o [X] depois do lembrete; "
                    "o turno nao fechou a tarefa"
                )
            self.lembrete_do_x.write_text("", encoding="utf-8")
            _diz("marque a linha da tarefa com [X] antes de encerrar o turno.")
            _diz(
                "se a tarefa nao pode ser feita como esta escrita, encerre de novo sem o [X]:"
            )
            _diz("cada parada seguinte sem ele conta tentativa, ate o bloqueio.")
            raise Saida(RETEM)

        preparados = arvore.prepara(self.raiz, self.perfil.ignoravel)
        if not preparados:
            _diz(f"{self.tarefa} concluída mas nada preparado para commit.")
            self._fila().estado.grava(self.tarefa, estado=estado_do_laco.EM_ANDAMENTO)
            raise Saida(RETEM)
        _diz(f"preparado para commit de {self.tarefa}:")
        for preparado in preparados:
            _despeja(f"  {preparado}")
        self.confere_o_tamanho(preparados)

        # A regra de arquivo de planejamento no commit nao roda aqui: e o gancho nativo de
        # pre-commit, que dispara tambem para o commit abaixo. O comentario que cita procedencia
        # roda aqui, e so aqui: no pre-commit ela recusaria tambem o commit que uma pessoa do
        # time faz a mao. Vem antes do segredo por custo, e porque o agente a corrige sozinho.
        try:
            achados = procedencia.no_indice(str(self.raiz))
        except (OSError, subprocess.SubprocessError) as erro:
            _diz(
                "nao foi possivel conferir a procedencia dos comentarios — turno retido."
            )
            raise Saida(RETEM) from erro
        if achados:
            _diz(
                "comentario cita procedencia de planejamento — commit abortado, "
                f"a linha de {self.tarefa} volta para [ ]."
            )
            for achado in achados:
                _despeja(f"  {achado}")
            self.recusa_commit(
                "o comentario explica a razao tecnica; de onde a decisao veio fica no "
                "planejamento.",
                resumo=f"comentario cita procedencia: {achados[0]}",
                limpa_revisao=True,
            )

        # Segredo antes da revisao, por custo e por confiabilidade: regex e entropia decidem em
        # milissegundos e nao erram a chave literal, que e o ponto cego do modelo. E o indice
        # com a credencial nao vai para outro processo.
        if not segredo.varre(self.raiz, self.ganchos, self.perfil.gitleaks):
            self.recusa_commit(
                f"gitleaks reprovou — commit abortado, a linha de {self.tarefa} volta para [ ].",
                "veja .gitleaks-pending para os achados.",
                resumo="segredo no indice preparado (gitleaks)",
                limpa_revisao=True,
            )

        bloco = self._fila().fila().bloco(self.tarefa)
        desfecho = revisao.portao(
            self.raiz,
            self.ganchos,
            self.perfil.revisores_da_passada(),
            self.perfil.arquivo_de_precedentes(),
            self.tarefa,
            bloco,
            self.perfil.modelos_dos_revisores(),
        )
        if desfecho is revisao.Desfecho.FINDING:
            self.recusa_commit(
                f"revisao reprovou — commit abortado, a linha de {self.tarefa} volta para [ ].",
                "veja .review-pending para os findings.",
                resumo="finding de revisao nao resolvido",
                limpa_revisao=False,
            )
        if desfecho is not revisao.Desfecho.SEGUE:
            self.sem_veredito(desfecho)

        tarefa = self._fila().fila().tarefa(self.tarefa)
        paragrafos = (
            mensagem_do_commit.paragrafos(
                tarefa,
                self.perfil.commit,
                self._fila().feature.nome,
                self.entrada.sessao,
            )
            if tarefa is not None
            else [self.tarefa]
        )
        mensagem = paragrafos[0]
        commit = casca.roda(
            COMMIT_PELO_BASH,
            *mensagem_do_commit.argumentos_do_commit(self.perfil.commit, paragrafos),
            cwd=self.raiz,
            ambiente=self.comandos,
        )
        if not commit.ok:
            _diz(f"commit de {self.tarefa} falhou — a linha da tarefa volta para [ ].")
            _despeja(commit.saida)
            primeira = commit.saida.splitlines()[0] if commit.saida else ""
            self.devolve_tarefa()
            self.reter_ou_bloquear(f"commit recusado: {primeira}")
        _diz(f'commit de {self.tarefa} — "{mensagem}".')
        # O laco confere, ao fim da sessao, que o commit novo e este. Commit que aparecer por
        # outro caminho nao passou por nada do que esta acima.
        head = _git_linhas(self.raiz, "rev-parse", "HEAD")
        (self.ganchos / COMMIT_DO_PORTAO).write_text(
            f"{head[0] if head else ''}\n", encoding="utf-8", newline="\n"
        )
        # A conclusao em si e o `[X]` que acabou de entrar no commit; o estado so deixa de
        # apontar a tarefa como a da vez.
        self._fila().estado.grava(self.tarefa, estado=estado_do_laco.CONCLUIDA)

    # ---- o turno inteiro ------------------------------------------------------------------

    def roda(self, ambiente: dict[str, str]) -> int:
        self.guardas(ambiente)
        self.raiz = raiz_do_repositorio(self.ganchos)

        alvo = acha_alvo(self.raiz, self.perfil.alvo)
        if alvo is None:
            # Marcador presente e nenhuma solution ainda: o harness vive antes do scaffold.
            self.limpa_codigo()
            return LIBERA

        self.le_fila()

        if not self.marcador_de_codigo.exists() and self.nada_a_preparar():
            _diz(
                "sem marcador de codigo, sem alteracao preparavel — "
                "nada a verificar nem a commitar."
            )
            _diz("nenhuma etapa do portao foi executada.")
            # Turno vazio e turno que falhou. Liberar aqui deixaria o teto de tentativas
            # inalcancavel justamente para a tarefa que o agente nao consegue cumprir. Ponto cego
            # assumido: decidindo antes de qualquer comando, este caminho nunca ve a assinatura
            # de falha de ambiente.
            self.reter_ou_bloquear(
                "turno encerrado sem alteracao preparavel; o portao nao chegou a rodar"
            )

        self.resolve_afetados()
        self.roda_etapas(alvo)
        self.roda_testes()
        if self.de_laco:
            self.fecha_e_commita()
        self.limpa_marcadores()
        return LIBERA


def _inteiro_do_arquivo(arquivo: Path) -> int:
    try:
        return int(arquivo.read_text(encoding="utf-8").strip() or "0")
    except (OSError, ValueError):
        return 0


def _presenca(arquivo: Path) -> str:
    return "presente" if arquivo.exists() else "ausente"


def _instala_limpeza_por_sinal(portao: Portao) -> None:
    """Morte por sinal externo — o teto de tempo do gancho estourando no meio do build, do teste
    ou da revisao — deixaria marcadores de um turno que nunca terminou. Uma saida normal os
    preserva de proposito quando ha trabalho a retomar; so a morte por sinal os apaga, e mesmo
    ai so os do proprio turno."""

    def trata(numero: int, _quadro: object) -> None:
        portao.limpa_marcadores()
        sys.exit(128 + numero)

    for nome in ("SIGTERM", "SIGINT", "SIGHUP", "SIGBREAK"):
        if hasattr(signal, nome):
            signal.signal(getattr(signal, nome), trata)


def executa(ganchos: Path, entrada: str, ambiente: dict[str, str]) -> int:
    try:
        perfil = perfil_do_repositorio.exige(ganchos)
    except perfil_do_repositorio.PerfilAusente:
        print(
            "perfil: nenhum perfil.sh instalado ao lado dos ganchos.", file=sys.stderr
        )
        print(
            "perfil: o harness nao roda sem perfil — instale um antes de soltar o laco.",
            file=sys.stderr,
        )
        return AMBIENTE
    except perfil_do_repositorio.PerfilInvalido as erro:
        print(f"perfil: {erro}", file=sys.stderr)
        return AMBIENTE
    return roda_portao(ganchos, perfil, entrada, ambiente, limpa_por_sinal=True)


def roda_portao(
    ganchos: Path,
    perfil: perfil_do_repositorio.Perfil,
    entrada: str,
    ambiente: dict[str, str],
    limpa_por_sinal: bool = False,
) -> int:
    portao = Portao(ganchos=ganchos, perfil=perfil, entrada=carga.le(entrada))
    if limpa_por_sinal:
        _instala_limpeza_por_sinal(portao)
    try:
        return portao.roda(ambiente)
    except Saida as saida:
        return saida.codigo


def main(argv: list[str]) -> int:
    for fluxo in (sys.stdout, sys.stderr):
        if isinstance(fluxo, io.TextIOWrapper):
            fluxo.reconfigure(newline="\n", encoding="utf-8")
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--ganchos", required=True)
    argumentos = parser.parse_args(argv)
    entrada = sys.stdin.buffer.read().decode("utf-8", errors="replace")
    return executa(Path(argumentos.ganchos), entrada, dict(os.environ))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
