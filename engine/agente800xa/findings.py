"""Análise das evidências: regras que leem os detalhes de cada KPI (horários, contagens, nomes, versões)
e escrevem achados específicos do cliente, além da contagem "X de Y ativos".

Regras (todas genéricas: não dependem de nomes de máquinas, de cliente nem de quantidade de nós):
  1. RNRP     quedas do mesmo caminho em vários nós no mesmo intervalo -> equipamento comum (switch/uplink);
              os dois caminhos caindo juntos no mesmo nó -> problema do próprio nó; quedas isoladas -> cabo/porta.
  2. Log      mesma contagem de erros em nós diferentes -> mesma falha repetindo (ex.: serviço em loop);
              concentração (poucos nós com quase todos os eventos) e fontes espalhadas (problema comum).
  3. Log      passo a passo montado só com as fontes de evento que existem nos dados (energia, driver,
              serviços, travamentos, GPO, DNS, tempo, DCOM, disco, 800xA, outras).
  4. Tempo    nós buscando a hora em servidor da internet numa rede de automação; fontes diferentes entre nós.
  5. Rollups  os mesmos pacotes faltando na maioria dos nós -> uma campanha única de atualização.

Cada regra devolve, para o id da causa (grupo do catálogo): frases extras para o insight, e opcionalmente
uma ação e um passo a passo que substituem os textos fixos. Qualquer formato inesperado de dado faz a
regra ser ignorada (a análise nunca quebra por causa dela).
"""
from __future__ import annotations

import ipaddress
import re
from collections import defaultdict

from .features import num

BAD = ("Error", "Warning", "Uncertain")


# ---------------------------------------------------------------- utilidades
def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def _get(fields: dict, *names, default=None):
    """Lê um campo tolerando variações de nome entre versões do coletor ("Event ID", "EventID", "event_id")."""
    if not isinstance(fields, dict):
        return default
    idx = {_norm(k): v for k, v in fields.items()}
    for n in names:
        v = idx.get(_norm(n))
        if v not in (None, ""):
            return v
    return default


def fmt_int(n) -> str:
    return f"{int(n):,}".replace(",", ".")


def pl(n, sing: str, plur: str) -> str:
    """Concordância: pl(1, 'nó usa', 'nós usam') -> '1 nó usa'."""
    return f"{fmt_int(n)} {sing if n == 1 else plur}"


def fmt_list(items, limit=5) -> str:
    items = [str(i) for i in items]
    if len(items) > limit:
        return ", ".join(items[:limit]) + f" e mais {len(items) - limit}"
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " e " + items[-1]


def _kpi(rows, kpi, bad_only=False):
    g = rows[rows.kpi == kpi]
    g = g[g.result != "Hidden"]
    return g[g.result.isin(BAD)] if bad_only else g


# ---------------------------------------------------------------- 1. RNRP
# aceita "26/1014:58:50.986" (mês colado na hora) e "30/9 15:16:06.422"
_RNRP = re.compile(r"(\d{1,2})/(\d{1,2})\s*(\d{1,2}):(\d{2}):(\d{2})(?:\.\d+)?\s+Netw_(down|up)\s+area\s*=\s*(\d+)\s+path\s*=\s*(\d+)",
                   re.I)
RNRP_WINDOW_MIN = 5   # quedas a até 5 min uma da outra contam como o mesmo evento
RNRP_MIN_NODES = 3    # nós caindo juntos para apontar equipamento comum


def _rnrp_events(rows):
    out = []
    for _, r in _kpi(rows, "RNRP Event Logs, xA").iterrows():
        text = " ".join(str(_get(r.fields, n, default="")) for n in ("RNRP node errors", "RNRP errors", "RNRP warnings"))
        for m in _RNRP.finditer(text):
            d, mo, h, mi, _s, kind, area, path = m.groups()
            if kind.lower() != "down":
                continue
            t = ((int(mo) * 31 + int(d)) * 24 + int(h)) * 60 + int(mi)  # minutos (só para ordenar e agrupar)
            out.append({"dev": r.device, "t": t, "when": f"{int(d):02d}/{int(mo):02d} {int(h):02d}:{mi}", "area": area, "path": path})
    return out


