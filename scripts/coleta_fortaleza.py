"""Coleta os campeonatos de Lorcana das lojas de Fortaleza no Ravensburger Play Hub
e gera dados.json (o site lê) e participacoes.csv (base da planilha de tintas).

Uso:  python scripts/coleta_fortaleza.py
Eventos encerrados ficam em cache/ e não são baixados de novo.
Se existir tintas.csv (cópia da planilha), as tintas já registradas entram no participacoes.csv.
Se a variável FORMULARIO_CSV apontar para o CSV de respostas do formulário "Registro de deck"
(scripts/formulario.gs), os decks informados são cruzados com os torneios e entram no dados.json.
"""
import csv
import difflib
import json
import os
import re
import time
import unicodedata
import urllib.request
from datetime import datetime
from pathlib import Path

API = "https://api.cloudflare.ravensburgerplay.com/hydraproxy/api/v2"
DUELS = "https://duels.ink/api/stats/meta"  # meta online do simulador duels.ink (público, sem token)
FORTALEZA = (-3.7319, -38.5267)
GAME = "disney-lorcana"

# Lojas acompanhadas (id da loja no Play Hub). Para incluir outra, adicione aqui.
LOJAS = [
    {"id": 17625, "nome": "Dominaria Cards & Games", "curto": "Dominaria", "bairro": "Benfica"},
    {"id": 40894, "nome": "Reboot Comic Store", "curto": "Reboot", "bairro": "Benfica"},
    {"id": 66860, "nome": "King Cards", "curto": "King Cards", "bairro": "Cidade dos Funcionários"},
]

BASE = Path(__file__).resolve().parent.parent
CACHE = BASE / "cache"
SAIDA = BASE / "dados.json"
TINTAS = BASE / "tintas.csv"
PARTICIPACOES = BASE / "participacoes.csv"
COLUNAS = ["evento_id", "data", "loja", "evento", "posicao", "jogador_id", "jogador", "tinta1", "tinta2", "arquetipo"]

INK = {"amber": "amber", "amethyst": "amethyst", "emerald": "emerald",
       "ruby": "ruby", "sapphire": "sapphire", "steel": "steel"}
ORDEM_TINTAS = ["amber", "amethyst", "emerald", "ruby", "sapphire", "steel"]
APELIDO_TINTA = {"ambar": "amber", "amber": "amber", "ametista": "amethyst", "amethyst": "amethyst",
                 "esmeralda": "emerald", "emerald": "emerald", "rubi": "ruby", "ruby": "ruby",
                 "safira": "sapphire", "sapphire": "sapphire", "aco": "steel", "steel": "steel"}
NAO_ESTOU = "nao estou na lista"


def get(path):
    url = path if path.startswith("http") else API + path
    for tentativa in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (painel-lorcana-fortaleza)"})
            with urllib.request.urlopen(req, timeout=30) as r:
                dado = json.load(r)
            time.sleep(0.35)
            return dado
        except Exception as e:  # noqa: BLE001
            if tentativa == 3:
                raise
            print(f"  erro em {path}: {e}; tentando de novo")
            time.sleep(2 * (tentativa + 1))


def paginas(path):
    sep = "&" if "?" in path else "?"
    pagina, saida = 1, []
    while True:
        d = get(f"{path}{sep}page_size=100&page={pagina}")
        saida += d["results"]
        if not d.get("next_page_number"):
            return saida
        pagina = d["next_page_number"]


def tintas(ues):
    lab = (ues or {}).get("deck_descriptor_label") or {}
    out = []
    for parte in lab.get("parts") or []:
        for s in parte.get("symbols") or []:
            k = (s.get("symbol_key") or "").lower()
            if k in INK:
                out.append(INK[k])
    return sorted(set(out)) or None


