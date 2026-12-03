"""Fotos dos equipamentos.

As imagens ficam em ``dados/fotos_equipamentos`` (copie essa pasta junto com os
backups) e o banco guarda só o nome do arquivo. O navegador já reduz a foto
antes de enviar (lado maior com até 1600 px, em JPEG), então uma foto de celular
de 5 MB chega com uns 200 a 400 KB. O servidor aceita só JPEG, PNG e WebP,
conferidos pelo conteúdo do arquivo e não pela extensão.
"""
import secrets
from pathlib import Path

from flask import current_app

SCHEMA = """
CREATE TABLE IF NOT EXISTS equipamento_fotos (
    id INTEGER PRIMARY KEY,
    equipamento_id INTEGER NOT NULL REFERENCES equipamentos(id) ON DELETE CASCADE,
    arquivo TEXT NOT NULL,
    tipo_mime TEXT NOT NULL,
    nome_original TEXT,
    tamanho INTEGER NOT NULL,
    enviado_por TEXT NOT NULL,
    enviado_em TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_equip_fotos ON equipamento_fotos(equipamento_id);
"""

MAX_FOTO = 10 * 1024 * 1024
MAX_POR_EQUIPAMENTO = 12
EXTENSOES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}


class ErroFoto(Exception):
    pass


def tipo_imagem(bruto: bytes) -> str | None:
    """Tipo MIME pelo conteúdo (assinatura do arquivo), ou None se não for imagem aceita."""
    if bruto[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if bruto[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if bruto[:4] == b"RIFF" and bruto[8:12] == b"WEBP":
        return "image/webp"
    return None


def pasta() -> Path:
    p = Path(current_app.config["PASTA_DADOS"]) / "fotos_equipamentos"
    p.mkdir(parents=True, exist_ok=True)
    return p


def ler_envio(arquivo) -> tuple[bytes, str]:
    """Lê e valida um arquivo enviado. Retorna (conteúdo, tipo MIME)."""
    nome = arquivo.filename or "foto"
    bruto = arquivo.read(MAX_FOTO + 1)
    if len(bruto) > MAX_FOTO:
        raise ErroFoto(f"{nome}: a foto passa de 10 MB.")
    if not bruto:
        raise ErroFoto(f"{nome}: arquivo vazio.")
    mime = tipo_imagem(bruto)
    if not mime:
        raise ErroFoto(f"{nome}: use uma foto em JPG, PNG ou WebP.")
    return bruto, mime


def salvar(con, eid: int, arquivos, usuario: str, agora: str) -> tuple[int, list[str]]:
    """Grava as fotos enviadas. Retorna (quantas foram salvas, erros)."""
    arquivos = [a for a in arquivos if a and a.filename]
    if not arquivos:
        return 0, []
    ja_tem = con.execute("SELECT COUNT(*) FROM equipamento_fotos WHERE equipamento_id = ?", (eid,)).fetchone()[0]
    erros, salvas = [], 0
    for arq in arquivos:
        if ja_tem + salvas >= MAX_POR_EQUIPAMENTO:
            erros.append(f"Cada equipamento pode ter até {MAX_POR_EQUIPAMENTO} fotos. "
                         "Remova alguma para enviar outra.")
            break
        try:
            bruto, mime = ler_envio(arq)
        except ErroFoto as e:
            erros.append(str(e))
            continue
        nome_arq = f"{eid}_{secrets.token_hex(8)}.{EXTENSOES[mime]}"
        (pasta() / nome_arq).write_bytes(bruto)
        con.execute("INSERT INTO equipamento_fotos (equipamento_id, arquivo, tipo_mime, nome_original, "
                    "tamanho, enviado_por, enviado_em) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (eid, nome_arq, mime, Path(arq.filename).name[:150], len(bruto), usuario, agora))
        salvas += 1
    return salvas, erros


def listar(con, eid: int):
    return con.execute("SELECT * FROM equipamento_fotos WHERE equipamento_id = ? ORDER BY id",
                       (eid,)).fetchall()


def apagar_arquivos(nomes):
    """Remove os arquivos do disco (depois de apagar as linhas no banco)."""
    for nome in nomes:
        try:
            (pasta() / nome).unlink()
        except OSError:
            pass