def _clusters(events):
    """Agrupa eventos ordenados no tempo quando o intervalo para o anterior é <= RNRP_WINDOW_MIN."""
    out, cur = [], []
    for e in sorted(events, key=lambda e: e["t"]):
        if cur and e["t"] - cur[-1]["t"] > RNRP_WINDOW_MIN:
            out.append(cur)
            cur = []
        cur.append(e)
    if cur:
        out.append(cur)
    return out


def _when(cl):
    a, b = cl[0]["when"], cl[-1]["when"]
    return a if a == b else (f"{a}–{b.split(' ')[1]}" if a.split(" ")[0] == b.split(" ")[0] else f"{a} a {b}")


def rnrp(rows) -> dict | None:
    ev = _rnrp_events(rows)
    if not ev:
        return None
    nodes_with_data = _kpi(rows, "RNRP Event Logs, xA").device.nunique()
    min_nodes = min(RNRP_MIN_NODES, max(2, nodes_with_data))
    by_path = defaultdict(list)
    for e in ev:
        by_path[(e["area"], e["path"])].append(e)
    shared = []
    for (area, path), es in by_path.items():
        for cl in _clusters(es):
            devs = sorted({e["dev"] for e in cl})
            if len(devs) >= min_nodes:
                shared.append({"area": area, "path": path, "devs": devs, "when": _when(cl), "events": cl})
    shared.sort(key=lambda s: -len(s["devs"]))

    # as duas redes da mesma área caindo juntas nos mesmos nós -> causa comum às duas (não é um switch de um caminho)
    both, single = [], []
    used = set()
    for i, a in enumerate(shared):
        if i in used:
            continue
        for j, b in enumerate(shared):
            if j <= i or j in used or a["area"] != b["area"] or a["path"] == b["path"]:
                continue
            close = abs(a["events"][0]["t"] - b["events"][0]["t"]) <= RNRP_WINDOW_MIN
            common = sorted(set(a["devs"]) & set(b["devs"]))
            if close and len(common) >= min_nodes:
                both.append({"area": a["area"], "devs": common, "when": a["when"],
                             "events": a["events"] + b["events"]})
                used.update((i, j))
                break
        if i not in used:
            single.append(a)
    covered = {(e["dev"], e["t"], e["area"], e["path"]) for s in single + both for e in s["events"]}

    # nó que perdeu os dois caminhos no mesmo intervalo, fora dos eventos coletivos -> o problema é o próprio nó
    whole = defaultdict(list)
    for dev in sorted({e["dev"] for e in ev}):
        mine = [e for e in ev if e["dev"] == dev and (e["dev"], e["t"], e["area"], e["path"]) not in covered]
        for cl in _clusters(mine):
            paths = defaultdict(set)
            for e in cl:
                paths[e["area"]].add(e["path"])
            if any(len(p) >= 2 for p in paths.values()):
                whole[dev].append(_when(cl))
    in_whole = {(dev, w) for dev, ws in whole.items() for w in ws}
    isolated = sorted({e["dev"] for e in ev if (e["dev"], e["t"], e["area"], e["path"]) not in covered
                       and not any((e["dev"], w) in in_whole for w in whole.get(e["dev"], []))})

    text, steps, action = [], [], None
    if single:
        s = single[0]
        text.append(f"As quedas não são aleatórias: {len(s['devs'])} nós perderam o caminho {s['path']} da área {s['area']} "
                    f"praticamente ao mesmo tempo ({s['when']}). Isso aponta para um equipamento comum desse caminho "
                    "(switch, uplink ou alimentação), e não para o cabo de cada máquina.")
        if len(single) > 1:
            text.append("Também houve quedas simultâneas em: "
                        + "; ".join(f"caminho {x['path']} da área {x['area']} em {x['when']} ({len(x['devs'])} nós)" for x in single[1:3]) + ".")
        for x in single[:3]:
            steps.append(f"No switch e no uplink do caminho {x['path']} da área {x['area']}, veja o log por volta de {x['when']}: "
                         f"reinício, queda de energia, porta com erro ou loop ({len(x['devs'])} nós caíram juntos: {fmt_list(x['devs'], 4)}).")
        action = (f"Verificar primeiro o switch/uplink do caminho {s['path']} da área {s['area']} em {s['when']}; "
                  "só depois os cabos de cada nó.")
    both.sort(key=lambda x: -len(x["devs"]))
    if both:
        x = both[0]
        rep = [f"{y['when']} ({len(y['devs'])} nós)" for y in both[1:4]]
        again = f" Isso se repetiu em {fmt_list(rep)}." if rep else ""
        text.append(f"{len(x['devs'])} nós ({fmt_list(x['devs'], 4)}) perderam os dois caminhos da área {x['area']} juntos em {x['when']}: "
                    "como as duas redes caíram ao mesmo tempo, a causa provável é comum a elas (energia do painel/rack, "
                    "reinício desses nós ou um equipamento compartilhado), e não um switch de um caminho só." + again)
        for y in both[:2]:
            steps.append(f"Para {y['when']}, confira a alimentação do painel/rack, o log do Windows de {fmt_list(y['devs'], 3)} "
                         "(reinício ou falha de energia) e os equipamentos comuns às duas redes.")
        action = action or (f"Verificar a alimentação e os equipamentos comuns às duas redes da área {x['area']} em {x['when']}.")
    if whole:
        items = sorted(whole.items(), key=lambda kv: -len(kv[1]))
        desc = fmt_list([f"{d} ({fmt_list(ws, 2) if len(ws) <= 2 else f'{len(ws)} vezes'})" for d, ws in items], 3)
        text.append(f"Quedas dos dois caminhos num nó só, fora das quedas coletivas: {desc}. Nesses casos a causa provável é o próprio nó "
                    "(reinício, energia ou placa de rede), não a rede.")
        steps.append(f"Em {fmt_list([d for d, _ in items], 3)}, confira no log do Windows se houve reinício ou falha de energia "
                     "nos horários das quedas.")
    if isolated:
        if text:
            text.append(f"Quedas isoladas, sem relação com as demais, em {fmt_list(isolated, 4)}.")
        steps.append(f"Nos nós com quedas isoladas ({fmt_list(isolated, 4)}), inspecione cabo, conector e porta do switch.")
    if not text:
        return None
    steps += ["Confira se as placas primária e secundária de cada nó estão na rede correta e com o mesmo padrão de configuração.",
              "Após corrigir, monitore o log RNRP por alguns dias para confirmar que não há novas quedas."]
    return {"text": text, "action": action, "steps": steps[:9]}


