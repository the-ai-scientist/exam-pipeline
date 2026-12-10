"""Tests of retrieval.py. The parts that need the optional packages (uv sync --extra rag) are skipped without them, so
that the plain test run, without PyTorch and LangChain, still passes."""

import csv
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import retrieval  # noqa: E402  (after the repository is on sys.path)

HAS_RAG = all(importlib.util.find_spec(name) for name in ("pymupdf", "langchain_text_splitters", "langchain_core",
                                                         "rank_bm25", "langchain_huggingface"))


class Fusion(unittest.TestCase):
    def test_a_passage_both_searches_find_comes_before_one_only_one_ranks_first(self):
        self.assertEqual(retrieval.fuse([[10, 20, 30], [30, 40]], k=2), [30, 10])

    def test_k_limits_the_passages_and_empty_rankings_give_none(self):
        self.assertEqual(len(retrieval.fuse([[1, 2, 3, 4], [5, 6]], k=3)), 3)
        self.assertEqual(retrieval.fuse([[], []], k=5), [])

    def test_the_cap_per_download_lets_other_downloads_in(self):
        from types import SimpleNamespace

        sources = ["c/extracted/long/long.pdf"] * 4 + ["c/extracted/a/a.pdf", "c/b.pdf"]
        chunks = [SimpleNamespace(metadata={"source": s, "download": retrieval.download(s)}) for s in sources]
        ranked = [0, 1, 2, 3, 4, 5]  # the long summary first, four times
        self.assertEqual(retrieval.capped(ranked, chunks, k=4, per_source=2), [0, 1, 4, 5])
        self.assertEqual(retrieval.capped(ranked, chunks, k=4, per_source=0), [0, 1, 2, 3])  # 0: no cap
        # the sheets of one zip are one download, however many files it holds
        sheets = [f"c/extracted/Serien/sheet{n}.pdf" for n in range(4)] + ["c/extracted/ZF/ZF.pdf"]
        chunks = [SimpleNamespace(metadata={"source": s, "download": retrieval.download(s)}) for s in sheets]
        self.assertEqual(retrieval.capped([0, 1, 2, 3, 4], chunks, k=3, per_source=2), [0, 1, 4])
        self.assertEqual(retrieval.download("baustatik-ii/hilfsblatt_01.pdf"), "baustatik-ii/hilfsblatt_01.pdf")

    def test_course_and_words(self):
        self.assertEqual(retrieval.course("baustatik-ii_2026_fs"), "baustatik-ii")
        self.assertEqual(retrieval.words("Moment M = 12,5 kNm über der Stütze"),
                         ["moment", "m", "12,5", "knm", "über", "der", "stütze"])


@unittest.skipUnless(HAS_RAG, "needs the optional packages: uv sync --extra rag")
class Corpus(unittest.TestCase):
    """A corpus of two small PDFs, one per course, and one more that the manifest leaves out."""

    def corpus(self, tmp: str) -> Path:
        import pymupdf

        folder = Path(tmp)
        texts = {"bs1.pdf": "Fachwerk: Stabkräfte mit dem Knotengleichgewicht. Arbeitssatz und Kraftmethode.",
                 "bs2.pdf": "Verformungsmethode: Steifigkeitsmatrix und Einflusslinien eines Durchlaufträgers.",
                 "scan.pdf": "Fachwerk Fachwerk Fachwerk"}
        for name, text in texts.items():
            pdf = pymupdf.open()
            pdf.new_page().insert_text((72, 72), text)
            pdf.save(folder / name)
        with (folder / "manifest.csv").open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["path", "course", "use"])
            writer.writeheader()
            writer.writerows([{"path": "bs1.pdf", "course": "baustatik-i", "use": "yes"},
                              {"path": "bs2.pdf", "course": "baustatik-ii", "use": "yes"},
                              {"path": "scan.pdf", "course": "baustatik-i", "use": "no"}])
        return folder

    def test_only_the_files_the_manifest_uses_are_loaded_with_their_course(self):
        with tempfile.TemporaryDirectory() as tmp:
            pages, fingerprint = retrieval.load(self.corpus(tmp))
            chunks = retrieval.split(pages)
        self.assertEqual(sorted(page.metadata["source"] for page in pages), ["bs1.pdf", "bs2.pdf"])
        self.assertEqual([chunk.metadata["chunk"] for chunk in chunks], list(range(len(chunks))))
        self.assertEqual(len(fingerprint), 12)

    def test_a_part_gets_passages_of_its_own_course_only(self):
        from langchain_core.embeddings import DeterministicFakeEmbedding

        with tempfile.TemporaryDirectory() as tmp:
            chunks = retrieval.split(retrieval.load(self.corpus(tmp))[0])
            with mock.patch("langchain_huggingface.HuggingFaceEmbeddings",
                            lambda **kwargs: DeterministicFakeEmbedding(size=16)):
                index = retrieval.Index(chunks)
            found = index.search("baustatik-i", "Berechne die Stabkräfte im Fachwerk", k=5)
        self.assertEqual({passage["source"] for passage in found}, {"bs1.pdf"})
        self.assertEqual(found[0]["bm25_rank"], 1)  # the words of the question are in it
        self.assertEqual(index.search("hydrology", "Abfluss", k=5), [])  # a course without corpus gets nothing


if __name__ == "__main__":
    unittest.main()
