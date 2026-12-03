"""Assinatura eletrônica dos termos:  python -m pytest testes/test_assinatura.py -q"""
import base64
import io
import re
import struct
import sys
import zlib
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from controle_ti import assinatura as A  # noqa: E402
from controle_ti import create_app  # noqa: E402
from test_fluxo import post  # noqa: E402
from test_termos import enviar, preparar, termo_json  # noqa: E402


@pytest.fixture()
def app(tmp_path):
    a = create_app(str(tmp_path))
    a.config["SESSION_COOKIE_SECURE"] = False
    return a


def png_assinatura(w=300, h=100) -> str:
    """PNG real (traço diagonal) em data URL, como o canvas manda."""
    linhas = b""
    for y in range(h):
        linha = bytearray(w * 4)
        x = int(y * w / h)
        linha[x * 4:x * 4 + 4] = b"\x10\x20\x50\xff"
        linhas += b"\x00" + bytes(linha)

    def bloco(tipo, dados):
        return struct.pack(">I", len(dados)) + tipo + dados + struct.pack(">I", zlib.crc32(tipo + dados))
    png = (b"\x89PNG\r\n\x1a\n" + bloco(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) +
           bloco(b"IDAT", zlib.compress(linhas)) + bloco(b"IEND", b""))
    return "data:image/png;base64," + base64.b64encode(png).decode()


def novo_termo(cli, unidades, eid, cid, **extra):
    r = enviar(cli, "/termos/novo", termo_json(unidades["Barra"], eid, cid, **extra))
    assert r.status_code == 200, r.get_data(as_text=True)
    return r.get_json()["id"]


def gerar_link(cli, tid, **dados):
    r = post(cli, f"/termos/{tid}/assinatura/link", dados, pagina=f"/termos/{tid}")
    assert r.status_code == 302
    html = cli.get(f"/termos/{tid}").get_data(as_text=True)
    m = re.search(r'value="(http://[^"]+/assinar/([^"]+))"', html)
    assert m, "link não aparece na tela do termo"
    return m.group(2)


def csrf_publico(html):
    return re.search(r'name="_csrf" value="([^"]+)"', html).group(1)


