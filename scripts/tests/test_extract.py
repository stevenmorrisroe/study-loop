import os
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import extract  # noqa: E402

A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def slide_xml(paragraphs):
    body = "".join(
        "<a:p>" + "".join("<a:r><a:t>%s</a:t></a:r>" % run for run in runs) + "</a:p>"
        for runs in paragraphs
    )
    return (
        '<?xml version="1.0"?><p:sld xmlns:p="%s" xmlns:a="%s"><p:txBody>%s</p:txBody></p:sld>'
        % (P_NS, A_NS, body)
    )


class ExtractTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def path(self, name):
        return os.path.join(self.dir.name, name)

    def make_zip(self, name, parts):
        path = self.path(name)
        with zipfile.ZipFile(path, "w") as archive:
            for part, data in parts.items():
                archive.writestr(part, data)
        return path

    def test_pptx_slides_come_out_in_numeric_order_with_notes(self):
        path = self.make_zip(
            "deck.pptx",
            {
                "ppt/slides/slide10.xml": slide_xml([["Tenth"]]),
                "ppt/slides/slide2.xml": slide_xml([["Loop ", "diuretics"], ["Block NKCC2"]]),
                "ppt/slides/slide1.xml": slide_xml([["Title"]]),
                "ppt/notesSlides/notesSlide2.xml": slide_xml([["Say: thick ascending limb"], ["2"]]),
            },
        )
        slides = extract.pptx_slides(path)
        self.assertEqual([number for number, _, _ in slides], [1, 2, 10])
        self.assertEqual(slides[1][1], ["Loop diuretics", "Block NKCC2"])
        self.assertEqual(slides[1][2], ["Say: thick ascending limb"])
        text = extract.render(path)
        self.assertLess(text.index("## Slide 2"), text.index("## Slide 10"))
        self.assertIn("Notes:\nSay: thick ascending limb", text)

    def test_docx_paragraphs(self):
        document = (
            '<?xml version="1.0"?><w:document xmlns:w="%s"><w:body>'
            "<w:p><w:r><w:t>First</w:t></w:r><w:r><w:tab/><w:t>line</w:t></w:r></w:p>"
            "<w:p></w:p>"
            "<w:p><w:r><w:t>Second</w:t></w:r></w:p>"
            "</w:body></w:document>" % W_NS
        )
        path = self.make_zip("notes.docx", {"word/document.xml": document})
        self.assertEqual(extract.docx_paragraphs(path), ["First line", "Second"])

    def test_doctype_is_refused(self):
        bomb = (
            '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]>'
            '<p:sld xmlns:p="%s" xmlns:a="%s"><a:p><a:r><a:t>&a;</a:t></a:r></a:p></p:sld>'
            % (P_NS, A_NS)
        )
        path = self.make_zip("bad.pptx", {"ppt/slides/slide1.xml": bomb})
        with self.assertRaises(extract.ExtractError):
            extract.pptx_slides(path)
        self.assertEqual(extract.main([path]), 2)

    def test_oversized_part_is_refused(self):
        path = self.make_zip("big.pptx", {"ppt/slides/slide1.xml": slide_xml([["x"]])})
        original = extract.MAX_PART_BYTES
        extract.MAX_PART_BYTES = 10
        try:
            with self.assertRaises(extract.ExtractError):
                extract.pptx_slides(path)
        finally:
            extract.MAX_PART_BYTES = original

    def test_not_a_zip_and_wrong_type(self):
        path = self.path("fake.pptx")
        with open(path, "w") as handle:
            handle.write("not a zip")
        self.assertEqual(extract.main([path]), 2)
        self.assertEqual(extract.main([self.path("x.pdf")]), 2)


if __name__ == "__main__":
    unittest.main()