# ---------------------------------------------------------------- 2 e 3. Log do Windows
IDENTICAL_MIN = 50       # contagem mínima para "mesmo número em nós diferentes" não ser coincidência
EVENT_CAP = 2500         # nos dados, nenhuma contagem passa de ~2.501: tratamos como teto da coleta, não valor exato
CONCENTRATION = 0.8      # fração dos eventos que caracteriza concentração
SPREAD_MIN_NODES = 3
SPREAD_CATEGORIES = {"gpo", "dns", "tempo", "dcom", "servico"}   # espalhadas indicam configuração/política comum


def fmt_count(n) -> str:
    return f"mais de {fmt_int(EVENT_CAP)}" if n >= EVENT_CAP else fmt_int(n)

# categorias de fonte -> (rótulo, orientação). A primeira que casar vale; o que não casar vai para "outras".
EVENT_CATEGORIES = [
    ("energia", r"kernel-power|eventlog.*6008|^6008$|^41$", "Desligamentos inesperados (Kernel-Power)",
     "verifique alimentação/UPS, desligamentos forçados e travamentos da máquina"),
    ("disco", r"\bdisk\b|ntfs|volsnap|storahci|iastor|stornvme", "Erros de disco",
     "rode chkdsk, verifique o SMART do disco e programe a troca se os erros continuarem"),
    ("servico", r"service control manager", "Falhas de serviço (Service Control Manager)",
     "veja qual serviço falhou e trate junto com 'Serviços parados'"),
    ("aplicativo", r"application error|application hang|windows error reporting", "Programas travando (Application Error)",
     "identifique o programa com falha e confira se a versão é a homologada"),
    ("driver_video", r"nvlddmkm|amdkmdag|atikmdag|igfx|display", "Erros do driver de vídeo",
     "atualize o driver de vídeo para a versão homologada pela ABB"),
    ("gpo", r"grouppolicy", "Falhas ao aplicar GPO",
     "rode 'gpresult /h' e verifique a comunicação com o controlador de domínio"),
    ("dns", r"dns-client|dnsapi", "Falhas de resolução de nomes (DNS)",
     "confira o DNS das placas de rede (ver 'Falhas de DNS')"),
    ("tempo", r"time-service|w32time", "Falhas do serviço de tempo",
     "veja 'Sincronização de horário' e a fonte de tempo configurada"),
    ("dcom", r"\bdcom\b", "Erros de DCOM",
     "confira permissões DCOM/OPC e se o nó de destino citado no evento está acessível"),
    ("abb", r"^afw|^abb|800xa", "Erros de componentes do 800xA",
     "verifique o log do 800xA no nó e abra chamado ABB se persistir"),
]
_SERVICE = re.compile(r"The (.+?) service (?:failed|terminated|did not|could not|is marked)", re.I)
_APP = re.compile(r"Faulting application name:\s*([^,\s]+)", re.I)


