/**
 * Formulário "Registro de deck" do painel Lorcana em Fortaleza (Google Apps Script).
 *
 * Como usar (uma vez só):
 *   1. Abra https://script.google.com e crie um projeto novo.
 *   2. Apague o conteúdo do arquivo Code.gs e cole este arquivo inteiro.
 *   3. Escolha a função "criarFormulario" no menu de cima e clique em Executar.
 *      O Google pede autorização (Forms, Planilhas, Drive e acesso à internet): aceite.
 *   4. Abra "Registro de execução": ele mostra o link do formulário para divulgar e o
 *      link CSV das respostas, que vai no segredo FORMS_CSV_URL do GitHub.
 *
 * Depois disso, todo dia às 5h o script relê o dados.json do painel e atualiza as listas
 * de torneios e de jogadores do formulário. Dá para rodar "atualizarListas" na hora, se quiser.
 *
 * O coletor (scripts/coleta_fortaleza.py) reconhece as perguntas pelo título. Se mudar o texto
 * de uma pergunta, mantenha as palavras-chave: "torneio", "nick", "não está na lista",
 * "tintas", "nome do deck", "decklist" e "link".
 */

const DADOS_URL = 'https://raw.githubusercontent.com/Erick-CrispimEZ/Ligalorcana-fortaleza/main/dados.json';
const TZ = 'America/Fortaleza';
const DIAS_DE_TORNEIOS = 30;           // torneios encerrados que aparecem na lista
const NAO_ESTOU = 'Não estou na lista';
const TINTAS = ['Âmbar', 'Ametista', 'Esmeralda', 'Rubi', 'Safira', 'Aço'];

const T = {
  torneio: 'Torneio',
  nick: 'Seu nick no Play Hub',
  nickNovo: 'Seu nick no Play Hub (se não está na lista)',
  tintas: 'Tintas do deck',
  nome: 'Nome do deck',
  lista: 'Decklist',
  link: 'Link do deck',
};

function criarFormulario() {
  const props = PropertiesService.getScriptProperties();
  if (props.getProperty('formId')) {
    throw new Error('O formulário já foi criado. Para atualizar as listas, rode "atualizarListas".');
  }
  const dados = lerDados();

  const form = FormApp.create('Lorcana Fortaleza: registro de deck');
  form.setDescription(
    'Conte com qual deck você jogou o torneio. Leva menos de 1 minuto.\n' +
    'Colocação, vitórias e adversários já vêm do Play Hub: aqui só entra o deck.\n' +
    'Se mandar mais de uma resposta para o mesmo torneio, vale a última.');
  form.setConfirmationMessage('Valeu! Seu deck aparece no painel na próxima atualização (todo dia às 3h).');
  form.setShowLinkToRespondAgain(true);

  const torneio = form.addListItem().setTitle(T.torneio)
    .setHelpText('Escolha o torneio pela data e pela loja.').setRequired(true);
  const nick = form.addListItem().setTitle(T.nick)
    .setHelpText('O nome que aparece nos resultados do Play Hub. Primeiro torneio? Escolha "' + NAO_ESTOU + '".')
    .setRequired(true);
  form.addTextItem().setTitle(T.nickNovo)
    .setHelpText('Só se você escolheu "' + NAO_ESTOU + '". Escreva exatamente como no Play Hub.');
  form.addCheckboxItem().setTitle(T.tintas).setChoiceValues(TINTAS).setRequired(true)
    .setValidation(FormApp.createCheckboxValidation().requireSelectAtMost(2).build());
  form.addTextItem().setTitle(T.nome)
    .setHelpText('Opcional. Ex.: Steelsong, Amber/Steel Songs, Ruby/Sapphire Aggro.');
  form.addParagraphTextItem().setTitle(T.lista)
    .setHelpText('Opcional. Cole a lista exportada do Dreamborn, Inkdecks ou duels.ink, uma carta por linha: "4 Nome da carta".');
  form.addTextItem().setTitle(T.link)
    .setHelpText('Opcional. Link do deck no Dreamborn, Inkdecks ou outro site.')
    .setValidation(FormApp.createTextValidation().requireTextIsUrl().build());

  preencher(torneio, nick, dados);

  // Planilha de respostas, legível por quem tiver o link (o GitHub precisa ler o CSV).
  const planilha = SpreadsheetApp.create('Lorcana Fortaleza: respostas do registro de deck');
  form.setDestination(FormApp.DestinationType.SPREADSHEET, planilha.getId());
  SpreadsheetApp.flush();
  Utilities.sleep(2000);
  const aba = planilha.getSheets().find(s => s.getFormUrl()) || planilha.getSheets()[0];
  DriveApp.getFileById(planilha.getId()).setSharing(DriveApp.Access.ANYONE_WITH_LINK, DriveApp.Permission.VIEW);

  props.setProperties({
    formId: form.getId(),
    itemTorneio: String(torneio.getId()),
    itemNick: String(nick.getId()),
    planilhaId: planilha.getId(),
  });

  ScriptApp.getProjectTriggers()
    .filter(t => t.getHandlerFunction() === 'atualizarListas')
    .forEach(t => ScriptApp.deleteTrigger(t));
  ScriptApp.newTrigger('atualizarListas').timeBased().everyDays(1).atHour(5).inTimezone(TZ).create();

  const csv = 'https://docs.google.com/spreadsheets/d/' + planilha.getId() + '/export?format=csv&gid=' + aba.getSheetId();
  Logger.log('Formulário para divulgar: ' + form.getPublishedUrl());
  Logger.log('Editar o formulário: ' + form.getEditUrl());
  Logger.log('Planilha de respostas: ' + planilha.getUrl());
  Logger.log('Segredo FORMS_CSV_URL no GitHub: ' + csv);
}

