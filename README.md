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
4. No GitHub, em **Settings → Secrets and variables → Actions → Variables**, crie a variável
   `TINTAS_CSV_URL` com esse link. A atualização diária passa a baixar a planilha.
5. Para mostrar o botão "Abrir planilha de registro" no site, coloque o link de edição em
   `const PLANILHA=''` no `index.html`.

Campeonatos novos: depois de cada atualização, as linhas novas aparecem no `participacoes.csv`;
copie-as para o fim da planilha.

## Fonte

Dados públicos do Ravensburger Play Hub (`api.cloudflare.ravensburgerplay.com/hydraproxy/api/v2`).
API não oficial: pode mudar sem aviso.
