"""O gitleaks baixado para a instalacao: so com o resumo publicado, e so o executavel."""

from __future__ import annotations

import hashlib
import io
import tarfile
import zipfile
from pathlib import Path

import pytest
import segredo

from operacao import baixa_gitleaks

ZIP = f"gitleaks_{baixa_gitleaks.VERSAO}_windows_x64.zip"
TAR = f"gitleaks_{baixa_gitleaks.VERSAO}_linux_x64.tar.gz"


def _zip(membros: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as arquivo:
        for nome, dados in membros.items():
            arquivo.writestr(nome, dados)
    return buffer.getvalue()


def _tar(membros: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as arquivo:
        for nome, dados in membros.items():
            info = tarfile.TarInfo(nome)
            info.size = len(dados)
            arquivo.addfile(info, io.BytesIO(dados))
    return buffer.getvalue()


def _publica(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, nome: str, dados: bytes
) -> str:
    """Poe o arquivo numa release local e declara o resumo dele como o publicado."""
    pasta = tmp_path / "releases" / f"v{baixa_gitleaks.VERSAO}"
    pasta.mkdir(parents=True)
    (pasta / nome).write_bytes(dados)
    monkeypatch.setitem(baixa_gitleaks.RESUMOS, nome, hashlib.sha256(dados).hexdigest())
    return (tmp_path / "releases").as_uri()


def test_o_executavel_vai_para_a_instalacao_e_o_portao_o_prefere(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = _publica(
        tmp_path,
        monkeypatch,
        ZIP,
        _zip({"LICENSE": b"mit", "README.md": b"leia", "gitleaks.exe": b"binario"}),
    )
    raiz = tmp_path / "repo"
    baixado = baixa_gitleaks.baixa(raiz, ZIP, base=base)

    assert baixado.motivo == ""
    assert baixado.caminho == raiz / ".claude" / "harness" / "bin" / "gitleaks.exe"
    assert baixado.caminho.read_bytes() == b"binario"
    assert sorted(p.name for p in baixado.caminho.parent.iterdir()) == ["gitleaks.exe"]
    assert segredo.binario(raiz) == baixado.caminho.as_posix()


def test_o_tar_tambem_e_lido_so_pelo_executavel(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = _publica(
        tmp_path,
        monkeypatch,
        TAR,
        _tar({"../../fora": b"nao", "gitleaks": b"binario-linux"}),
    )
    raiz = tmp_path / "repo"
    baixado = baixa_gitleaks.baixa(raiz, TAR, base=base)
    assert baixado.caminho is not None
    assert baixado.caminho.name == "gitleaks"
    assert baixado.caminho.read_bytes() == b"binario-linux"
    assert not (tmp_path / "fora").exists()


def test_resumo_que_nao_confere_nao_grava_nada(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = _publica(tmp_path, monkeypatch, ZIP, _zip({"gitleaks.exe": b"original"}))
    pasta = tmp_path / "releases" / f"v{baixa_gitleaks.VERSAO}"
    (pasta / ZIP).write_bytes(_zip({"gitleaks.exe": b"trocado"}))
    raiz = tmp_path / "repo"
    baixado = baixa_gitleaks.baixa(raiz, ZIP, base=base)
    assert baixado.caminho is None and "nao confere" in baixado.motivo
    assert not (raiz / ".claude").exists()


def test_sem_rede_diz_o_endereco(tmp_path: Path) -> None:
    baixado = baixa_gitleaks.baixa(
        tmp_path, ZIP, base=(tmp_path / "nao-existe").as_uri()
    )
    assert baixado.caminho is None and "nao consegui baixar" in baixado.motivo


def test_arquivo_sem_o_executavel_e_recusado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = _publica(tmp_path, monkeypatch, ZIP, _zip({"LICENSE": b"mit"}))
    baixado = baixa_gitleaks.baixa(tmp_path / "repo", ZIP, base=base)
    assert baixado.caminho is None and "nao traz" in baixado.motivo


def test_a_plataforma_escolhe_o_arquivo_da_release() -> None:
    assert baixa_gitleaks.arquivo_da_plataforma("Windows", "AMD64") == ZIP
    assert baixa_gitleaks.arquivo_da_plataforma("Linux", "x86_64") == TAR
    assert baixa_gitleaks.arquivo_da_plataforma(
        "Darwin",
        "arm64",
    ).endswith("darwin_arm64.tar.gz")
    assert baixa_gitleaks.arquivo_da_plataforma("Plan9", "x86_64") is None
    assert baixa_gitleaks.arquivo_da_plataforma("Linux", "riscv64") is None


def test_sem_binario_na_instalacao_vale_o_caminho_de_busca(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(segredo.casca, "existe", lambda binario: True)
    assert segredo.binario(tmp_path) == "gitleaks"
    monkeypatch.setattr(segredo.casca, "existe", lambda binario: False)
    assert segredo.binario(tmp_path) is None