def test_assinatura_no_sistema_sem_email(app):
    cli, con, unidades, eid, cid = preparar(app)
    tid = novo_termo(cli, unidades, eid, cid)
    numero = con.execute("SELECT numero FROM termos WHERE id = ?", (tid,)).fetchone()[0]
    token = gerar_link(cli, tid)

    # o colaborador abre o link sem login (outro navegador) e não vê senhas
    pub = app.test_client()
    r = pub.get(f"/assinar/{token}")
    html = r.get_data(as_text=True)
    assert r.status_code == 200 and numero in html and "Maria da Silva" in html
    assert "Cofre#Senha1" not in html and "Provisoria#9" not in html
    assert "codigo" not in re.findall(r'name="(\w+)"', html)  # sem e-mail configurado: sem código
    assert "Set-Cookie" not in r.headers  # não cria sessão para o colaborador
    tok = csrf_publico(html)

    base = {"_csrf": tok, "nome": "Maria da Silva", "aceite": "1", "imagem": png_assinatura()}
    # CSRF errado, CPF errado, sem desenho, sem aceite
    assert pub.post(f"/assinar/{token}", data={**base, "_csrf": "x", "cpf": "52998224725"}).status_code == 400
    html = pub.post(f"/assinar/{token}", data={**base, "cpf": "111.111.111-11"}).get_data(as_text=True)
    assert "CPF inválido" in html
    html = pub.post(f"/assinar/{token}", data={**base, "cpf": "52998224725", "imagem": "data:image/png;base64,AAAA"}).get_data(as_text=True)
    assert "Desenhe" in html
    html = pub.post(f"/assinar/{token}", data={**base, "cpf": "52998224725", "aceite": ""}).get_data(as_text=True)
    assert "Marque a caixa" in html
    assert con.execute("SELECT status FROM termo_assinaturas").fetchone()[0] == "pendente"

    r = pub.post(f"/assinar/{token}", data={**base, "cpf": "529.982.247-25"},
                 headers={"X-Real-IP": "200.1.2.3", "User-Agent": "Celular de teste"})
    assert r.status_code == 302
    row = con.execute("SELECT * FROM termo_assinaturas").fetchone()
    cols = [c[0] for c in con.execute("SELECT * FROM termo_assinaturas").description]
    row = dict(zip(cols, row))
    assert row["status"] == "assinado" and row["ip"] == "200.1.2.3" and row["cpf"] == "52998224725"
    assert row["user_agent"] == "Celular de teste" and re.fullmatch(r"[A-Z2-9]{4}-[A-Z2-9]{4}", row["codigo_verificacao"])
    assert len(row["hash_documento"]) == 64 and row["email_confirmado"] == 0
    # o CPF digitado pelo colaborador passa a valer no termo (antes era 123.456.789-00)
    cpf_termo, dados_txt = con.execute("SELECT cpf, dados FROM termos WHERE id = ?", (tid,)).fetchone()
    assert cpf_termo == "529.982.247-25" and '"cpf": "529.982.247-25"' in dados_txt
    assert "CPF informado pelo colaborador na assinatura" in [
        h[0] for h in con.execute("SELECT acao FROM termo_historico WHERE termo_id = ?", (tid,))]

    # depois de assinar, o link mostra o termo assinado com o comprovante; não aceita nova assinatura
    html = pub.get(f"/assinar/{token}").get_data(as_text=True)
    assert "Termo assinado com sucesso" in html and row["codigo_verificacao"] in html
    assert "Comprovante de assinatura eletrônica" in html and 'name="imagem"' not in html
    pub.post(f"/assinar/{token}", data={**base, "cpf": "52998224725"})
    assert con.execute("SELECT COUNT(*) FROM termo_assinaturas WHERE status = 'assinado'").fetchone()[0] == 1

    # tela do termo, impressão e lista mostram a assinatura
    html = cli.get(f"/termos/{tid}").get_data(as_text=True)
    assert "Assinado por Maria da Silva" in html and row["hash_documento"] in html
    assert "Ver termo assinado" in html and f"/assinar/{token}" in html
    html = cli.get(f"/termos/{tid}/imprimir").get_data(as_text=True)
    assert 'class="sig assinada"' in html and "data:image/png;base64," in html and "200.1.2.3" in html
    assert "Assinado eletronicamente" in cli.get("/termos").get_data(as_text=True)
    hist = [h[0] for h in con.execute("SELECT acao FROM termo_historico WHERE termo_id = ?", (tid,))]
    assert "assinado eletronicamente" in hist

    # editar o termo depois de assinado invalida a assinatura (hash não confere mais)
    ed = termo_json(unidades["Barra"], eid, cid, cargo="Gerente")
    for i, a in enumerate(ed["acessos"]):
        a["orig"] = i
        a.pop("senha", None)
        a["usar_cofre"] = False
    assert enviar(cli, f"/termos/{tid}/editar", ed).status_code == 200
    html = cli.get(f"/termos/{tid}/imprimir").get_data(as_text=True)
    assert "alterado depois da assinatura" in html and 'class="sig assinada"' not in html
    assert "alterado depois da assinatura eletrônica" in [
        h[0] for h in con.execute("SELECT acao FROM termo_historico WHERE termo_id = ?", (tid,))]

    # um link novo cancela o anterior
    token2 = gerar_link(cli, tid)
    token3 = gerar_link(cli, tid)
    assert token2 != token3
    assert "não está mais disponível" in pub.get(f"/assinar/{token2}").get_data(as_text=True)
    assert pub.get("/assinar/token-que-nao-existe").status_code == 404


def test_link_expirado_e_cancelado(app):
    cli, con, unidades, eid, cid = preparar(app)
    tid = novo_termo(cli, unidades, eid, cid)
    token = gerar_link(cli, tid)
    con.execute("UPDATE termo_assinaturas SET expira_em = '2000-01-01 00:00:00'")
    con.commit()
    pub = app.test_client()
    html = pub.get(f"/assinar/{token}").get_data(as_text=True)
    assert "não está mais disponível" in html
    with app.app_context():
        tok = A.csrf_publico(token)
    pub.post(f"/assinar/{token}", data={"_csrf": tok, "nome": "Maria da Silva", "cpf": "52998224725",
                                        "aceite": "1", "imagem": png_assinatura()})
    assert con.execute("SELECT status FROM termo_assinaturas").fetchone()[0] == "pendente"

    token = gerar_link(cli, tid)
    post(cli, f"/termos/{tid}/assinatura/cancelar", pagina=f"/termos/{tid}")
    assert "não está mais disponível" in pub.get(f"/assinar/{token}").get_data(as_text=True)


