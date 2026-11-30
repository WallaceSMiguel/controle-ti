// Mede onde ficam os destaques (anéis laranja) de cada tela. Rode depois do capturar_telas.js.
const {chromium}=require('playwright');const fs=require('fs');
(async()=>{
const b=await chromium.launch();const ctx=await b.newContext({viewport:{width:1440,height:860},deviceScaleFactor:2,locale:'pt-BR'});
const p=await ctx.newPage();const B='http://127.0.0.1:5055';const out={};
const bx=async(n,sel)=>{try{const l=p.locator(sel).first();const r=await l.boundingBox({timeout:3000});out[n]=out[n]||[];out[n].push(r)}catch(e){console.log('falhou',n,sel)}};
await p.goto(B+'/login');await bx('01-login','form');
await p.fill('[name=usuario]','maria');await p.fill('[name=senha]','MinhaSenha#Forte9');await p.click('button[type=submit]');await p.waitForLoadState();
await bx('05-painel','text=Cadastrar equipamento');await bx('05-painel','.lateral .menu');
await p.goto(B+'/estoque');await bx('06-equipamentos','form');await bx('06-equipamentos','text=Exportar para Excel');
await p.goto(B+'/estoque/5');await bx('08-equipamento-detalhe','text=Termos de responsabilidade');await bx('08-equipamento-detalhe','text=Gerar termo');
await p.goto(B+'/estoque/novo');await bx('09-equipamento-novo','text=Preencher pelo msinfo32');
await p.goto(B+'/termos/novo');await p.waitForTimeout(600);await bx('11-termo-novo','#termo-editor');
await p.goto(B+'/termos/2/editar');await p.waitForTimeout(800);await bx('11b-termo-faros','.doc-logo, #termo-editor img');
await p.goto(B+'/termos/1');await bx('12-termo-detalhe','text=Imprimir / PDF');await bx('12-termo-detalhe','text=Atualizar situação');
await p.goto(B+'/cofre');await bx('13-cofre','[data-revelar]');await bx('13-cofre','[data-copiar]');
await bx('perfil','.perfil');
await p.goto(B+'/conta/senha');await bx('03-trocar-senha','form');
fs.writeFileSync('caixas.json',JSON.stringify(out,null,1));await b.close()})();
