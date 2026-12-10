"""Tests of the RAG part of the harnesses (harnesses/rag.py, solve --rag): excerpts retrieved beforehand are added to
every request of a part, and the answers are filed and reported under the retrieval's name."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_pipeline import EXAM_ID, SYNTHETIC, PipelineTest, synthetic_items

import harnesses
import llm
import pipeline
import prompts
from harnesses.rag import INTRO, Rag, with_excerpts


def passages_file(folder: Path, parts: list[str] | None = None) -> Path:
    """A passages.json like retrieval.py writes, with two excerpts for each of these parts (default: all of the
    invented exam)."""
    keys = parts if parts is not None else [f"{EXAM_ID}/{item['item_id']}" for item in synthetic_items()]
    data = {"name": "rag-test", "fingerprint": "abc123def456", "k": 2,
            "parts": {key: [{"chunk": 1, "source": "course/summary.pdf", "page": 3, "text": f"Formula for {key}."},
                            {"chunk": 7, "source": "course/sheet.pdf", "page": 1, "text": "A table."}]
                      for key in keys}}
    path = folder / "passages.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


class Excerpts(unittest.TestCase):
    def test_excerpts_come_before_the_question_and_after_its_figures(self):
        question = [{"role": "system", "content": "Exam."}, {"role": "user", "content": "Question?"}]
        self.assertEqual(with_excerpts(question, "EXCERPTS")[1]["content"], "EXCERPTS\n\nQuestion?")
        self.assertEqual(with_excerpts(question, "EXCERPTS")[0], question[0])  # the system message is unchanged
        figures = [{"type": "image_url", "image_url": {"url": "data:..."}}, {"type": "text", "text": "Question?"}]
        changed = with_excerpts([{"role": "user", "content": figures}], "EXCERPTS")[0]["content"]
        self.assertEqual(changed, [figures[0], {"type": "text", "text": "EXCERPTS\n\nQuestion?"}])

    def test_the_excerpts_of_a_part_name_their_source_and_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            rag = Rag.load(passages_file(Path(tmp)))
        text = rag.text(f"{EXAM_ID}/1.a")
        self.assertTrue(text.startswith(INTRO))
        self.assertIn(f"[1] summary.pdf, page 3:\nFormula for {EXAM_ID}/1.a.", text)
        self.assertIsNone(rag.text("another_exam/1.a"))
        self.assertEqual(rag.missing([f"{EXAM_ID}/1.a", "another_exam/1.a"]), ["another_exam/1.a"])
        self.assertEqual((rag.name, rag.version), ("rag-test", "1 (corpus abc123def456, 2 excerpts)"))

    def test_every_request_gets_the_excerpts_once_a_continuation_too(self):
        sent = []

        def chat(model, messages, task, meta=None, **kwargs):
            sent.append(messages)
            return "", {"usage": {}, "finish_reason": "time" if len(sent) == 1 else "stop", "reasoning_chars": 0,
                        "reasoning": "half", "seconds": 1.0}

        harness = harnesses.harness("bare", ["concise"], continuation=harnesses.Continuation(),
                                    rag=Rag("rag-test", "f", 1, {"exam/1.a": [{"source": "s.pdf", "page": 1,
                                                                               "text": "Tip."}]}))
        session = harness.session(SimpleNamespace(chat=chat), "fake/solver", "1.a", None, 1000, 600, [],
                                  exam_id="exam")
        harnesses.agent.respond(session, "answer", [{"role": "system", "content": "Exam."},
                                                    {"role": "user", "content": "Question?"}])
        self.assertEqual(len(sent), 2)  # the first request and its continuation
        for messages in sent:
            self.assertEqual(json.dumps(messages).count("<excerpts>"), 1)
            self.assertTrue(messages[0]["content"].endswith(prompts.CONCISE_NOTE))  # concise still applies
        self.assertEqual(harness.name, "bare+continue+rag-test+concise")


class SolveWithExcerpts(PipelineTest):
    def test_solve_sends_the_excerpts_and_report_finds_the_answers(self):
        seen = []

        def chat(self_, model, messages, task, meta=None, **kwargs):
            if task == "solve":
                seen.append(json.dumps(messages))
            return llm._fake_chat(model, messages, task, meta or {})

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pipeline.LLM, "chat", chat):
            results, passages = Path(tmp) / "results", passages_file(Path(tmp))
            self.run_pipeline(results, "solve", str(SYNTHETIC), "--models", "fake/solver", "--rag", str(passages))
            answer = json.loads((results / EXAM_ID / "answers" / "fake_solver~bare+rag-test" / "run1" / "1.a.json")
                                .read_text())
            self.run_pipeline(results, "grade", str(SYNTHETIC), "--model", "fake/grader")
            self.run_pipeline(results, "report", str(SYNTHETIC), "--rag", str(passages))
            selection = json.loads((results / "_reports" / f"{EXAM_ID}~bare+rag-test" / "selection.json").read_text())
        self.assertEqual(len(seen), 3)
        self.assertTrue(all("<excerpts>" in messages for messages in seen))
        self.assertIn(f"Formula for {EXAM_ID}/1.a.", json.dumps(answer["trace"]))
        self.assertEqual(answer["harness_version"], "bare 1, rag-test 1 (corpus abc123def456, 2 excerpts)")
        self.assertEqual(selection["harness"], "bare+rag-test")

    def test_the_correct_strategy_sends_the_excerpts_to_the_proposer_and_the_corrector(self):
        seen = []

        def chat(self_, model, messages, task, meta=None, **kwargs):
            if task == "solve":
                seen.append(json.dumps(messages))
            return llm._fake_chat(model, messages, task, meta or {})

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pipeline.LLM, "chat", chat):
            results, passages = Path(tmp) / "results", passages_file(Path(tmp))
            self.run_pipeline(results, "solve", str(SYNTHETIC), "--models", "fake/solver", "--harness", "correct",
                              "--continuations", "1", "--time-limit", "600", "--rag", str(passages))
            folder = results / EXAM_ID / "answers" / "fake_solver~correct+continue+rag-test" / "run1"
            answer = json.loads((folder / "1.a.json").read_text())
        self.assertEqual(len(seen), 6)  # three parts, each a proposal and a correction
        self.assertTrue(all(messages.count("<excerpts>") == 1 for messages in seen))
        self.assertEqual(sum(prompts.CORRECT_REQUEST[:40] in messages for messages in seen), 3)  # the corrections
        self.assertTrue(answer["harness_version"].startswith("correct 3"))

    def test_solve_refuses_parts_without_excerpts(self):
        with tempfile.TemporaryDirectory() as tmp:
            passages = passages_file(Path(tmp), parts=[f"{EXAM_ID}/1.a"])
            with self.assertRaises(SystemExit) as stop:
                self.run_pipeline(Path(tmp) / "results", "solve", str(SYNTHETIC), "--models", "fake/solver",
                                  "--rag", str(passages))
        self.assertIn("2 of the 3 selected parts have no excerpts", str(stop.exception))


class Proposals(PipelineTest):
    """solve --proposals: the correct strategy takes its proposals from earlier bare answers and asks only the
    corrector, so that both are compared on the same proposals."""

    def solve(self, results: Path, *args: str) -> list[str]:
        """Runs solve and returns the messages of every request it sent."""
        sent = []

        def chat(self_, model, messages, task, meta=None, **kwargs):
            sent.append(json.dumps(messages))
            return llm._fake_chat(model, messages, task, meta or {})

        with mock.patch.object(pipeline.LLM, "chat", chat):
            self.run_pipeline(results, "solve", str(SYNTHETIC), "--models", "fake/slow", *args)
        return sent

    def test_the_proposer_replays_the_bare_answer_a_continuation_too_and_only_the_corrector_is_asked(self):
        with tempfile.TemporaryDirectory() as tmp:
            earlier, results, passages = Path(tmp) / "earlier", Path(tmp) / "results", passages_file(Path(tmp))
            arm = ["--continuations", "1", "--time-limit", "600", "--rag", str(passages)]
            self.solve(earlier, *arm)
            bare = json.loads((earlier / EXAM_ID / "answers" / "fake_slow~bare+continue+rag-test" / "run1"
                               / "1.a.json").read_text())
            sent = self.solve(results, "--harness", "correct", *arm, "--proposals", str(earlier))
            answer = json.loads((results / EXAM_ID / "answers" / "fake_slow~correct+continue+rag-test" / "run1"
                                 / "1.a.json").read_text())
        self.assertEqual(len(bare["trace"]), 2)  # fake/slow is cut off at the time limit, then continued
        proposer = [request for request in answer["trace"] if request["agent"] == "proposer"]
        self.assertEqual([request["reply"] for request in proposer], [request["reply"] for request in bare["trace"]])
        self.assertTrue(all(request.get("replayed") for request in proposer))
        self.assertEqual(len(sent), 6)  # three parts, each a correction cut off and continued: no proposal asked
        self.assertTrue(all(prompts.CORRECT_REQUEST[:40] in messages for messages in sent))
        self.assertEqual(answer["proposal"], {"from": str(earlier / EXAM_ID / "answers" / "fake_slow~bare+continue"
                                                          "+rag-test" / "run1" / "1.a.json"),
                                              "requests": 2, "replayed": 2})

    def test_a_part_whose_bare_answer_had_other_settings_fails_without_a_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            earlier, results, passages = Path(tmp) / "earlier", Path(tmp) / "results", passages_file(Path(tmp))
            self.solve(earlier, "--continuations", "1", "--time-limit", "600", "--rag", str(passages))
            sent = self.solve(results, "--harness", "correct", "--continuations", "1", "--time-limit", "300",
                              "--rag", str(passages), "--proposals", str(earlier))
            self.assertFalse((results / EXAM_ID / "answers").exists())
        self.assertEqual(sent, [])

    def test_proposals_go_with_the_correct_strategy_only(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(SystemExit) as stop:
            self.solve(Path(tmp), "--proposals", tmp)
        self.assertIn("--proposals goes with --harness correct", str(stop.exception))


if __name__ == "__main__":
    unittest.main()
