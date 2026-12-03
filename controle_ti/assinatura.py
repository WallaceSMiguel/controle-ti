"""Assinatura eletrônica dos termos de responsabilidade.

Dois caminhos, que podem ser usados juntos (modelo "híbrido"):

1. Assinatura no próprio sistema: a TI gera um link único; o colaborador abre o link
   (celular ou computador), lê o termo, confirma o CPF, confirma um código enviado ao
   e-mail dele (quando o envio de e-mail está configurado e o termo tem e-mail) e desenha
   a assinatura na tela. Ficam registrados data e hora (Brasília), IP, navegador, e-mail
   confirmado e o hash SHA-256 do conteúdo do termo, que prova que ele não foi alterado
   depois. Base legal: MP 2.200-2/2001, art. 10, § 2º, e Lei 14.063/2020.

2. gov.br: o PDF do termo assinado pelo colaborador no assinador do gov.br
   (assinador.iti.gov.br) é anexado ao termo. A validade pode ser conferida em
   validar.iti.gov.br.

O token do link é guardado cifrado (para a TI poder copiar o link de novo) e o código
do e-mail é guardado só como hash.
"""
import base64
import hashlib
import hmac
import json
import re
import secrets
import smtplib
import ssl
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

from flask import current_app

from . import cripto, db

VALIDADE_LINK_DIAS = 7
VALIDADE_CODIGO_MIN = 15
MAX_ENVIOS_CODIGO = 5
INTERVALO_ENVIO_SEG = 60
MAX_TENTATIVAS_CODIGO = 5
MAX_IMAGEM = 400 * 1024          # data URL da assinatura desenhada
MAX_PDF = 15 * 1024 * 1024       # PDF assinado no gov.br
CHAVE_SMTP = "email_smtp"

SCHEMA = """
CREATE TABLE IF NOT EXISTS termo_assinaturas (
    id INTEGER PRIMARY KEY,
    termo_id INTEGER NOT NULL REFERENCES termos(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    token_enc TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pendente' CHECK (status IN ('pendente', 'assinado', 'cancelado')),
    criado_em TEXT NOT NULL,
    criado_por TEXT,
    expira_em TEXT NOT NULL,
    email TEXT,
    codigo_hash TEXT,
    codigo_expira TEXT,
    codigo_envios INTEGER NOT NULL DEFAULT 0,
    codigo_ultimo_envio TEXT,
    codigo_tentativas INTEGER NOT NULL DEFAULT 0,
    email_confirmado INTEGER NOT NULL DEFAULT 0,
    assinado_em TEXT,
    nome TEXT,
    cpf TEXT,
    ip TEXT,
    user_agent TEXT,
    imagem TEXT,
    hash_documento TEXT,
    codigo_verificacao TEXT
);
CREATE INDEX IF NOT EXISTS ix_termo_ass ON termo_assinaturas(termo_id);

CREATE TABLE IF NOT EXISTS termo_anexos (
    id INTEGER PRIMARY KEY,
    termo_id INTEGER NOT NULL REFERENCES termos(id) ON DELETE CASCADE,
    tipo TEXT NOT NULL DEFAULT 'govbr',
    nome_original TEXT NOT NULL,
    arquivo TEXT NOT NULL,
    tamanho INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    tem_assinatura_digital INTEGER NOT NULL DEFAULT 0,
    enviado_por TEXT,
    enviado_em TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_termo_anexos ON termo_anexos(termo_id);
"""


# ------------------------------------------------------------------ horários ---
def _fuso_brasilia():
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo("America/Sao_Paulo")
    except Exception:  # sem base de fusos no servidor: Brasília não tem horário de verão desde 2019
        return timezone(timedelta(hours=-3))


def agora_brasilia() -> str:
    return datetime.now(_fuso_brasilia()).strftime("%Y-%m-%d %H:%M:%S")


def _mais(minutos: int = 0, dias: int = 0) -> str:
    return (datetime.now() + timedelta(minutes=minutos, days=dias)).strftime("%Y-%m-%d %H:%M:%S")


def _vencido(quando: str | None) -> bool:
    return not quando or quando < db.agora()


# --------------------------------------------------------------- utilidades ---
def _chave() -> bytes:
    return hashlib.sha256(("assinatura-termo:" + current_app.config["SECRET_KEY"]).encode()).digest()


def _sha(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def so_digitos(s) -> str:
    return re.sub(r"\D", "", s or "")


def cpf_valido(s) -> bool:
    """Confere os dígitos verificadores do CPF."""
    d = so_digitos(s)
    if len(d) != 11 or d == d[0] * 11:
        return False
    for n in (9, 10):
        soma = sum(int(d[i]) * (n + 1 - i) for i in range(n))
        if (soma * 10 % 11) % 10 != int(d[n]):
            return False
    return True


def formatar_cpf(s) -> str:
    d = so_digitos(s)
    return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}" if len(d) == 11 else (s or "")


def mascarar_email(email: str) -> str:
    if "@" not in (email or ""):
        return email or ""
    nome, dom = email.split("@", 1)
    return (nome[:2] + "•" * max(1, len(nome) - 2)) + "@" + dom


