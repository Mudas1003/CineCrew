
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.styles import ParagraphStyle

from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    LongTable,
    TableStyle
)


def shot_label(number):

    label = ""

    while number > 0:

        number, remainder = divmod(number - 1, 26)

        label = chr(65 + remainder) + label

    return label


def export_shotlist_pdf(project, cinematography):

    buffer = BytesIO()

    page_width, page_height = landscape(A3)

    doc = SimpleDocTemplate(
        buffer,
        pagesize=(page_width, page_height),
        rightMargin=28,
        leftMargin=28,
        topMargin=35,
        bottomMargin=40,
        title=f"{project['title']} - Shot List",
        author="CineCrew Production Studio"
    )

    gold = colors.HexColor("#A18149")
    dark = colors.HexColor("#242424")

    title_style = ParagraphStyle(
        "ProductionTitle",
        fontName="Helvetica-Bold",
        fontSize=24,
        leading=29,
        textColor=dark
    )

    subtitle_style = ParagraphStyle(
        "Subtitle",
        fontName="Helvetica",
        fontSize=10,
        leading=15,
        textColor=colors.HexColor("#666666")
    )

    scene_style = ParagraphStyle(
        "SceneHeading",
        fontName="Helvetica-Bold",
        fontSize=12,
        leading=17,
        textColor=dark,
        spaceBefore=12,
        spaceAfter=8,
        keepWithNext=True
    )

    cell_style = ParagraphStyle(
        "ShotCell",
        fontName="Helvetica",
        fontSize=9,
        leading=12,
        textColor=dark,
        splitLongWords=True
    )

    header_style = ParagraphStyle(
        "ShotHeader",
        fontName="Helvetica-Bold",
        fontSize=9,
        leading=12,
        textColor=colors.white
    )

    def paragraph(value, style=cell_style):

        text = escape(str(value or "—"))

        return Paragraph(
            text.replace("\n", "<br/>"),
            style
        )

    elements = []

    elements.append(
        paragraph("CineCrew. | SHOT LIST", title_style)
    )

    elements.append(Spacer(1, 8))

    elements.append(
        paragraph(project["title"], title_style)
    )

    elements.append(
        paragraph(
            f"Genre: {project['genre']} | "
            f"Runtime: {project['runtime']} minutes | "
            f"Version: {cinematography['version']} | "
            f"Status: {cinematography['status'].upper()}",
            subtitle_style
        )
    )

    elements.append(
        paragraph(
            f"Total scenes: {len(cinematography['scenes'])} | "
            f"Total shots: {sum(len(s['shots']) for s in cinematography['scenes'])}",
            subtitle_style
        )
    )

    elements.append(Spacer(1, 20))

    headers = [
        "Shot",
        "Shot Size",
        "Camera",
        "Style",
        "Characters",
        "Props",
        "Action",
        "Dialogue",
        "Blocking"
    ]

    widths = [
        0.045,
        0.085,
        0.085,
        0.085,
        0.09,
        0.075,
        0.18,
        0.19,
        0.165
    ]

    available_width = doc.width - 12

    for scene in cinematography["scenes"]:

        number = scene["scene_number"]

        elements.append(
            paragraph(
                f"SCENE {number:02d} | {scene['heading']}",
                scene_style
            )
        )

        rows = [
            [
                paragraph(header, header_style)
                for header in headers
            ]
        ]

        for shot in scene["shots"]:

            label = (
                f"{number}"
                f"{shot_label(shot['shot_number'])}"
            )

            values = [
                label,
                shot.get("shot_size"),
                shot.get("camera"),
                shot.get("style"),
                shot.get("characters"),
                shot.get("props"),
                shot.get("action"),
                shot.get("dialogue"),
                shot.get("blocking")
            ]

            rows.append([
                paragraph(value)
                for value in values
            ])

        table = LongTable(
            rows,
            colWidths=[
                available_width * width
                for width in widths
            ],
            repeatRows=1,
            splitByRow=1,
            splitInRow=1
        )

        table.setStyle(TableStyle([

            ("BACKGROUND", (0, 0), (-1, 0), dark),

            ("VALIGN", (0, 0), (-1, -1), "TOP"),

            ("GRID", (0, 0), (-1, -1),
             0.4, colors.HexColor("#CCCCCC")),

            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
                colors.white,
                colors.HexColor("#F4F4F4")
            ]),

            ("LEFTPADDING", (0, 0), (-1, -1), 7),

            ("RIGHTPADDING", (0, 0), (-1, -1), 7),

            ("TOPPADDING", (0, 0), (-1, -1), 8),

            ("BOTTOMPADDING", (0, 0), (-1, -1), 8)

        ]))

        elements.append(table)
        elements.append(Spacer(1, 14))

    def footer(canvas, document):

        canvas.saveState()

        canvas.setStrokeColor(gold)

        canvas.line(
            28, 28,
            page_width - 28, 28
        )

        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.grey)

        canvas.drawString(
            28, 16,
            "CineCrew Production Studio | Shot List"
        )

        canvas.drawRightString(
            page_width - 28,
            16,
            f"Page {document.page}"
        )

        canvas.restoreState()

    doc.build(
        elements,
        onFirstPage=footer,
        onLaterPages=footer
    )

    buffer.seek(0)

    return buffer
