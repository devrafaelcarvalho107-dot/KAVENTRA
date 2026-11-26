"""v6.16: cifra das cópias de segurança enviadas para a pasta externa (OneDrive, Google Drive, disco USB).

Só biblioteca padrão (sem dependências novas). Formato do ficheiro `.enc`:

    MAGIA (8) | sal (16) | nonce (16) | dados cifrados | etiqueta HMAC-SHA256 (32)

- Chaves: PBKDF2-HMAC-SHA256 (200 000 iterações) do segredo `KAVENTRA_BACKUP_KEY` do `.env` com o sal do ficheiro,
  64 bytes: 32 para a cifra e 32 para a autenticação.
- Cifra de fluxo: blocos de 1 MiB XOR com SHAKE-256(chave | nonce | nº do bloco).
- Encrypt-then-MAC: o HMAC cobre o cabeçalho e todo o cifrado e é verificado (comparação em tempo constante) ANTES
  de qualquer desencriptação; chave errada ou ficheiro alterado → `ErroCifra`.

O segredo é gerado automaticamente na primeira cópia cifrada. Sem ele as cópias `.enc` não podem ser lidas: guardar
uma cópia do `KAVENTRA_BACKUP_KEY` fora deste PC (ex.: gestor de passwords).

Desencriptar à mão: `python -m app.cifra desencriptar <ficheiro.enc> [destino]`.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import sys
from pathlib import Path

from . import config

CHAVE_ENV = "KAVENTRA_BACKUP_KEY"
MAGIA = b"KAVENC1\0"
TAM_SAL = 16
TAM_NONCE = 16
TAM_TAG = 32
CABECALHO = len(MAGIA) + TAM_SAL + TAM_NONCE
ITERACOES = 200_000
BLOCO = 1024 * 1024
EXTENSAO = ".enc"
MENSAGEM_ERRO = "Não foi possível desencriptar a cópia: chave errada ou ficheiro corrompido."


class ErroCifra(ValueError):
    """Chave errada, ficheiro truncado ou alterado."""


def segredo(criar: bool = True) -> str:
    """Segredo das cópias cifradas (`KAVENTRA_BACKUP_KEY`). Se faltar e `criar`, gera-o e grava-o no `.env`."""
    valor = config.obter(CHAVE_ENV)
    if not valor and criar:
        valor = secrets.token_urlsafe(32)
        config.gravar(CHAVE_ENV, valor)
    if not valor:
        raise ErroCifra("Falta a chave das cópias cifradas (KAVENTRA_BACKUP_KEY no .env).")
    return valor


def _chaves(chave: str, sal: bytes) -> tuple[bytes, bytes]:
    material = hashlib.pbkdf2_hmac("sha256", chave.encode("utf-8"), sal, ITERACOES, 64)
    return material[:32], material[32:]


def _xor(dados: bytes, chave_cifra: bytes, nonce: bytes, indice: int) -> bytes:
    fluxo = hashlib.shake_256(chave_cifra + nonce + indice.to_bytes(8, "big")).digest(len(dados))
    return (int.from_bytes(dados, "big") ^ int.from_bytes(fluxo, "big")).to_bytes(len(dados), "big")


def esta_cifrado(caminho: str | Path) -> bool:
    """True se o ficheiro começa pela assinatura das cópias cifradas KAVENTRA."""
    try:
        with open(caminho, "rb") as f:
            return f.read(len(MAGIA)) == MAGIA
    except OSError:
        return False


def cifrar_ficheiro(origem: str | Path, destino: str | Path, chave: str | None = None) -> Path:
    """Cifra `origem` para `destino` (escreve primeiro `destino.part` e só no fim o renomeia)."""
    chave = chave or segredo(criar=True)
    destino = Path(destino)
    parcial = destino.with_name(destino.name + ".part")
    sal, nonce = os.urandom(TAM_SAL), os.urandom(TAM_NONCE)
    k_cifra, k_mac = _chaves(chave, sal)
    mac = hmac.new(k_mac, digestmod=hashlib.sha256)
    try:
        with open(origem, "rb") as src, open(parcial, "wb") as dst:
            cab = MAGIA + sal + nonce
            dst.write(cab)
            mac.update(cab)
            indice = 0
            while bloco := src.read(BLOCO):
                cifrado = _xor(bloco, k_cifra, nonce, indice)
                dst.write(cifrado)
                mac.update(cifrado)
                indice += 1
            dst.write(mac.digest())
        parcial.replace(destino)
    except BaseException:
        parcial.unlink(missing_ok=True)
        raise
    return destino


def decifrar_ficheiro(origem: str | Path, destino: str | Path, chave: str | None = None) -> Path:
    """Verifica a etiqueta HMAC e só depois desencripta `origem` para `destino`. Falha → `ErroCifra`."""
    chave = chave or segredo(criar=False)
    origem, destino = Path(origem), Path(destino)
    tamanho = origem.stat().st_size
    if tamanho < CABECALHO + TAM_TAG or not esta_cifrado(origem):
        raise ErroCifra(MENSAGEM_ERRO)
    fim_dados = tamanho - TAM_TAG
    with open(origem, "rb") as src:
        cab = src.read(CABECALHO)
        sal = cab[len(MAGIA):len(MAGIA) + TAM_SAL]
        nonce = cab[len(MAGIA) + TAM_SAL:]
        k_cifra, k_mac = _chaves(chave, sal)
        mac = hmac.new(k_mac, cab, hashlib.sha256)
        restante = fim_dados - CABECALHO
        while restante > 0:
            bloco = src.read(min(BLOCO, restante))
            if not bloco:
                raise ErroCifra(MENSAGEM_ERRO)
            mac.update(bloco)
            restante -= len(bloco)
        if not hmac.compare_digest(mac.digest(), src.read(TAM_TAG)):
            raise ErroCifra(MENSAGEM_ERRO)
        src.seek(CABECALHO)
        parcial = destino.with_name(destino.name + ".part")
        try:
            with open(parcial, "wb") as dst:
                restante, indice = fim_dados - CABECALHO, 0
                while restante > 0:
                    bloco = src.read(min(BLOCO, restante))
                    dst.write(_xor(bloco, k_cifra, nonce, indice))
                    restante -= len(bloco)
                    indice += 1
            parcial.replace(destino)
        except BaseException:
            parcial.unlink(missing_ok=True)
            raise
    return destino


def _principal(argv: list[str]) -> int:
    if len(argv) < 2 or argv[0] != "desencriptar":
        print("Uso: python -m app.cifra desencriptar <ficheiro.enc> [destino]")
        return 2
    origem = Path(argv[1])
    destino = Path(argv[2]) if len(argv) > 2 else origem.with_name(
        origem.name[:-len(EXTENSAO)] if origem.name.endswith(EXTENSAO) else origem.name + ".dec")
    try:
        decifrar_ficheiro(origem, destino)
    except (ErroCifra, OSError) as e:
        print(f"Erro: {e}")
        return 1
    print(f"Desencriptado para {destino}")
    return 0


if __name__ == "__main__":
    sys.exit(_principal(sys.argv[1:]))
