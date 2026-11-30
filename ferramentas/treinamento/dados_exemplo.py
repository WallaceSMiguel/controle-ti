"""Cria um banco de DEMONSTRAÇÃO (dados fictícios) em ferramentas/treinamento/dados.
Nunca aponte para o banco de produção."""
import sys, sqlite3, shutil, json, re
from pathlib import Path
RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ)); sys.path.insert(0, str(RAIZ / 'testes'))
from controle_ti import create_app
from test_fluxo import instalar, login, post
pasta = Path(__file__).resolve().parent / 'dados'; shutil.rmtree(pasta, ignore_errors=True)
app = create_app(str(pasta)); app.config["SESSION_COOKIE_SECURE"] = False
cli, _ = instalar(app)
login(cli, "admin", "SenhaForte123")
con = sqlite3.connect(app.config["DB_PATH"])
un = dict(con.execute("SELECT nome, id FROM unidades").fetchall())
eqs = [
 ("Del Castilho (Matriz)","Notebook","Em uso","Dell","Latitude 5440","DL5440-001","VAL-0101","VAL-DC-01","João Pereira","Fiscal"),
 ("Del Castilho (Matriz)","Desktop","Em uso","Lenovo","ThinkCentre M70q","LNV-M70-88","VAL-0102","VAL-DC-02","Fernanda Lima","Contábil"),
 ("Del Castilho (Matriz)","Monitor","Em uso","LG","24MK430H","LG24-3321","VAL-0103","","Fernanda Lima","Contábil"),
 ("Barra","Notebook","Em estoque","Dell","Latitude 3420","DL3420-077","VAL-0201","VAL-BR-01","",""),
 ("Barra","Desktop","Em uso","HP","ProDesk 400 G7","HP400-5521","VAL-0202","VAL-BR-02","Carlos Mendes","DP"),
 ("Barra","Impressora","Em uso","Brother","DCP-L5652DN","BR-L5652-9","VAL-0203","","Recepção","Administrativo"),
 ("Caxias","Notebook","Em manutenção","Lenovo","IdeaPad 3","LNV-IP3-401","VAL-0301","VAL-CX-01","",""),
 ("Caxias","Desktop","Em uso","Dell","OptiPlex 3080","DL3080-212","VAL-0302","VAL-CX-02","Paula Rocha","Fiscal"),
]
ids={}
for u,t,s,m,mo,sn,pat,h,r,se in eqs:
    rr = post(cli, "/estoque/novo", {"unidade_id":un[u],"tipo":t,"status":s,"marca":m,"modelo":mo,"numero_serie":sn,"patrimonio":pat,"hostname":h,"responsavel":r,"setor":se}, pagina="/")
    ids[pat]=int(rr.location.rstrip('/').split('/')[-1])
cof=[("Domínio Web","CARLOS.MENDES","https://www.dominioweb.com.br","Dom#2026Web",""),
     ("E-mail corporativo","carlos.mendes@valorizacao.com","https://outlook.office.com","Mail#Carl0s",""),
     ("e-CAC (Receita Federal)","certificado digital","https://cav.receita.fazenda.gov.br","Cert#Rf2026",""),
     ("Wi-Fi Barra","VALORIZACAO-BARRA","","WifiBarra@2026",str(un["Barra"]))]
for s,u,url,pw,uid in cof:
    post(cli,"/cofre/novo",{"sistema":s,"usuario":u,"url":url,"senha":pw,"unidade_id":uid},pagina="/")
# usuario tecnico
post(cli,"/admin/usuarios/novo",{"usuario":"maria","nome":"Maria Souza","perfil":"tecnico","acesso_cofre":"1","todas_unidades":"1","ativo":"1","senha":"Provisoria@2026","confirmacao":"Provisoria@2026"},pagina="/")
print(con.execute("select usuario,perfil,acesso_cofre from usuarios").fetchall())
# termo
def csrf_de(c): return re.search(r'name="csrf" content="([^"]+)"', c.get("/").get_data(as_text=True)).group(1)
cid = con.execute("SELECT id FROM cofre WHERE sistema='Domínio Web'").fetchone()[0]
d={"tipo":"completo","unidade_id":un["Barra"],"nome":"Carlos Mendes","cpf":"123.456.789-00","setor":"DP","local":"Rio de Janeiro - RJ","data":"2026-11-27","recNome":"Maria Souza",
   "itens":[{"equipamento_id":ids["VAL-0202"],"item":"","serie":"","qtd":1,"estado":"Bom","obs":"com teclado e mouse"}],
   "acessos":[{"cofre_id":cid,"sistema":"","usuario":"CARLOS.MENDES","detalhe":"","usar_cofre":True},{"sid":"email","sistema":"E-mail corporativo","usuario":"carlos.mendes@valorizacao.com","senha":"Mail#Carl0s"}]}
r=cli.post("/termos/novo",json={"dados":d},headers={"X-CSRF-Token":csrf_de(cli)}); print(r.status_code, r.get_json())
print(con.execute("select count(*) from equipamentos").fetchone(), con.execute("select count(*) from cofre").fetchone())
# segundo termo, da unidade Faros (mostra a logo da Faros)
d2 = dict(d, unidade_id=un["Faros"], nome="Juliana Faria", cpf="987.654.321-00", setor="Atendimento",
          itens=[{"equipamento_id": ids["VAL-0201"], "item": "", "serie": "", "qtd": 1, "estado": "Bom", "obs": "com carregador"}],
          acessos=[{"sid": "email", "sistema": "E-mail corporativo", "usuario": "juliana.faria@faros.com", "senha": "Mail#Jul1ana"}])
r = cli.post("/termos/novo", json={"dados": d2}, headers={"X-CSRF-Token": csrf_de(cli)}); print(r.status_code, r.get_json())

