"""Baixar todas as senhas (cofre e computadores):  python -m pytest testes/test_exportar_senhas.py -q"""
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from controle_ti import create_app  # noqa: E402
from test_fluxo import instalar, login, post  # noqa: E402


@pytest.fixture()
def app(tmp_path):
    a = create_app(str(tmp_path))
    a.config["SESSION_COOKIE_SECURE"] = False
    return a


def preparar(app):
    cli, _ = instalar(app)
    login(cli, "admin", "SenhaForte123")
    con = sqlite3.connect(app.config["DB_PATH"])
    un = dict(con.execute("SELECT nome, id FROM unidades").fetchall())
    for unidade, sn, host in (("Barra", "SN-BR-1", "VAL-BR-01"), ("Caxias", "SN-CX-1", "VAL-CX-01")):
        r = post(cli, "/estoque/novo", {"unidade_id": un[unidade], "tipo": "Desktop", "status": "Em uso",
                                        "numero_serie": sn, "hostname": host}, pagina="/")
        eid = int(r.location.rstrip("/").split("/")[-1])
        post(cli, f"/estoque/{eid}/senhas/nova", {"tipo": "Administrador local", "usuario": "admin",
                                                 "senha": f"Pc#{unidade}9"}, pagina="/")
    post(cli, "/cofre/novo", {"sistema": "Domínio Web", "usuario": "MARIA", "url": "dominio.com",
                              "senha": "Cofre#Senha1", "notas": "codigo 2FA 123", "unidade_id": ""}, pagina="/")
    post(cli, "/cofre/novo", {"sistema": "Wi-Fi Caxias", "usuario": "rede", "url": "",
                              "senha": "Wifi#Caxias2", "unidade_id": un["Caxias"]}, pagina="/")
    return cli, con, un


def entrar_novo(cli, usuario):
    """Primeiro acesso: entra com a senha provisória e troca para uma pessoal."""
    cli.get("/logout")
    login(cli, usuario, "Provisoria@1")
    post(cli, "/conta/senha", {"atual": "Provisoria@1", "nova": "Pessoal#2026",
                               "confirmacao": "Pessoal#2026"}, pagina="/conta/senha")


def acoes(con):
    return [r[0] for r in con.execute("SELECT acao FROM auditoria ORDER BY id")]


def test_cofre_exporta_com_logo_e_confirmacao(app):
    cli, con, _ = preparar(app)
    assert "Baixar todas as senhas" in cli.get("/cofre").get_data(as_text=True)
    html = cli.get("/cofre/exportar").get_data(as_text=True)
    assert "Confirme a sua senha" in html and "Cofre#Senha1" not in html

    r = post(cli, "/cofre/exportar", {"senha": "errada123"}, pagina="/cofre/exportar")
    html = r.get_data(as_text=True)
    assert "Senha incorreta" in html and "Cofre#Senha1" not in html
    assert "cofre_exportacao_negada" in acoes(con)

    r = post(cli, "/cofre/exportar", {"senha": "SenhaForte123"}, pagina="/cofre/exportar")
    html = r.get_data(as_text=True)
    assert r.status_code == 200
    assert "Cofre#Senha1" in html and "Wifi#Caxias2" in html and "codigo 2FA 123" in html
    assert "logo-termo.jpg" in html and "CONFIDENCIAL" in html and "Geral (todas as unidades)" in html
    assert r.headers["Cache-Control"] == "no-store"
    assert "cofre_senhas_exportadas" in acoes(con)


def test_computadores_exporta_e_respeita_unidades(app):
    cli, con, un = preparar(app)
    assert "Baixar todas as senhas" in cli.get("/estoque").get_data(as_text=True)
    r = post(cli, "/estoque/senhas/exportar", {"senha": "SenhaForte123"}, pagina="/estoque/senhas/exportar")
    html = r.get_data(as_text=True)
    assert "Pc#Barra9" in html and "Pc#Caxias9" in html and "VAL-BR-01" in html
    assert "pc_senhas_exportadas" in acoes(con)

    # técnico só da Barra: não vê a Caxias
    post(cli, "/admin/usuarios/novo", {"usuario": "tec", "nome": "Téc Barra", "perfil": "tecnico",
                                       "unidades": str(un["Barra"]), "ativo": "1",
                                       "senha": "Provisoria@1", "confirmacao": "Provisoria@1"}, pagina="/")
    entrar_novo(cli, "tec")
    r = post(cli, "/estoque/senhas/exportar", {"senha": "Pessoal#2026"}, pagina="/")
    html = r.get_data(as_text=True)
    assert "Pc#Barra9" in html and "Pc#Caxias9" not in html


def test_consulta_nao_exporta(app):
    cli, con, un = preparar(app)
    post(cli, "/admin/usuarios/novo", {"usuario": "ver", "nome": "Só Consulta", "perfil": "consulta",
                                       "todas_unidades": "1", "ativo": "1",
                                       "senha": "Provisoria@1", "confirmacao": "Provisoria@1"}, pagina="/")
    entrar_novo(cli, "ver")
    assert "Baixar todas as senhas" not in cli.get("/estoque").get_data(as_text=True)
    assert cli.get("/estoque/senhas/exportar").status_code == 403
    assert cli.get("/cofre/exportar").status_code == 403
