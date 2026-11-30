#!/usr/bin/env python3
"""Print the text of a PowerPoint (.pptx) or Word (.docx) file.

Standard library only. PowerPoint output is grouped by slide, with speaker
notes after each slide's text, so a reader can cite "slide 14".

    python3 scripts/extract.py lecture.pptx
    python3 scripts/extract.py handout.docx

The file is treated as untrusted: nothing in it is executed, XML with a
DOCTYPE is refused, and oversized archives are refused.
"""

import argparse
import re
import sys
import zipfile
import xml.etree.ElementTree as ET

MAX_PART_BYTES = 20 * 1024 * 1024
MAX_TOTAL_BYTES = 200 * 1024 * 1024
MAX_PARTS = 5000

A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class ExtractError(Exception):
    pass


def _open(path):
    try:
        archive = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise ExtractError("cannot open %s: %s" % (path, exc))
    infos = archive.infolist()
    if len(infos) > MAX_PARTS:
        raise ExtractError("refusing %s: too many parts" % path)
    if sum(info.file_size for info in infos) > MAX_TOTAL_BYTES:
        raise ExtractError("refusing %s: too large when unpacked" % path)
    return archive


def _xml(archive, name):
    info = archive.getinfo(name)
    if info.file_size > MAX_PART_BYTES:
        raise ExtractError("refusing part %s: too large" % name)
    with archive.open(info) as handle:
        data = handle.read(MAX_PART_BYTES + 1)
    if len(data) > MAX_PART_BYTES:
        raise ExtractError("refusing part %s: too large" % name)
    # Office XML is UTF-8. A UTF-16 or UTF-32 part would hide "<!DOCTYPE" from the
    # byte check below while expat still expanded its entities, so refuse those.
    if b"\x00" in data or data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        raise ExtractError("refusing part %s: not UTF-8" % name)
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        raise ExtractError("refusing part %s: contains a DOCTYPE" % name)
    try:
        return ET.fromstring(data)
    except (ET.ParseError, ValueError) as exc:
        raise ExtractError("cannot parse part %s: %s" % (name, exc))


def _numbered(names, pattern):
    found = []
    for name in names:
        match = re.fullmatch(pattern, name)
        if match:
            found.append((int(match.group(1)), name))
    return sorted(found)


def _drawing_paragraphs(root):
    lines = []
    for para in root.iter(A + "p"):
        text = "".join(node.text or "" for node in para.iter(A + "t")).strip()
        if text:
            lines.append(text)
    return lines


def pptx_slides(path):
    """Return a list of (slide_number, text_lines, notes_lines)."""
    archive = _open(path)
    with archive:
        names = archive.namelist()
        slides = _numbered(names, r"ppt/slides/slide(\d+)\.xml")
        if not slides:
            raise ExtractError("%s has no slides" % path)
        notes = dict(_numbered(names, r"ppt/notesSlides/notesSlide(\d+)\.xml"))
        out = []
        for number, name in slides:
            lines = _drawing_paragraphs(_xml(archive, name))
            note_lines = []
            if number in notes:
                note_lines = [
                    line
                    for line in _drawing_paragraphs(_xml(archive, notes[number]))
                    if not line.isdigit()
                ]
            out.append((number, lines, note_lines))
        return out


def docx_paragraphs(path):
    archive = _open(path)
    with archive:
        if "word/document.xml" not in archive.namelist():
            raise ExtractError("%s has no document body" % path)
        root = _xml(archive, "word/document.xml")
        lines = []
        for para in root.iter(W + "p"):
            parts = []
            for node in para.iter():
                if node.tag == W + "t":
                    parts.append(node.text or "")
                elif node.tag == W + "tab":
                    parts.append(" ")
                elif node.tag == W + "br":
                    parts.append("\n")
            text = "".join(parts).strip()
            if text:
                lines.append(text)
        return lines


def render(path):
    lower = path.lower()
    if lower.endswith(".pptx"):
        chunks = []
        for number, lines, note_lines in pptx_slides(path):
            chunks.append("## Slide %d" % number)
            chunks.extend(lines or ["(no text on this slide)"])
            if note_lines:
                chunks.append("Notes:")
                chunks.extend(note_lines)
            chunks.append("")
        return "\n".join(chunks)
    if lower.endswith(".docx"):
        return "\n".join(docx_paragraphs(path)) + "\n"
    raise ExtractError("unsupported file type: %s (use .pptx or .docx)" % path)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Print the text of a PowerPoint (.pptx) or Word (.docx) file."
    )
    parser.add_argument("file", help="a .pptx or .docx file")
    args = parser.parse_args(argv)
    try:
        sys.stdout.write(render(args.file))
    except ExtractError as exc:
        sys.stderr.write("extract: %s\n" % exc)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