def _event_rows(rows):
    out = []
    for _, r in _kpi(rows, "Important Windows Log Events, xA", bad_only=True).iterrows():
        f = r.fields
        src = str(_get(f, "Source", default="?"))
        eid = str(_get(f, "Event ID", "EventID", default=""))
        desc = str(_get(f, "Description", default=""))
        m = _SERVICE.search(desc) or _APP.search(desc)
        out.append({"dev": r.device, "src": src, "eid": eid, "count": int(num(_get(f, "Count")) or 1),
                    "detail": m.group(1).strip() if m else ""})
    return out


def _category(src, eid):
    key = f"{src} {eid}".lower()
    for cid, pat, label, advice in EVENT_CATEGORIES:
        if re.search(pat, src.lower()) or re.search(pat, eid.lower()) or (cid != "energia" and re.search(pat, key)):
            return cid, label, advice
    return "outras", None, None


def windows_log(rows) -> dict | None:
    ev = _event_rows(rows)
    if not ev:
        return None
    text, steps = [], []
    # 2a. mesma contagem em nós diferentes
    by_key = defaultdict(dict)
    for e in ev:
        k = (e["src"], e["eid"], e["detail"])
        by_key[k][e["dev"]] = max(by_key[k].get(e["dev"], 0), e["count"])
    # mesmo número exato em nós diferentes; contagens no teto da coleta não valem (todas "batem" no limite)
    same = defaultdict(list)   # nós -> [(contagem, o quê)]
    for (src, eid, detail), devs in by_key.items():
        by_count = defaultdict(list)
        for d, c in devs.items():
            if IDENTICAL_MIN <= c < EVENT_CAP:
                by_count[c].append(d)
        for c, ds in by_count.items():
            if len(ds) >= 2:
                same[tuple(sorted(ds))].append((c, f"“{detail}”" if detail else f"da fonte “{src}”"))
    action = None
    for ds, items in sorted(same.items(), key=lambda kv: -max(c for c, _ in kv[1]))[:2]:
        items.sort(key=lambda x: -x[0])
        what = fmt_list([f"{fmt_int(c)} eventos {w}" for c, w in items], 3)
        text.append(f"{fmt_list(ds)} têm exatamente a mesma contagem: {what}. O mesmo número em nós diferentes indica a mesma "
                    "falha se repetindo em todos (por exemplo, um serviço reiniciando em loop), provavelmente por uma configuração comum.")
        if action is None:
            action = f"Descobrir por que {items[0][1].replace('da fonte ', 'a fonte ')} falha repetidamente em {fmt_list(ds)} e corrigir a configuração comum."
    capped = sorted({e["dev"] for e in ev if e["count"] >= EVENT_CAP})
    if capped:
        text.append(f"Em {fmt_list(capped, 4)} a contagem chegou ao limite da coleta ({fmt_int(EVENT_CAP)} eventos): o número real pode ser maior.")

    # 2b. concentração
    per_dev = defaultdict(int)
    for e in ev:
        per_dev[e["dev"]] += e["count"]
    total = sum(per_dev.values())
    ranked = sorted(per_dev.items(), key=lambda kv: -kv[1])
    if len(ranked) >= 3 and total:
        acc, top = 0, []
        for d, c in ranked:
            top.append(d)
            acc += c
            if acc >= CONCENTRATION * total:
                break
        if len(top) <= max(1, round(0.3 * len(ranked))):
            who = f"{top[0]} concentra" if len(top) == 1 else f"{len(top)} de {len(ranked)} nós ({fmt_list(top, 4)}) concentram"
            text.append(f"{who} {round(100 * acc / total)}% dos {fmt_int(total)} eventos: comece por {'ele' if len(top) == 1 else 'eles'}.")
            action = action or f"Começar por {fmt_list(top, 4)}, que {'concentra' if len(top) == 1 else 'concentram'} a maior parte dos eventos."

    # 2c. fontes espalhadas (problema comum) e 3. passos só com o que existe
    cats = defaultdict(lambda: {"devs": defaultdict(int), "details": defaultdict(int), "srcs": set()})
    for e in ev:
        cid, label, advice = _category(e["src"], e["eid"])
        c = cats[(cid, label, advice)]
        c["devs"][e["dev"]] += e["count"]
        c["srcs"].add(e["src"])
        if e["detail"]:
            c["details"][e["detail"]] += e["count"]
    n_nodes = len(per_dev)
    for (cid, label, _a), c in sorted(cats.items(), key=lambda kv: -len(kv[1]["devs"])):
        if cid in SPREAD_CATEGORIES and len(c["devs"]) >= SPREAD_MIN_NODES and len(c["devs"]) >= 0.5 * n_nodes:
            text.append(f"{label} aparecem em {len(c['devs'])} de {n_nodes} nós: é um problema comum (política, imagem ou "
                        "configuração), não de uma máquina só.")
            break
    order = [x[0] for x in EVENT_CATEGORIES] + ["outras"]
    steps.append("Abra os detalhes técnicos e confira os eventos por fonte e por máquina (os 'Critical' primeiro).")
    for (cid, label, advice), c in sorted(cats.items(), key=lambda kv: order.index(kv[0][0])):
        devs = sorted(c["devs"].items(), key=lambda kv: -kv[1])
        where = fmt_list([f"{d} ({fmt_count(n)})" for d, n in devs], 3)
        det = sorted(c["details"].items(), key=lambda kv: -kv[1])
        det_txt = f" — principal: {det[0][0]}" if det else ""
        if cid == "outras":
            steps.append(f"Outras fontes ({fmt_list(sorted(c['srcs']), 3)}) em {where}: pesquise a fonte e o Event ID e trate caso a caso.")
        else:
            steps.append(f"{label} em {where}{det_txt}: {advice}.")
    steps.append("Acompanhe se a contagem cai na próxima coleta; persistindo, abra chamado ABB com os logs.")
    return {"text": text, "action": action, "steps": steps[:9]}


