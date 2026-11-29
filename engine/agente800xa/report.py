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
from reportlab.lib.utils import ImageReader
from reportlab.platypus import Frame, KeepInFrame, Paragraph, Spacer, Table, TableStyle
from reportlab.pdfgen import canvas

# ---------------------------------------------------------------- aparência (identidade ABB)
# Base branca e cinzas; o vermelho ABB é a assinatura da marca (logo, filete com curva, canto do rodapé).
# Severidade sempre com rótulo em texto. Mesmos tons do tema do app (app.css).
ABB_RED = colors.HexColor("#ff000f")
INK = colors.HexColor("#262626")
NAVY = INK                      # cabeçalho das tabelas (grafite)
MUTED = colors.HexColor("#696969")
LINE = colors.HexColor("#dcdcdc")
SOFT = colors.HexColor("#f2f2f2")
LEVEL_COLOR = {"crítica": colors.HexColor("#a8000b"), "alta": colors.HexColor("#d65a00"),
               "média": colors.HexColor("#c49000"), "baixa": colors.HexColor("#2e7d32")}
LOGO = os.path.join(os.path.dirname(__file__), "assets", "abb_logo.png")
PHASE = {"agora": "Imediato (0–7 dias)", "curto": "Curto prazo (30 dias)", "medio": "Médio prazo (1–3 meses)",
         "planejar": "Planejamento (3–12 meses)"}
N_RISKS = 5
N_RECS = 6

ST = {
    "h2": ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=11.5, leading=14, textColor=INK, spaceBefore=7, spaceAfter=3.5),
    "body": ParagraphStyle("body", fontName="Helvetica", fontSize=8.6, leading=11, textColor=INK, alignment=TA_LEFT),
    "small": ParagraphStyle("small", fontName="Helvetica", fontSize=7.6, leading=9.6, textColor=MUTED),
    "cell": ParagraphStyle("cell", fontName="Helvetica", fontSize=8, leading=10, textColor=INK),
    "cellb": ParagraphStyle("cellb", fontName="Helvetica-Bold", fontSize=8, leading=10, textColor=INK),
    "factk": ParagraphStyle("factk", fontName="Helvetica", fontSize=7.4, leading=9, textColor=MUTED),
    "factv": ParagraphStyle("factv", fontName="Helvetica-Bold", fontSize=13, leading=15.5, textColor=INK),
    "head": ParagraphStyle("head", fontName="Helvetica-Bold", fontSize=7.8, leading=9.5, textColor=colors.white),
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
    d.add(Rect(0, 0, w, h, fillColor=col, strokeColor=None))
    d.add(String(w / 2, h - 7 * mm, "Índice de saúde", fontName="Helvetica-Bold", fontSize=8, fillColor=colors.white, textAnchor="middle"))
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


def _level(level: str) -> Drawing:
    """Etiqueta de severidade: cor + texto (nunca só cor)."""
    col = LEVEL_COLOR.get(level, MUTED)
    w, h = 14.5 * mm, 4.4 * mm
    d = Drawing(w, h)
    d.add(Rect(0, 0, w, h, fillColor=col, strokeColor=None))
    ink = INK if level == "média" else colors.white
    d.add(String(w / 2, 1.25 * mm, _t(level.capitalize() or "-").replace("&amp;", "&"), fontName="Helvetica-Bold", fontSize=7.4,
                 fillColor=ink, textAnchor="middle"))
    return d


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
    cells = [[[_P(_t(k), "factk"), _P(_t(v), "factv")] for k, v in facts[i:i + 4]] for i in (0, 4)]
    grid = Table(cells, colWidths=[(width - 44 * mm) / 4] * 4, hAlign="LEFT")
    grid.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.white), ("BOX", (0, 0), (-1, -1), 0.4, LINE),
                              ("INNERGRID", (0, 0), (-1, -1), 0.4, LINE), ("TOPPADDING", (0, 0), (-1, -1), 3.2),
                              ("BOTTOMPADDING", (0, 0), (-1, -1), 3.2), ("LEFTPADDING", (0, 0), (-1, -1), 5)]))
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
    rows = [[_P("Tema", "head"), _P("Saúde", "head"), _P("", "head"), _P("Erros", "head"), _P("Avisos", "head"),
             _P("Ativos afetados", "head"), _P("Principal causa", "head")]]
    for t in sorted(themes, key=lambda x: x.get("health", 100)):
        rows.append([_P(_t(t.get("theme")), "cellb"), _bar(t.get("health", 0)),
                     _P(f'{t.get("health", 0):.0f}%'.replace(".", ",")), _P(_num(t.get("errors"))), _P(_num(t.get("warnings"))),
                     _P(_num(t.get("assets_affected"))), _P(_t(t.get("top_group") or "-"))])
    w = [30 * mm, 33 * mm, 11 * mm, 14 * mm, 14 * mm, 19 * mm]
    w.append(width - sum(w))
    return [_table(rows, w)]


def _risks(a: dict, width: float):
    pri = a.get("pages", {}).get("visao_geral", {}).get("priorities", []) or a.get("groups", [])
    rows = [[_P("#", "head"), _P("Nível", "head"), _P("Risco e o que está acontecendo", "head"), _P("Ativos", "head")]]
    for i, g in enumerate(pri[:N_RISKS], 1):
        txt = f"<b>{_t(g.get('title'))}</b><br/>{_t(_first(g.get('insight'), 170))}"
        aff = g.get("affected_assets")
        rows.append([_P(str(i), "cellb"), _level(g.get("level", "")), _P(txt),
                     _P(f"{_num(aff)} de {_num(g.get('assets_checked'))}" if g.get("scope") != "sistema" else "sistema")])
    w = [7 * mm, 18 * mm, 0, 20 * mm]
    w[2] = width - sum(w)
    return [_table(rows, w)]