def baixar_evento(ev, jogadores):
    """Rodadas, partidas e classificação de um evento."""
    rodadas, tintas_api = [], {}
    for fase in ev.get("tournament_phases") or []:
        for r in fase.get("rounds") or []:
            if r["round_type"] == "PLAYER_MEETING":
                continue
            partidas = []
            for m in paginas(f"/tournament-rounds/{r['id']}/matches/paginated/"):
                ps = sorted(m["player_match_relationships"], key=lambda p: p["player_order"])
                ids = []
                for p in ps:
                    pid = p["player"]["id"]
                    ues = p.get("user_event_status") or {}
                    nome = ues.get("best_identifier") or p["player"].get("best_identifier")
                    jogadores.setdefault(pid, {"nome": nome, "visto": ev["start_datetime"]})
                    if ev["start_datetime"] >= jogadores[pid]["visto"]:
                        jogadores[pid] = {"nome": nome, "visto": ev["start_datetime"]}
                    t = tintas(ues)
                    if t:
                        tintas_api[pid] = t
                    ids.append(pid)
                partidas.append({
                    "a": ids[0] if ids else None,
                    "b": ids[1] if len(ids) > 1 else None,
                    "v": m.get("winning_player"),
                    "gv": m.get("games_won_by_winner"),
                    "gp": m.get("games_won_by_loser"),
                    "bye": bool(m.get("match_is_bye")) or len(ids) == 1,
                    "mesa": m.get("table_number"),
                })
            rodadas.append({"n": r["round_number"], "tipo": fase.get("round_type") or r["round_type"],
                            "fase": fase.get("phase_name"), "id": r["id"], "partidas": partidas})

    classificacao = []
    if rodadas:
        ult = rodadas[-1]
        # classificação final: última rodada suíça (o top cut, se houver, sai das partidas)
        suicas = [r for r in rodadas if r["tipo"] == "SWISS"] or rodadas
        for s in paginas(f"/tournament-rounds/{suicas[-1]['id']}/standings/paginated/"):
            ues = s.get("user_event_status") or {}
            classificacao.append({
                "p": s["player"]["id"], "rank": s["rank"],
                "v": ues.get("matches_won", 0), "d": ues.get("matches_lost", 0), "e": ues.get("matches_drawn", 0),
                "pts": s.get("match_points"),
                "omw": s.get("opponent_match_win_percentage"),
                "gw": s.get("game_win_percentage"),
            })
            t = tintas(ues)
            if t:
                tintas_api[s["player"]["id"]] = t
        # top cut: reordena o topo pelo mata-mata
        elim = [r for r in rodadas if r["tipo"] != "SWISS"]
        if elim and ult["partidas"]:
            final = ult["partidas"][0]
            if final.get("v"):
                camp = final["v"]
                vice = final["b"] if final["a"] == camp else final["a"]
                topo = [camp, vice]
                resto = [c for c in classificacao if c["p"] not in topo]
                por_id = {c["p"]: c for c in classificacao}
                classificacao = [por_id[p] for p in topo if p in por_id] + resto
                for i, c in enumerate(classificacao):
                    c["final"] = i + 1
    return rodadas, classificacao, tintas_api


def resumo(ev, loja):
    fmt = (ev.get("gameplay_format") or {}).get("name") or ""
    return {
        "id": ev["id"], "nome": ev["name"], "inicio": ev["start_datetime"],
        "loja": loja["id"], "formato": fmt.replace(" Constructed", "").strip() or "Outro",
        "formatoNome": fmt, "tipo": ev.get("event_type"),
        "inscritos": ev.get("registered_user_count") or 0,
        "custo": (ev.get("cost_in_cents") or 0) / 100, "moeda": ev.get("currency"),
        "topCut": ev.get("top_cut_size"),
    }


def resumo_proximo(ev, loja):
    item = resumo(ev, loja)
    item.update({
        "fim": ev.get("end_datetime"),
        "capacidade": ev.get("capacity"),
        "descricao": (ev.get("description") or "").strip()[:600],
        "inscricoes": ev.get("queue_status"),
    })
    return item


