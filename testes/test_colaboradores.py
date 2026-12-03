"""Ficha do colaborador:  python -m pytest testes/test_colaboradores.py -q"""
import io
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from controle_ti import create_app, seguranca  # noqa: E402
from test_exportar_senhas import entrar_novo  # noqa: E402
from test_fluxo import csrf, post  # noqa: E402
from test_termos import enviar, preparar, termo_json  # noqa: E402

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 200 + b"\xff\xd9"


@pytest.fixture()
def app(tmp_path):
    seguranca._falhas.clear()
    a = create_app(str(tmp_path))
    a.config["SESSION_COOKIE_SECURE"] = False
    return a


def test_ficha_do_colaborador(app):
    cli, con, unidades, eid, cid = preparar(app)
    token = csrf(cli.get("/").get_data(as_text=True))
    cli.post(f"/estoque/{eid}/fotos", data={"_csrf": token, "fotos": [(io.BytesIO(JPEG), "nb.jpg")]},
             content_type="multipart/form-data")
    fid = con.execute("SELECT id FROM equipamento_fotos").fetchone()[0]
    r = enviar(cli, "/termos/novo", termo_json(unidades["Barra"], eid, cid, cargo="Analista", email="maria@val.com"))
    tid = r.get_json()["id"]
    # outro equipamento só com o responsável (sem termo)
    post(cli, "/estoque/novo", {"unidade_id": unidades["Barra"], "tipo": "Monitor", "status": "Em uso",
                                "marca": "LG", "responsavel": "maria da silva", "acao": "salvar"}, pagina="/")

    lista = cli.get("/colaboradores?q=maria").get_data(as_text=True)
    assert "Maria da Silva" in lista and "Gerar ficha" in lista
    assert "Ficha do colaborador" in cli.get(f"/termos/{tid}").get_data(as_text=True)

    r = cli.get("/colaboradores/ficha?nome=MARIA DA SILVA")
    html = r.get_data(as_text=True)
    assert r.status_code == 200
    for trecho in ("FICHA DO COLABORADOR", "Maria da Silva", "123.456.789-00", "Analista", "maria@val.com",
                   "Latitude 3420", "SN-XYZ-99", "Monitor LG", f"/estoque/{eid}/fotos/{fid}",
                   "Domínio Web", "E-mail corporativo", "Ramal 2031"):
        assert trecho in html, trecho
    assert "Provisoria#9" not in html and "Cofre#Senha1" not in html  # nunca mostra senha
    assert cli.get("/colaboradores/ficha?nome=Ninguem").status_code == 404
    assert con.execute("SELECT COUNT(*) FROM auditoria WHERE acao = 'ficha_colaborador_gerada'").fetchone()[0] == 1


def test_ficha_respeita_unidade(app):
    cli, con, unidades, eid, cid = preparar(app)  # termo e equipamento na Barra
    enviar(cli, "/termos/novo", termo_json(unidades["Barra"], eid, cid))
    post(cli, "/admin/usuarios/novo", {"usuario": "tec", "nome": "Téc Caxias", "perfil": "tecnico",
                                       "unidades": str(unidades["Caxias"]), "ativo": "1",
                                       "senha": "Provisoria@1", "confirmacao": "Provisoria@1"}, pagina="/")
    entrar_novo(cli, "tec")
    assert "Maria da Silva" not in cli.get("/colaboradores").get_data(as_text=True)
    assert cli.get("/colaboradores/ficha?nome=Maria da Silva").status_code == 404
