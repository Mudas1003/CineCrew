
import re

from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch

from reportlab.lib.enums import (
    TA_LEFT,
    TA_CENTER,
    TA_RIGHT
)

from reportlab.lib.styles import ParagraphStyle

from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    PageBreak,
    KeepTogether
)


def create_screenplay_styles():

    base = {
        "fontName": "Courier",
        "fontSize": 12,
        "leading": 12,
        "spaceAfter": 0
    }

    return {

        "title": ParagraphStyle(
            "ScreenplayTitle",
            **{
                **base,
                "fontName": "Courier-Bold",
                "fontSize": 18,
                "leading": 24
            },
            alignment=TA_CENTER
        ),

        "subtitle": ParagraphStyle(
            "ScreenplaySubtitle",
            **base,
            alignment=TA_CENTER
        ),

        "heading": ParagraphStyle(
            "SceneHeading",
            **{
                **base,
                "fontName": "Courier-Bold"
            },
            alignment=TA_LEFT,
            spaceBefore=18,
            keepWithNext=True
        ),

        "action": ParagraphStyle(
            "SceneAction",
            **base,
            alignment=TA_LEFT,
            spaceBefore=12
        ),

        "character": ParagraphStyle(
            "CharacterCue",
            **base,
            leftIndent=2.0 * inch,
            spaceBefore=12,
            keepWithNext=True
        ),

        "dialogue": ParagraphStyle(
            "Dialogue",
            **base,
            leftIndent=1 * inch,
            rightIndent=1.0 * inch
        ),

        "parenthetical": ParagraphStyle(
            "Parenthetical",
            **base,
            leftIndent=1.6 * inch,
            rightIndent=1.0 * inch,
            keepWithNext=True
        ),

        "transition": ParagraphStyle(
            "Transition",
            **base,
            alignment=TA_RIGHT,
            spaceBefore=12
        ),

        "camera": ParagraphStyle(
            "CameraDirection",
            **base,
            spaceBefore=12,
            alignment=TA_LEFT
        )
    }


def safe_text(value):

    return escape(str(value)).replace(
        "\n",
        "<br/>"
    )


def draw_page_number(canvas, doc):

    # The title page is excluded from numbering.
    page_number = doc.page - 1

    if page_number < 1:
        return

    canvas.saveState()

    canvas.setFont("Courier", 12)

    width, height = letter

    canvas.drawRightString(
        width - inch,
        height - 0.5 * inch,
        f"{page_number}."
    )

    canvas.restoreState()


def create_screenplay_pdf(
    project,
    screenplay,
    export_type="literary",
    author=""
):

    if export_type not in {
        "literary",
        "shooting"
    }:

        raise ValueError(
            "Invalid screenplay export type."
        )

    scenes = screenplay.get("scenes", [])

    if not scenes:

        raise ValueError(
            "Screenplay contains no scenes."
        )

    # Built-in Courier does not support native
    # Devanagari or other complex writing systems.
    # Reject unsupported characters rather than
    # silently producing unreadable dialogue.

    all_text = [
        project["title"],
        author
    ]

    for scene in scenes:

        all_text.append(scene["heading"])

        for block in scene["blocks"]:

            if (
                export_type == "literary"
                and block["type"] == "camera"
            ):
                continue

            all_text.append(block["text"])

    for text in all_text:

        try:
            str(text).encode("cp1252")

        except UnicodeEncodeError:

            raise ValueError(
                "This PDF formatter currently supports "
                "English and Roman-script dialogue. "
                "Native-script font support is required "
                "for this screenplay."
            )

    buffer = BytesIO()

    document = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        leftMargin=1.5 * inch,
        rightMargin=1 * inch,
        topMargin=1 * inch,
        bottomMargin=1 * inch,
        title=project["title"],
        author=author or "CineCrew"
    )

    styles = create_screenplay_styles()

    elements = []

    # -------------------------
    # TITLE PAGE
    # -------------------------

    elements.append(
        Spacer(1, 2.5 * inch)
    )

    elements.append(
        Paragraph(
            safe_text(project["title"].upper()),
            styles["title"]
        )
    )

    elements.append(
        Spacer(1, 0.4 * inch)
    )

    elements.append(
        Paragraph(
            "Written by",
            styles["subtitle"]
        )
    )

    elements.append(
        Spacer(1, 0.15 * inch)
    )

    elements.append(
        Paragraph(
            safe_text(author or "Author not specified"),
            styles["subtitle"]
        )
    )

    elements.append(
        Spacer(1, 0.6 * inch)
    )

    label = (
        "LITERARY SCREENPLAY"
        if export_type == "literary"
        else "SHOOTING SCREENPLAY"
    )

    elements.append(
        Paragraph(
            label,
            styles["subtitle"]
        )
    )

    elements.append(
        Spacer(1, 0.2 * inch)
    )

    elements.append(
        Paragraph(
            f"Version {screenplay['version']}",
            styles["subtitle"]
        )
    )

    elements.append(
        Spacer(1, 0.15 * inch)
    )

    elements.append(
        Paragraph(
            f"Target runtime: "
            f"{project['runtime']} minutes",
            styles["subtitle"]
        )
    )

    elements.append(PageBreak())

    # -------------------------
    # SCREENPLAY CONTENT
    # -------------------------

    for scene in scenes:

        heading = scene["heading"].upper()

        if export_type == "shooting":

            heading = (
                f"{scene['scene_number']}. "
                f"{heading}"
            )

        elements.append(
            Paragraph(
                safe_text(heading),
                styles["heading"]
            )
        )

        blocks = scene["blocks"]

        index = 0

        while index < len(blocks):

            block = blocks[index]

            block_type = block["type"]

            text = block["text"]

            if (
                block_type == "camera"
                and export_type == "literary"
            ):

                index += 1
                continue

            if block_type == "character":

                dialogue_group = [
                    Paragraph(
                        safe_text(text.upper()),
                        styles["character"]
                    )
                ]

                index += 1

                while index < len(blocks):

                    following = blocks[index]

                    kind = following["type"]

                    if kind not in {
                        "dialogue",
                        "parenthetical"
                    }:

                        break

                    value = following["text"]

                    if kind == "parenthetical":

                        value = (
                            f"({value.strip('()')})"
                        )

                    dialogue_group.append(
                        Paragraph(
                            safe_text(value),
                            styles[kind]
                        )
                    )

                    index += 1

                elements.append(
                    KeepTogether(dialogue_group)
                )

                continue

            if block_type == "transition":

                text = text.upper()

            if block_type == "camera":

                text = f"CAMERA: {text}"

            if block_type == "parenthetical":

                text = f"({text.strip('()')})"

            elements.append(
                Paragraph(
                    safe_text(text),
                    styles.get(
                        block_type,
                        styles["action"]
                    )
                )
            )

            index += 1

    document.build(
        elements,
        onFirstPage=draw_page_number,
        onLaterPages=draw_page_number
    )

    buffer.seek(0)

    return buffer.getvalue()


def create_screenplay_filename(
    title,
    version,
    export_type
):

    clean_title = re.sub(
        r"[^a-zA-Z0-9_-]+",
        "_",
        title
    ).strip("_")

    clean_title = clean_title or "Screenplay"

    return (
        f"{clean_title}_"
        f"{export_type}_"
        f"V{version}.pdf"
    )
