from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from document_intelligence import (
    DocumentError,
    DocumentIntelligenceStore,
    chunk_text,
    cosine_similarity,
)


class DocumentIntelligenceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.store = DocumentIntelligenceStore(
            root=Path(self.temporary_directory.name) / "documents",
            ollama_base_url="http://127.0.0.1:1",
        )

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_txt_upload_extracts_and_indexes_utf8_text(self) -> None:
        document = self.store.upload(
            "tamil-notes.txt",
            "வணக்கம். CLIRO Tamil document.\nImportant rule: use local embeddings.".encode("utf-8"),
        )
        self.assertEqual(document["type"], "txt")
        self.assertGreater(document["chunkCount"], 0)
        self.assertEqual(document["status"], "indexed")

    def test_invalid_and_empty_upload_rejection(self) -> None:
        with self.assertRaises(DocumentError):
            self.store.upload("malware.exe", b"MZ")
        with self.assertRaises(DocumentError):
            self.store.upload("empty.txt", b"")
        with self.assertRaises(DocumentError):
            self.store.upload("binary.txt", b"\x00\x01\x02")

    def test_utf8_decode_error_is_safe(self) -> None:
        with self.assertRaises(DocumentError):
            self.store.upload("bad.txt", b"\xff\xfe\xfa")

    def test_chunking_preserves_page_and_index_metadata(self) -> None:
        chunks = chunk_text("First paragraph.\n\nSecond paragraph.", page_number=3)
        self.assertEqual(chunks[0]["pageNumber"], 3)
        self.assertEqual(chunks[0]["chunkIndex"], 0)

    def test_cosine_similarity(self) -> None:
        self.assertAlmostEqual(cosine_similarity([1.0, 0.0], [1.0, 0.0]), 1.0)
        self.assertAlmostEqual(cosine_similarity([1.0, 0.0], [0.0, 1.0]), 0.0)
        self.assertEqual(cosine_similarity([], [1.0]), 0.0)

    def test_duplicate_chunks_are_prevented_in_retrieval(self) -> None:
        with patch.object(self.store, "generate_embedding", return_value=([1.0] * 384, "test")):
            self.store.upload("notes.txt", b"CLIRO local document retrieval uses cosine similarity.")
            matches = self.store.retrieve("cosine similarity")
        self.assertGreaterEqual(len(matches), 1)
        texts = [match["text"] for match in matches]
        self.assertEqual(len(texts), len(set(texts)))

    def test_retrieval_returns_sources_and_bounded_results(self) -> None:
        self.store.upload("alpha.txt", b"The project uses Python and React.")
        with patch.object(self.store, "generate_embedding", return_value=([1.0] * 384, "test")):
            matches = self.store.retrieve("What language does the project use?")
        self.assertLessEqual(len(matches), 5)
        if matches:
            self.assertEqual(matches[0]["documentName"], "alpha.txt")
            self.assertIn("documentId", matches[0])

    def test_cloud_sharing_is_disabled_by_default(self) -> None:
        status = self.store.status()
        self.assertFalse(status["cloudSharing"])
        status = self.store.set_cloud_sharing(True)
        self.assertTrue(status["cloudSharing"])

    def test_document_delete_removes_file_and_index(self) -> None:
        document = self.store.upload("delete-me.txt", b"Temporary document content.")
        self.assertTrue(self.store.delete_document(document["id"]))
        self.assertEqual(self.store.list_documents(), [])

    def test_missing_document_delete_is_not_found(self) -> None:
        with self.assertRaises(DocumentError):
            self.store.delete_document("missing")

    def test_corrupted_registry_is_not_overwritten_by_upload(self) -> None:
        self.store.root.mkdir(parents=True, exist_ok=True)
        self.store.registry_path.write_text("{broken", encoding="utf-8")
        with self.assertRaises(DocumentError):
            self.store.upload("notes.txt", b"Valid text")
        self.assertEqual(self.store.registry_path.read_text(encoding="utf-8"), "{broken")

    def test_pdf_extract_failure_reports_missing_text(self) -> None:
        with self.assertRaises(DocumentError):
            self.store.upload("scanned.pdf", b"%PDF-1.4\nnot-a-real-pdf")

    def test_local_hash_embedding_is_available_without_ollama(self) -> None:
        embedding = self.store._fallback_embedding("தமிழ் English project")
        self.assertEqual(len(embedding), 384)
        self.assertNotEqual(sum(embedding), 0)


if __name__ == "__main__":
    unittest.main()
