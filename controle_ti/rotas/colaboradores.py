"""Colaboradores e a ficha completa de cada um.

Não existe um cadastro próprio de colaboradores: eles aparecem como
"responsável" nos equipamentos e como "colaborador" nos termos. A ficha junta
tudo pelo nome (sem diferenciar maiúsculas): dados pessoais do termo mais
recente, equipamentos sob responsabilidade (com foto), acessos dos termos
ativos (nunca com senha) e todos os termos.
"""
import json

from flask import Blueprint, abort, g, render_template, request

from .. import db, fotos
from .. import seguranca as seg
from .. import termos as T

bp = Blueprint("colaboradores", __name__)

CAMPOS_PESSOAIS = ["cpf", "rg", "cargo", "setor", "email", "endereco"]


def _nome(valor) -> str:
    return " ".join((valor or "").split())[:200]


@bp.route("/colaboradores")
def lista():
    q = _nome(request.args.get("q"))
    con = db.get_db()
    f_e, p_e = g.usuario.filtro_unidade("e.unidade_id")
    f_t, p_t = g.usuario.filtro_unidade("t.unidade_id")
    pessoas: dict[str, dict] = {}

    def pessoa(nome):
        chave = nome.lower()
        if chave not in pessoas:
            pessoas[chave] = {"nome": nome, "equipamentos": 0, "termos_ativos": 0, "termos": 0,
                              "setor": "", "unidades": set(), "ultimo": ""}
        return pessoas[chave]

    for r in con.execute(f"SELECT TRIM(e.responsavel) nome, e.setor, un.nome unidade FROM equipamentos e "
                         f"JOIN unidades un ON un.id = e.unidade_id "
                         f"WHERE TRIM(COALESCE(e.responsavel, '')) != '' AND e.status != 'Baixado' AND {f_e}", p_e):
        p = pessoa(_nome(r["nome"]))
        p["equipamentos"] += 1
        p["setor"] = p["setor"] or (r["setor"] or "")
        p["unidades"].add(r["unidade"])
    for r in con.execute(f"SELECT TRIM(t.colaborador) nome, t.status, t.unidade_nome, t.criado_em FROM termos t "
                         f"WHERE TRIM(t.colaborador) != '' AND {f_t} ORDER BY t.criado_em", p_t):
        p = pessoa(_nome(r["nome"]))
        p["termos"] += 1
        p["termos_ativos"] += r["status"] == "ativo"
        if r["unidade_nome"]:
            p["unidades"].add(r["unidade_nome"])
        p["ultimo"] = max(p["ultimo"], r["criado_em"] or "")
    itens = sorted(pessoas.values(), key=lambda p: p["nome"].lower())
    if q:
        itens = [p for p in itens if q.lower() in p["nome"].lower()]
    return render_template("colaboradores_lista.html", itens=itens, q=q)


def montar_ficha(nome: str) -> dict:
    con = db.get_db()
    f_t, p_t = g.usuario.filtro_unidade("t.unidade_id")
    termos = []
    for r in con.execute(f"SELECT t.* FROM termos t WHERE TRIM(t.colaborador) = ? COLLATE NOCASE AND {f_t} "
                         f"ORDER BY t.criado_em DESC, t.id DESC", [nome] + p_t):
        t = dict(r)
        try:
            t["dados"] = json.loads(r["dados"] or "{}")
        except ValueError:
            t["dados"] = {}
        termos.append(t)

    # dados pessoais: o termo mais recente que tiver cada campo
    pessoais = {c: "" for c in CAMPOS_PESSOAIS}
    for t in termos:
        for c in CAMPOS_PESSOAIS:
            if not pessoais[c] and str(t["dados"].get(c) or "").strip():
                pessoais[c] = str(t["dados"][c]).strip()

    # equipamentos: responsável hoje + vinculados a termos ativos
    f_e, p_e = g.usuario.filtro_unidade("e.unidade_id")
    ids_termo = [t["id"] for t in termos if t["status"] == "ativo"]
    cond = "TRIM(e.responsavel) = ? COLLATE NOCASE"
    params = [nome]
    if ids_termo:
        cond = (f"({cond} OR e.id IN (SELECT equipamento_id FROM termo_equipamentos "
                f"WHERE termo_id IN ({','.join('?' * len(ids_termo))})))")
        params += ids_termo
    equipamentos = []
    for r in con.execute(
            f"SELECT e.*, un.nome unidade, h.processador, h.memoria_gb, h.armazenamento, h.sistema_operacional "
            f"FROM equipamentos e JOIN unidades un ON un.id = e.unidade_id "
            f"LEFT JOIN hardware h ON h.equipamento_id = e.id "
            f"WHERE {cond} AND e.status != 'Baixado' AND {f_e} ORDER BY e.tipo, e.patrimonio", params + p_e):
        e = dict(r)
        e["fotos"] = [f["id"] for f in fotos.listar(con, e["id"])]
        e["termos"] = [x["numero"] for x in con.execute(
            "SELECT t.numero FROM termos t JOIN termo_equipamentos te ON te.termo_id = t.id "
            "WHERE te.equipamento_id = ? AND t.status = 'ativo' AND TRIM(t.colaborador) = ? COLLATE NOCASE",
            (e["id"], nome))]
        equipamentos.append(e)

    # acessos dos termos ativos (sem senha)
    acessos = []
    for t in termos:
        if t["status"] != "ativo":
            continue
        for a in t["dados"].get("acessos") or []:
            if isinstance(a, dict) and (a.get("sistema") or a.get("usuario")):
                acessos.append({"sistema": a.get("sistema") or "", "usuario": a.get("usuario") or "",
                                "detalhe": a.get("detalhe") or a.get("link") or "", "termo": t["numero"]})

    unidade = next((t["unidade_nome"] for t in termos if t["unidade_nome"]), "") or \
        next((e["unidade"] for e in equipamentos), "")
    setor = pessoais["setor"] or next((e["setor"] for e in equipamentos if e["setor"]), "")
    nome_exibido = next((_nome(t["colaborador"]) for t in termos), "") or \
        next((_nome(e["responsavel"]) for e in equipamentos if e["responsavel"]), nome)
    return {"nome": nome_exibido, "pessoais": dict(pessoais, setor=setor), "unidade": unidade,
            "termos": termos, "equipamentos": equipamentos, "acessos": acessos}


@bp.route("/colaboradores/ficha")
def ficha():
    nome = _nome(request.args.get("nome"))
    if not nome:
        abort(404)
    f = montar_ficha(nome)
    if not f["termos"] and not f["equipamentos"]:
        abort(404, "Nenhum equipamento ou termo encontrado para este colaborador.")
    seg.auditar("ficha_colaborador_gerada", f["nome"])
    return render_template("colaborador_ficha.html", f=f, empresa=T.empresa(), status_termo=T.STATUS,
                           tipos_termo=T.TIPOS, agora=db.agora())
