import unittest

from backend.app.services.knowledge_extraction import (
    DocumentExtractionError,
    TextSection,
    chunk_sections,
    extract_document,
    validate_document,
)


class KnowledgeExtractionTests(unittest.TestCase):
    def test_text_file_extracts_sections_and_heading(self):
        content = b"Screening guidance\n\nPatients with diabetes should have regular eye examinations."
        extension = validate_document("guide.txt", content, 1024)
        sections = extract_document(extension, content)
        self.assertEqual(sections[0].section_title, "Screening guidance")
        self.assertTrue(any("regular eye examinations" in section.text for section in sections))

    def test_rejects_unsupported_and_oversized_uploads(self):
        with self.assertRaises(DocumentExtractionError):
            validate_document("guide.exe", b"text", 100)
        with self.assertRaises(DocumentExtractionError):
            validate_document("guide.txt", b"x" * 101, 100)

    def test_chunks_preserve_page_and_section_metadata(self):
        chunks = chunk_sections(
            [TextSection("one two three four five six seven", 3, "Methods")],
            chunk_size=12,
            overlap=2,
        )
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(chunk.page_number == 3 for chunk in chunks))
        self.assertTrue(all(chunk.section_title == "Methods" for chunk in chunks))
        self.assertTrue(all(len(chunk.text) <= 12 for chunk in chunks))


if __name__ == "__main__":
    unittest.main()
