"""Assinatura eletrônica dos termos (híbrida: no próprio sistema + PDF assinado no gov.br).

Rotas da TI (com login): gerar/cancelar/enviar o link, anexar e baixar o PDF do gov.br,
configurar o envio de e-mail.
Rotas públicas (sem login): /assinar/<token>, que o colaborador abre para assinar.
"""
import hashlib
import json
import os
import secrets
from pathlib import Path

from flask import (Blueprint, abort, current_app, flash, g, jsonify, redirect, render_template,
                   request, send_file, url_for)

from .. import assinatura as A
from .. import db
from .. import seguranca as seg
from .. import termos as T
from . import txt
from .termos import obter_termo

bp = Blueprint("assinatura", __name__)


def _link_publico(token: str) -> str:
    return url_for("assinatura.assinar", token=token, _external=True)


def _termo_por_id(tid: int):
    """Termo sem checar o usuário (uso nas páginas públicas, já validadas pelo token)."""
    row = db.get_db().execute("SELECT * FROM termos WHERE id = ?", (tid,)).fetchone()
    if not row:
        abort(404)
    t = dict(row)
    try:
        t["dados"] = json.loads(row["dados"] or "{}")
    except ValueError:
        t["dados"] = {}
    return t


def _email_link(t, token: str):
    link = _link_publico(token)
    nome = (t["dados"].get("nome") or "").split(" ")[0]
    texto = (f"Olá{', ' + nome if nome else ''}!\n\n"
             f"O termo de responsabilidade {t['numero']} está pronto para a sua assinatura eletrônica.\n"
             f"Abra o link abaixo, leia o termo e assine na tela (funciona no celular):\n\n{link}\n\n"
             f"O link vale por {A.VALIDADE_LINK_DIAS} dias e é pessoal. Não encaminhe para outras pessoas.\n\n"
             "TI - Valorização")
    A.enviar_email(t["dados"]["email"], f"Assinatura do termo {t['numero']}", texto)


# ------------------------------------------------------------- rotas da TI ---
@bp.route("/termos/<int:tid>/assinatura/link", methods=["POST"])
@seg.requer_editor
def gerar_link(tid):
    t = obter_termo(tid)
    if t["status"] != "ativo":
        flash("Só é possível assinar termos ativos.", "erro")
        return redirect(url_for("termos.detalhe", tid=tid))
    con = db.get_db()
    token = A.criar_link(con, tid, t["dados"].get("email"), g.usuario.nome)
    T.historico(con, tid, g.usuario.nome, "link de assinatura eletrônica gerado")
    con.commit()
    seg.auditar("termo_link_assinatura", t["numero"])
    if request.form.get("enviar_email") == "1" and t["dados"].get("email"):
        try:
            _email_link(t, token)
            T.historico(con, tid, g.usuario.nome, "link de assinatura enviado por e-mail",
                        t["dados"]["email"])
            con.commit()
            flash(f"Link de assinatura enviado para {t['dados']['email']}.", "ok")
        except RuntimeError as e:
            flash(f"Link gerado, mas o e-mail não foi enviado: {e}", "erro")
    else:
        flash("Link de assinatura gerado. Copie e envie ao colaborador.", "ok")
    return redirect(url_for("termos.detalhe", tid=tid) + "#assinatura")


@bp.route("/termos/<int:tid>/assinatura/enviar", methods=["POST"])
@seg.requer_editor
def enviar_link(tid):
    t = obter_termo(tid)
    con = db.get_db()
    pend = A.link_pendente(con, tid)
    token = A.token_do_link(pend) if pend else None
    if not token or not t["dados"].get("email"):
        abort(400)
    try:
        _email_link(t, token)
        T.historico(con, tid, g.usuario.nome, "link de assinatura enviado por e-mail", t["dados"]["email"])
        con.commit()
        flash(f"Link enviado para {t['dados']['email']}.", "ok")
    except RuntimeError as e:
        flash(str(e), "erro")
    return redirect(url_for("termos.detalhe", tid=tid) + "#assinatura")


