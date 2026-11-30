# Material de treinamento do Controle TI

Material para quem vai começar a usar o sistema. Todas as telas usam **dados fictícios** de um banco de demonstração; nenhum dado de produção aparece.

| Arquivo | O que é |
|---|---|
| [Guia-Controle-TI.mp4](Guia-Controle-TI.mp4) | Vídeo de 1 min 30 s, 12 passos, texto na tela (sem narração) |
| [Guia-Controle-TI.pptx](Guia-Controle-TI.pptx) | Apresentação editável (14 slides, com anotações do apresentador) |
| [Guia-Controle-TI.pdf](Guia-Controle-TI.pdf) | A mesma apresentação em PDF |
| [guia/index.html](guia/index.html) | Guia online: vídeo, passo a passo com as telas e links para baixar |
| [email-acesso/gerador.html](email-acesso/gerador.html) | Gerador do e-mail de acesso para novos usuários |

## Passos cobertos

1. O que é o Controle TI
2. Entrar no sistema
3. Criar a própria senha no primeiro acesso
4. Painel
5. Encontrar um equipamento (busca, filtros, Excel)
6. Detalhes do equipamento
7. Cadastrar equipamento (msinfo32)
8. Montar um termo de responsabilidade
9. Termos da Faros (logo e cores da Faros)
10. Imprimir e acompanhar o termo
11. Cofre de senhas
12. Sair com segurança

## E-mail de acesso

Abra `email-acesso/gerador.html` no navegador, preencha nome, usuário e senha provisória (ou clique em **Gerar**), clique em **Copiar e-mail** e cole no corpo de uma mensagem nova no Outlook ou no Gmail. O botão de acesso é uma imagem com link, para o Outlook não mudar o visual. O gerador guarda os campos no navegador para os próximos envios, **menos a senha**.

O campo "Link do guia" já vem com o endereço do guia publicado; troque se o guia for hospedado em outro lugar.

## Como gerar de novo

Os scripts ficam em [`ferramentas/treinamento`](../../ferramentas/treinamento). Precisam de Python com as dependências do projeto, Node com `playwright`, `pptxgenjs` e `sharp`, e `ffmpeg`.

```bash
cd ferramentas/treinamento
python dados_exemplo.py          # banco de demonstração em ./dados (dados fictícios)
python servidor.py &             # sistema em http://127.0.0.1:5055
node capturar_telas.js           # telas em ./telas
node caixas.js                   # posição dos destaques -> caixas.json
node quadros.js full             # quadros animados do vídeo
python montar_video.py           # Guia-Controle-TI.mp4
node apresentacao.js             # Guia-Controle-TI.pptx
python guia.py repo              # docs/treinamento/guia/index.html
python guia.py artefato          # versão para publicar como artefato
```

Os textos de cada passo ficam em `slides.json`; mude ali e gere de novo. Copie os arquivos gerados para esta pasta.