def _recommendations(a: dict, width: float):
    items = [i for ph in a.get("pages", {}).get("roadmap", {}).get("phases", []) for i in ph.get("items", [])]
    items.sort(key=lambda i: i.get("order", 999))
    rows = [[_P("#", "head"), _P("Quando", "head"), _P("O que fazer", "head"), _P("Responsável", "head"), _P("Esforço", "head")]]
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
def _motif(c, x0, x1, y, top, color, width, fade=True):
    """Filete da identidade ABB: linha horizontal que sobe em curva até a borda superior da página."""
    if fade:   # entrada suave da linha (degradê de transparente para a cor)
        steps = 48
        seg = (x1 - x0) * 0.28 / steps
        for i in range(steps):
            c.setStrokeColor(color, alpha=(i + 1) / steps)
            c.setLineWidth(width)
            c.line(x0 + i * seg, y, x0 + (i + 1) * seg, y)
        x0 = x0 + steps * seg
    c.setStrokeColor(color, alpha=1)
    c.setLineWidth(width)
    # canto arredondado de 45 graus e depois diagonal até sair pela borda (como no material da marca)
    r, k, d = 6 * mm, 0.2652, 0.7071
    ex, ey = x1 + r * d, y + r * (1 - d)
    p = c.beginPath()
    p.moveTo(x0, y)
    p.lineTo(x1, y)
    p.curveTo(x1 + k * r, y, ex - k * r * d, ey - k * r * d, ex, ey)
    p.lineTo(ex + (top - ey), top)
    c.drawPath(p, stroke=1, fill=0)


def _page_chrome(c, W, H, margin, client, plant, a) -> float:
    """Cabeçalho (logo | título), filete com curva e rodapé com o canto vermelho. Devolve a altura do cabeçalho."""
    band = 27 * mm
    # logo + divisória + título (mesma composição do app)
    logo_h = 8.2 * mm
    x = margin
    if os.path.exists(LOGO):
        img = ImageReader(LOGO)
        iw, ih = img.getSize()
        lw = logo_h * iw / ih
        c.drawImage(img, x, H - 15.5 * mm, width=lw, height=logo_h, mask="auto")
        x += lw + 5 * mm
        c.setStrokeColor(colors.HexColor("#bdbdbd"))
        c.setLineWidth(0.6)
        c.line(x, H - 17 * mm, x, H - 6 * mm)
        x += 5 * mm
    c.setFillColor(INK)
    c.setFont("Helvetica-Bold", 15)
    c.drawString(x, H - 11.2 * mm, _plain(f"Relatório executivo - {client}")[:70])
    c.setFillColor(MUTED)
    c.setFont("Helvetica", 8.4)
    sub = " - ".join(v for v in [f"Planta {plant}" if plant else "", f"coleta de {_fmt_date(a.get('collected_at'))}",
                                 "ABB System 800xA"] if v)
    c.drawString(x, H - 16 * mm, _plain(sub))
    # filetes: cinza e vermelho, subindo em curva à direita (como no material da marca)
    _motif(c, W * 0.46, W - 31 * mm, H - band + 3.2 * mm, H + 1, colors.HexColor("#c8c8c8"), 0.8)
    _motif(c, W * 0.34, W - 42 * mm, H - band + 5.8 * mm, H + 1, ABB_RED, 1.4)
    # rodapé: canto vermelho, filete cinza e textos
    c.setFillColor(ABB_RED)
    p = c.beginPath()
    p.moveTo(0, 0)
    p.lineTo(0, 9 * mm)
    p.lineTo(3 * mm, 9 * mm)
    p.curveTo(5 * mm, 9 * mm, 6 * mm, 8.6 * mm, 7.2 * mm, 7.4 * mm)
    p.lineTo(14.6 * mm, 0)
    p.close()
    c.drawPath(p, stroke=0, fill=1)
    c.setStrokeColor(colors.HexColor("#d0d0d0"))
    c.setLineWidth(0.5)
    c.line(margin + 6 * mm, 11.5 * mm, W - margin, 11.5 * mm)
    c.setFillColor(MUTED)
    c.setFont("Helvetica", 7)
    c.drawString(margin + 6 * mm, 7.5 * mm, "Gerado pelo ABB Attention Intelligence a partir dos dados da coleta. "
                                            "Ativos e passo a passo completos no aplicativo.")
    c.drawRightString(W - margin, 7.5 * mm, f"Gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')} - página 1 de 1")
    return band


def _plain(s: str) -> str:
    return str(s).encode("cp1252", "replace").decode("cp1252")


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
    c.setAuthor("ABB Attention Intelligence")
    band = _page_chrome(c, W, H, margin, client, plant, a)

    story = []
    story += [Paragraph("1. Estado da planta", ST["h2"])] + _plant_state(a, width)
    story += [Paragraph("2. Indicadores de saúde do sistema", ST["h2"])] + _health_indicators(a, width)
    story += [Paragraph("3. Principais riscos", ST["h2"])] + _risks(a, width)
    story += [Paragraph("4. Recomendações priorizadas", ST["h2"])] + _recommendations(a, width)

    top, bottom = H - band - 1 * mm, 14 * mm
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