function atualizarListas() {
  const props = PropertiesService.getScriptProperties();
  const id = props.getProperty('formId');
  if (!id) throw new Error('Rode "criarFormulario" primeiro.');
  const form = FormApp.openById(id);
  const torneio = form.getItemById(+props.getProperty('itemTorneio')).asListItem();
  const nick = form.getItemById(+props.getProperty('itemNick')).asListItem();
  preencher(torneio, nick, lerDados());
}

function lerDados() {
  const r = UrlFetchApp.fetch(DADOS_URL, { muteHttpExceptions: true });
  if (r.getResponseCode() !== 200) throw new Error('Não consegui ler o dados.json (' + r.getResponseCode() + ').');
  return JSON.parse(r.getContentText());
}

function preencher(itemTorneio, itemNick, dados) {
  const lojas = {};
  dados.lojas.forEach(l => { lojas[l.id] = l.curto; });
  const agora = Date.now();
  const desde = agora - DIAS_DE_TORNEIOS * 864e5;
  const ate = agora + 864e5;  // inclui o torneio de hoje, que ainda está entre os "próximos"

  const vistos = {};
  const torneios = [];
  dados.eventos.concat(dados.proximos || []).forEach(e => {
    const t = new Date(e.inicio).getTime();
    if (t < desde || t > ate || vistos[e.id]) return;
    vistos[e.id] = true;
    torneios.push({ t: t, rotulo: rotuloTorneio(e, lojas) });
  });
  torneios.sort((a, b) => b.t - a.t);
  if (torneios.length) itemTorneio.setChoiceValues(torneios.map(x => x.rotulo));

  // Nomes repetidos (dois jogadores com o mesmo nick) levam o id do Play Hub junto.
  const nomes = Object.keys(dados.jogadores).map(id => ({ id: id, nome: String(dados.jogadores[id]).trim() }));
  const conta = {};
  nomes.forEach(j => { const k = j.nome.toLowerCase(); conta[k] = (conta[k] || 0) + 1; });
  const rotulos = nomes.map(j => conta[j.nome.toLowerCase()] > 1 ? j.nome + ' · id ' + j.id : j.nome);
  rotulos.sort((a, b) => a.localeCompare(b, 'pt-BR', { sensitivity: 'base' }));
  itemNick.setChoiceValues([NAO_ESTOU].concat(rotulos));
}

// O "#id" no fim é o que o coletor usa para achar o torneio. Não tire.
function rotuloTorneio(e, lojas) {
  const dia = Utilities.formatDate(new Date(e.inicio), TZ, 'dd/MM');
  return dia + ' · ' + (lojas[e.loja] || '?') + ' · ' + e.nome + ' · ' + e.formato + ' · #' + e.id;
}