def detalhes_lojas():
    """Endereço, contato e foto das lojas (cadastro público no Play Hub)."""
    try:
        lat, lng = FORTALEZA
        res = paginas(f"/game-stores/?game_id=1&latitude={lat}&longitude={lng}&num_miles=25")
    except Exception as e:  # noqa: BLE001
        print(f"  lojas: sem detalhes ({e})")
        return
    por_id = {r["store"]["id"]: r["store"] for r in res if r.get("store")}
    for loja in LOJAS:
        st = por_id.get(loja["id"])
        if not st:
            continue
        loja.update({
            "endereco": st.get("full_address") or "",
            "telefone": st.get("preferred_contact_phone") or st.get("phone_number") or "",
            "email": st.get("preferred_contact_email") or st.get("email") or "",
            "site": st.get("website") or "",
            "instagram": st.get("instagram_handle") or "",
            "foto": st.get("google_places_photo_url") or "",
            "mesas": st.get("seat_count"),
            "lat": st.get("latitude"), "lng": st.get("longitude"),
        })


def meta_online():
    """Duplas de tintas mais jogadas no Core do duels.ink, por era (coleção)."""
    try:
        base = get(DUELS + "?queue=core-bo1")
        eras_api = base["meta"]["eras"]
        eras = [eras_api["currentEra"]] + list(eras_api.get("pastEras") or [])
    except Exception as e:  # noqa: BLE001
        print(f"  duels.ink: indisponível ({e})")
        return None
    saida = {"fonte": "duels.ink (Core, melhor de 1)", "eras": []}
    for era in eras[:4]:
        try:
            d = get(f"{DUELS}?queue=core-bo1&era={era['key']}")
        except Exception as e:  # noqa: BLE001
            print(f"  duels.ink {era['key']}: {e}")
            continue
        pares = d.get("colorPairs") or []
        total = sum(c.get("games") or 0 for c in pares) or 1
        top = sorted(pares, key=lambda c: -(c.get("games") or 0))[:8]
        saida["eras"].append({
            "key": era["key"], "nome": era.get("name"), "inicio": era.get("startedAt"), "fim": era.get("endedAt"),
            "partidas": total,
            "pares": [{"t": sorted(c["colors"]), "uso": round((c.get("games") or 0) / total * 100, 1),
                       "wr": c.get("winRate")} for c in top],
        })
    return saida


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    detalhes_lojas()
    jogadores, eventos, proximos = {}, [], []
    for loja in LOJAS:
        print(f"== {loja['nome']}")
        passados = paginas(f"/events/?game_slug={GAME}&store={loja['id']}&display_status=past")
        loja["eventos"] = 0
        for ev in sorted(passados, key=lambda e: e["start_datetime"]):
            cache = CACHE / f"{ev['id']}.json"
            if cache.exists():
                item = json.loads(cache.read_text(encoding="utf-8"))
                for pid, j in item.pop("_jogadores", {}).items():
                    pid = int(pid)
                    if pid not in jogadores or j["visto"] >= jogadores[pid]["visto"]:
                        jogadores[pid] = j
            else:
                print(f"  baixando {ev['start_datetime'][:10]} {ev['name']}")
                locais = {}
                rodadas, classificacao, tintas_api = baixar_evento(ev, locais)
                item = resumo(ev, loja)
                item.update(rodadas=rodadas, classificacao=classificacao, tintasApi=tintas_api)
                if ev.get("display_status") == "complete" and classificacao:
                    cache.write_text(json.dumps({**item, "_jogadores": locais}, ensure_ascii=False), encoding="utf-8")
                for pid, j in locais.items():
                    if pid not in jogadores or j["visto"] >= jogadores[pid]["visto"]:
                        jogadores[pid] = j
            if item["classificacao"]:
                eventos.append(item)
                loja["eventos"] += 1
        for ev in paginas(f"/events/?game_slug={GAME}&store={loja['id']}&display_status=upcoming"):
            proximos.append(resumo_proximo(ev, loja))

    dados = {
        "atualizado": datetime.now().astimezone().isoformat(timespec="minutes"),
        "fonte": "Ravensburger Play Hub (dados públicos)",
        "lojas": LOJAS,
        "jogadores": {str(k): v["nome"] for k, v in jogadores.items()},
        "eventos": sorted(eventos, key=lambda e: e["inicio"], reverse=True),
        "proximos": sorted(proximos, key=lambda e: e["inicio"]),
        "online": meta_online(),
    }
    form = os.environ.get("FORMULARIO_CSV")
    if form and Path(form).exists():
        dados["formulario"] = cruzar_formulario(Path(form), dados)
    SAIDA.write_text(json.dumps(dados, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    escrever_participacoes(dados)
    print(f"\nOK: {len(eventos)} campeonatos, {len(jogadores)} jogadores, {len(proximos)} próximos -> {SAIDA}")


def sem_acento(txt):
    txt = unicodedata.normalize("NFD", str(txt or ""))
    return "".join(c for c in txt if unicodedata.category(c) != "Mn").strip().lower()


def chave_nome(txt):
    """Nome comparável: sem acento, sem maiúsculas, só letras e números."""
    return re.sub(r"[^a-z0-9]", "", sem_acento(txt))


def ler_decklist(txt):
    """'4 Nome da carta' por linha -> [[4, 'Nome da carta'], ...]. Linhas fora do padrão são ignoradas."""
    cartas = []
    for linha in str(txt or "").splitlines():
        m = re.match(r"^\s*(\d{1,2})\s*x?\s+(.+?)\s*$", linha, re.I)
        if m and 0 < int(m.group(1)) <= 4:
            cartas.append([int(m.group(1)), m.group(2)[:80]])
    return cartas[:80]


def colunas_formulario(cabecalho):
    """Acha as perguntas do formulário pelo título (ver scripts/formulario.gs)."""
    col = {}
    for i, h in enumerate(cabecalho):
        k = sem_acento(h)
        if "nao esta na lista" in k:
            col.setdefault("nick_novo", i)
        elif "nick" in k:
            col.setdefault("nick", i)
        elif "torneio" in k:
            col.setdefault("torneio", i)
        elif "tintas" in k:
            col.setdefault("tintas", i)
        elif "nome do deck" in k:
            col.setdefault("nome", i)
        elif "decklist" in k:
            col.setdefault("lista", i)
        elif "link" in k:
            col.setdefault("link", i)
    return col


def achar_jogador(escolha, digitado, ev, dados):
    """Devolve (id do jogador, motivo se não achou)."""
    participantes = [c["p"] for c in ev["classificacao"]]
    nomes = {p: dados["jogadores"].get(str(p), "") for p in participantes}
    m = re.search(r"·\s*id\s*(\d+)\s*$", escolha)
    if m:
        p = int(m.group(1))
        return (p, None) if p in participantes else (None, "o jogador escolhido não jogou esse torneio")
    if sem_acento(escolha) and sem_acento(escolha) != NAO_ESTOU:
        alvo = chave_nome(escolha)
        achou = [p for p in participantes if chave_nome(nomes[p]) == alvo]
        if len(achou) == 1:
            return achou[0], None
        return None, "o jogador escolhido não jogou esse torneio"
    alvo = chave_nome(digitado)
    if not alvo:
        return None, "nick em branco"
    achou = [p for p in participantes if chave_nome(nomes[p]) == alvo]
    if len(achou) == 1:
        return achou[0], None
    notas = sorted(((difflib.SequenceMatcher(None, alvo, chave_nome(nomes[p])).ratio(), p) for p in participantes),
                   reverse=True)
    if notas and notas[0][0] >= 0.8 and (len(notas) == 1 or notas[1][0] < notas[0][0] - 0.1):
        return notas[0][1], None
    return None, "nick não encontrado nesse torneio"


def cruzar_formulario(caminho, dados):
    """Cruza as respostas do formulário com os torneios e grava os decks em cada evento."""
    with caminho.open(encoding="utf-8-sig", newline="") as f:
        linhas = list(csv.reader(f))
    if not linhas:
        return {"respostas": 0, "cruzadas": 0, "aguardando": 0, "pendentes": []}
    col = colunas_formulario(linhas[0])
    falta = [c for c in ("torneio", "nick", "tintas") if c not in col]
    if falta:
        print(f"  formulário: perguntas não encontradas: {', '.join(falta)}")
        return {"respostas": len(linhas) - 1, "cruzadas": 0, "aguardando": 0, "pendentes": [],
                "erro": "perguntas não encontradas: " + ", ".join(falta)}

    por_id = {e["id"]: e for e in dados["eventos"]}
    proximos = {e["id"] for e in dados["proximos"]}
    agora = datetime.now().astimezone()
    pega = lambda r, c: r[col[c]].strip() if c in col and col[c] < len(r) else ""  # noqa: E731
    decks, pendentes, aguardando, respostas = {}, [], 0, 0
    for r in linhas[1:]:
        if not any(x.strip() for x in r):
            continue
        respostas += 1
        rotulo, escolha, digitado = pega(r, "torneio"), pega(r, "nick"), pega(r, "nick_novo")
        quem = digitado if sem_acento(escolha) in ("", NAO_ESTOU) else escolha
        pend = {"quando": r[0].strip() if r else "", "torneio": rotulo[:120], "nick": quem[:60]}
        m = re.search(r"#(\d+)\s*$", rotulo)
        ev = por_id.get(int(m.group(1))) if m else None
        if not ev:
            if m and int(m.group(1)) in proximos:
                aguardando += 1  # torneio de hoje: o resultado entra na próxima coleta
            else:
                pendentes.append({**pend, "motivo": "torneio não encontrado"})
            continue
        p, motivo = achar_jogador(escolha, digitado, ev, dados)
        if p is None:
            pendentes.append({**pend, "motivo": motivo})
            continue
        tintas_ = [APELIDO_TINTA.get(sem_acento(x)) for x in pega(r, "tintas").split(",")]
        tintas_ = [k for k in ORDEM_TINTAS if k in tintas_]
        if not tintas_ or len(tintas_) > 2:
            pendentes.append({**pend, "motivo": "tintas inválidas"})
            continue
        deck = {"t": tintas_}
        if pega(r, "nome"):
            deck["a"] = pega(r, "nome")[:60]
        lista = ler_decklist(pega(r, "lista"))
        if lista:
            deck["lista"] = lista
        link = pega(r, "link")
        if re.match(r"^https?://", link):
            deck["link"] = link[:300]
        decks[(ev["id"], p)] = deck  # a última resposta vale

    for (eid, p), deck in decks.items():
        por_id[eid].setdefault("decks", {})[str(p)] = deck
    print(f"  formulário: {respostas} respostas, {len(decks)} decks cruzados, "
          f"{aguardando} aguardando resultado, {len(pendentes)} sem par")
    return {"respostas": respostas, "cruzadas": len(decks), "aguardando": aguardando,
            "pendentes": pendentes[-50:], "lido": agora.isoformat(timespec="minutes")}


def escrever_participacoes(dados):
    """Uma linha por jogador em cada campeonato, já com as tintas registradas em tintas.csv."""
    ja = {}
    if TINTAS.exists():
        with TINTAS.open(encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                k = (str(r.get("evento_id", "")).strip(), str(r.get("jogador_id", "")).strip())
                if any((r.get(c) or "").strip() for c in ("tinta1", "tinta2", "arquetipo")):
                    ja[k] = r
    lojas = {l["id"]: l["curto"] for l in dados["lojas"]}
    with PARTICIPACOES.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUNAS)
        w.writeheader()
        for e in dados["eventos"]:
            ordem = sorted(e["classificacao"], key=lambda c: c.get("final") or c["rank"])
            for i, c in enumerate(ordem, 1):
                k = (str(e["id"]), str(c["p"]))
                velho = ja.get(k, {})
                w.writerow({
                    "evento_id": e["id"], "data": e["inicio"][:10], "loja": lojas.get(e["loja"], ""),
                    "evento": e["nome"], "posicao": i, "jogador_id": c["p"],
                    "jogador": dados["jogadores"].get(str(c["p"]), ""),
                    "tinta1": velho.get("tinta1", ""), "tinta2": velho.get("tinta2", ""),
                    "arquetipo": velho.get("arquetipo", ""),
                })


if __name__ == "__main__":
    main()