@bp.route("/termos/<int:tid>/assinatura/cancelar", methods=["POST"])
@seg.requer_editor
def cancelar_link(tid):
    t = obter_termo(tid)
    con = db.get_db()
    con.execute("UPDATE termo_assinaturas SET status = 'cancelado' WHERE termo_id = ? AND status = 'pendente'",
                (tid,))
    T.historico(con, tid, g.usuario.nome, "link de assinatura cancelado")
    con.commit()
    seg.auditar("termo_link_assinatura_cancelado", t["numero"])
    flash("Link de assinatura cancelado.", "ok")
    return redirect(url_for("termos.detalhe", tid=tid) + "#assinatura")


def _pasta_anexos() -> Path:
    p = Path(current_app.config["PASTA_DADOS"]) / "termos_assinados"
    p.mkdir(parents=True, exist_ok=True)
    return p


@bp.route("/termos/<int:tid>/govbr", methods=["POST"])
@seg.requer_editor
def anexar_govbr(tid):
    t = obter_termo(tid)
    arq = request.files.get("pdf")
    volta = redirect(url_for("termos.detalhe", tid=tid) + "#assinatura")
    if not arq or not arq.filename:
        flash("Escolha o PDF assinado no gov.br.", "erro")
        return volta
    bruto = arq.read(A.MAX_PDF + 1)
    if len(bruto) > A.MAX_PDF:
        flash("O PDF passa de 15 MB.", "erro")
        return volta
    if not A.eh_pdf(bruto):
        flash("O arquivo enviado não é um PDF.", "erro")
        return volta
    sha = hashlib.sha256(bruto).hexdigest()
    con = db.get_db()
    if con.execute("SELECT 1 FROM termo_anexos WHERE termo_id = ? AND sha256 = ?", (tid, sha)).fetchone():
        flash("Este PDF já está anexado ao termo.", "erro")
        return volta
    assinado = A.tem_assinatura_digital(bruto)
    nome_arq = f"{t['numero']}_{db.agora().replace(':', '').replace(' ', '_')}_{sha[:8]}.pdf"
    (_pasta_anexos() / nome_arq).write_bytes(bruto)
    nome_original = os.path.basename(arq.filename)[:150]
    con.execute("INSERT INTO termo_anexos (termo_id, tipo, nome_original, arquivo, tamanho, sha256, "
                "tem_assinatura_digital, enviado_por, enviado_em) VALUES (?, 'govbr', ?, ?, ?, ?, ?, ?, ?)",
                (tid, nome_original, nome_arq, len(bruto), sha, 1 if assinado else 0, g.usuario.nome, db.agora()))
    T.historico(con, tid, g.usuario.nome, "PDF assinado no gov.br anexado", nome_original)
    con.commit()
    seg.auditar("termo_govbr_anexado", f"{t['numero']} {nome_original}")
    if assinado:
        flash("PDF assinado anexado. Para conferir a assinatura, use o validar.iti.gov.br.", "ok")
    else:
        flash("PDF anexado, mas não encontrei assinatura digital nele. Confira se é o arquivo baixado "
              "depois de assinar no gov.br.", "erro")
    return volta


@bp.route("/termos/<int:tid>/anexos/<int:aid>")
def baixar_anexo(tid, aid):
    t = obter_termo(tid)
    r = db.get_db().execute("SELECT * FROM termo_anexos WHERE id = ? AND termo_id = ?", (aid, tid)).fetchone()
    if not r:
        abort(404)
    caminho = _pasta_anexos() / r["arquivo"]
    if not caminho.is_file():
        abort(404, "O arquivo não está mais no servidor.")
    return send_file(caminho, mimetype="application/pdf", as_attachment=True,
                     download_name=f"{t['numero']}_assinado_govbr.pdf")