def test_assinatura_com_codigo_por_email(app, monkeypatch):
    enviados = []
    monkeypatch.setattr(A, "enviar_email", lambda para, assunto, texto, html=None: enviados.append((para, assunto, texto)))
    cli, con, unidades, eid, cid = preparar(app)
    # configura o SMTP pela tela de administração (senha gravada cifrada)
    r = post(cli, "/admin/email", {"host": "smtp.exemplo.com", "porta": "587", "seguranca": "starttls",
                                   "usuario": "ti@val.com", "senha": "SenhaSmtp#1", "remetente": "ti@val.com",
                                   "nome_remetente": "TI"}, pagina="/admin/email")
    assert r.status_code == 302
    cfg = con.execute("SELECT valor FROM config WHERE chave = 'email_smtp'").fetchone()[0]
    assert "SenhaSmtp#1" not in cfg and "smtp.exemplo.com" in cfg

    tid = novo_termo(cli, unidades, eid, cid, email="maria@val.com")
    token = gerar_link(cli, tid, enviar_email="1")
    assert enviados[-1][0] == "maria@val.com" and token in enviados[-1][2]

    pub = app.test_client()
    html = pub.get(f"/assinar/{token}").get_data(as_text=True)
    assert 'name="codigo"' in html and "ma•••@val.com" in html
    tok = csrf_publico(html)
    base = {"_csrf": tok, "nome": "Maria da Silva", "cpf": "52998224725", "aceite": "1", "imagem": png_assinatura()}

    # sem pedir código não assina
    html = pub.post(f"/assinar/{token}", data={**base, "codigo": "123456"}).get_data(as_text=True)
    assert "Enviar código" in html
    assert pub.post(f"/assinar/{token}/codigo", headers={"X-CSRF-Token": "errado"}).status_code == 400
    r = pub.post(f"/assinar/{token}/codigo", headers={"X-CSRF-Token": tok})
    assert r.status_code == 200, r.get_data(as_text=True)
    codigo = re.search(r"\b(\d{6})\b", enviados[-1][2]).group(1)
    # pedir de novo logo em seguida é bloqueado
    assert pub.post(f"/assinar/{token}/codigo", headers={"X-CSRF-Token": tok}).status_code == 429

    errado = "000000" if codigo != "000000" else "111111"
    assert "Código incorreto" in pub.post(f"/assinar/{token}", data={**base, "codigo": errado}).get_data(as_text=True)
    r = pub.post(f"/assinar/{token}", data={**base, "codigo": codigo})
    assert r.status_code == 302
    em, conf = con.execute("SELECT email, email_confirmado FROM termo_assinaturas WHERE status = 'assinado'").fetchone()
    assert (em, conf) == ("maria@val.com", 1)
    assert "código enviado ao e-mail maria@val.com" in cli.get(f"/termos/{tid}/imprimir").get_data(as_text=True)


def test_anexo_govbr(app, tmp_path):
    cli, con, unidades, eid, cid = preparar(app)
    tid = novo_termo(cli, unidades, eid, cid)

    def anexar(conteudo, nome="termo_assinado.pdf"):
        import test_fluxo
        token = test_fluxo.csrf(cli.get(f"/termos/{tid}").get_data(as_text=True))
        return cli.post(f"/termos/{tid}/govbr", data={"_csrf": token, "pdf": (io.BytesIO(conteudo), nome)},
                        content_type="multipart/form-data", follow_redirects=True).get_data(as_text=True)

    assert "não é um PDF" in anexar(b"nao sou pdf", "x.pdf")
    pdf = (b"%PDF-1.7\n1 0 obj<</Type/Sig/Filter/Adobe.PPKLite/SubFilter/ETSI.CAdES.detached"
           b"/ByteRange[0 10 20 30]/Contents<00>>>endobj\n%%EOF")
    html = anexar(pdf)
    assert "PDF assinado anexado" in html and "com assinatura digital" in html
    assert "já está anexado" in anexar(pdf)
    aid, arquivo = con.execute("SELECT id, arquivo FROM termo_anexos").fetchone()
    assert (tmp_path / "termos_assinados" / arquivo).read_bytes() == pdf
    r = cli.get(f"/termos/{tid}/anexos/{aid}")
    assert r.status_code == 200 and r.data == pdf and r.mimetype == "application/pdf"
    assert "PDF gov.br anexado" in cli.get("/termos").get_data(as_text=True)
    assert "sem assinatura digital" in anexar(b"%PDF-1.4\n%%EOF", "sem_assinatura.pdf")
    # sem login não baixa
    assert app.test_client().get(f"/termos/{tid}/anexos/{aid}").status_code == 302
