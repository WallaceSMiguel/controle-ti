"""Relatório com todas as senhas (cofre ou equipamentos), com a logo da Valorização.

Fluxo seguro: o usuário confirma a própria senha, o relatório é montado só com o que
ele pode ver (unidades liberadas), sai sem cache e cada geração fica na auditoria.
"""
from flask import g, render_template, request
from werkzeug.security import check_password_hash

from . import db
from . import seguranca as seg


def confirmar_e_gerar(tipo: str, titulo: str, montar):
    """GET mostra a confirmação; POST com a senha correta mostra o relatório.

    montar(dek) -> (colunas, grupos) onde grupos = [(nome_do_grupo, [linhas])].
    """
    erro = None
    if request.method == "POST":
        row = db.get_db().execute("SELECT senha_hash FROM usuarios WHERE id = ?",
                                  (g.usuario.id,)).fetchone()
        if not row or not check_password_hash(row["senha_hash"], request.form.get("senha", "")):
            seg.auditar(f"{tipo}_exportacao_negada", "Senha de confirmação incorreta")
            erro = "Senha incorreta."
        else:
            colunas, grupos = montar(seg.dek_atual())
            total = sum(len(linhas) for _, linhas in grupos)
            seg.auditar(f"{tipo}_senhas_exportadas", f"{total} senhas")
            return render_template("senhas_relatorio.html", titulo=titulo, colunas=colunas,
                                   grupos=grupos, total=total, gerado_em=db.agora())
    return render_template("senhas_confirmar.html", titulo=titulo, erro=erro)
