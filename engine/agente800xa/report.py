"""Relatório executivo de UMA página (PDF) a partir da análise de um cliente (output/analysis_<cliente>.json).

Seções: estado da planta, indicadores de saúde do sistema (por tema), principais riscos e recomendações
priorizadas. O conteúdo é encolhido para caber sempre numa única página A4.

Uso:  python -m agente800xa report --client Laplace --out Relatorio_Laplace.pdf
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Frame, KeepInFrame, Paragraph, Spacer, Table, TableStyle
from reportlab.pdfgen import canvas

# ---------------------------------------------------------------- aparência
NAVY = colors.HexColor("#1b2433")
INK = colors.HexColor("#1f2937")
MUTED = colors.HexColor("#6b7280")
LINE = colors.HexColor("#e5e7eb")
SOFT = colors.HexColor("#f3f4f6")
LEVEL_COLOR = {"crítica": colors.HexColor("#c62828"), "alta": colors.HexColor("#e8710a"),
               "média": colors.HexColor("#b8860b"), "baixa": colors.HexColor("#2e7d32")}
PHASE = {"agora": "Imediato (0–7 dias)", "curto": "Curto prazo (30 dias)", "medio": "Médio prazo (1–3 meses)",
         "planejar": "Planejamento (3–12 meses)"}
N_RISKS = 5
N_RECS = 6

ST = {
    "h2": ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=11, leading=14, textColor=NAVY, spaceBefore=6, spaceAfter=3),
    "body": ParagraphStyle("body", fontName="Helvetica", fontSize=8.6, leading=11, textColor=INK, alignment=TA_LEFT),
    "small": ParagraphStyle("small", fontName="Helvetica", fontSize=7.6, leading=9.6, textColor=MUTED),
    "cell": ParagraphStyle("cell", fontName="Helvetica", fontSize=8, leading=10, textColor=INK),
    "cellb": ParagraphStyle("cellb", fontName="Helvetica-Bold", fontSize=8, leading=10, textColor=INK),
    "head": ParagraphStyle("head", fontName="Helvetica-Bold", fontSize=7.6, leading=9.5, textColor=colors.white),
}


# ---------------------------------------------------------------- texto
_REPL = {"→": "->", "≥": ">=", "≤": "<=", "✦": "", "·": "-", "−": "-", "✓": "", "⚠": "!"}


def _t(s) -> str:
    """Texto seguro para as fontes padrão do PDF (Windows-1252) e para o mini-HTML do Paragraph."""
    s = "" if s is None else str(s)
    for a, b in _REPL.items():
        s = s.replace(a, b)
    s = s.encode("cp1252", "replace").decode("cp1252")
    return escape(s)


def _first(s: str, limit: int = 230) -> str:
    """Primeira(s) frase(s) até ~limit caracteres."""
    s = " ".join(str(s or "").split())
    parts = re.split(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ0-9“\"])", s)
    out = ""
    for p in parts:
        if out and len(out) + len(p) + 1 > limit:
            break
        out = (out + " " + p).strip()
    if len(out) > limit:
        out = out[:limit - 1].rsplit(" ", 1)[0] + "…"
    return out


def _fmt_date(iso: str) -> str:
    try:
        return datetime.fromisoformat(str(iso)[:19]).strftime("%d/%m/%Y")
    except ValueError:
        return str(iso or "?")[:10]


def _num(n) -> str:
    try:
        return f"{int(n):,}".replace(",", ".")
    except (TypeError, ValueError):
        return str(n)


def health_state(hi: float) -> tuple[str, colors.Color]:
    """Mesmos limites do app: >= 90 bom, >= 75 atenção, abaixo crítico."""
    if hi >= 90:
        return "Bom", LEVEL_COLOR["baixa"]
    if hi >= 75:
        return "Atenção", LEVEL_COLOR["média"]
    return "Crítico", LEVEL_COLOR["crítica"]


# ---------------------------------------------------------------- blocos
def _bar(pct: float, width=30 * mm, height=3.2 * mm) -> Drawing:
    pct = max(0.0, min(100.0, float(pct or 0)))
    _, col = health_state(pct)
    d = Drawing(width, height)
    d.add(Rect(0, 0, width, height, fillColor=SOFT, strokeColor=None))
    d.add(Rect(0, 0, width * pct / 100, height, fillColor=col, strokeColor=None))
    return d


def _health_box(hi: float) -> Drawing:
    label, col = health_state(hi)
    w, h = 40 * mm, 27 * mm
    d = Drawing(w, h)
    d.add(Rect(0, 0, w, h, fillColor=col, strokeColor=None, rx=6, ry=6))
    d.add(String(w / 2, h - 7 * mm, "ÍNDICE DE SAÚDE", fontName="Helvetica-Bold", fontSize=7, fillColor=colors.white, textAnchor="middle"))
    d.add(String(w / 2, 9.5 * mm, f"{hi:.1f}".replace(".", ","), fontName="Helvetica-Bold", fontSize=24, fillColor=colors.white, textAnchor="middle"))
    d.add(String(w / 2, 3.5 * mm, f"de 100 - {label}", fontName="Helvetica", fontSize=8, fillColor=colors.white, textAnchor="middle"))
    return d


def _table(rows, widths, header=True, zebra=True) -> Table:
    t = Table(rows, colWidths=widths, repeatRows=1 if header else 0, hAlign="LEFT")
    style = [("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 2.2),
             ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2), ("LEFTPADDING", (0, 0), (-1, -1), 3),
             ("RIGHTPADDING", (0, 0), (-1, -1), 3), ("LINEBELOW", (0, 0), (-1, -1), 0.3, LINE)]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), NAVY)]
    if zebra:
        style += [("ROWBACKGROUNDS", (0, 1 if header else 0), (-1, -1), [colors.white, colors.HexColor("#fafafa")])]
    t.setStyle(TableStyle(style))
    return t


def _P(text, style="cell") -> Paragraph:
    return Paragraph(text, ST[style])


def _level(level: str) -> Paragraph:
    col = LEVEL_COLOR.get(level, MUTED).hexval()[2:]
    return Paragraph(f'<font color="#{col}"><b>{_t(level.upper())}</b></font>', ST["cell"])


# ---------------------------------------------------------------- seções
def _plant_state(a: dict, width: float):
    s = a.get("summary", {})
    ctx = a.get("context") or {}
    nodes = ctx.get("nodes") or {}
    hi = float(s.get("health_index", 0) or 0)
    facts = [
        ("Computadores", _num(s.get("computers"))), ("Controladores", _num(s.get("controllers"))),
        ("Ativos com problema", _num(s.get("assets_with_issues"))), ("Ativos críticos", _num(s.get("critical_assets"))),
        ("Itens com erro", _num(s.get("errors"))), ("Itens com aviso", _num(s.get("warnings"))),
        ("Causas identificadas", _num(s.get("groups"))), ("Equip. obsoletos", _num(s.get("obsolete_assets"))),
    ]
    cells = [[_P(f'<font color="#6b7280" size="7">{_t(k.upper())}</font><br/><b><font size="12">{_t(v)}</font></b>')
              for k, v in facts[i:i + 4]] for i in (0, 4)]
    grid = Table(cells, colWidths=[(width - 44 * mm) / 4] * 4, hAlign="LEFT")
    grid.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), SOFT), ("BOX", (0, 0), (-1, -1), 0.3, LINE),
                              ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.white), ("TOPPADDING", (0, 0), (-1, -1), 3),
                              ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    top = Table([[_health_box(hi), grid]], colWidths=[44 * mm, width - 44 * mm], hAlign="LEFT")
    top.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    out = [top, Spacer(1, 3)]
    head = a.get("pages", {}).get("visao_geral", {}).get("headline", "")
    if head:
        out.append(_P(_t(head), "body"))
    notes = []
    if nodes.get("Number of nodes"):
        notes.append(f"Coleta: {nodes.get('Analyzed nodes', '?')} de {nodes.get('Number of nodes')} nós analisados"
                     + (f" ({nodes.get('Devices not collected')} não coletados)" if str(nodes.get("Devices not collected", "0")) not in ("0", "") else "") + ".")
    pred = (a.get("predictive") or {}).get("text")
    if pred:
        notes.append("Modelo preditivo: " + _first(pred, 200))
    if notes:
        out.append(_P(_t(" ".join(notes)), "small"))
    return out


def _health_indicators(a: dict, width: float):
    themes = a.get("pages", {}).get("visao_geral", {}).get("themes", [])
    rows = [[_P("TEMA", "head"), _P("SAÚDE", "head"), _P("", "head"), _P("ERROS", "head"), _P("AVISOS", "head"),
             _P("ATIVOS AFETADOS", "head"), _P("PRINCIPAL CAUSA", "head")]]
    for t in sorted(themes, key=lambda x: x.get("health", 100)):
        rows.append([_P(_t(t.get("theme")), "cellb"), _bar(t.get("health", 0)),
                     _P(f'{t.get("health", 0):.0f}%'.replace(".", ",")), _P(_num(t.get("errors"))), _P(_num(t.get("warnings"))),
                     _P(_num(t.get("assets_affected"))), _P(_t(t.get("top_group") or "-"))])
    w = [30 * mm, 33 * mm, 11 * mm, 14 * mm, 14 * mm, 19 * mm]
    w.append(width - sum(w))
    return [_table(rows, w)]


def _risks(a: dict, width: float):
    pri = a.get("pages", {}).get("visao_geral", {}).get("priorities", []) or a.get("groups", [])
    rows = [[_P("#", "head"), _P("NÍVEL", "head"), _P("RISCO E O QUE ESTÁ ACONTECENDO", "head"), _P("ATIVOS", "head")]]
    for i, g in enumerate(pri[:N_RISKS], 1):
        txt = f"<b>{_t(g.get('title'))}</b><br/>{_t(_first(g.get('insight'), 170))}"
        aff = g.get("affected_assets")
        rows.append([_P(str(i), "cellb"), _level(g.get("level", "")), _P(txt),
                     _P(f"{_num(aff)} de {_num(g.get('assets_checked'))}" if g.get("scope") != "sistema" else "sistema")])
    w = [7 * mm, 17 * mm, 0, 20 * mm]
    w[2] = width - sum(w)
    return [_table(rows, w)]


def _recommendations(a: dict, width: float):
    items = [i for ph in a.get("pages", {}).get("roadmap", {}).get("phases", []) for i in ph.get("items", [])]
    items.sort(key=lambda i: i.get("order", 999))
    rows = [[_P("#", "head"), _P("QUANDO", "head"), _P("O QUE FAZER", "head"), _P("RESPONSÁVEL", "head"), _P("ESFORÇO", "head")]]
    for i in items[:N_RECS]:
        txt = f"<b>{_t(i.get('title'))}</b><br/>{_t(_first(i.get('action'), 150))}"
        rows.append([_P(str(i.get("order", "")), "cellb"), _P(_t(PHASE.get(i.get("phase"), i.get("phase")))), _P(txt),
                     _P(_t(i.get("owner"))), _P(_t(i.get("effort")))])
    w = [7 * mm, 27 * mm, 0, 30 * mm, 17 * mm]
    w[2] = width - sum(w)
    out = [_table(rows, w)]
    rest = len(items) - N_RECS
    if rest > 0:
        out.append(_P(_t(f"+ {rest} ações no roadmap completo do aplicativo."), "small"))
    return out


# ---------------------------------------------------------------- página
def build(analysis: dict, path: str) -> str:
    """Gera o PDF de uma página e devolve o caminho."""
    W, H = A4
    margin = 13 * mm
    width = W - 2 * margin
    a = analysis
    ctx = a.get("context") or {}
    plant = (ctx.get("company") or {}).get("Name of Plant") or ""
    client = a.get("client", "")

    c = canvas.Canvas(path, pagesize=A4)
    c.setTitle(f"Relatório executivo - {client}")
    c.setAuthor("Agente 800xA")
    # cabeçalho
    band = 21 * mm
    c.setFillColor(NAVY)
    c.rect(0, H - band, W, band, stroke=0, fill=1)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 15)
    c.drawString(margin, H - 10.5 * mm, f"Relatório executivo - {client}"[:80])
    c.setFont("Helvetica", 8.5)
    sub = " - ".join(x for x in [f"Planta: {plant}" if plant else "", f"Coleta de {_fmt_date(a.get('collected_at'))}",
                                 "ABB System 800xA - fingerprint MCS Analyzer"] if x)
    c.drawString(margin, H - 16.5 * mm, sub.encode("cp1252", "replace").decode("cp1252"))
    c.drawRightString(W - margin, H - 16.5 * mm, f"Gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')}")
    # rodapé
    c.setFillColor(MUTED)
    c.setFont("Helvetica", 7)
    c.drawString(margin, 8 * mm, "Gerado automaticamente pelo Agente 800xA a partir dos dados da coleta. "
                                 "Detalhes técnicos, ativos e passo a passo completos no aplicativo.")
    c.drawRightString(W - margin, 8 * mm, "Página 1 de 1")

    story = []
    story += [Paragraph("1. Estado da planta", ST["h2"])] + _plant_state(a, width)
    story += [Paragraph("2. Indicadores de saúde do sistema", ST["h2"])] + _health_indicators(a, width)
    story += [Paragraph("3. Principais riscos", ST["h2"])] + _risks(a, width)
    story += [Paragraph("4. Recomendações priorizadas", ST["h2"])] + _recommendations(a, width)

    top, bottom = H - band - 3 * mm, 12 * mm
    frame = Frame(margin, bottom, width, top - bottom, leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
    frame.addFromList([KeepInFrame(width, top - bottom, story, mode="shrink")], c)   # sempre cabe em 1 página
    c.showPage()
    c.save()
    return path


def build_for_client(output_dir: str, client: str, path: str) -> str:
    f = os.path.join(output_dir, f"analysis_{client}.json")
    with open(f, encoding="utf-8") as fh:
        analysis = json.load(fh)
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    return build(analysis, path)