def ip_cliente(request) -> str:
    """IP de quem assinou. No PythonAnywhere o IP real vem em X-Real-IP (proxy deles)."""
    ip = request.headers.get("X-Real-IP") or (request.headers.get("X-Forwarded-For") or "").split(",")[0]
    return (ip.strip() or request.remote_addr or "")[:64]


def hash_documento(numero: str, dados: dict) -> str:
    """SHA-256 do conteúdo do termo. Senhas (cifradas) ficam de fora: só conta se existem."""
    limpo = dict(dados)
    limpo.pop("unidade_id", None)
    limpo["acessos"] = [{**{k: v for k, v in a.items() if k != "senha_enc"},
                         "tem_senha": bool(a.get("senha_enc"))} for a in dados.get("acessos") or []]
    bruto = json.dumps({"numero": numero, "dados": limpo}, ensure_ascii=False, sort_keys=True,
                       separators=(",", ":"))
    return _sha(bruto)


def csrf_publico(token: str) -> str:
    """Proteção do formulário público, sem depender de sessão (o colaborador não tem login)."""
    return hmac.new(_chave(), ("csrf:" + token).encode(), hashlib.sha256).hexdigest()


# ------------------------------------------------------------------ links ---
def criar_link(con, termo_id: int, email: str, usuario: str) -> str:
    """Cancela links pendentes do termo e cria um novo. Devolve o token (vai na URL)."""
    con.execute("UPDATE termo_assinaturas SET status = 'cancelado' WHERE termo_id = ? AND status = 'pendente'",
                (termo_id,))
    token = secrets.token_urlsafe(32)
    con.execute("INSERT INTO termo_assinaturas (termo_id, token_hash, token_enc, criado_em, criado_por, "
                "expira_em, email) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (termo_id, _sha(token), cripto.cifrar(_chave(), token, "link-assinatura"), db.agora(),
                 usuario, _mais(dias=VALIDADE_LINK_DIAS), (email or "").strip() or None))
    return token


def token_do_link(row) -> str | None:
    try:
        return cripto.decifrar(_chave(), row["token_enc"], "link-assinatura")
    except cripto.ErroCripto:
        return None


def buscar_por_token(con, token: str):
    if not token or len(token) > 100:
        return None
    return con.execute("SELECT * FROM termo_assinaturas WHERE token_hash = ?", (_sha(token),)).fetchone()


def link_pendente(con, termo_id: int):
    r = con.execute("SELECT * FROM termo_assinaturas WHERE termo_id = ? AND status = 'pendente' "
                    "ORDER BY id DESC LIMIT 1", (termo_id,)).fetchone()
    return r if r and not _vencido(r["expira_em"]) else None


def ultima_assinatura(con, termo_id: int):
    return con.execute("SELECT * FROM termo_assinaturas WHERE termo_id = ? AND status = 'assinado' "
                       "ORDER BY id DESC LIMIT 1", (termo_id,)).fetchone()


def link_valido(row) -> bool:
    return bool(row) and row["status"] == "pendente" and not _vencido(row["expira_em"])


def para_documento(row, numero: str, dados: dict) -> dict | None:
    """Dados da assinatura para a folha do termo (None se não houver)."""
    if not row:
        return None
    a = dict(row)
    a["valida"] = a["hash_documento"] == hash_documento(numero, dados)
    a["cpf_fmt"] = formatar_cpf(a["cpf"])
    return a


# ---------------------------------------------------- código por e-mail ---
def exige_codigo(row) -> bool:
    return bool(row["email"]) and smtp_configurado()


def gerar_codigo(con, row) -> str:
    """Novo código de 6 dígitos para o link. Lança ValueError se passou do limite."""
    if row["codigo_envios"] >= MAX_ENVIOS_CODIGO:
        raise ValueError("Limite de envios de código atingido. Peça um novo link à TI.")
    if row["codigo_ultimo_envio"]:
        ultimo = datetime.strptime(row["codigo_ultimo_envio"], "%Y-%m-%d %H:%M:%S")
        espera = INTERVALO_ENVIO_SEG - int((datetime.now() - ultimo).total_seconds())
        if espera > 0:
            raise ValueError(f"Aguarde {espera} segundos para pedir outro código.")
    codigo = f"{secrets.randbelow(1_000_000):06d}"
    con.execute("UPDATE termo_assinaturas SET codigo_hash = ?, codigo_expira = ?, codigo_envios = codigo_envios + 1, "
                "codigo_ultimo_envio = ?, codigo_tentativas = 0 WHERE id = ?",
                (_sha(f"{row['id']}:{codigo}"), _mais(minutos=VALIDADE_CODIGO_MIN), db.agora(), row["id"]))
    return codigo


