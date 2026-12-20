# Lorcana em Fortaleza

Painel com os resultados dos campeonatos de Disney Lorcana nas lojas de Fortaleza:
campeões, classificação, partidas, ranking de jogadores e meta por tintas.

## Como funciona

- `index.html` é o site. Ele lê `dados.json` e `tintas.csv`.
- `scripts/coleta_fortaleza.py` busca os campeonatos na API pública do Ravensburger Play Hub
  e gera `dados.json` e `participacoes.csv`.
- `.github/workflows/atualizar.yml` roda a coleta todo dia às 03h (Fortaleza) e salva os dados novos.
  Também dá para rodar na hora em **Actions → Atualizar dados → Run workflow**.
- `cache/` guarda os campeonatos já encerrados, para não baixar de novo.

## Lojas

Configuradas no topo do script (`LOJAS`), pelo id da loja no Play Hub:
Dominaria (17625), Reboot (40894) e King Cards (66860).

## Tintas dos decks

As lojas locais não pedem decklist na plataforma, então as tintas vêm de uma planilha Google:

1. Importe `participacoes.csv` numa planilha (uma linha por jogador em cada campeonato).
2. Preencha `tinta1`, `tinta2` e, se quiser, `arquetipo`. Vale escrever em português
   (Âmbar, Ametista, Esmeralda, Rubi, Safira, Aço) ou em inglês.
3. Em **Arquivo → Compartilhar → Publicar na Web**, publique a aba como **CSV** e copie o link.
4. No GitHub, em **Settings → Secrets and variables → Actions → Secrets**, crie o segredo
   `TINTAS_CSV_URL` com esse link. A atualização diária passa a baixar a planilha.
5. Para mostrar o botão "Abrir planilha de registro" no site, coloque o link de edição em
   `const PLANILHA=''` no `index.html`.

Campeonatos novos: depois de cada atualização, as linhas novas aparecem no `participacoes.csv`;
copie-as para o fim da planilha.

## Formulário de decks (Google Forms)

Depois de cada torneio, o jogador informa no formulário o torneio, o nick e o deck (tintas, nome,
decklist e link). A coleta diária cruza cada resposta com o resultado do Play Hub.

1. Em [script.google.com](https://script.google.com), crie um projeto, cole o `scripts/formulario.gs`
   e execute `criarFormulario`. Ele cria o formulário e a planilha de respostas, e agenda a
   atualização diária das listas de torneios e jogadores (lidas do `dados.json`).
2. O registro de execução mostra o link CSV das respostas: cadastre como segredo `FORMS_CSV_URL`
   em **Settings → Secrets and variables → Actions**.
3. Coloque o link do formulário em `const FORMULARIO=''` no `index.html` para aparecer o botão
   "Registrar meu deck".

O torneio é reconhecido pelo `#id` no fim da opção e o jogador pelo nick (com tolerância a pequenos
erros de digitação). Se a mesma pessoa responder duas vezes para o mesmo torneio, vale a última.
Respostas que não batem aparecem no fim da página Tintas.

## Login e decks registrados pelos jogadores (Firebase, plano gratuito)

- `firebase-config.js`: configuração do app Web do Firebase. Enquanto estiver `null`, o site
  funciona sem login.
- `conta.js`: login com Google, pedido de vínculo ("Sou eu"), aprovação pelo administrador e
  registro das tintas.
- As regras de segurança do Firestore ficam só no Console do Firebase (não neste repositório).
  Elas garantem que cada jogador só altera o próprio deck e que só o administrador aprova vínculos.

Ordem de prioridade das tintas: registro no site, depois o formulário, depois a planilha, depois o Play Hub.

## Temporadas do ranking

Cada coleção vai do dia seguinte ao Set Championship anterior até o último Set Championship dela em
Fortaleza. Quando sair uma coleção nova, acrescente uma linha na lista `SETS` do `index.html`
(número, nome, data do último Set Championship e coleções válidas no Core). Set Championship vale
o dobro de pontos no ranking.

O coletor também guarda o meta online do Core no [duels.ink](https://duels.ink/stats) (público, sem token)
e o endereço e contato das lojas cadastrados no Play Hub.

## Fonte

Dados públicos do Ravensburger Play Hub (`api.cloudflare.ravensburgerplay.com/hydraproxy/api/v2`).
API não oficial: pode mudar sem aviso.
