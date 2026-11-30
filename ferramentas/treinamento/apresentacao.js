// Gera o PowerPoint: node apresentacao.js  (precisa de pptxgenjs e sharp)
const pptxgen=require('pptxgenjs');const fs=require('fs');const sharp=require('sharp');
const slides=JSON.parse(fs.readFileSync('slides.json'));const cx=JSON.parse(fs.readFileSync('caixas.json'));
const THEME={name:'Valorizacao',headFontFace:'Arial',bodyFontFace:'Arial',colors:{dk1:'14161B',lt1:'FFFFFF',dk2:'23262D',lt2:'C9CDD4',accent1:'F04E0F',accent2:'FF6A2B',accent3:'9AA0AA',accent4:'2E7D32',accent5:'1F6FB2',accent6:'7D838E',hlink:'FF6A2B',folHlink:'FF8A55'}};
const uni=bs=>{const x=Math.min(...bs.map(b=>b.x)),y=Math.min(...bs.map(b=>b.y)),X=Math.max(...bs.map(b=>b.x+b.width)),Y=Math.max(...bs.map(b=>b.y+b.height));return{x,y,width:X-x,height:Y-y}};
const boxDe=s=>{if(!s.caixa)return null;const bs=cx[s.caixa];if(s.caixa_idx!==undefined)return bs[s.caixa_idx];if(s.caixa==='08-equipamento-detalhe')return bs[1];if(['06-equipamentos','12-termo-detalhe'].includes(s.caixa))return bs[0];return uni(bs)};
(async()=>{
const logo=(await sharp('logo.svg',{density:600}).resize(256,256).png().toBuffer()).toString('base64');
const pres=new pptxgen();pres.layout='LAYOUT_WIDE';pres.theme={headFontFace:'Arial',bodyFontFace:'Arial'};
pres.title='Como usar o Controle TI';pres.author='Wallace Silvano Miguel';pres.company='Valorização Assessoria Contábil';
pres.defineSlideMaster({title:'CAPA',background:{color:'14161B'},objects:[
 {placeholder:{options:{name:'title',type:'title',x:0.8,y:4.05,w:11.73,h:1.0,fontSize:44,bold:true,color:'FFFFFF',align:'center',valign:'middle',margin:0},text:''}},
 {placeholder:{options:{name:'body',type:'body',x:0.8,y:5.1,w:11.73,h:0.6,fontSize:20,color:'C9CDD4',align:'center',valign:'top',margin:0},text:''}}]});
pres.defineSlideMaster({title:'PASSO',background:{color:'14161B'},objects:[
 {image:{x:0.6,y:0.45,w:0.5,h:0.5,data:'image/png;base64,'+logo}},
 {text:{text:'Valorização · Controle de TI',options:{x:1.2,y:0.45,w:4,h:0.5,fontSize:14,bold:true,color:'C9CDD4',valign:'middle',margin:0}}},
 {placeholder:{options:{name:'title',type:'title',x:0.6,y:1.75,w:4.6,h:1.4,fontSize:36,bold:true,color:'FFFFFF',align:'left',valign:'top',margin:0},text:''}},
 {placeholder:{options:{name:'body',type:'body',x:0.6,y:3.2,w:4.6,h:1.25,fontSize:16,color:'C9CDD4',align:'left',valign:'top',margin:0},text:''}}],
 slideNumber:{x:12.3,y:6.95,w:0.6,h:0.3,fontSize:10,color:'9AA0AA'}});
pres.addSection({title:'Guia do Controle TI'});
let n=0;const total=slides.filter(s=>!s.tipo).length;
for(const s of slides){
 if(s.tipo){
  const sl=pres.addSlide({masterName:'CAPA',sectionTitle:'Guia do Controle TI'});
  sl.addShape(pres.shapes.ROUNDED_RECTANGLE,{x:3.9,y:1.1,w:5.53,h:2.45,fill:{color:'F7F7F7'},rectRadius:0.2,line:{type:'none'},objectName:'Fundo da logo'});
  sl.addImage({path:'logo-valorizacao.png',x:4.17,y:1.57,w:5.0,h:1.4,objectName:'Logo Valorização',altText:'Valorização Assessoria Contábil'});
  sl.addText(s.titulo,{placeholder:'title'});sl.addText(s.texto,{placeholder:'body'});
  if(s.tipo==='capa')sl.addText([{text:'valorizacaocontroleti.pythonanywhere.com',options:{hyperlink:{url:'https://valorizacaocontroleti.pythonanywhere.com/login'}}}],{isTextBox:true,x:0.8,y:5.9,w:11.73,h:0.5,fontSize:18,bold:true,color:'FF6A2B',align:'center',margin:0,objectName:'Endereço'});
  sl.addNotes(s.tipo==='capa'?'Este guia mostra, em poucos passos, como entrar no Controle TI e usar as principais telas.':'Em caso de dúvida, procure Wallace Silvano Miguel, Analista de Sistemas.');
  continue;}
 n++;const sl=pres.addSlide({masterName:'PASSO',sectionTitle:'Guia do Controle TI'});
 sl.addText(`Passo ${n} de ${total}`,{isTextBox:true,x:0.6,y:1.3,w:4.6,h:0.35,fontSize:16,bold:true,color:'FF6A2B',margin:0,objectName:'Número do passo'});
 sl.addText(s.titulo,{placeholder:'title'});sl.addText(s.texto,{placeholder:'body'});
 (s.pontos||[]).forEach((t,i)=>{const y=4.6+i*0.62;
  sl.addShape(pres.shapes.OVAL,{x:0.6,y:y+0.02,w:0.32,h:0.32,fill:{color:'F04E0F'},line:{type:'none'},objectName:`Marcador ${i+1}`});
  sl.addText('✓',{isTextBox:true,x:0.6,y:y+0.02,w:0.32,h:0.32,fontSize:12,bold:true,color:'FFFFFF',align:'center',valign:'middle',margin:0,objectName:`Check ${i+1}`});
  sl.addText(t,{isTextBox:true,x:1.1,y:y-0.04,w:4.1,h:0.5,fontSize:15,color:'FFFFFF',valign:'top',margin:0,objectName:`Ponto ${i+1}`});});
 const X=5.6,Y=1.4,W=7.2,H=W*860/1440;
 sl.addShape(pres.shapes.RECTANGLE,{x:X,y:Y-0.3,w:W,h:0.3,fill:{color:'E9EBEF'},line:{type:'none'},objectName:'Barra do navegador',shadow:{type:'outer',color:'000000',opacity:0.5,blur:20,offset:6,angle:90}});
 ['FF5F57','FEBC2E','28C840'].forEach((c,i)=>sl.addShape(pres.shapes.OVAL,{x:X+0.12+i*0.17,y:Y-0.2,w:0.1,h:0.1,fill:{color:c},line:{type:'none'},objectName:`Botão janela ${i+1}`}));
 sl.addText('valorizacaocontroleti.pythonanywhere.com',{isTextBox:true,x:X+0.7,y:Y-0.27,w:4,h:0.24,fontSize:10,color:'555555',margin:0,valign:'middle',objectName:'Endereço'});
 sl.addImage({path:`telas/${s.tela}.png`,x:X,y:Y,w:W,h:H,objectName:'Tela do sistema',altText:`Tela do Controle TI: ${s.titulo}`});
 const b=boxDe(s);if(b){const k=W/1440,pd=0.07;
  sl.addShape(pres.shapes.ROUNDED_RECTANGLE,{x:X+b.x*k-pd,y:Y+b.y*k-pd,w:Math.min(b.width*k+2*pd,X+W-(X+b.x*k-pd)),h:Math.min(b.height*k+2*pd,Y+H-(Y+b.y*k-pd)+0.05),fill:{type:'none'},line:{color:'FF5A1A',width:3},rectRadius:0.06,objectName:'Destaque'});}
 sl.addShape(pres.shapes.RECTANGLE,{x:0,y:7.42,w:13.333*n/total,h:0.08,fill:{color:'F04E0F'},line:{type:'none'},objectName:'Progresso'});
 sl.addNotes(`${s.texto} ${(s.pontos||[]).join('. ')}.`);
}
await pres.writeFile({fileName:'Guia-Controle-TI.pptx'});console.log('ok');
})();