@bp.route("/termos/<int:tid>/anexos/<int:aid>/excluir", methods=["POST"])
@seg.requer_admin
def excluir_anexo(tid, aid):
    t = obter_termo(tid)
    con = db.get_db()
    r = con.execute("SELECT * FROM termo_anexos WHERE id = ? AND termo_id = ?", (aid, tid)).fetchone()
    if not r:
        abort(404)
    con.execute("DELETE FROM termo_anexos WHERE id = ?", (aid,))
    try:
        (_pasta_anexos() / r["arquivo"]).unlink()
    except OSError:
        pass
    T.historico(con, tid, g.usuario.nome, "PDF do gov.br removido", r["nome_original"])
    con.commit()
    seg.auditar("termo_govbr_removido", f"{t['numero']} {r['nome_original']}")
    flash("PDF removido.", "ok")
    return redirect(url_for("termos.detalhe", tid=tid) + "#assinatura")


# --------------------------------------------------- configuração de e-mail ---
@bp.route("/admin/email", methods=["GET", "POST"])
@seg.requer_admin
def config_email():
    c = A.smtp_config()
    if request.method == "POST":
        novo = {"host": txt(request.form, "host", 150), "porta": txt(request.form, "porta", 5) or "587",
                "seguranca": request.form.get("seguranca") if request.form.get("seguranca") in
                ("starttls", "ssl", "nenhuma") else "starttls",
                "usuario": txt(request.form, "usuario", 150), "remetente": txt(request.form, "remetente", 150),
                "nome_remetente": txt(request.form, "nome_remetente", 100)}
        senha = request.form.get("senha") or None
        if request.form.get("limpar_senha") == "1":
            senha = ""
        A.salvar_smtp(novo, senha)
        db.get_db().commit()
        seg.auditar("email_configurado", novo["host"])
        teste = txt(request.form, "teste_para", 150)
        if teste:
            try:
                A.enviar_email(teste, "Teste do Controle TI",
                               "Este é um e-mail de teste do Controle TI. O envio está funcionando.")
                flash(f"Configuração salva e e-mail de teste enviado para {teste}.", "ok")
            except RuntimeError as e:
                flash(f"Configuração salva, mas o teste falhou: {e}", "erro")
        else:
            flash("Configuração de e-mail salva.", "ok")
        return redirect(url_for("assinatura.config_email"))
    return render_template("email_config.html", c=c, tem_senha=bool(c["senha_enc"]))


# ------------------------------------------------------- páginas públicas ---
def _contexto_publico(row, t, **extra):
    doc = T.para_documento(t["dados"])  # sem senhas: nunca aparecem no link público
    ass = A.para_documento(row, t["numero"], t["dados"]) if row["status"] == "assinado" else None
    return dict(t=t, doc=doc, empresa=T.empresa(), row=row, ass=ass, link_ok=A.link_valido(row),
                exige_codigo=A.exige_codigo(row), email_mascarado=A.mascarar_email(row["email"]),
                csrf=A.csrf_publico(request.view_args["token"]),
                **extra)


