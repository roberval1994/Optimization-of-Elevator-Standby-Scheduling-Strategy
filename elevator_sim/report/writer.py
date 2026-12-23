"""Escrita do relatorio final em CSV e PDF.

O PDF e feito para LEITURA DE GESTAO: comeca com um veredito em destaque (qual
politica venceu e a que custo), lista avisos de atendimento incompleto, e so
depois mostra a tabela comparativa com a melhor celula de cada linha destacada.
Tempos aparecem em mm:ss; a energia e rotulada como indice relativo.
"""

from __future__ import annotations

import math
from pathlib import Path

import pandas as pd

from ..core.simulation import Simulation, seconds_to_clock
from .metrics import (
    _METRIC_LABELS, _fmt_seconds, business_verdict, collect_metrics,
    metrics_dataframe,
)
from .phase_report import (
    PHASE_LABEL, phase_breakdown_dataframe, phase_winner_lines)


def write_csv(sim: Simulation, path: str | Path) -> Path:
    """Escreve o relatorio do dia inteiro e, ao lado, um CSV '*_por_fase.csv'
    com a quebra por fase do dia (uma linha por fase x politica)."""
    path = Path(path)
    try:
        metrics_dataframe(sim).to_csv(path, index=False)
        phase_path = path.with_name(path.stem + "_por_fase" + path.suffix)
        phase_breakdown_dataframe(sim).drop(columns=["fase_chave"]).to_csv(
            phase_path, index=False)
    except PermissionError as exc:
        raise PermissionError(
            f"Nao foi possivel salvar {path.name}: feche o arquivo se estiver "
            f"aberto em outro programa.") from exc
    return path


def _cell_text(key, is_time, value) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "—"
    if is_time:
        return _fmt_seconds(value)
    if key in ("served", "total_stops"):
        return f"{int(value):,}"
    if key == "pct_served":
        return f"{value:.1f}%"
    return f"{value:,.1f}"


