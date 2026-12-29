from html import escape
from io import BytesIO
from pathlib import Path

from casc_data.registry import write
from django.conf import settings

from .models import InterpretationReport


def create(job, assessment, **fields):
    return InterpretationReport.objects.create(
        pk=job.pk,
        event=job.event,
        snapshot=assessment.snapshot,
        warning_assessment=assessment,
        title=f"{assessment.snapshot.payload['event']['name']} · 回放解读 v{assessment.snapshot.version}",
        created_by=job.created_by,
        **fields,
    )


def paragraphs(report):
    sections = report.sections
    yield (
        report.title,
        [
            sections["notice"],
            f"生成方式 {report.generated_by} · 策略 v{report.warning_assessment.policy_version} · 模板 {report.prompt_template_version}",
            f"评估时刻 {sections['evaluation_time']} · 数据截至 {sections['data_until']}",
            f"快照 {report.snapshot_id}",
        ],
    )
    yield "态势摘要", [sections["summary"]]
    yield "信号解读", list(sections["signals"].values())
    yield "预警与行动窗口", [sections["warning"]]
    yield "建议行动", sections["actions"] or ["暂无激活的行动项"]
    yield "局限与不确定性", sections["limitations"]
    yield "引用", sections["references"]


def render(report, fmt):
    rows = list(paragraphs(report))
    if fmt == "md":
        return "\n\n".join(
            "## " + escape(title) + "\n\n" + "\n\n".join(escape(s) for s in lines)
            for title, lines in rows
        ).encode()
    if fmt == "html":
        return (
            '<!doctype html><html lang="zh"><meta charset="utf-8"><title>'
            + escape(report.title)
            + "</title><body>"
            + "".join(
                f"<h2>{escape(title)}</h2>" + "".join(f"<p>{escape(s)}</p>" for s in lines)
                for title, lines in rows
            )
            + "</body></html>"
        ).encode()
    if fmt != "pdf":
        raise ValueError("未知格式")
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    from reportlab.platypus import Paragraph, SimpleDocTemplate

    font_path = Path("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc")
    if font_path.is_file():
        from reportlab.pdfbase.ttfonts import TTFont

        font = "WenQuanYi"
        pdfmetrics.registerFont(TTFont(font, str(font_path), subfontIndex=0))
    else:
        font = "STSong-Light"
        pdfmetrics.registerFont(UnicodeCIDFont(font))

    def style(size):
        return ParagraphStyle(
            str(size),
            fontName=font,
            fontSize=size,
            leading=size * 1.55,
            spaceAfter=7,
            wordWrap="CJK",
            keepWithNext=size > 12,
        )

    stream = BytesIO()
    doc = SimpleDocTemplate(stream, pagesize=A4, title=report.title)
    story = []
    for title, lines in rows:
        story.append(Paragraph(escape(title), style(15)))
        story.extend(Paragraph(escape(s), style(11)) for s in lines if s)
    doc.build(story)
    return stream.getvalue()


def export(job):
    report = InterpretationReport.objects.get(event=job.event, pk=job.target_id)
    fmt = job.params["format"]
    uri = f"exports/{job.event_id}/{report.pk}/{job.pk}.{fmt}"
    return dict(
        report_id=str(report.pk),
        download_url=f"/api/v1/jobs/{job.pk}/download",
        **write(settings.ARTIFACTS_ROOT, uri, render(report, fmt)),
    )
