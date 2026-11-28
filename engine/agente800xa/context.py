"""Leitura do relatório Word "Performance Detailed (All results)" do MCS Analyzer.

O Excel traz os dados; o Word traz o CONTEXTO: empresa/planta, nós não coletados e, para cada KPI,
o achado (Finding), a explicação, a recomendação da ABB, o impacto e as referências. O agente usa
isso para explicar e detalhar o roadmap de ações.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from datetime import datetime

KPI_HEAD = re.compile(r"^[-]\s+(.+?)\s*$")   # ícone (fonte privada) + nome do KPI
RESULT = re.compile(r"^\|(Error|Warning|Uncertain|Passed|Info|ToBeDone|Skipped)$")
LABELS = ("Nodes", "Finding", "Explanation", "Recommendation", "Impact", "Reference")


@dataclass
class ReportContext:
    client: str
    source_file: str
    company: dict = field(default_factory=dict)
    report: dict = field(default_factory=dict)
    nodes: dict = field(default_factory=dict)
    not_collected: list = field(default_factory=list)
    summary_text: str = ""
    sections: list = field(default_factory=list)        # {section, errors, warnings}
    findings: list = field(default_factory=list)        # {kpi, result, nodes[], finding, explanation, recommendation, impact, reference}

    @property
    def sid(self) -> str:
        return self.company.get("SID", "")

    @property
    def collected_at(self) -> datetime | None:
        s = self.report.get("Collection Date", "")
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                return datetime.strptime(s.strip(), fmt)
            except ValueError:
                pass
        return None

    def for_kpi(self, kpi: str) -> list[dict]:
        return [f for f in self.findings if f["kpi"] == kpi]

    def to_dict(self) -> dict:
        return {"client": self.client, "source_file": self.source_file, "company": self.company, "report": self.report,
                "nodes": self.nodes, "not_collected": self.not_collected, "summary": self.summary_text,
                "sections": self.sections, "n_findings": len(self.findings)}


def _client_from_name(path: str) -> str | None:
    m = re.search(r"Cliente[_ ]+([A-Za-z0-9]+)", os.path.basename(path))
    return m.group(1) if m else None


def _kv_table(t) -> dict:
    out = {}
    for r in t.rows[1:]:
        cells = [c.text.strip() for c in r.cells]
        if len(cells) >= 2 and cells[0]:
            out[cells[0]] = cells[1]
    return out


def _finding_table(t) -> dict:
    d = {}
    for r in t.rows:
        seen = set()
        for c in r.cells:
            x = c.text.strip()
            if not x or x in seen:
                continue
            seen.add(x)
            head, _, body = x.partition("\n")
            if head in LABELS:
                d[head.lower()] = body.strip()
    return d


def read_report(path: str) -> ReportContext:
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    doc = docx.Document(path)
    ctx = ReportContext(client=_client_from_name(path) or os.path.splitext(os.path.basename(path))[0],
                        source_file=os.path.basename(path))
    kpi, result, section = None, None, None
    for el in doc.element.body.iterchildren():
        tag = el.tag.rsplit("}", 1)[-1]
        if tag == "p":
            text = Paragraph(el, doc).text.strip()
            if not text:
                continue
            m = KPI_HEAD.match(text)
            if m:
                kpi, result = m.group(1), None
                continue
            m = RESULT.match(text)
            if m and kpi and result is None:
                result = m.group(1)
                continue
            if text.endswith(" Summary") and len(text) < 60:
                section = text[:-8]
            m = re.search(r"In total, (\d+) errors and (\d+) warnings", text)
            if m:
                if text.startswith("In this report") or "out of" in text:
                    ctx.summary_text = text
                else:
                    ctx.sections.append({"section": section or "Geral", "errors": int(m.group(1)), "warnings": int(m.group(2))})
        elif tag == "tbl":
            t = Table(el, doc)
            if not t.rows:
                continue
            first = t.rows[0].cells[0].text.strip()
            hdr = [c.text.strip() for c in t.rows[0].cells]
            if first == "Company":
                ctx.company = _kv_table(t)
            elif first == "Report":
                ctx.report = _kv_table(t)
            elif first == "Collected nodes":
                ctx.nodes = _kv_table(t)
            elif first in ("Computer Name", "Controller Name") and "Collection State" in hdr:
                i = hdr.index("Collection State")
                for r in t.rows[1:]:
                    cells = [c.text.strip() for c in r.cells]
                    if len(cells) > i and cells[i] and cells[i].lower() != "collected":
                        ctx.not_collected.append({"name": cells[0], "type": "Controlador" if first.startswith("Controller") else "Computador",
                                                  "state": cells[i]})
            elif first.startswith("Nodes"):
                f = _finding_table(t)
                if f.get("finding"):
                    nodes = [n.strip() for n in re.split(r"[•,]", f.get("nodes", "")) if n.strip()]
                    ctx.findings.append({"kpi": kpi or "", "result": result or "", "nodes": nodes,
                                         "finding": f.get("finding", ""), "explanation": f.get("explanation", ""),
                                         "recommendation": f.get("recommendation", ""), "impact": f.get("impact", ""),
                                         "reference": f.get("reference", "")})
    return ctx