def write_pdf(sim: Simulation, path: str | Path, instance_name: str = "",
              app_version: str = "") -> Path:
    # Compatibilidade com OpenSSL em modo FIPS (ambientes corporativos):
    # neutraliza o erro "usedforsecurity is an invalid keyword for openssl_md5"
    # que o reportlab dispara ao gerar o PDF. Deve rodar ANTES de importar o
    # reportlab.
    from ._hashlib_compat import apply as _apply_md5_compat
    _apply_md5_compat()

    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable,
        PageBreak)

    path = Path(path)
    stats = {s.name: collect_metrics(s, sim.total_passengers) for s in sim.systems}
    names = [s.name for s in sim.systems]
    verdict = business_verdict(sim)

    styles = getSampleStyleSheet()
    AZUL = colors.HexColor("#2C3E50")
    VERDE = colors.HexColor("#27AE60")
    VERDE_CLARO = colors.HexColor("#D5F5E3")
    LARANJA = colors.HexColor("#E67E22")
    VERM = colors.HexColor("#C0392B")
    CINZA = colors.HexColor("#ECF0F1")

    h1 = ParagraphStyle("h1", parent=styles["Heading1"], textColor=AZUL,
                        fontSize=20, spaceAfter=4)
    h2 = ParagraphStyle("h2", parent=styles["Heading2"], textColor=AZUL,
                        fontSize=14, spaceBefore=10, spaceAfter=6)
    body = ParagraphStyle("body", parent=styles["BodyText"], fontSize=10, leading=14)
    verdict_st = ParagraphStyle("v", parent=body, fontSize=12, leading=17,
                                textColor=AZUL, backColor=VERDE_CLARO,
                                borderPadding=10, spaceBefore=4, spaceAfter=10)
    warn_st = ParagraphStyle("w", parent=body, textColor=VERM, fontSize=9.5,
                             leading=13)

    story = [
        Paragraph("Relatorio de Simulacao de Elevadores", h1),
        HRFlowable(width="100%", thickness=2, color=VERDE, spaceAfter=10),
    ]
    status = "INCOMPLETA (atingiu o teto de tempo)" if getattr(sim, "incomplete", False) else "completa"
    ver = f" &nbsp;|&nbsp; versao {app_version}" if app_version else ""
    story.append(Paragraph(
        f"Instancia: <b>{instance_name or '-'}</b> &nbsp;|&nbsp; "
        f"Passageiros: <b>{sim.total_passengers}</b> &nbsp;|&nbsp; "
        f"Tempo simulado: <b>{seconds_to_clock(sim.env.now)}</b> &nbsp;|&nbsp; "
        f"Corrida: <b>{status}</b>{ver}", body))
    story.append(Paragraph("Politicas comparadas: " + ", ".join(names), body))
    story.append(Spacer(1, 10))

    # veredito em destaque
    story.append(Paragraph("<b>Conclusao:</b> " + verdict["headline"], verdict_st))
    for w in verdict["warnings"]:
        story.append(Paragraph("⚠ " + w, warn_st))
    if verdict["warnings"]:
        story.append(Spacer(1, 8))

    # tabela: cabecalho
    header = ["Metrica"] + names
    data = [header]
    best_cells = []  # (row_idx, col_idx) a destacar
    for ri, (label, key, less_better, is_time) in enumerate(_METRIC_LABELS, start=1):
        row = [label]
        vals = [stats[n][key] for n in names]
        row += [_cell_text(key, is_time, v) for v in vals]
        data.append(row)
        # destaca a melhor celula (ignora NaN); served/pct: maior e melhor
        numeric = [(ci, v) for ci, v in enumerate(vals)
                   if v is not None and not (isinstance(v, float) and math.isnan(v))]
        if numeric and key != "std_wait_s":
            if less_better:
                best = min(numeric, key=lambda x: x[1])
            else:
                best = max(numeric, key=lambda x: x[1])
            best_cells.append((ri, best[0] + 1))

    ncol = len(header)
    widths = [60 * mm] + [(170 - 60) / max(1, ncol - 1) * mm] * (ncol - 1)
    t = Table(data, colWidths=widths, repeatRows=1)
    tstyle = [
        ("BACKGROUND", (0, 0), (-1, 0), AZUL),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#BDC3C7")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, CINZA]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (1, 0), (-1, -1), "CENTER"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    for (r, c) in best_cells:
        tstyle.append(("BACKGROUND", (c, r), (c, r), VERDE_CLARO))
        tstyle.append(("FONTNAME", (c, r), (c, r), "Helvetica-Bold"))
    t.setStyle(TableStyle(tstyle))
    story.append(t)
    story.append(Spacer(1, 8))
    story.append(Paragraph(
        "<font size=8 color='#7F8C8D'>Celula em verde = melhor valor da linha. "
        "Para espera, distancia, paradas e energia, menor e melhor; para "
        "atendimento, maior e melhor. O <b>indice de energia</b> e uma medida "
        "RELATIVA para comparar politicas, nao uma previsao de consumo real.</font>",
        body))

    # --- secao POR FASE DO DIA -------------------------------------------- #
    _append_phase_section(story, sim, names, h2, body,
                          {"AZUL": AZUL, "VERDE_CLARO": VERDE_CLARO,
                           "CINZA": CINZA, "colors": colors, "mm": mm,
                           "Table": Table, "TableStyle": TableStyle,
                           "Paragraph": Paragraph, "Spacer": Spacer,
                           "PageBreak": PageBreak})

    doc = SimpleDocTemplate(str(path), pagesize=A4,
                            leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=18 * mm, bottomMargin=16 * mm,
                            title="Relatorio de Simulacao de Elevadores")
    try:
        doc.build(story)
    except PermissionError as exc:
        raise PermissionError(
            f"Nao foi possivel salvar {path.name}: feche o PDF se estiver "
            f"aberto em um leitor.") from exc
    return path


def _append_phase_section(story, sim, names, h2, body, R):
    """Adiciona ao relatorio a analise por fase do dia: um resumo de quem venceu
    cada fase e uma tabela espera media / p90 por fase x politica."""
    colors = R["colors"]
    mm = R["mm"]
    df = phase_breakdown_dataframe(sim)
    if df.empty:
        return
    story.append(R["PageBreak"]())
    story.append(R["Paragraph"]("Desempenho por fase do dia", h2))
    story.append(R["Paragraph"](
        "Cada passageiro e classificado pela fase de trafego vigente no momento "
        "da sua chamada. A mesma linha do tempo de fases vale para todas as "
        "politicas, entao a comparacao por fase e justa.", body))
    story.append(R["Spacer"](1, 6))

    # veredito por fase
    for ln in phase_winner_lines(sim):
        story.append(R["Paragraph"]("• " + ln, body))
    story.append(R["Spacer"](1, 8))

    # tabela: fase | (chegadas) | por politica: espera media e p90
    fases = list(dict.fromkeys(df["fase"].tolist()))
    header = ["Fase", "Chegadas"] + [f"{n}\n(media / p90)" for n in names]
    data = [header]
    best_cells = []
    for ri, fase in enumerate(fases, start=1):
        sub = df[df["fase"] == fase]
        chegadas = int(sub["chegadas_na_fase"].iloc[0])
        row = [fase, f"{chegadas:,}"]
        avgs = []
        for n in names:
            r = sub[sub["politica"] == n]
            if len(r) and r["atendidos"].iloc[0] > 0:
                avg = r["espera_media_s"].iloc[0]
                p90 = r["p90_s"].iloc[0]
                row.append(f"{_fmt_seconds(avg)} / {_fmt_seconds(p90)}")
                avgs.append((len(avgs), avg))
            else:
                row.append("—")
                avgs.append((len(avgs), float("inf")))
        data.append(row)
        if avgs:
            best = min(avgs, key=lambda x: x[1])
            if best[1] != float("inf"):
                best_cells.append((ri, best[0] + 2))  # +2: 2 colunas iniciais

    ncol = len(header)
    widths = [38 * mm, 18 * mm] + \
             [(170 - 56) / max(1, ncol - 2) * mm] * (ncol - 2)
    t = R["Table"](data, colWidths=widths, repeatRows=1)
    tstyle = [
        ("BACKGROUND", (0, 0), (-1, 0), R["AZUL"]),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#BDC3C7")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, R["CINZA"]]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (1, 0), (-1, -1), "CENTER"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    for (r, c) in best_cells:
        tstyle.append(("BACKGROUND", (c, r), (c, r), R["VERDE_CLARO"]))
        tstyle.append(("FONTNAME", (c, r), (c, r), "Helvetica-Bold"))
    t.setStyle(R["TableStyle"](tstyle))
    story.append(t)
    story.append(R["Spacer"](1, 6))
    story.append(R["Paragraph"](
        "<font size=8 color='#7F8C8D'>Valores = espera media / percentil 90 na "
        "fase. Celula verde = menor espera media da linha. '—' = politica sem "
        "passageiros atendidos naquela fase.</font>", body))