# ---------------------------------------------------------------- 4. Fonte de tempo
PUBLIC_TIME_HOSTS = ("time.windows.com", "pool.ntp.org", "time.nist.gov", "time.google.com", "time.apple.com",
                     "time.cloudflare.com", "ntp.br", "ntp.org", "time.facebook.com", "time.aws.com")


def _time_hosts(value: str) -> list[str]:
    hosts = []
    for tok in re.split(r"[\s,;]+", str(value or "")):
        tok = tok.strip()
        if not tok or re.fullmatch(r"0x[0-9a-f]+", tok, re.I):
            continue
        hosts.append(tok.lower())
    return hosts


def _is_internet(host: str) -> bool:
    try:
        return not ipaddress.ip_address(host).is_private
    except ValueError:
        return any(host == h or host.endswith("." + h) for h in PUBLIC_TIME_HOSTS)


def time_source(rows) -> dict | None:
    g = _kpi(rows, "Double Time Synchronization, xA")
    if g.empty:
        return None
    internet, internal, configs = {}, {}, defaultdict(list)
    for _, r in g.iterrows():
        hosts = _time_hosts(_get(r.fields, "SNTP Server Location", "NTP Server", "Time Server"))
        if not hosts:
            continue
        configs[" ".join(sorted(hosts))].append(r.device)
        pub = [h for h in hosts if _is_internet(h)]
        (internet if pub else internal)[r.device] = pub or hosts
    if not internet:
        if len(configs) >= 3:
            return {"text": [f"Os nós usam {len(configs)} configurações diferentes de fonte de tempo: padronize uma só."],
                    "assets": [], "action": None, "steps": None}
        return None
    total = len(internet) + len(internal)
    pub_hosts = sorted({h for hs in internet.values() for h in hs})
    int_hosts = sorted({h for hs in internal.values() for h in hs})
    n_int = len(internet)
    who = (f"{n_int} de {total} nós buscam" if n_int > 1 else f"1 de {total} nós ({next(iter(internet))}) busca")
    rest = ""
    if internal:
        rest = (f"; só {pl(len(internal), 'usa', 'usam')} a fonte interna" if len(internal) < n_int
                else f"; {'o outro usa' if len(internal) == 1 else f'os outros {len(internal)} usam'} a fonte interna")
        rest += f" ({fmt_list(int_hosts, 3)})"
    text = [f"{who} a hora em servidor da internet ({fmt_list(pub_hosts, 3)}){rest}. Numa rede de automação, que normalmente "
            f"não tem acesso à internet, {'esse nó fica' if n_int == 1 else 'esses nós ficam'} sem fonte de tempo válida e o relógio deriva aos poucos."]
    log_time = {e["dev"] for e in _event_rows(rows) if _category(e["src"], e["eid"])[0] == "tempo"}
    both = sorted(set(internet) & log_time)
    if both:
        text.append(f"{pl(len(both), 'desses nós também registra', 'desses nós também registram')} erros do serviço de tempo "
                    f"no log do Windows ({fmt_list(both, 3)}).")
    if len(configs) >= 3:
        text.append(f"Ao todo há {len(configs)} configurações diferentes de fonte de tempo entre os nós.")
    target = fmt_list(int_hosts, 2) if int_hosts else "o servidor de tempo do 800xA ou o controlador de domínio"
    action = f"Padronizar todos os nós na fonte de tempo interna ({target}) em vez de servidores da internet."
    steps = [f"Defina a fonte de tempo única do sistema: {target}.",
             f"{'No nó' if n_int == 1 else f'Nos {n_int} nós'} que {'usa' if n_int == 1 else 'usam'} {fmt_list(pub_hosts, 2)}, "
             "troque a fonte (GPO de Windows Time ou 'w32tm /config "
             "/manualpeerlist:<servidor interno> /syncfromflags:manual /update').",
             "Nos nós com sincronização dupla, deixe só uma fonte (ex.: desative o Windows Time quando o 800xA Time Service está ativo).",
             "Rode 'w32tm /resync' e confirme o desvio (< 1 s) na próxima coleta."]
    return {"text": text, "assets": sorted(internet), "action": action, "steps": steps}


