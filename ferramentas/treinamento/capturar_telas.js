// Rode com o servidor.py no ar, logo após o dados_exemplo.py (a usuária maria ainda tem a senha provisória).
const {chromium}=require('playwright');const fs=require('fs');fs.mkdirSync('telas',{recursive:true});
(async()=>{
const b=await chromium.launch();const ctx=await b.newContext({viewport:{width:1440,height:860},deviceScaleFactor:2,locale:'pt-BR'});
const p=await ctx.newPage();const B='http://127.0.0.1:5055';const S=n=>p.screenshot({path:`telas/${n}.png`});
await p.goto(B+'/login');await S('01-login');
await p.fill('[name=usuario]','maria');await p.fill('[name=senha]','Provisoria@2026');await S('02-login-preenchido');
await p.click('button[type=submit]');await p.waitForLoadState();console.log('apos login',p.url());await S('03-trocar-senha');
await p.fill('[name=atual]','Provisoria@2026');await p.fill('[name=nova]','MinhaSenha#Forte9');await p.fill('[name=confirmacao]','MinhaSenha#Forte9');await S('04-trocar-senha-preenchido');
await p.click('button[type=submit]');await p.waitForLoadState();console.log('apos troca',p.url());await S('05-painel');
await p.goto(B+'/estoque');await S('06-equipamentos');
await p.goto(B+'/estoque?q=Dell');await S('07-equipamentos-busca');
await p.goto(B+'/estoque/5');await S('08-equipamento-detalhe');
await p.goto(B+'/estoque/novo');await S('09-equipamento-novo');
await p.goto(B+'/termos');await S('10-termos');
await p.goto(B+'/termos/novo');await p.waitForTimeout(800);await S('11-termo-novo');
await p.goto(B+'/termos/2/editar');await p.waitForTimeout(800);await S('11b-termo-faros');
await p.goto(B+'/termos/1');await S('12-termo-detalhe');
await p.goto(B+'/cofre');await S('13-cofre');
const rv=await p.$('button[data-revelar], .revelar, button:has-text("Mostrar"), button:has-text("Ver")');console.log('revelar',!!rv);
if(rv){await rv.click();await p.waitForTimeout(800);await S('14-cofre-revelado');}
await p.goto(B+'/cofre/novo');await S('15-cofre-novo');
await p.goto(B+'/');const sair=await p.$('a[href="/logout"]');console.log('sair',!!sair);
await b.close()})();
