"""Fotos dos equipamentos:  python -m pytest testes/test_fotos.py -q"""
import io
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from controle_ti import create_app, fotos, seguranca  # noqa: E402
from test_exportar_senhas import entrar_novo  # noqa: E402
from test_fluxo import csrf, instalar, login, post  # noqa: E402

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 200 + b"\xff\xd9"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100


@pytest.fixture()
def app(tmp_path):
    seguranca._falhas.clear()  # o teste de bloqueio de login usa o mesmo usuário
    a = create_app(str(tmp_path))
    a.config["SESSION_COOKIE_SECURE"] = False
    return a


def enviar(cli, url, dados, arquivos):
    token = csrf(cli.get("/").get_data(as_text=True))
    d = {**dados, "_csrf": token, "fotos": [(io.BytesIO(b), n) for n, b in arquivos]}
    return cli.post(url, data=d, content_type="multipart/form-data")


def test_fotos_no_cadastro_ficha_e_lista(app, tmp_path):
    cli, _ = instalar(app)
    login(cli, "admin", "SenhaForte123")
    con = sqlite3.connect(app.config["DB_PATH"])
    barra = con.execute("SELECT id FROM unidades WHERE nome = 'Barra'").fetchone()[0]
    base = {"unidade_id": barra, "tipo": "Notebook", "status": "Em uso", "marca": "Dell",
            "modelo": "Latitude 3420", "acao": "salvar"}

    # cadastro já com foto; arquivo que não é imagem é recusado sem perder o cadastro
    r = enviar(cli, "/estoque/novo", base, [("frente.jpg", JPEG), ("virus.jpg", b"MZ\x90\x00 nao e foto")])
    assert r.status_code == 302
    eid = int(r.location.rstrip("/").split("/")[-1])
    linhas = con.execute("SELECT id, arquivo, tipo_mime FROM equipamento_fotos WHERE equipamento_id = ?",
                         (eid,)).fetchall()
    assert len(linhas) == 1 and linhas[0][2] == "image/jpeg"
    fid, arquivo = linhas[0][0], linhas[0][1]
    assert (tmp_path / "fotos_equipamentos" / arquivo).read_bytes() == JPEG

    html = cli.get(f"/estoque/{eid}").get_data(as_text=True)
    assert "virus.jpg: use uma foto em JPG, PNG ou WebP." in html
    assert f"/estoque/{eid}/fotos/{fid}" in html and "1 foto adicionada" in html

    # a foto abre e pode ficar no cache do navegador
    r = cli.get(f"/estoque/{eid}/fotos/{fid}")
    assert r.status_code == 200 and r.data == JPEG and r.mimetype == "image/jpeg"
    assert "max-age" in r.headers["Cache-Control"]
    assert cli.get(f"/estoque/{eid}/fotos/9999").status_code == 404

    # miniatura na lista
    assert f"/estoque/{eid}/fotos/{fid}" in cli.get("/estoque").get_data(as_text=True)

    # mais uma pela ficha e pela edição
    assert enviar(cli, f"/estoque/{eid}/fotos", {}, [("etiqueta.png", PNG)]).status_code == 302
    assert enviar(cli, f"/estoque/{eid}/editar", base, [("lateral.jpg", JPEG)]).status_code == 302
    assert con.execute("SELECT COUNT(*) FROM equipamento_fotos WHERE equipamento_id = ?", (eid,)).fetchone()[0] == 3
    assert "image/png" in {r[0] for r in con.execute("SELECT tipo_mime FROM equipamento_fotos")}

    # remover uma foto apaga o arquivo
    token = csrf(cli.get("/").get_data(as_text=True))
    assert cli.post(f"/estoque/{eid}/fotos/{fid}/excluir", data={"_csrf": token}).status_code == 302
    assert not (tmp_path / "fotos_equipamentos" / arquivo).exists()
    assert con.execute("SELECT COUNT(*) FROM equipamento_fotos WHERE equipamento_id = ?", (eid,)).fetchone()[0] == 2

    # limite por equipamento
    enviar(cli, f"/estoque/{eid}/fotos", {}, [(f"f{i}.jpg", JPEG) for i in range(fotos.MAX_POR_EQUIPAMENTO)])
    assert con.execute("SELECT COUNT(*) FROM equipamento_fotos WHERE equipamento_id = ?",
                       (eid,)).fetchone()[0] == fotos.MAX_POR_EQUIPAMENTO

    # excluir o equipamento apaga as fotos do disco
    token = csrf(cli.get("/").get_data(as_text=True))
    assert cli.post(f"/estoque/{eid}/excluir", data={"_csrf": token}).status_code == 302
    assert list((tmp_path / "fotos_equipamentos").iterdir()) == []
    assert con.execute("SELECT COUNT(*) FROM equipamento_fotos").fetchone()[0] == 0


def test_foto_respeita_unidade_e_perfil(app):
    cli, _ = instalar(app)
    login(cli, "admin", "SenhaForte123")
    con = sqlite3.connect(app.config["DB_PATH"])
    un = dict(con.execute("SELECT nome, id FROM unidades").fetchall())
    r = enviar(cli, "/estoque/novo", {"unidade_id": un["Caxias"], "tipo": "Monitor", "status": "Em uso",
                                      "acao": "salvar"}, [("m.jpg", JPEG)])
    eid = int(r.location.rstrip("/").split("/")[-1])
    fid = con.execute("SELECT id FROM equipamento_fotos").fetchone()[0]
    # técnico só da Barra não vê a foto da Caxias nem envia fotos para ela
    post(cli, "/admin/usuarios/novo", {"usuario": "tec", "nome": "Téc Barra", "perfil": "tecnico",
                                       "unidades": str(un["Barra"]), "ativo": "1",
                                       "senha": "Provisoria@1", "confirmacao": "Provisoria@1"}, pagina="/")
    entrar_novo(cli, "tec")
    assert cli.get(f"/estoque/{eid}/fotos/{fid}").status_code == 404
    assert enviar(cli, f"/estoque/{eid}/fotos", {}, [("x.jpg", JPEG)]).status_code == 404
    # consulta (todas as unidades) vê a foto, mas não envia nem remove
    cli.get("/logout")
    login(cli, "admin", "SenhaForte123")
    post(cli, "/admin/usuarios/novo", {"usuario": "ver", "nome": "Só Consulta", "perfil": "consulta",
                                       "todas_unidades": "1", "ativo": "1",
                                       "senha": "Provisoria@1", "confirmacao": "Provisoria@1"}, pagina="/")
    entrar_novo(cli, "ver")
    assert cli.get(f"/estoque/{eid}/fotos/{fid}").status_code == 200
    assert "Adicionar foto" not in cli.get(f"/estoque/{eid}").get_data(as_text=True)
    assert enviar(cli, f"/estoque/{eid}/fotos", {}, [("x.jpg", JPEG)]).status_code == 403
    token = csrf(cli.get("/").get_data(as_text=True))
    assert cli.post(f"/estoque/{eid}/fotos/{fid}/excluir", data={"_csrf": token}).status_code == 403
    assert con.execute("SELECT COUNT(*) FROM equipamento_fotos").fetchone()[0] == 1