@bp.route("/assinar/<token>", methods=["GET", "POST"])
def assinar(token):
    con = db.get_db()
    row = A.buscar_por_token(con, token)
    if not row:
        abort(404, "Link de assinatura inválido.")
    t = _termo_por_id(row["termo_id"])
    erros = []
    form = {}
    if request.method == "POST":
        if not secrets.compare_digest(request.form.get("_csrf", ""), A.csrf_publico(token)):
            abort(400, "Formulário expirado. Recarregue a página.")
        if not A.link_valido(row) or t["status"] != "ativo":
            return redirect(url_for("assinatura.assinar", token=token))
        form = {"nome": txt(request.form, "nome", 150), "cpf": txt(request.form, "cpf", 20)}
        if len(form["nome"].split()) < 2:
            erros.append("Informe seu nome completo.")
        cpf = A.so_digitos(form["cpf"])
        if not A.cpf_valido(cpf):
            erros.append("CPF inválido. Confira os números digitados.")
        if request.form.get("aceite") != "1":
            erros.append("Marque a caixa confirmando que leu e concorda com o termo.")
        imagem = A.validar_imagem(request.form.get("imagem", ""))
        if not imagem:
            erros.append("Desenhe a sua assinatura no quadro.")
        if not erros and A.exige_codigo(row):
            msg = A.conferir_codigo(con, row, request.form.get("codigo", ""))
            if msg:
                erros.append(msg)
        if not erros:
            # o CPF digitado pelo colaborador passa a valer no termo (antes do hash da assinatura)
            cpf_fmt = A.formatar_cpf(cpf)
            if A.so_digitos(t["dados"].get("cpf")) != cpf:
                anterior = t["dados"].get("cpf") or ""
                t["dados"]["cpf"] = cpf_fmt
                con.execute("UPDATE termos SET cpf = ?, dados = ? WHERE id = ?",
                            (cpf_fmt, json.dumps(t["dados"], ensure_ascii=False), t["id"]))
                T.historico(con, t["id"], form["nome"], "CPF informado pelo colaborador na assinatura",
                            f"{anterior} → {cpf_fmt}" if anterior else cpf_fmt)
            codigo = A.registrar(con, row, t["numero"], t["dados"], form["nome"], cpf, imagem,
                                 A.ip_cliente(request), request.headers.get("User-Agent", ""))
            T.historico(con, t["id"], form["nome"], "assinado eletronicamente",
                        f"código {codigo}" + (" · e-mail confirmado" if row["codigo_hash"] else ""))
            con.commit()
            seg.auditar("termo_assinado", f"{t['numero']} {form['nome']} {codigo}", usuario="(colaborador)")
            return redirect(url_for("assinatura.assinar", token=token))
        row = A.buscar_por_token(con, token)
    return render_template("assinar.html", erros=erros, form=form, **_contexto_publico(row, t))


@bp.route("/assinar/<token>/codigo", methods=["POST"])
def enviar_codigo(token):
    con = db.get_db()
    row = A.buscar_por_token(con, token)
    if not row:
        abort(404)
    if not secrets.compare_digest(request.headers.get("X-CSRF-Token", ""), A.csrf_publico(token)):
        return jsonify(erro="Página expirada. Recarregue."), 400
    if not A.link_valido(row) or not A.exige_codigo(row):
        return jsonify(erro="Este link não está mais disponível."), 410
    try:
        codigo = A.gerar_codigo(con, row)
    except ValueError as e:
        return jsonify(erro=str(e)), 429
    t = _termo_por_id(row["termo_id"])
    try:
        A.enviar_email(row["email"], f"Código para assinar o termo {t['numero']}: {codigo}",
                       f"Seu código para assinar o termo de responsabilidade {t['numero']} é:\n\n"
                       f"    {codigo}\n\nEle vale por {A.VALIDADE_CODIGO_MIN} minutos. "
                       "Se você não pediu este código, ignore este e-mail.\n\nTI - Valorização")
    except RuntimeError:
        con.rollback()
        return jsonify(erro="Não foi possível enviar o e-mail agora. Avise a TI."), 502
    con.commit()
    return jsonify(ok=True, msg=f"Código enviado para {A.mascarar_email(row['email'])}. "
                               f"Ele vale por {A.VALIDADE_CODIGO_MIN} minutos.")


# --------------------------------------------- dados para a tela do termo ---
def painel_assinatura(t) -> dict:
    """Informações do quadro "Assinatura eletrônica" na tela do termo."""
    con = db.get_db()
    pend = A.link_pendente(con, t["id"])
    token = A.token_do_link(pend) if pend else None
    assinada = A.ultima_assinatura(con, t["id"])
    token_ass = A.token_do_link(assinada) if assinada else None
    anexos = con.execute("SELECT * FROM termo_anexos WHERE termo_id = ? ORDER BY id DESC", (t["id"],)).fetchall()
    return {
        "ass": A.para_documento(assinada, t["numero"], t["dados"]),
        "link_assinado": _link_publico(token_ass) if token_ass else None,
        "pendente": pend,
        "link": _link_publico(token) if token else None,
        "email": t["dados"].get("email") or "",
        "smtp": A.smtp_configurado(),
        "anexos": anexos,
    }