def conferir_codigo(con, row, codigo: str) -> str | None:
    """None se o código confere; senão, a mensagem de erro."""
    codigo = so_digitos(codigo)
    if not row["codigo_hash"]:
        return "Clique em \"Enviar código\" para receber o código no seu e-mail."
    if row["codigo_tentativas"] >= MAX_TENTATIVAS_CODIGO:
        return "Muitas tentativas. Peça um novo código."
    if _vencido(row["codigo_expira"]):
        return "O código expirou. Peça um novo código."
    if not secrets.compare_digest(row["codigo_hash"], _sha(f"{row['id']}:{codigo}")):
        con.execute("UPDATE termo_assinaturas SET codigo_tentativas = codigo_tentativas + 1 WHERE id = ?",
                    (row["id"],))
        con.commit()
        return "Código incorreto."
    return None


# -------------------------------------------------------------- assinatura ---
def validar_imagem(data_url: str) -> str | None:
    """Confere que a assinatura desenhada é um PNG em data URL de tamanho razoável."""
    if not data_url or len(data_url) > MAX_IMAGEM or not data_url.startswith("data:image/png;base64,"):
        return None
    try:
        bruto = base64.b64decode(data_url.split(",", 1)[1], validate=True)
    except (ValueError, TypeError):
        return None
    if not bruto.startswith(b"\x89PNG\r\n\x1a\n") or len(bruto) < 200:
        return None
    return data_url


def registrar(con, row, numero: str, dados: dict, nome: str, cpf: str, imagem: str, ip: str,
              user_agent: str) -> str:
    """Grava a assinatura. Devolve o código de verificação."""
    alfabeto = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    bruto = "".join(secrets.choice(alfabeto) for _ in range(8))
    codigo = f"{bruto[:4]}-{bruto[4:]}"
    con.execute("UPDATE termo_assinaturas SET status = 'assinado', assinado_em = ?, nome = ?, cpf = ?, ip = ?, "
                "user_agent = ?, imagem = ?, hash_documento = ?, codigo_verificacao = ?, "
                "email_confirmado = ?, codigo_hash = NULL WHERE id = ?",
                (agora_brasilia(), nome, so_digitos(cpf), ip, (user_agent or "")[:300], imagem,
                 hash_documento(numero, dados), codigo, 1 if row["codigo_hash"] else 0, row["id"]))
    return codigo


# ------------------------------------------------------------- anexo gov.br ---
def eh_pdf(bruto: bytes) -> bool:
    return bruto[:1024].lstrip().startswith(b"%PDF-")


def tem_assinatura_digital(bruto: bytes) -> bool:
    """Indício de assinatura digital no PDF (campo de assinatura com /ByteRange).
    A validação completa é feita no validar.iti.gov.br."""
    return b"/ByteRange" in bruto and (b"/Sig" in bruto or b"adbe.pkcs7" in bruto or b"ETSI.CAdES" in bruto)


# -------------------------------------------------------------------- SMTP ---
SMTP_PADRAO = {"host": "", "porta": "587", "seguranca": "starttls", "usuario": "", "senha_enc": "",
               "remetente": "", "nome_remetente": "TI - Valorização"}


def smtp_config() -> dict:
    try:
        salvo = json.loads(db.config_get(CHAVE_SMTP) or "{}")
    except ValueError:
        salvo = {}
    return {k: salvo.get(k, v) for k, v in SMTP_PADRAO.items()}


def smtp_configurado() -> bool:
    c = smtp_config()
    return bool(c["host"] and c["remetente"])


def salvar_smtp(novo: dict, senha: str | None):
    c = smtp_config()
    c.update({k: v for k, v in novo.items() if k in SMTP_PADRAO and k != "senha_enc"})
    if senha is not None:
        c["senha_enc"] = cripto.cifrar(_chave(), senha, "smtp") if senha else ""
    db.config_set(CHAVE_SMTP, json.dumps(c, ensure_ascii=False))


def enviar_email(para: str, assunto: str, texto: str, html: str | None = None):
    """Envia um e-mail pelo servidor SMTP configurado. Lança RuntimeError em caso de falha."""
    c = smtp_config()
    if not (c["host"] and c["remetente"]):
        raise RuntimeError("O envio de e-mail não está configurado.")
    msg = EmailMessage()
    msg["Subject"] = assunto
    msg["From"] = formataddr((c["nome_remetente"] or "", c["remetente"]))
    msg["To"] = para
    msg["Message-ID"] = make_msgid()
    msg.set_content(texto)
    if html:
        msg.add_alternative(html, subtype="html")
    senha = ""
    if c["senha_enc"]:
        try:
            senha = cripto.decifrar(_chave(), c["senha_enc"], "smtp")
        except cripto.ErroCripto:
            raise RuntimeError("Senha do e-mail ilegível. Salve a configuração de e-mail de novo.")
    try:
        porta = int(c["porta"] or 587)
        ctx = ssl.create_default_context()
        if c["seguranca"] == "ssl":
            srv = smtplib.SMTP_SSL(c["host"], porta, timeout=20, context=ctx)
        else:
            srv = smtplib.SMTP(c["host"], porta, timeout=20)
            if c["seguranca"] == "starttls":
                srv.starttls(context=ctx)
        with srv:
            if c["usuario"]:
                srv.login(c["usuario"], senha)
            srv.send_message(msg)
    except (OSError, smtplib.SMTPException, ValueError) as e:
        raise RuntimeError(f"Falha ao enviar e-mail: {e}") from e