# ---------------------------------------------------------------- 5. Rollups
CAMPAIGN_SHARE = 0.8   # pacote faltando em >= 80% dos nós com pendência = campanha
CAMPAIGN_MIN_NODES = 3


def rollups(rows) -> dict | None:
    g = _kpi(rows, "ABB Software Rollups, xA", bad_only=True)
    if g.empty:
        return None
    pkg = defaultdict(set)
    target = {}
    for _, r in g.iterrows():
        name = str(_get(r.fields, "Name", "Product", "Software", default="")).strip()
        if not name:
            continue
        pkg[name].add(r.device)
        target[name] = str(_get(r.fields, "LatestRollup", "Latest Rollup", default="")).strip()
    nodes = set().union(*pkg.values()) if pkg else set()
    if len(nodes) < CAMPAIGN_MIN_NODES:
        return None
    camp = sorted((p for p, d in pkg.items() if len(d) >= CAMPAIGN_SHARE * len(nodes)), key=lambda p: -len(pkg[p]))
    if not camp:
        return None
    rest = [p for p in pkg if p not in camp]
    n_occ = len(g)
    everywhere = all(len(pkg[p]) == len(nodes) for p in camp)
    lead = (f"{len(camp)} deles ({fmt_list(camp, 4)}) faltam" if len(camp) > 1 else f"um deles ({camp[0]}) falta")
    text = [f"As {fmt_int(n_occ)} pendências se resumem a {pl(len(pkg), 'pacote', 'pacotes')}; {lead} em "
            f"{'todos os' if everywhere else 'quase todos os'} {len(nodes)} nós com pendência. "
            "Uma única campanha de atualização resolve a maior parte."]
    if rest:
        text.append(f"{'O outro pacote falta' if len(rest) == 1 else f'Os outros {len(rest)} pacotes faltam'} em poucos nós "
                    "e pode(m) ser tratado(s) caso a caso.".replace("pode(m) ser tratado(s)", "pode ser tratado" if len(rest) == 1 else "podem ser tratados"))
    tgt = [target[p] or p for p in camp]
    action = f"Fazer uma campanha única de atualização com {fmt_list(tgt, 4)} em todos os nós, numa parada programada."
    steps = [f"Monte um pacote único com os rollups: {fmt_list(tgt, 6)} (confira as notas de liberação de cada um).",
             "Instale primeiro em um cliente/estação de engenharia e valide o 800xA.",
             "Nos servidores redundantes, instale um de cada vez (nunca o par ao mesmo tempo), conferindo o par antes de seguir.",
             (f"Trate depois os pacotes que faltam em poucos nós ({fmt_list(rest, 3)})." if rest else
              "Confirme na próxima coleta que não há rollups pendentes.")]
    return {"text": text, "action": action, "steps": steps}


# ---------------------------------------------------------------- entrada
RULES = {"rnrp": rnrp, "eventos_log": windows_log, "tempo": time_source, "rollups": rollups}


def analyze(rows) -> dict:
    """{id da causa: {"text": [...], "action": str|None, "steps": [...]|None, "assets": [...] (opcional)}}."""
    out = {}
    for gid, fn in RULES.items():
        try:
            r = fn(rows)
        except Exception:  # dado em formato inesperado: a regra é ignorada, a análise continua
            r = None
        if r and r.get("text"):
            out[gid] = r
    return out
