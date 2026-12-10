"""Offline tests on the synthetic exam. They need no key, no network and no real exam data."""

# The tests replace the server client with stand-ins and read generated PDFs through pypdf's loose types, which
# the type checker would flag; these two checks are switched off for this file only.
# pyright: reportAttributeAccessIssue=false, reportIndexIssue=false

import argparse
import csv
import json
import re
import shutil
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import analysis  # noqa: E402
import common  # noqa: E402
import exam_items  # noqa: E402
import exams  # noqa: E402
import failures  # noqa: E402
import graders  # noqa: E402
import harnesses  # noqa: E402
import images  # noqa: E402
import llm  # noqa: E402
import pipeline  # noqa: E402
import prompts  # noqa: E402
import tools  # noqa: E402

EXAMPLES = ROOT / "examples"
SYNTHETIC = EXAMPLES / "synthetic-ml" / "2026_hs"  # the invented exam, in the question database's format
EXAM_ID = "synthetic-ml_2026_hs"


def reply_info(finish="stop"):
    """What LLM.chat returns next to the reply text, for a reply that ended as given and had no token count."""
    return {"usage": {}, "finish_reason": finish, "reasoning_chars": 0, "reasoning": "", "seconds": 0.0}


def synthetic_items(exam=SYNTHETIC, allow_draft=False):
    with redirect_stdout(StringIO()):
        return exams.load_items([exam], allow_draft)


def copied_exam(tmp):
    """A copy of the invented exam, laid out as in problemdb/data/<subject>/<exam>/, so that a test can change it."""
    target = Path(tmp) / "data" / "synthetic-ml" / "2026_hs"
    shutil.copytree(SYNTHETIC, target)
    return target


def edit_json(path, change):
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def exam_with_figures(tmp):
    """The invented exam with a question figure and a solution figure on item 1.a (generated pictures of numbers)."""
    exam = copied_exam(tmp)
    (exam / "figures").mkdir()
    (exam / "figures" / "1_fig1.png").write_bytes(images.number_png(1))
    (exam / "figures" / "1_sol1.png").write_bytes(images.number_png(2))

    def add(problem):
        problem["figures"] = [{"id": "fig1", "file": "figures/1_fig1.png", "role": "question"},
                              {"id": "sol1", "file": "figures/1_sol1.png", "role": "solution"}]
        problem["parts"][0].update(figures=["fig1"], solution_figures=["sol1"])

    edit_json(exam / "problems" / "1.json", add)
    return exam


class ExamsFromDatabase(unittest.TestCase):
    """exams.py: the items of the question database, and what each side sees of them."""

    def test_synthetic_exam_gives_one_item_per_part(self):
        items = synthetic_items()
        self.assertEqual([item["item_id"] for item in items], ["1.a", "1.b", "2"])
        self.assertEqual([item["question"]["points"] for item in items], [3, 2, 3])
        self.assertEqual([item["answer_type"] for item in items], [["derivation"], ["explanation"], ["explanation"]])
        self.assertEqual(items[0]["grading"]["rubric"][0],
                         {"id": "loglik", "points": 1, "criterion": "Writes down the log-likelihood",
                          "allowed": [0, 0.5, 1]})
        self.assertIn(r"\frac{1}{n}", items[0]["grading"]["solution"])  # LaTeX backslashes survive

    def test_question_holds_nothing_of_the_solution_or_rubric(self):
        for item in synthetic_items():
            shown = " ".join(str(value) for value in item["question"].values())
            self.assertNotIn(item["grading"]["solution"], shown)
            for criterion in item["grading"]["rubric"]:
                self.assertNotIn(criterion["criterion"], shown)

    def test_planted_answers_fit_the_rubric_and_the_questions(self):
        items = {item["item_id"]: item for item in synthetic_items()}
        totals = {}
        for path in sorted((EXAMPLES / "planted_answers").glob("*/run*/*.json")):
            answer = json.loads(path.read_text(encoding="utf-8"))
            item = items[answer["item_id"]]
            maxima = [criterion["points"] for criterion in item["grading"]["rubric"]]
            self.assertEqual(len(answer["expected_steps"]), len(maxima), path.name)
            self.assertTrue(all(0 <= e <= m for e, m in zip(answer["expected_steps"], maxima)), path.name)
            self.assertTrue(answer["answer"] and answer["model"] == path.parent.parent.name, path.name)
            # When the invented exam changes, the planted answers need the new hash, or grade skips them.
            self.assertEqual(answer["question_hash"], item["question_hash"], path.name)
            totals[answer["model"]] = totals.get(answer["model"], 0) + sum(answer["expected_steps"])
        self.assertEqual(totals, {"planted-errors": 5, "planted-self-correction": 3, "planted-unsupported-result": 1})

    def test_draft_problems_are_left_out_unless_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            exam = copied_exam(tmp)
            edit_json(exam / "problems" / "2.json", lambda problem: problem.update(status="draft"))
            with redirect_stdout(StringIO()) as out:
                items = exams.load_items([exam], allow_draft=False)
            self.assertEqual([item["item_id"] for item in items], ["1.a", "1.b"])
            self.assertIn("1 draft problem(s) left out", out.getvalue())
            self.assertEqual(len(synthetic_items(exam, allow_draft=True)), 3)

    def test_exam_with_errors_stops_before_anything_is_sent(self):
        with tempfile.TemporaryDirectory() as tmp:
            exam = copied_exam(tmp)
            edit_json(exam / "problems" / "1.json",
                      lambda problem: problem["parts"][0].update(prompt="SECRET " + problem["parts"][0]["prompt"],
                                                                 points=4))
            with redirect_stdout(StringIO()) as out, self.assertRaises(SystemExit) as caught:
                exams.load_items([exam], allow_draft=False)
            self.assertIn("1 exam(s) do not pass problemdb's checks", str(caught.exception.code))
            self.assertIn("parts add up to 6, not the problem's 5 points", out.getvalue())
            self.assertNotIn("SECRET", out.getvalue())

    def test_excluded_criteria_and_parts_with_nothing_left_are_left_out(self):
        def exclude(problem):
            problem["parts"][0]["rubric"][2]["excluded"] = "no reference answer: invented for the test"
            for criterion in problem["parts"][1]["rubric"]:
                criterion["excluded"] = "no reference answer: invented for the test"

        with tempfile.TemporaryDirectory() as tmp:
            exam = copied_exam(tmp)
            edit_json(exam / "problems" / "1.json", exclude)
            items = synthetic_items(exam)
        self.assertEqual([item["item_id"] for item in items], ["1.a", "2"])
        self.assertEqual(items[0]["question"]["points"], 2)
        self.assertEqual([criterion["id"] for criterion in items[0]["grading"]["rubric"]], ["loglik", "derivative"])

    def test_hashes_follow_what_each_side_sees(self):
        before = {item["item_id"]: item for item in synthetic_items()}
        with tempfile.TemporaryDirectory() as tmp:
            exam = copied_exam(tmp)
            edit_json(exam / "problems" / "1.json",
                      lambda problem: problem["parts"][0].update(solution=problem["parts"][0]["solution"] + " Done."))
            after = {item["item_id"]: item for item in synthetic_items(exam)}
            self.assertNotEqual(after["1.a"]["grading_hash"], before["1.a"]["grading_hash"])
            self.assertEqual(after["1.a"]["question_hash"], before["1.a"]["question_hash"])
            self.assertEqual(after["1.b"]["grading_hash"], before["1.b"]["grading_hash"])
            edit_json(exam / "exam.json", lambda e: e.update(instructions="Answer every question."))
            later = {item["item_id"]: item for item in synthetic_items(exam)}
            self.assertTrue(all(later[i]["question_hash"] != before[i]["question_hash"] for i in before))

    def test_a_subject_or_the_whole_data_folder_finds_each_exam_once(self):
        with redirect_stdout(StringIO()):
            items = exams.load_items([EXAMPLES / "synthetic-ml", EXAMPLES], allow_draft=False)
        self.assertEqual([item["item_id"] for item in items], ["1.a", "1.b", "2"])

    def test_paths_without_exams_are_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            for paths in ([Path(tmp)], [Path(tmp) / "missing"]):
                with redirect_stdout(StringIO()), self.assertRaises(SystemExit):
                    exams.load_items(paths, allow_draft=False)

    def test_report_names(self):
        def items(*exam_ids):
            return [{"exam_id": exam_id} for exam_id in exam_ids]

        self.assertEqual(exams.report_name(items("hydrology_2019_hs", "hydrology_2019_hs"), []), "hydrology_2019_hs")
        self.assertEqual(exams.report_name(items("hydrology_2019_hs", "hydrology_2020_fs", "statik_2021_hs"),
                                           ["no-figures"]), "hydrology+statik_no-figures")
        self.assertEqual(exams.report_name(items(*(f"s{n}_2020_hs" for n in range(4))), []), "4-exams")

    def test_filters_choose_parts_by_answer_type_figures_and_language(self):
        def chosen(parts=None, **given):
            args = SimpleNamespace(**{"type": None, "exclude_type": None, "no_figures": False,
                                      "no_solution_figures": False, "language": None, "items": None, **given})
            return [item["item_id"] for item in exams.select(parts or synthetic_items(), args)]

        self.assertEqual(chosen(type=["explanation"]), ["1.b", "2"])
        self.assertEqual(chosen(type=["choice", "derivation"]), ["1.a"])
        self.assertEqual(chosen(exclude_type=["derivation"]), ["1.b", "2"])
        self.assertEqual(chosen(language="de"), [])
        with tempfile.TemporaryDirectory() as tmp:
            listed = Path(tmp) / "pilot.txt"
            listed.write_text(f"# a pilot\n{EXAM_ID}/1.b\n\n{EXAM_ID}/2\nother_2020_hs/1.a\n", encoding="utf-8")
            self.assertEqual(chosen(items=listed), ["1.b", "2"])
        with tempfile.TemporaryDirectory() as tmp:
            with_figures = synthetic_items(exam_with_figures(tmp))
            self.assertEqual(chosen(with_figures, no_figures=True), ["1.b", "2"])
            self.assertEqual(chosen(with_figures, no_solution_figures=True), ["1.b", "2"])
            edit_json(Path(tmp) / "data" / "synthetic-ml" / "2026_hs" / "problems" / "1.json",
                      lambda problem: problem["parts"][0].update(solution_figures=[]))
            edit_json(Path(tmp) / "data" / "synthetic-ml" / "2026_hs" / "problems" / "1.json",
                      lambda problem: problem.update(figures=problem["figures"][:1]))
            question_figure_only = synthetic_items(Path(tmp) / "data" / "synthetic-ml" / "2026_hs")
            self.assertEqual(chosen(question_figure_only, no_solution_figures=True), ["1.a", "1.b", "2"])
            self.assertEqual(chosen(question_figure_only, no_figures=True), ["1.b", "2"])

    def test_unknown_answer_types_are_an_error(self):
        self.assertEqual(exams.answer_types("choice, drawing"), ["choice", "drawing"])
        with self.assertRaises(argparse.ArgumentTypeError):
            exams.answer_types("derivaton")


class GradeCheck(unittest.TestCase):
    """Which grader replies check_grade in exam_items.py accepts."""

    def setUp(self):
        self.rubric = synthetic_items()[0]["grading"]["rubric"]  # three steps of 1 point each

    @staticmethod
    def grade(*awarded, reason="fine"):
        return {
            "steps": [{"index": n, "awarded": a, "reason": reason} for n, a in enumerate(awarded, 1)],
            "total": sum(a for a in awarded if exam_items.is_number(a)),
            "flag_for_review": False,
            "comment": "",
        }

    def test_valid_grade_is_accepted(self):
        self.assertEqual(exam_items.check_grade(self.grade(1, 0.5, 0), self.rubric), [])

    def test_step_above_its_maximum_is_rejected(self):
        self.assertTrue(exam_items.check_grade(self.grade(2, 1, 0), self.rubric))

    def test_negative_points_are_rejected(self):
        self.assertTrue(exam_items.check_grade(self.grade(-1, 1, 1), self.rubric))

    def test_wrong_number_of_steps_is_rejected(self):
        self.assertTrue(exam_items.check_grade(self.grade(1, 1), self.rubric))

    def test_points_must_be_numbers(self):
        self.assertTrue(exam_items.check_grade(self.grade("1", 1, 1), self.rubric))

    def test_total_must_match_the_steps(self):
        grade = self.grade(1, 1, 0)
        grade["total"] = 3
        self.assertTrue(exam_items.check_grade(grade, self.rubric))

    def test_only_allowed_scores_are_accepted(self):
        self.assertTrue(exam_items.check_grade(self.grade(0.3, 1, 1), self.rubric))  # by default, halves only
        rubric = [dict(self.rubric[0], allowed=[0, 1]), dict(self.rubric[1], allowed=[0, 0.25, 0.5, 0.75, 1]),
                  self.rubric[2]]
        self.assertEqual(exam_items.check_grade(self.grade(0.5, 0.75, 1), rubric),
                         ["step 1: awarded 0.5 is not one of the allowed scores 0, 1"])
        self.assertEqual(exam_items.check_grade(self.grade(1, 0.75, 1), rubric), [])

    def test_grader_sees_the_allowed_scores_of_each_step(self):
        text = prompts.grade_user(synthetic_items()[0], "an answer")
        self.assertIn("Step 1 (1 points; allowed scores 0, 0.5, 1): Writes down the log-likelihood", text)

    def test_problems_never_quote_the_reason(self):
        problems = exam_items.check_grade(self.grade(5, 1, 1, reason="SECRET"), self.rubric)
        self.assertFalse(any("SECRET" in p for p in problems))

    def test_schema_describes_the_reply_that_is_checked(self):
        schema = exam_items.GRADE_SCHEMA["json_schema"]["schema"]
        reply = self.grade(1, 0.5, 0)
        self.assertEqual(set(schema["required"]), set(reply))
        self.assertEqual(set(schema["properties"]["steps"]["items"]["required"]), set(reply["steps"][0]))


class Helpers(unittest.TestCase):
    """The helpers in common.py that clean up model replies, turn names into file names and write JSON files."""

    def test_thinking_blocks_are_removed(self):
        reply = "<think>first idea\nsecond idea</think>\nThe answer is 4.<think>check</think>"
        self.assertEqual(common.strip_thinking(reply), "The answer is 4.")

    def test_unclosed_or_unopened_thinking_is_removed(self):
        # cut off while still reasoning: nothing of the reasoning may reach the grader
        self.assertEqual(common.strip_thinking("The answer is<think>let me check this again"), "The answer is")
        # a server that leaves out the opening tag
        self.assertEqual(common.strip_thinking("first idea\nsecond idea</think>\nThe answer is 4."), "The answer is 4.")

    def test_limits_must_be_positive(self):
        self.assertEqual(pipeline.positive(float)("1.5"), 1.5)
        for text in ("0", "-3"):
            with self.assertRaises(argparse.ArgumentTypeError):
                pipeline.positive(int)(text)

    def test_grade_is_found_after_thinking_and_inside_a_fence(self):
        # the braces in the thinking would come first if it were not removed before parsing
        reply = '<think>the {first} step</think>The grade:\n```json\n{"total": 1, "steps": [{"index": 1}]}\n```\nDone.'
        self.assertEqual(common.parse_json(common.strip_thinking(reply)), {"total": 1, "steps": [{"index": 1}]})

    def test_reply_without_a_json_object_raises_value_error(self):
        # grade in pipeline.py catches ValueError and asks again, so every failure must be one
        for reply in ["no grade here", "} before {", '{"total": 1,}']:
            with self.subTest(reply=reply), self.assertRaises(ValueError):
                common.parse_json(reply)

    def test_model_names_become_one_folder_name(self):
        self.assertEqual(common.slug("CSCS-Inference/moonshotai/Kimi-K2.7-Code"),
                         "CSCS-Inference_moonshotai_Kimi-K2.7-Code")
        self.assertEqual(common.slug("1 (a)"), "1_a_")

    def test_model_list_ignores_spaces_and_empty_names(self):
        self.assertEqual(common.model_list(" a/b , c,, d ,"), ["a/b", "c", "d"])

    def test_write_json_creates_folders_and_leaves_no_temporary_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "grades" / "run1" / "1a.json"
            common.write_json(path, {"comment": "Lösung über die Ableitung"})
            self.assertEqual(common.read_json(path), {"comment": "Lösung über die Ableitung"})
            self.assertIn("ö", path.read_text(encoding="utf-8"))
            self.assertEqual([p.name for p in path.parent.iterdir()], ["1a.json"])


class Images(unittest.TestCase):
    def test_number_png_is_a_valid_image_of_the_digits(self):
        import struct
        import zlib
        data = images.number_png(1, scale=1, margin=0)  # one digit: 5 x 7 pixels
        self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertEqual(struct.unpack(">II", data[16:24]), (5, 7))
        idat_length = struct.unpack(">I", data[33:37])[0]
        rows = zlib.decompress(data[41:41 + idat_length])
        top_row = rows[1:1 + 5 * 3]  # skip the filter byte, 3 bytes per pixel
        self.assertEqual(top_row[2 * 3:3 * 3], b"\x00\x00\x00")  # "  #  ": the middle pixel is black
        self.assertEqual(top_row[0:3], b"\xff\xff\xff")

    def test_vision_check_reports_models_that_read_the_number(self):
        with redirect_stdout(StringIO()) as out:
            pipeline.main(["--fake", "vision", "--models", "fake/reader"])
        self.assertIn("fake/reader: reads images", out.getvalue())

    def test_vision_check_tells_a_cut_reply_from_a_model_without_images(self):
        with redirect_stdout(StringIO()) as out, \
                mock.patch.object(tools.LLM, "chat", side_effect=llm.IncompleteReply("no finish reason")):
            pipeline.main(["--fake", "vision", "--models", "fake/reader"])
        self.assertIn("fake/reader: reply stopped early (no finish reason)", out.getvalue())

    def test_detailed_vision_check_runs_five_variants(self):
        with redirect_stdout(StringIO()) as out:
            pipeline.main(["--fake", "vision", "--models", "fake/reader", "--detailed"])
        lines = out.getvalue().splitlines()
        self.assertEqual(len(lines), 5)
        self.assertTrue(all("reads images" in line for line in lines), lines)

    def test_page_sized_number_image(self):
        import struct
        data = images.number_page_png(1234)
        self.assertEqual(struct.unpack(">II", data[16:24]), (1241, 1754))


class EnvFile(unittest.TestCase):
    """Loading the .env file. Creating the client opens no connection, so no network is needed."""

    @staticmethod
    def load(text):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.env"
            path.write_text(text, encoding="utf-8")
            return llm.LLM(path)

    def test_key_and_url_reach_the_client(self):
        client = self.load("API_BASE_URL=https://api.swissai.svc.cscs.ch/v1\nSWISSAI_RESEARCH_API_KEY=test-key\n").client
        self.assertEqual(client.api_key, "test-key")
        self.assertEqual(client.base_url.host, "api.swissai.svc.cscs.ch")

    def test_remote_server_needs_a_key(self):
        with self.assertRaises(SystemExit) as caught:
            self.load("API_BASE_URL=https://api.swissai.svc.cscs.ch/v1\n")
        self.assertIn("SWISSAI_RESEARCH_API_KEY missing", str(caught.exception.code))

    def test_ollama_needs_no_key(self):
        client = llm.LLM(ROOT / "ollama.env").client
        self.assertEqual(client.base_url.host, "localhost")
        self.assertEqual(client.timeout, 1800)

    def test_timeout_option_replaces_the_env_value(self):
        self.assertEqual(llm.LLM(ROOT / "ollama.env", timeout=660).client.timeout, 660)


class Streaming(unittest.TestCase):
    """chat() on a made-up stream, shaped like the chunks an OpenAI-compatible server sends."""

    @staticmethod
    def client(chunks):
        """An LLM whose server streams the given chunks, and the mock that stands for the request."""
        client = llm.LLM(ROOT / "ollama.env")
        create = mock.Mock(return_value=iter(chunks))
        client.client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        return client, create

    @staticmethod
    def chunk(content=None, reasoning=None, finish=None):
        delta = SimpleNamespace(content=content, model_extra={"reasoning": reasoning} if reasoning else {})
        return SimpleNamespace(choices=[SimpleNamespace(delta=delta, finish_reason=finish)], usage=None)

    def test_a_refused_request_is_sent_again_after_the_wait_the_server_asks_for(self):
        from openai import RateLimitError

        response = SimpleNamespace(status_code=429, headers={"retry-after": "7"}, request=None)  # what the error reads
        refused = RateLimitError("Rate limit of 15 requests per minute exceeded.", body=None, response=response)
        client, create = self.client([self.chunk(content="4", finish="stop")])
        create.side_effect = [refused, refused, iter([self.chunk(content="4", finish="stop")])]
        with mock.patch.object(llm.time, "sleep") as sleep:
            text, _ = client.chat("some-model", [], "solve")
        self.assertEqual(text, "4")
        self.assertEqual(create.call_count, 3)
        self.assertEqual([c.args[0] for c in sleep.call_args_list], [7.0, 7.0])

        create.side_effect = [refused] * llm.RATE_LIMIT_ATTEMPTS
        with mock.patch.object(llm.time, "sleep"), self.assertRaises(RateLimitError):
            client.chat("some-model", [], "solve")  # after the last attempt the request counts as failed

    def test_rate_limit_spreads_requests_evenly(self):
        clock = [0.0]
        with mock.patch.object(llm.time, "monotonic", lambda: clock[0]), \
                mock.patch.object(llm.time, "sleep", lambda seconds: clock.__setitem__(0, clock[0] + seconds)):
            limit = llm.RateLimit(2)
            starts = []
            for _ in range(5):
                limit.wait()
                starts.append(clock[0])
        self.assertEqual(starts, [0, 30, 60, 90, 120])  # two per minute, never two at once

    def test_a_refusal_pauses_every_request_of_the_command(self):
        clock = [0.0]
        with mock.patch.object(llm.time, "monotonic", lambda: clock[0]), \
                mock.patch.object(llm.time, "sleep", lambda seconds: clock.__setitem__(0, clock[0] + seconds)):
            limit = llm.RateLimit(10)
            limit.wait()
            limit.pause(30)  # the server asked to wait 30 seconds
            limit.wait()
        self.assertEqual(clock[0], 30)

    def test_the_openai_library_does_not_retry_by_itself(self):
        self.assertEqual(llm.LLM(ROOT / "ollama.env").client.max_retries, 0)

    def test_reply_is_assembled_from_the_stream(self):
        usage = {"prompt_tokens": 10, "completion_tokens": 5}
        chunks = [
            self.chunk(reasoning="let me think"),
            self.chunk(content="Hello "),
            self.chunk(content="world", finish="stop"),
            SimpleNamespace(choices=[], usage=SimpleNamespace(model_dump=lambda: usage)),
        ]
        client, create = self.client(chunks)

        text, info = client.chat("some-model", [], "solve")

        self.assertEqual(text, "Hello world")
        self.assertGreaterEqual(info.pop("seconds"), 0)
        self.assertEqual(info, {"usage": usage, "finish_reason": "stop", "reasoning_chars": len("let me think"),
                                "reasoning": "let me think"})
        self.assertTrue(create.call_args.kwargs["stream"])
        self.assertNotIn("temperature", create.call_args.kwargs)
        self.assertNotIn("extra_body", create.call_args.kwargs)
        self.assertNotIn("response_format", create.call_args.kwargs)

    def test_stream_that_stops_without_a_finish_reason_is_not_a_reply(self):
        chunks = [self.chunk(reasoning="let me think"), self.chunk(content="The answer is\nSECRET")]  # no finish
        client, _ = self.client(chunks)

        with self.assertRaises(llm.IncompleteReply) as caught:
            client.chat("some-model", [], "solve")
        self.assertIn("12 characters of reasoning and 20 of answer, no finish reason and no token count",
                      str(caught.exception))
        self.assertNotIn("SECRET", str(caught.exception))

    def test_reply_stopped_by_the_server_is_not_a_reply(self):
        usage = {"prompt_tokens": 10, "completion_tokens": 5}
        chunks = [self.chunk(content="partial", finish="abort"),
                  SimpleNamespace(choices=[], usage=SimpleNamespace(model_dump=lambda: usage))]
        client, _ = self.client(chunks)

        with self.assertRaises(llm.IncompleteReply) as caught:
            client.chat("some-model", [], "solve")
        self.assertIn("finish reason 'abort' and 5 tokens counted by the server", str(caught.exception))

    def test_reply_is_cut_off_and_kept_at_the_time_limit(self):
        clock = [0.0]

        def chunks():  # each chunk arrives at the time set just before it
            yield self.chunk(reasoning="let me think")
            clock[0] = 300.0
            yield self.chunk(content="The answer")
            clock[0] = 595.0
            yield self.chunk(content=" so far")  # already received when the limit is noticed, so it is kept
            yield self.chunk(content=" never read", finish="stop")

        client, create = self.client([])
        stream, closed = mock.MagicMock(), threading.Event()
        stream.__iter__.return_value = chunks()
        stream.close.side_effect = closed.set
        create.return_value = stream
        with mock.patch.object(llm.time, "monotonic", lambda: clock[0]):
            text, info = client.chat("some-model", [], "solve", time_limit=590)
        self.assertEqual(text, "The answer so far")
        self.assertEqual((info["finish_reason"], info["seconds"]), ("time", 595.0))
        self.assertTrue(closed.wait(2))  # so that the server stops writing

    def test_reasoning_cut_off_at_the_time_limit_is_kept(self):
        clock = [0.0]

        def chunks():
            yield self.chunk(reasoning="first ")
            clock[0] = 595.0
            yield self.chunk(reasoning="second")
            yield self.chunk(content="never read", finish="stop")

        client, create = self.client([])
        stream = mock.MagicMock()
        stream.__iter__.return_value = chunks()
        create.return_value = stream
        with mock.patch.object(llm.time, "monotonic", lambda: clock[0]):
            text, info = client.chat("some-model", [], "solve", time_limit=590)
        self.assertEqual((text, info["finish_reason"]), ("", "time"))
        self.assertEqual((info["reasoning"], info["reasoning_chars"]), ("first second", len("first second")))

    def test_a_native_tool_call_becomes_a_python_block(self):
        def call(index, name=None, arguments=None):
            return SimpleNamespace(index=index, function=SimpleNamespace(name=name, arguments=arguments))

        def chunk(calls, finish=None):
            delta = SimpleNamespace(content=None, model_extra={}, tool_calls=calls)
            return SimpleNamespace(choices=[SimpleNamespace(delta=delta, finish_reason=finish)], usage=None)

        client, _ = self.client([self.chunk(reasoning="Let's examine the figure."),
                                 chunk([call(0, "python", '{"code": "print(')]),
                                 chunk([call(0, None, '6 * 7)"}')], finish="tool_calls")])
        text, info = client.chat("some-model", [], "solve")
        self.assertEqual(text, "\n\n```python\nprint(6 * 7)\n```")
        self.assertEqual((info["finish_reason"], info["tool_calls"]),
                         ("stop", [{"name": "python", "arguments": '{"code": "print(6 * 7)"}'}]))

    def test_stream_ended_by_the_server_after_the_time_limit_is_kept(self):
        clock = [0.0]

        def chunks():
            yield self.chunk(content="partial")
            clock[0] = 601.0  # CSCS ends every request after ten minutes, without a finish reason

        client, create = self.client([])
        create.return_value = chunks()
        with mock.patch.object(llm.time, "monotonic", lambda: clock[0]):
            text, info = client.chat("some-model", [], "solve", time_limit=590)
            self.assertEqual((text, info["finish_reason"]), ("partial", "time"))

            clock[0] = 0.0
            create.return_value = iter([self.chunk(content="partial")])  # stopped before the limit: still a failure
            with self.assertRaises(llm.IncompleteReply):
                client.chat("some-model", [], "solve", time_limit=590)

    def test_a_silent_server_is_cut_off_at_the_time_limit(self):
        silence = threading.Event()

        def chunks():
            yield self.chunk(content="partial")
            silence.wait(10)  # the server sends nothing more
            yield self.chunk(content=" too late", finish="stop")

        client, create = self.client([])
        stream, closed = mock.MagicMock(), threading.Event()
        stream.__iter__.return_value = chunks()
        stream.close.side_effect = closed.set
        create.return_value = stream
        try:
            started = time.monotonic()
            text, info = client.chat("some-model", [], "solve", time_limit=0.3)
            self.assertLess(time.monotonic() - started, 2)  # not the ten seconds of silence
        finally:
            silence.set()
        self.assertEqual((text, info["finish_reason"]), ("partial", "time"))
        self.assertTrue(closed.wait(2))  # by the reader, once the server sent its next piece

    def test_a_stop_function_ends_the_reply_where_it_says(self):
        client, create = self.client([])
        stream = mock.MagicMock()
        stream.__iter__.return_value = iter([self.chunk(content="Let's compute.\n```python\nprint(1)\n``"),
                                             self.chunk(content="`\n```text\n1\n```"),
                                             self.chunk(content=" never read", finish="stop")])
        closed = threading.Event()
        stream.close.side_effect = closed.set
        create.return_value = stream
        text, info = client.chat("some-model", [], "solve", stop=harnesses.agent.end_of_round)
        self.assertEqual(text, "Let's compute.\n```python\nprint(1)\n```")
        self.assertEqual((info["finish_reason"], info["stopped"]), ("stop", True))
        self.assertTrue(closed.wait(2))

    def test_response_format_reaches_the_server(self):
        client, create = self.client([self.chunk(content="{}", finish="stop")])

        client.chat("some-model", [], "grade", response_format=exam_items.GRADE_SCHEMA)

        self.assertEqual(create.call_args.kwargs["response_format"], exam_items.GRADE_SCHEMA)

    def test_thinking_can_be_switched_off(self):
        client, create = self.client([self.chunk(content="1234", finish="stop")])

        client.chat("some-model", [], "vision", thinking=False)

        self.assertEqual(create.call_args.kwargs["extra_body"],
                         {"chat_template_kwargs": {"enable_thinking": False}})


class PipelineTest(unittest.TestCase):
    """Helpers that run commands with fake models on the invented exam, with a temporary results folder; no tests."""

    @staticmethod
    def run_pipeline(results, *args):
        with redirect_stdout(StringIO()) as out:
            pipeline.main(["--fake", "--results", str(results), *args])
        return out.getvalue()

    @staticmethod
    def planted_results(tmp):
        """A results folder with the five planted answers to the invented exam, ready for grade."""
        results = Path(tmp) / "results"
        shutil.copytree(EXAMPLES / "planted_answers", results / EXAM_ID / "answers")
        return results


class LaterSteps(PipelineTest):
    """The guard for solutions, solve, grade, report and view, and a run of every step."""

    def test_grading_refuses_models_on_other_servers(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pipeline.LLM, "chat") as chat:
            env = Path(tmp) / "remote.env"
            env.write_text("API_BASE_URL=https://serving.example.org/v1\nSWISSAI_RESEARCH_API_KEY=x\n")
            results = self.planted_results(tmp)
            with redirect_stdout(StringIO()), self.assertRaises(SystemExit) as caught:
                pipeline.main(["--env", str(env), "--results", str(results), "grade", str(SYNTHETIC),
                               "--model", "SwissAI-Research/some-model"])
            self.assertIn("SwissAI-Research/some-model is run neither by CSCS nor by RCP", str(caught.exception.code))
            chat.assert_not_called()

    def test_models_on_cscs_and_rcp_may_grade(self):
        def chat(self_, model, messages, task, meta=None, **kwargs):
            return llm._fake_reply(model, task, meta or {}), reply_info()

        graders = ["CSCS-Inference/some-model", "RCP-AIaaS/some-model"]
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pipeline.LLM, "chat", chat), \
                mock.patch.object(pipeline.LLM, "list_models", return_value=graders):
            env = Path(tmp) / "remote.env"
            env.write_text("API_BASE_URL=https://serving.example.org/v1\nSWISSAI_RESEARCH_API_KEY=x\n")
            results = self.planted_results(tmp)
            for grader in graders:
                with redirect_stdout(StringIO()):
                    pipeline.main(["--env", str(env), "--results", str(results), "grade", str(SYNTHETIC),
                                   "--model", grader])
            self.assertEqual(len(list((results / EXAM_ID / "grades").glob("*/*/run1/*.json"))), 10)

    def test_a_model_on_this_mac_may_grade(self):
        def chat(self_, model, messages, task, meta=None, **kwargs):
            return llm._fake_reply(model, task, meta or {}), reply_info()

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pipeline.LLM, "chat", chat), \
                mock.patch.object(pipeline.LLM, "list_models", return_value=["qwen3:8b"]):
            results = self.planted_results(tmp)
            with redirect_stdout(StringIO()):
                pipeline.main(["--env", str(ROOT / "ollama.env"), "--results", str(results), "grade", str(SYNTHETIC),
                               "--model", "qwen3:8b"])
            self.assertTrue((results / EXAM_ID / "grades" / "qwen3_8b").is_dir())

    def test_a_misspelt_model_stops_before_any_request(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pipeline.LLM, "chat") as chat, \
                mock.patch.object(pipeline.LLM, "list_models", return_value=["qwen3:8b"]):
            for step, model in (("solve", ["--models", "qwen3:8b,qwen3:8bb"]), ("grade", ["--model", "qwen3:8bb"])):
                with redirect_stdout(StringIO()), self.assertRaises(SystemExit) as caught:
                    pipeline.main(["--env", str(ROOT / "ollama.env"), "--results", str(Path(tmp) / "results"), step,
                                   str(SYNTHETIC), *model])
                self.assertIn("Not on the server: qwen3:8bb", str(caught.exception.code), step)
            chat.assert_not_called()

    def test_solve_sends_the_models_in_turn_and_run_by_run(self):
        order = []

        def chat(self_, model, messages, task, meta=None, **kwargs):
            order.append(model)
            return llm._fake_reply(model, task, meta or {}), reply_info()

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pipeline.LLM, "chat", chat):
            self.run_pipeline(Path(tmp) / "results", "solve", str(SYNTHETIC), "--models", "fake/a,fake/b",
                              "--runs", "2")
        self.assertEqual(order, ["fake/a", "fake/b"] * 6)  # 3 parts × 2 runs, the two models alternating

    def test_solve_passes_the_time_limit_and_keeps_an_answer_cut_off_there(self):
        limits = []

        def chat(self_, model, messages, task, meta=None, **kwargs):
            limits.append(kwargs.get("time_limit"))
            return "The answer so far", reply_info("time")

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pipeline.LLM, "chat", chat):
            results = Path(tmp) / "results"
            output = self.run_pipeline(results, "solve", str(SYNTHETIC), "--models", "fake/solver",
                                       "--time-limit", "590")
            answers = [json.loads(path.read_text()) for path in results.glob("*/answers/*/run1/*.json")]
        self.assertEqual(limits, [590.0] * 3)
        self.assertEqual({(a["time_limit"], a["finish_reason"], a["answer"]) for a in answers},
                         {(590.0, "time", "The answer so far")})
        self.assertIn("cut off at the time limit", output)

    def test_parallel_requests_write_the_same_answers_and_grades(self):
        with tempfile.TemporaryDirectory() as tmp:
            results = Path(tmp) / "results"
            output = self.run_pipeline(results, "solve", str(SYNTHETIC), "--models", "fake/a,fake/b", "--runs", "2",
                                       "--parallel", "5")
            graded = self.run_pipeline(results, "grade", str(SYNTHETIC), "--model", "fake/grader", "--parallel", "4")
            self.run_pipeline(results, "report", str(SYNTHETIC))
            summary = list(csv.DictReader((results / "_reports" / EXAM_ID / "summary.csv").open(encoding="utf-8")))
        self.assertIn("12 answered, 0 already there, 0 failed", output)
        self.assertEqual(len([line for line in output.splitlines() if " characters in " in line]), 12)
        self.assertIn("12 graded", graded)
        self.assertEqual({(row["points"], row["items_graded"]) for row in summary}, {("5", "3/3")})

    def test_steps_refuse_folders_without_exams(self):
        with tempfile.TemporaryDirectory() as tmp:
            for step, extra in (("solve", ["--models", "fake/a"]), ("grade", ["--model", "fake/g"]),
                                ("report", []), ("view", ["--solver", "fake/a"])):
                with redirect_stdout(StringIO()), self.assertRaises(SystemExit) as caught:
                    pipeline.main(["--fake", "--results", str(Path(tmp) / "results"), step, tmp, *extra])
                self.assertIn("No items to use", str(caught.exception.code), step)

    def test_solve_sends_only_what_the_solver_may_see(self):
        sent = []

        def chat(self_, model, messages, task, meta=None, **kwargs):
            sent.append(json.dumps(messages))
            return llm._fake_reply(model, task, meta or {}), reply_info()

        def mark(problem):
            part = problem["parts"][0]
            part["solution"] += " LEAK-SOLUTION"
            part["rubric"][0]["criterion"] += " LEAK-CRITERION"

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pipeline.LLM, "chat", chat):
            exam = copied_exam(tmp)
            edit_json(exam / "problems" / "1.json", mark)
            edit_json(exam / "exam.json", lambda e: e.update(notes="LEAK-NOTES", instructions="Show your work."))
            self.run_pipeline(Path(tmp) / "results", "solve", str(exam), "--models", "fake/solver")
        self.assertEqual(len(sent), 3)
        self.assertTrue(all("Show your work." in messages for messages in sent))  # the instructions do reach it
        self.assertFalse(any("LEAK-" in messages for messages in sent))

    def test_grade_can_be_limited_to_one_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            results = Path(tmp) / "results"
            self.run_pipeline(results, "solve", str(SYNTHETIC), "--models", "fake/a", "--runs", "2")
            output = self.run_pipeline(results, "grade", str(SYNTHETIC), "--model", "fake/grader", "--run", "1")
            graded = sorted(path.parent.name for path in (results / EXAM_ID / "grades").glob("*/*/*/*.json"))
        self.assertIn("3 graded, 0 already there", output)
        self.assertEqual(graded, ["run1"] * 3)

    def test_an_empty_answer_is_graded_0_without_a_request(self):
        requests = []

        def chat(self_, model, messages, task, meta=None, **kwargs):
            requests.append(model)
            return llm._fake_reply(model, task, meta or {}), reply_info()

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pipeline.LLM, "chat", chat):
            results = self.planted_results(tmp)
            answers = results / EXAM_ID / "answers"
            empty = answers / "fake_empty" / "run1" / "1.a.json"
            empty.parent.mkdir(parents=True)
            planted = json.loads((answers / "planted-errors" / "run1" / "1.a.json").read_text())
            empty.write_text(json.dumps({**planted, "model": "fake/empty", "answer": "", "raw_reply": ""}))
            output = self.run_pipeline(results, "grade", str(SYNTHETIC), "--model", "fake/grader")
            self.run_pipeline(results, "report", str(SYNTHETIC))
            grade = json.loads((results / EXAM_ID / "grades" / "fake_grader" / "fake_empty" / "run1" /
                                "1.a.json").read_text())
            with (results / "_reports" / EXAM_ID / "summary.csv").open(encoding="utf-8") as f:
                summary = {row["solver_model"]: row for row in csv.DictReader(f)}
        self.assertEqual(len(requests), 5)  # the five planted answers, not the empty one
        self.assertIn("6 graded, 0 already there", output)
        self.assertIn("fake/empty run1 synthetic-ml_2026_hs 1.a: 0/3 points without a request, the answer is empty",
                      output)
        rubric = next(item for item in synthetic_items() if item["item_id"] == "1.a")["grading"]["rubric"]
        self.assertEqual(exam_items.check_grade(grade["grade"], rubric), [])
        self.assertEqual((grade["points"], grade["attempts"], grade["seconds"], grade["usage"]), (0, 0, 0, {}))
        self.assertEqual((summary["fake/empty"]["empty_answers"], float(summary["fake/empty"]["empty_points"])),
                         ("1", 3.0))

    def test_answers_to_changed_questions_are_not_graded(self):
        with tempfile.TemporaryDirectory() as tmp:
            results = self.planted_results(tmp)
            exam = copied_exam(tmp)
            edit_json(exam / "problems" / "2.json",
                      lambda problem: problem["parts"][0].update(prompt=problem["parts"][0]["prompt"] + " Be brief."))
            output = self.run_pipeline(results, "grade", str(exam), "--model", "fake/grader")
        self.assertIn("planted-errors run1 synthetic-ml_2026_hs 2: the question has changed", output)
        self.assertIn("4 graded, 0 already there, 1 answers to changed questions", output)

    def test_grader_gets_the_schema_unless_switched_off(self):
        sent, limits = [], set()

        def chat(self_, model, messages, task, meta=None, **kwargs):
            sent.append(kwargs.get("response_format"))
            limits.add(kwargs.get("max_tokens"))
            info = {"usage": {"completion_tokens": 7}, "finish_reason": "stop", "reasoning_chars": 42, "seconds": 1.0}
            return llm._fake_reply(model, task, meta or {}), info

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pipeline.LLM, "chat", chat):
            results = self.planted_results(tmp)
            self.run_pipeline(results, "grade", str(SYNTHETIC), "--model", "fake/grader")
            self.run_pipeline(results, "grade", str(SYNTHETIC), "--model", "fake/other-grader", "--no-schema")

            self.assertEqual(sent, [exam_items.GRADE_SCHEMA] * 5 + [None] * 5)
            self.assertEqual(limits, {16000})  # room for the grader's reasoning by default
            grade = json.loads((results / EXAM_ID / "grades" / "fake_grader" / "planted-errors" / "run1" /
                                "1.a.json").read_text())
            self.assertEqual((grade["schema"], grade["reasoning_chars"], grade["usage"], grade["seconds"]),
                             (True, 42, {"completion_tokens": 7}, 1.0))
            self.assertEqual(grade["criteria"], ["loglik", "derivative", "mean"])
            self.assertEqual(grade["answer_hash"], common.text_hash(json.loads(
                (results / EXAM_ID / "answers" / "planted-errors" / "run1" / "1.a.json").read_text())["answer"]))

    def test_grades_of_two_graders_are_kept_apart(self):
        with tempfile.TemporaryDirectory() as tmp:
            results = self.planted_results(tmp)
            self.run_pipeline(results, "grade", str(SYNTHETIC), "--model", "fake/grader")
            second = self.run_pipeline(results, "grade", str(SYNTHETIC), "--model", "fake/other-grader")
            self.run_pipeline(results, "report", str(SYNTHETIC))

            self.assertIn("5 graded, 0 already there", second)
            self.assertEqual(sorted(p.name for p in (results / EXAM_ID / "grades").iterdir()),
                             ["fake_grader", "fake_other-grader"])
            with (results / "_reports" / EXAM_ID / "summary.csv").open(encoding="utf-8") as f:
                summary = list(csv.DictReader(f))
            solvers = ["planted-errors", "planted-self-correction", "planted-unsupported-result"]
            self.assertEqual(sorted((row["grader_model"], row["solver_model"]) for row in summary),
                             [(grader, solver) for grader in ("fake/grader", "fake/other-grader") for solver in solvers])

    def test_report_gives_no_percentage_for_incomplete_gradings(self):
        with tempfile.TemporaryDirectory() as tmp:
            results = self.planted_results(tmp)
            self.run_pipeline(results, "grade", str(SYNTHETIC), "--model", "fake/grader")
            output = self.run_pipeline(results, "report", str(SYNTHETIC))

            with (results / "_reports" / EXAM_ID / "summary.csv").open(encoding="utf-8") as f:
                summary = {row["solver_model"]: row for row in csv.DictReader(f)}
            # planted-errors answered all three items; the other two planted solvers answered only item 1.a.
            self.assertEqual((summary["planted-errors"]["items_graded"], summary["planted-errors"]["percent"]),
                             ("3/3", "62.5"))
            self.assertEqual((summary["planted-self-correction"]["items_graded"],
                              summary["planted-self-correction"]["percent"]), ("1/3", ""))
            self.assertIn("planted-self-correction run1, graded by fake/grader: incomplete", output)

    def test_a_second_grader_can_check_one_solver(self):
        with tempfile.TemporaryDirectory() as tmp:
            results = self.planted_results(tmp)
            output = self.run_pipeline(results, "grade", str(SYNTHETIC), "--model", "fake/grader",
                                       "--solvers", "planted-self-correction")

            self.assertIn("1 graded, 0 already there", output)
            self.assertEqual([p.name for p in (results / EXAM_ID / "grades" / "fake_grader").iterdir()],
                             ["planted-self-correction"])

            self.run_pipeline(results, "grade", str(SYNTHETIC), "--model", "fake/grader")  # the other models' answers
            again = self.run_pipeline(results, "grade", str(SYNTHETIC), "--model", "fake/grader",
                                      "--solvers", "planted-self-correction")
            self.assertIn("0 graded, 1 already there", again)  # not the other models' grades as well

    def test_view_shows_answers_and_hides_grades_unless_asked(self):
        with tempfile.TemporaryDirectory() as tmp:
            results = self.planted_results(tmp)
            self.run_pipeline(results, "grade", str(SYNTHETIC), "--model", "fake/grader")
            path = results / EXAM_ID / "answers" / "planted-errors" / "run1" / "1.b.json"
            answer = json.loads(path.read_text(encoding="utf-8"))
            answer["answer"] += " Note: <b>x</b> < y."
            path.write_text(json.dumps(answer), encoding="utf-8")
            self.run_pipeline(results, "view", str(SYNTHETIC), "--solver", "planted-errors")
            self.run_pipeline(results, "view", str(SYNTHETIC), "--solver", "planted-errors", "--grades")

            blind = (results / EXAM_ID / "view" / "planted-errors-run1.html").read_text(encoding="utf-8")
            graded = (results / EXAM_ID / "view" / "planted-errors-run1-grades.html").read_text(encoding="utf-8")
            self.assertEqual(re.findall(r"<h2>Item (\S+) ", blind), ["1.a", "1.b", "2"])
            self.assertIn("mathjax@3.2.2", blind)
            self.assertIn("&lt;b&gt;x&lt;/b&gt; &lt; y.", blind)
            self.assertNotIn("Grade by", blind)
            self.assertIn("Grade by fake/grader", graded)

    def test_synthetic_exam_runs_through_every_step(self):
        with tempfile.TemporaryDirectory() as tmp:
            results = Path(tmp) / "results"
            self.run_pipeline(results, "solve", str(SYNTHETIC), "--models", "fake/solver-a,fake/solver-b",
                              "--runs", "2")
            rerun = self.run_pipeline(results, "solve", str(SYNTHETIC), "--models", "fake/solver-a,fake/solver-b",
                                      "--runs", "2")
            self.run_pipeline(results, "grade", str(SYNTHETIC), "--model", "fake/grader")
            self.run_pipeline(results, "report", str(SYNTHETIC))

            self.assertIn("0 answered, 12 already there", rerun)
            self.assertEqual(len(list((results / EXAM_ID / "answers").glob("*/run*/*.json"))), 12)
            self.assertEqual(len(list((results / EXAM_ID / "grades" / "fake_grader").glob("*/run*/*.json"))), 12)
            answer = json.loads((results / EXAM_ID / "answers" / "fake_solver-a" / "run1" / "1.a.json").read_text())
            self.assertNotIn("<think>", answer["answer"])
            self.assertEqual(answer["course"], "Synthetic Machine Learning")  # taken from exam.json
            with (results / "_reports" / EXAM_ID / "summary.csv").open(encoding="utf-8") as f:
                summary = list(csv.DictReader(f))
            self.assertEqual(len(summary), 4)
            # The fake grader withholds the last step of each item, which loses 3 of the 8 points.
            self.assertEqual({row["points"] for row in summary}, {"5"})


class Figures(PipelineTest):
    """solve --images and grade --images: which figures reach which model."""

    @staticmethod
    def capture():
        sent = []

        def chat(self_, model, messages, task, meta=None, **kwargs):
            sent.append(json.dumps(messages))
            return llm._fake_reply(model, task, meta or {}), reply_info()

        return sent, chat

    def test_solve_sends_the_question_figures_only_with_images(self):
        sent, chat = self.capture()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pipeline.LLM, "chat", chat):
            exam, results = exam_with_figures(tmp), Path(tmp) / "results"
            text_run = self.run_pipeline(results, "solve", str(exam), "--models", "fake/solver")
            self.run_pipeline(results, "solve", str(exam), "--models", "fake/solver", "--images")
            question_url = images.file_url(exam / "figures" / "1_fig1.png")
            solution_url = images.file_url(exam / "figures" / "1_sol1.png")
            answers = results / EXAM_ID / "answers"
            with_images = json.loads((answers / "fake_solver-images" / "run1" / "1.a.json").read_text())
            without = json.loads((answers / "fake_solver" / "run1" / "1.a.json").read_text())
        self.assertIn("1 item(s) have figures that the models will not see", text_run)
        self.assertEqual(len(sent), 6)  # three items, without and with images
        self.assertFalse(any("data:image" in messages for messages in sent[:3]))
        self.assertIn(question_url, sent[3])
        self.assertIn("The images above are, in order: 1 figure(s) of the question.", sent[3])
        self.assertNotIn("data:image", sent[4])  # 1.b has no figure
        self.assertFalse(any(solution_url in messages for messages in sent))
        self.assertEqual((with_images["images"], with_images["figures_sent"]), (True, ["figures/1_fig1.png"]))
        self.assertEqual((without["images"], without["figures_sent"]), (False, []))

    def test_items_that_need_solution_figures_are_graded_only_with_images(self):
        sent, chat = self.capture()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pipeline.LLM, "chat", chat):
            exam, results = exam_with_figures(tmp), Path(tmp) / "results"
            self.run_pipeline(results, "solve", str(exam), "--models", "fake/solver")
            del sent[:]
            text_grade = self.run_pipeline(results, "grade", str(exam), "--model", "fake/grader")
            graded_without_figures = len(sent)
            image_grade = self.run_pipeline(results, "grade", str(exam), "--model", "fake/grader", "--images")
            solution_url = images.file_url(exam / "figures" / "1_sol1.png")
            self.run_pipeline(results, "report", str(exam))
            with (results / "_reports" / EXAM_ID / "summary.csv").open(encoding="utf-8") as f:
                summary = list(csv.DictReader(f))
        self.assertEqual(graded_without_figures, 2)  # 1.b and 2
        self.assertIn("1 item(s) need the solution's figures and were left out", text_grade)
        self.assertIn("3 graded", image_grade)
        first = sent[graded_without_figures]  # 1.a, the first request with images
        self.assertIn(solution_url, first)
        self.assertIn("1 figure(s) of the question, then 1 figure(s) of the official solution", first)
        self.assertEqual(sorted((row["grader_images"], row["items_graded"]) for row in summary),
                         [("False", "2/3"), ("True", "3/3")])

    def test_view_shows_the_figures_and_the_allowed_scores(self):
        with tempfile.TemporaryDirectory() as tmp:
            exam, results = exam_with_figures(tmp), Path(tmp) / "results"
            edit_json(exam / "exam.json", lambda e: e.update(instructions="Show your work."))
            self.run_pipeline(results, "solve", str(exam), "--models", "fake/solver", "--images")
            self.run_pipeline(results, "view", str(exam), "--solver", "fake/solver", "--images")
            page = (results / EXAM_ID / "view" / "fake_solver-images-run1.html").read_text(encoding="utf-8")
            question_url = images.file_url(exam / "figures" / "1_fig1.png")
            solution_url = images.file_url(exam / "figures" / "1_sol1.png")
        self.assertEqual(page.count("Show your work."), 1)  # once for the exam, not once per item
        self.assertIn(question_url, page)
        self.assertIn(solution_url, page.split("Official solution", 1)[1])
        self.assertIn("(allowed scores 0, 0.5, 1)", page)

    def test_solvers_option_also_finds_runs_with_images(self):
        with tempfile.TemporaryDirectory() as tmp:
            results = Path(tmp) / "results"
            self.run_pipeline(results, "solve", str(SYNTHETIC), "--models", "fake/solver", "--images")
            output = self.run_pipeline(results, "grade", str(SYNTHETIC), "--model", "fake/grader",
                                       "--solvers", "fake/solver")
        self.assertIn("3 graded", output)


class Reports(PipelineTest):
    """report on a selection: the denominator, the answer types, stale grades and the record of the selection."""

    @staticmethod
    def read_csv(path):
        with path.open(encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def test_solve_prints_the_selection_before_any_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = self.run_pipeline(Path(tmp) / "results", "solve", str(SYNTHETIC), "--models", "fake/solver",
                                       "--type", "explanation")
            with redirect_stdout(StringIO()), self.assertRaises(SystemExit) as caught:
                pipeline.main(["--fake", "--results", str(Path(tmp) / "results"), "solve", str(SYNTHETIC),
                               "--models", "fake/solver", "--language", "de"])
        self.assertTrue(output.startswith("selected 2 items (5 points) from 1 exam(s); type-explanation, "
                                          "reviewed only\n"))
        self.assertIn("2 answered", output)
        self.assertIn("No item passes the filters", str(caught.exception.code))

    def test_report_on_a_subset_counts_only_its_items(self):
        with tempfile.TemporaryDirectory() as tmp:
            results = self.planted_results(tmp)
            self.run_pipeline(results, "grade", str(SYNTHETIC), "--model", "fake/grader")
            self.run_pipeline(results, "report", str(SYNTHETIC), "--type", "explanation")
            folder = results / "_reports" / f"{EXAM_ID}_type-explanation"
            summary = {row["solver_model"]: row for row in self.read_csv(folder / "summary.csv")}
            selection = json.loads((folder / "selection.json").read_text())
        # planted-errors answered 1.b and 2; the fake grader withholds their last steps: 1 of 2 and 2 of 3 points.
        row = summary["planted-errors"]
        self.assertEqual((row["items_graded"], row["points"], row["max_points"], row["percent"], row["whole_exam"]),
                         ("2/2", "3", "5", "60.0", "no"))
        self.assertNotIn("planted-self-correction", summary)  # it answered only 1.a
        self.assertEqual((selection["filters"], selection["items"]),
                         (["type-explanation"], [f"{EXAM_ID}/1.b", f"{EXAM_ID}/2"]))

    def test_answer_types_are_reported_apart_and_add_up(self):
        with tempfile.TemporaryDirectory() as tmp:
            results = self.planted_results(tmp)
            self.run_pipeline(results, "grade", str(SYNTHETIC), "--model", "fake/grader")
            self.run_pipeline(results, "report", str(SYNTHETIC))
            by_type = self.read_csv(results / "_reports" / EXAM_ID / "by_type.csv")
            summary = self.read_csv(results / "_reports" / EXAM_ID / "summary.csv")
        errors = {row["answer_type"]: row for row in by_type if row["solver_model"] == "planted-errors"}
        self.assertEqual({t: (row["items_graded"], row["points"], row["percent"]) for t, row in errors.items()},
                         {"derivation": ("1/1", "2", "66.7"), "explanation": ("2/2", "3", "60.0")})
        whole = next(row for row in summary if row["solver_model"] == "planted-errors")
        self.assertEqual((whole["points"], whole["whole_exam"]), ("5", "yes"))

    def test_empty_and_missing_answers_are_counted(self):
        with tempfile.TemporaryDirectory() as tmp:
            results = self.planted_results(tmp)
            path = results / EXAM_ID / "answers" / "planted-errors" / "run1" / "1.b.json"
            answer = json.loads(path.read_text(encoding="utf-8"))
            answer.update(answer="", finish_reason="length")  # used all its tokens reasoning, wrote nothing
            path.write_text(json.dumps(answer), encoding="utf-8")
            self.run_pipeline(results, "grade", str(SYNTHETIC), "--model", "fake/grader")
            self.run_pipeline(results, "report", str(SYNTHETIC))
            summary = {row["solver_model"]: row for row in self.read_csv(results / "_reports" / EXAM_ID /
                                                                         "summary.csv")}
            rows = self.read_csv(results / "_reports" / EXAM_ID / "items.csv")
        errors = summary["planted-errors"]
        self.assertEqual((errors["answers"], errors["empty_answers"], errors["empty_points"]), ("3/3", "1", "2"))
        self.assertEqual(summary["planted-self-correction"]["answers"], "1/3")  # it answered 1.a only
        empty = next(row for row in rows if row["solver_model"] == "planted-errors" and row["item_id"] == "1.b")
        self.assertEqual((empty["finish_reason"], empty["answer_chars"]), ("length", "0"))
        self.assertEqual(empty["grade_attempts"], "0")  # graded 0 without a request
        written = next(row for row in rows if row["solver_model"] == "planted-errors" and row["item_id"] == "1.a")
        self.assertEqual((written["grade_attempts"], written["question_figures"], written["solution_figures"]),
                         ("1", "0", "0"))

    def test_analysis_draws_the_charts_and_the_statistics(self):
        with tempfile.TemporaryDirectory() as tmp:
            results = Path(tmp) / "results"
            self.run_pipeline(results, "solve", str(SYNTHETIC), "--models", "fake/a,fake/b", "--runs", "2")
            self.run_pipeline(results, "grade", str(SYNTHETIC), "--model", "fake/grader")
            self.run_pipeline(results, "report", str(SYNTHETIC))
            report = results / "_reports" / EXAM_ID
            with redirect_stdout(StringIO()):
                analysis.main([str(report)])
            files = sorted(p.name for p in (report / "analysis").iterdir())
            statistics = self.read_csv(report / "analysis" / "statistics.csv")
        self.assertEqual(files, ["by_exam.png", "coverage.csv", "coverage.png", "figures.png", "overall.png",
                                 "points.png", "statistics.csv", "types.png"])
        overall = {row["model"]: row for row in statistics if row["chart"] == "overall"}
        self.assertEqual(overall["a"]["score"], "62.5")  # the fake grader withholds 3 of 8 points
        self.assertLessEqual(float(overall["a"]["low"]), 62.5)  # names lose the provider part
        difference = next(row for row in statistics if row["chart"] == "difference")
        self.assertEqual(float(difference["score"]), 0)  # both fake models get the same grades

    def test_stale_grades_are_listed_but_not_counted(self):
        def change(problem):
            problem["parts"][0]["solution"] += " Done."  # 1.a: the grading changed, the question did not

        with tempfile.TemporaryDirectory() as tmp:
            results = self.planted_results(tmp)
            self.run_pipeline(results, "grade", str(SYNTHETIC), "--model", "fake/grader")
            exam = copied_exam(tmp)
            edit_json(exam / "problems" / "1.json", change)
            output = self.run_pipeline(results, "report", str(exam))
            rows = self.read_csv(results / "_reports" / EXAM_ID / "items.csv")
            summary = {row["solver_model"]: row for row in self.read_csv(results / "_reports" / EXAM_ID /
                                                                         "summary.csv")}
        self.assertEqual({row["stale"] for row in rows if row["item_id"] == "1.a"}, {"grade"})
        self.assertEqual((summary["planted-errors"]["items_graded"], summary["planted-errors"]["stale"],
                          summary["planted-errors"]["percent"]), ("2/3", "1", ""))
        self.assertIn("planted-errors run1, graded by fake/grader: incomplete, 3 points so far, 2/3 items graded, "
                      "1 stale", output)


class Harnesses(PipelineTest):
    """How the models answer: the bare harness sends v2's request, others are filed and reported apart, and one
    budget holds for all the requests of an answer."""

    @staticmethod
    def capture():
        """A stand-in for LLM.chat that records the messages and what it was given, and replies with reasoning."""
        calls = []

        def chat(self_, model, messages, task, meta=None, **kwargs):
            calls.append({"messages": messages, "task": task, **kwargs})
            info = {**reply_info(), "reasoning": "thought", "reasoning_chars": len("thought")}
            return llm._fake_reply(model, task, meta or {}), info

        return calls, chat

    def test_bare_harness_sends_the_request_of_v2(self):
        calls, chat = self.capture()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pipeline.LLM, "chat", chat):
            exam, results = exam_with_figures(tmp), Path(tmp) / "results"
            self.run_pipeline(results, "solve", str(exam), "--models", "fake/solver", "--images", "--max-tokens",
                              "48000", "--time-limit", "590")
            item = next(i for i in synthetic_items(exam) if i["item_id"] == "1.a")
            answer = json.loads((results / EXAM_ID / "answers" / "fake_solver-images" / "run1" / "1.a.json")
                                .read_text())
            figure = images.file_url(exam / "figures" / "1_fig1.png")
        question = item["question"]
        text = prompts.figures_note(1) + prompts.solve_user("1.a", question)
        v2 = [{"role": "system", "content": prompts.SOLVE_SYSTEM.format(course=question["course"])},
              {"role": "user", "content": prompts.with_figures(text, [figure])}]
        first = calls[0]
        self.assertEqual(first["messages"], v2)
        self.assertEqual((first["task"], first["max_tokens"], first["time_limit"]), ("solve", 48000, 590))
        self.assertEqual((answer["harness"], answer["requests"]), ("bare", 1))
        self.assertEqual(answer["answer"], "Synthetic answer by fake/solver to item 1.a.")
        self.assertEqual(answer["trace"][0]["reasoning"], "thought")
        self.assertNotIn("data:image", json.dumps(answer["trace"]))  # the trace names the image, without its bytes
        self.assertIn(harnesses.IMAGE_PLACEHOLDER, json.dumps(answer["trace"]))

    def test_concise_modifier_adds_its_note_and_keeps_its_answers_apart(self):
        calls, chat = self.capture()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pipeline.LLM, "chat", chat):
            results = Path(tmp) / "results"
            self.run_pipeline(results, "solve", str(SYNTHETIC), "--models", "fake/solver")
            output = self.run_pipeline(results, "solve", str(SYNTHETIC), "--models", "fake/solver", "--concise")
            folders = sorted(path.name for path in (results / EXAM_ID / "answers").iterdir())
            answer = json.loads((results / EXAM_ID / "answers" / "fake_solver~bare+concise" / "run1" / "1.a.json")
                                .read_text())
        self.assertIn("3 answered, 0 already there", output)  # the bare answers are not taken for concise ones
        self.assertEqual(folders, ["fake_solver", "fake_solver~bare+concise"])
        bare, concise = calls[0]["messages"], calls[3]["messages"]
        self.assertEqual(concise[0]["content"], bare[0]["content"] + "\n\n" + prompts.CONCISE_NOTE)
        self.assertEqual(concise[1:], bare[1:])  # the question itself is unchanged
        self.assertEqual(answer["trace"][0]["messages"][0]["content"], concise[0]["content"])  # recorded as sent
        self.assertEqual((answer["harness"], answer["harness_version"]), ("bare+concise", "bare 1, concise 1"))

    def test_report_holds_the_answers_of_one_harness(self):
        with tempfile.TemporaryDirectory() as tmp:
            results = Path(tmp) / "results"
            self.run_pipeline(results, "solve", str(SYNTHETIC), "--models", "fake/solver")
            self.run_pipeline(results, "solve", str(SYNTHETIC), "--models", "fake/solver", "--concise")
            graded = self.run_pipeline(results, "grade", str(SYNTHETIC), "--model", "fake/grader",
                                       "--solvers", "fake/solver")
            self.run_pipeline(results, "report", str(SYNTHETIC))
            self.run_pipeline(results, "report", str(SYNTHETIC), "--concise")
            reports = results / "_reports"
            summaries = {name: Reports.read_csv(reports / name / "summary.csv")
                         for name in (EXAM_ID, EXAM_ID + "~bare+concise")}
            selection = json.loads((reports / (EXAM_ID + "~bare+concise") / "selection.json").read_text())
            grade = json.loads((results / EXAM_ID / "grades" / "fake_grader" / "fake_solver~bare+concise" / "run1"
                                / "1.a.json").read_text())
        self.assertIn("6 graded", graded)  # --solvers finds the answers of both harnesses
        for summary in summaries.values():
            self.assertEqual([(row["solver_model"], row["answers"], row["items_graded"]) for row in summary],
                             [("fake/solver", "3/3", "3/3")])
        self.assertEqual((selection["harness"], grade["solver_harness"]), ("bare+concise", "bare+concise"))

    def test_one_budget_holds_for_all_the_requests_of_an_answer(self):
        replies = iter([({"completion_tokens": 300}, "stop", 50.0), ({}, "length", 40.0)])
        given = []

        def chat(model, messages, task, meta=None, max_tokens=0, time_limit=None, **kwargs):
            usage, finish, seconds = next(replies)
            given.append((max_tokens, time_limit))
            return "reply", {"usage": usage, "finish_reason": finish, "reasoning_chars": 0, "reasoning": "",
                             "seconds": seconds}

        session = harnesses.Session(SimpleNamespace(chat=chat), "fake/solver", "1.a", None, 1000, 120)
        session.chat([{"role": "user", "content": "first"}])
        session.chat([{"role": "user", "content": "second"}])
        with self.assertRaises(harnesses.BudgetSpent):  # the second reply used every token it was given
            session.chat([{"role": "user", "content": "third"}])
        self.assertEqual(given, [(1000, 120), (700, 70.0)])
        self.assertEqual((session.tokens, session.seconds, len(session.trace)), (1000, 90.0, 2))
        self.assertEqual(session.usage()["completion_tokens"], 300)  # the server counted only the first

    @staticmethod
    def scripted(replies, finish=lambda messages: "stop"):
        """A stand-in for LLM whose chat gives each request the reply that replies(messages) returns, with the finish
        reason that finish(messages) returns, and records the messages and the budget it was given."""
        calls = []

        def chat(model, messages, task, meta=None, max_tokens=0, time_limit=None, **kwargs):
            calls.append({"messages": messages, "max_tokens": max_tokens, "time_limit": time_limit})
            return replies(messages), {"usage": {"completion_tokens": 100}, "finish_reason": finish(messages),
                                       "reasoning_chars": 0, "reasoning": "", "seconds": 1.0}

        return SimpleNamespace(chat=chat), calls

    @staticmethod
    def text_of(message):
        content = message["content"]
        return content if isinstance(content, str) else " ".join(p.get("text", "") for p in content)

    def test_sandbox_keeps_variables_saves_plots_and_survives_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            figure = Path(tmp) / "beam.png"
            figure.write_bytes(images.number_png(1234))
            sandbox = harnesses.Sandbox([figure], "local", timeout=30)
            try:
                first = sandbox.run("x = 6 * 7\nprint(x)")
                second = sandbox.run("print(x + 1)\nimport matplotlib.pyplot as plt\nplt.plot([0, 1], [0, x])")
                drawn = sandbox.run("ax = show_figure('beam.png')\nax.plot([0, 20], [0, 20])\n"
                                    "plt.savefig('drawn.png')")
                failed = sandbox.run("1 / 0")
                outside = sandbox.path("../../../etc/passwd")
                found = (sandbox.path("drawn.png"), sandbox.path("figures/beam.png"))
                folder = sandbox.folder
            finally:
                sandbox.close()
        self.assertEqual((first["stdout"], second["stdout"]), ("42\n", "43\n"))  # the namespace persists
        self.assertEqual(second["files"], ["plot_1.png"])  # an open figure is saved for the model
        self.assertEqual(drawn["files"], ["drawn.png"])
        self.assertIn("ZeroDivisionError", failed["error"])
        self.assertIsNone(outside)
        self.assertTrue(all(found))
        self.assertFalse(folder.exists())  # the sandbox is deleted with the answer

    def test_an_agent_runs_its_code_and_hands_in_its_figure(self):
        def replies(messages):
            if len(messages) == 2:
                return ("I compute it.\n```python\nx = 6 * 7\nprint(x)\nimport matplotlib.pyplot as plt\n"
                        "plt.plot([0, 1], [0, x])\nplt.savefig('line.png')\n```")
            return "## Final answer\nThe result is $42$.\n[figure: line.png]\n[figure: missing.png]"

        client, calls = self.scripted(replies)
        sandbox = harnesses.Sandbox([], "local", timeout=30)
        session = harnesses.Session(client, "fake/solver", "1.a", None, 1000, 120, sandbox=sandbox)
        try:
            answer = harnesses.agent.respond(session, "answer", [{"role": "system", "content": "Exam."},
                                                                 {"role": "user", "content": "Question?"}])
        finally:
            session.close()
        # the last reply with the final answer, without code, and only the cited files that exist
        self.assertEqual(answer, harnesses.Answer("## Final answer\nThe result is $42$.\n[figure: line.png]\n"
                                                  "[figure: missing.png]", ["line.png"], "answer"))
        self.assertIn("Python sandbox", calls[0]["messages"][0]["content"])
        self.assertIn(harnesses.sandbox.libraries(), calls[0]["messages"][0]["content"])  # what it may import
        feedback = calls[1]["messages"][-1]["content"]  # the output and the image go back to the model
        self.assertEqual(feedback[0]["type"], "image_url")
        self.assertIn("42", feedback[-1]["text"])
        self.assertEqual(calls[1]["max_tokens"], 900)  # one budget for all the requests of one agent
        self.assertIn("missing.png, which your code has not saved", self.text_of(calls[2]["messages"][-1]))  # told once
        self.assertEqual((len(session.trace), len(session.code_runs)), (3, 1))

    def test_the_model_is_told_what_the_image_installs(self):
        sandbox = harnesses.sandbox
        dockerfile = (sandbox.FOLDER / "Dockerfile").read_text()
        self.assertIn(f"FROM python:{sandbox.PYTHON_VERSION}.", dockerfile)  # the version the prompt names
        self.assertIn("pip install --no-cache-dir -r /tmp/requirements.txt", dockerfile)  # and nothing else
        told = sandbox.libraries()
        for name, version in sandbox.packages():
            shown, module = sandbox.IMPORT_NAMES.get(name, (name, name))
            self.assertIn(f"{shown} {version}", told)
            if module != shown:
                self.assertIn(f"(import {module})", told)
        self.assertEqual(dict(sandbox.packages())["opencv-python-headless"].split(".")[0], "4")

    def test_the_model_is_told_the_size_of_each_figure(self):
        with tempfile.TemporaryDirectory() as tmp:
            figure = Path(tmp) / "beam.png"
            figure.write_bytes(images.number_png(1234))
            sandbox = harnesses.Sandbox([figure], "local", timeout=30)
            try:
                width, height = sandbox.sizes["beam.png"]
                sentence = harnesses.agent._figures_sentence(sandbox)
            finally:
                sandbox.close()
        self.assertIn(f"figures/beam.png ({width} × {height} pixels)", sentence)
        self.assertIn('show_figure("beam.png")', sentence)

    def test_a_question_figure_opens_under_its_bare_name_and_a_wrong_name_is_pointed_out(self):
        with tempfile.TemporaryDirectory() as tmp:
            figure = Path(tmp) / "beam.png"
            figure.write_bytes(images.number_png(1234))
            replies = iter([
                ("```python\nfrom PIL import Image\nprint(Image.open('beam.png').size)\n"
                 "print(open('/mnt/data/beam.png', 'rb') if False else 'skipped')\n```"),
                "```python\nimport shutil\nshutil.copy('beam.png', 'copy.png')\n```",
                "## Final answer\nThe beam.\n[figure: beam.png]\n[figure: copy.png]", "## Final answer\nThe beam."])
            client, calls = self.scripted(lambda messages: next(replies))
            session = harnesses.Session(client, "fake/solver", "1.a", None, 10000, 600,
                                        sandbox=harnesses.Sandbox([figure], "local", timeout=30))
            try:
                answer = harnesses.agent.respond(session, "answer", [{"role": "system", "content": "Exam."},
                                                                     {"role": "user", "content": "Question?"}])
                saved = session.sandbox.saved()
            finally:
                session.close()
        self.assertEqual(session.code_runs[0]["error"], "")  # the bare name opens
        feedback = self.text_of(calls[1]["messages"][-1])
        self.assertIn("Note: /mnt/data/beam.png does not exist in the sandbox. The question's figures are "
                      "figures/beam.png.", feedback)
        self.assertEqual((saved, answer.figures), ([], []))  # copies of the question's figure are not the answer's
        self.assertIn("cites beam.png, copy.png, which your code has not saved",
                      self.text_of(calls[3]["messages"][-1]))
        self.assertTrue(session.trace[0]["started"] <= session.trace[0]["ended"])  # when each request was made

    def test_code_next_to_the_final_answer_is_run_first_and_only_one_block_per_reply(self):
        def replies(messages):
            if len(messages) == 2:
                return "```python\nprint('first')\n```\n```python\nprint('second')\n```"
            return ("## Final answer\nSee the plot.\n[figure: p.png]\n```python\nimport matplotlib.pyplot as plt\n"
                    "plt.plot([0, 1], [1, 0])\nplt.savefig('p.png')\n```")

        client, calls = self.scripted(replies)
        session = harnesses.Session(client, "fake/solver", "1.a", None, 10000, 600,
                                    sandbox=harnesses.Sandbox([], "local", timeout=30))
        try:
            answer = harnesses.agent.respond(session, "answer", [{"role": "system", "content": "Exam."},
                                                                 {"role": "user", "content": "Question?"}])
        finally:
            session.close()
        self.assertEqual([run["stdout"] for run in session.code_runs], ["first\n", ""])  # one block per reply
        self.assertIn("Only the first of your 2 code blocks was run", self.text_of(calls[1]["messages"][-1]))
        self.assertEqual(answer.figures, ["p.png"])  # the code beside the final answer made the figure it cites
        self.assertNotIn("```", answer.text)  # no code reaches the grader
        self.assertEqual(answer.text, "## Final answer\nSee the plot.\n[figure: p.png]")

    def test_a_reply_ends_after_its_first_code_block_unless_it_is_final(self):
        end = harnesses.agent.end_of_round
        block = "```python\nprint(1)\n```"
        self.assertEqual(end("Work.\n" + block + "\n```text\n1\n```"), len("Work.\n" + block))
        self.assertIsNone(end("Work.\n```python\nprint(1)\n"))  # not closed yet
        self.assertIsNone(end("## Final answer\nQ = 2.\n" + block))  # a final reply's code makes its figures
        self.assertEqual(end(block + "\n## Final answer\nQ = 2."), len(block))  # the code comes first
        self.assertIsNone(end("<think>try " + block))  # code in reasoning does not count
        self.assertEqual(end("<think>try " + block + "</think>Now " + block), len("<think>try " + block
                                                                                  + "</think>Now " + block))

    def test_a_reply_ended_after_its_code_counts_against_the_budget(self):
        def chat(model, messages, task, meta=None, max_tokens=0, time_limit=None, **kwargs):
            return "x" * 300, {"usage": {}, "finish_reason": "stop", "reasoning": "y" * 300, "seconds": 1.0,
                               "stopped": True}

        session = harnesses.Session(SimpleNamespace(chat=chat), "fake/solver", "1.a", None, 1000, 600)
        session.chat([{"role": "user", "content": "Question?"}])
        self.assertEqual(session.used["answer"][0], 200)
        self.assertTrue(session.trace[0]["stopped"])

    def test_every_code_block_of_a_final_reply_runs(self):
        reply = ("## Final answer\nThe two plots.\n[figure: a.png]\n[figure: b.png]\n"
                 "```python\nimport matplotlib.pyplot as plt\nplt.plot([0, 1])\nplt.savefig('a.png')\n```\n"
                 "```python\nplt.figure()\nplt.plot([1, 0])\nplt.savefig('b.png')\n```")
        client, calls = self.scripted(lambda messages: reply)
        session = harnesses.Session(client, "fake/solver", "1.a", None, 10000, 600,
                                    sandbox=harnesses.Sandbox([], "local", timeout=30))
        try:
            answer = harnesses.agent.respond(session, "answer", [{"role": "system", "content": "Exam."},
                                                                 {"role": "user", "content": "Question?"}])
        finally:
            session.close()
        self.assertEqual((len(calls), len(session.code_runs)), (1, 2))  # both blocks ran, no further request
        self.assertEqual(answer.figures, ["a.png", "b.png"])
        self.assertIn("This question has no figures.", calls[0]["messages"][0]["content"])

    def test_an_agent_whose_budget_is_spent_hands_in_its_work_in_a_closing_request(self):
        given = []

        def chat(model, messages, task, meta=None, max_tokens=0, time_limit=None, **kwargs):
            given.append({"max_tokens": max_tokens, "time_limit": time_limit, **kwargs, "messages": messages})
            if len(given) == 1:
                return ("```python\nimport matplotlib.pyplot as plt\nplt.plot([0, 1])\nplt.savefig('line.png')\n```",
                        {"usage": {"completion_tokens": 120}, "finish_reason": "stop", "reasoning_chars": 0,
                         "reasoning": "", "seconds": 1.0})
            return ("## Final answer\nThe line rises.\n[figure: line.png]\n```python\nprint('not run')\n```",
                    {"usage": {"completion_tokens": 30}, "finish_reason": "stop", "reasoning_chars": 0,
                     "reasoning": "", "seconds": 1.0})

        session = harnesses.Session(SimpleNamespace(chat=chat), "fake/solver", "1.a", None, 120, 600,
                                    sandbox=harnesses.Sandbox([], "local", timeout=30))
        try:
            answer = harnesses.agent.respond(session, "answer", [{"role": "system", "content": "Exam."},
                                                                 {"role": "user", "content": "Question?"}])
        finally:
            session.close()
        closing = given[1]  # the 120 tokens were spent by the first round
        self.assertEqual((closing["max_tokens"], closing["time_limit"]), harnesses.agent.CLOSING)
        self.assertIs(closing["thinking"], False)
        self.assertIn("Your code saved line.png", self.text_of(closing["messages"][-1]))
        self.assertEqual(len(session.code_runs), 1)  # the code of the closing reply is not run
        self.assertEqual((answer.text, answer.figures), ("## Final answer\nThe line rises.\n[figure: line.png]",
                                                         ["line.png"]))
        self.assertEqual(session.used["answer"][0], 150)  # the closing request is counted with the agent

    def test_a_reply_of_only_code_at_the_end_gets_a_closing_request(self):
        replies = iter(["## Final answer\n```python\nprint(1)\n```", "## Final answer\nThe result is 1."])
        client, calls = self.scripted(lambda messages: next(replies))
        session = harnesses.Session(client, "fake/solver", "1.a", None, 10000, 600,
                                    sandbox=harnesses.Sandbox([], "local", timeout=30))
        try:
            answer = harnesses.agent.respond(session, "answer", [{"role": "system", "content": "Exam."},
                                                                 {"role": "user", "content": "Question?"}])
        finally:
            session.close()
        self.assertIn("Your code saved no figures.", self.text_of(calls[1]["messages"][-1]))
        self.assertEqual(calls[1]["messages"][-2]["role"], "assistant")  # roles still alternate
        self.assertEqual(answer.text, "## Final answer\nThe result is 1.")  # the closing reply alone

    def test_a_failed_closing_request_leaves_what_the_agent_wrote(self):
        def chat(model, messages, task, meta=None, max_tokens=0, **kwargs):
            if kwargs.get("thinking") is False:
                raise llm.IncompleteReply("the server stopped")
            return "I start.\n```python\nprint(1)\n```", {"usage": {}, "finish_reason": "length",
                                                              "reasoning_chars": 0, "reasoning": "", "seconds": 1.0}

        session = harnesses.Session(SimpleNamespace(chat=chat), "fake/solver", "1.a", None, 1000, 600,
                                    sandbox=harnesses.Sandbox([], "local", timeout=30))
        try:
            answer = harnesses.agent.respond(session, "answer", [{"role": "system", "content": "Exam."},
                                                                 {"role": "user", "content": "Question?"}])
        finally:
            session.close()
        self.assertEqual(answer.text, "I start.")
        self.assertEqual((session.trace[-1]["reply"], session.trace[-1]["error"]),
                         ("", "IncompleteReply: the server stopped"))  # the failure is kept

    def test_an_empty_reply_gets_a_closing_request(self):
        replies = iter(["I start.\n```python\nprint(1)\n```", "", "## Final answer\nThe result is 1."])
        client, calls = self.scripted(lambda messages: next(replies))
        session = harnesses.Session(client, "fake/solver", "1.a", None, 10000, 600,
                                    sandbox=harnesses.Sandbox([], "local", timeout=30))
        try:
            answer = harnesses.agent.respond(session, "answer", [{"role": "system", "content": "Exam."},
                                                                 {"role": "user", "content": "Question?"}])
        finally:
            session.close()
        self.assertIn("Stop working now", self.text_of(calls[2]["messages"][-1]))  # the closing request
        self.assertEqual(answer.text, "## Final answer\nThe result is 1.")

    def test_code_in_another_form_gets_one_reminder(self):
        replies = iter(["<calculation>\nprint(1)\n</calculation>\nRun needed.", "```python\nprint(1)\n```",
                        "Q is 1, as computed.", "Still Q = 1."])
        client, calls = self.scripted(lambda messages: next(replies))
        session = harnesses.Session(client, "fake/solver", "1.a", None, 10000, 600,
                                    sandbox=harnesses.Sandbox([], "local", timeout=30))
        try:
            answer = harnesses.agent.respond(session, "answer", [{"role": "system", "content": "Exam."},
                                                                 {"role": "user", "content": "Question?"}])
        finally:
            session.close()
        self.assertEqual(self.text_of(calls[1]["messages"][-1]), prompts.NO_CODE_NOTE)
        self.assertEqual((len(calls), len(session.code_runs)), (3, 1))  # reminded once only: the third reply ends it
        self.assertIn("Q is 1, as computed.", answer.text)

    def test_a_plain_first_reply_is_the_answer(self):
        client, calls = self.scripted(lambda messages: "Q = 1, since the pipe is short.")
        session = harnesses.Session(client, "fake/solver", "1.a", None, 10000, 600,
                                    sandbox=harnesses.Sandbox([], "local", timeout=30))
        try:
            answer = harnesses.agent.respond(session, "answer", [{"role": "system", "content": "Exam."},
                                                                 {"role": "user", "content": "Question?"}])
        finally:
            session.close()
        self.assertEqual((len(calls), answer.text), (1, "Q = 1, since the pipe is short."))

    def test_a_reply_that_degenerates_is_cut_and_closed(self):
        work = "".join(f"The energy line falls by {n * 0.3:.1f} m at bend {n}, from friction loss {n}. " for n in range(20))
        salad = "de L l la L l l " * 200
        replies = iter([work + salad, "## Final answer\nThe energy line falls."])
        client, calls = self.scripted(lambda messages: next(replies))
        session = harnesses.Session(client, "fake/solver", "1.a", None, 10000, 600,
                                    sandbox=harnesses.Sandbox([], "local", timeout=30))
        try:
            answer = harnesses.agent.respond(session, "answer", [{"role": "system", "content": "Exam."},
                                                                 {"role": "user", "content": "Question?"}])
        finally:
            session.close()
        self.assertTrue(session.trace[0]["degenerate"])
        kept = calls[1]["messages"][-2]["content"]  # what the closing request shows of the first reply
        self.assertTrue(kept.startswith("The energy line falls") and len(kept) < len(work) + 800)
        self.assertEqual(answer.text, "## Final answer\nThe energy line falls.")

    def test_a_reply_stopped_at_its_repetition_gets_a_closing_request(self):
        work = "".join(f"Loss {n}: {n * 0.7:.1f} m from bend {n}. " for n in range(40))
        degenerated = work + "```python\n# so Q is 0.54\n" + "la l'sL} " * 300

        def chat(model, messages, task, meta=None, stop=None, **kwargs):
            reply = degenerated if len(messages) == 2 else "## Final answer\nQ = 0.54 m^3/s."
            keep = stop(reply) if stop else None
            return reply[:keep], {"usage": {}, "finish_reason": "stop", "reasoning_chars": 0, "reasoning": "",
                                  "seconds": 1.0, **({"stopped": True} if keep is not None else {})}

        session = harnesses.Session(SimpleNamespace(chat=chat), "fake/solver", "1.a", None, 10000, 600,
                                    sandbox=harnesses.Sandbox([], "local", timeout=30))
        try:
            answer = harnesses.agent.respond(session, "answer", [{"role": "system", "content": "Exam."},
                                                                 {"role": "user", "content": "Question?"}])
        finally:
            session.close()
        self.assertTrue(session.trace[0]["degenerate"])
        self.assertNotIn("la l'sL}", session.trace[1]["messages"][-2]["content"])  # none of the repetition is left
        self.assertEqual(answer.text, "## Final answer\nQ = 0.54 m^3/s.")

    def test_an_unclosed_code_block_is_not_handed_in(self):
        answer = harnesses.agent.final_answer(harnesses.Session(None, "m", "1.a", None, 1, 1), [
            "Q = 0.54 m^3/s, from the energy equation.\n```python\nimport numpy as np\n# check"], "answer")
        self.assertEqual(answer.text, "Q = 0.54 m^3/s, from the energy equation.")

    def test_repetition_is_found_but_not_in_normal_text(self):
        start = harnesses.agent.repetition_start
        steps = "".join(f"Segment {n}: $h_{{f,{n}}} = \\lambda_{n} \\cdot {n * 1.5:.1f}$ m. " for n in range(300))
        self.assertIsNone(start(steps))
        looped = "Start. " + "la l de L " * 300
        self.assertLessEqual(start(looped), len("Start. ") + 10 * 60)

    def test_correct_hands_in_the_corrected_answer_or_else_the_proposal(self):
        for corrector, expected in (("The answer is 42.", ("The answer is 42.", "corrector")),
                                    ("", ("The answer is 41.", "proposer"))):
            client, calls = self.scripted(lambda messages, c=corrector: c if "<candidate>" in self.text_of(
                messages[-1]) else "The answer is 41.")
            session = harnesses.Session(client, "fake/solver", "1.a", None, 1000, 120)
            question = synthetic_items()[0]["question"]
            answer = harnesses.Correct().answer("1.a", question, [], session)
            self.assertEqual((answer.text, answer.by), expected)
            self.assertIn("The answer is 41.", self.text_of(calls[1]["messages"][-1]))
            self.assertEqual([call["max_tokens"] for call in calls], [1000, 1000])  # each agent has a full budget
            self.assertEqual([request["agent"] for request in session.trace], ["proposer", "corrector"])

    def test_correct_hands_in_the_proposal_when_the_correction_is_cut_off_or_degenerate(self):
        looped = "The answer is 42 because " + "of the process.**** " * 400
        for corrector, finish in (("The answer is 4", "time"), (looped, "stop")):
            def corrected(messages):
                return "<candidate>" in self.text_of(messages[-1])
            client, _ = self.scripted(lambda messages, c=corrector: c if corrected(messages) else "The answer is 41.",
                                      lambda messages, f=finish: f if corrected(messages) else "stop")
            session = harnesses.Session(client, "fake/solver", "1.a", None, 1000, 120)
            answer = harnesses.Correct().answer("1.a", synthetic_items()[0]["question"], [], session)
            self.assertEqual((answer.text, answer.by), ("The answer is 41.", "proposer"))

    def test_correct_hands_in_a_cut_off_correction_rather_than_an_empty_proposal(self):
        # the proposer is cut off before it writes anything, the corrector while it writes
        client, _ = self.scripted(lambda messages: "The answer is 4" if "<candidate>" in self.text_of(messages[-1])
                                  else "", lambda messages: "time")
        session = harnesses.Session(client, "fake/solver", "1.a", None, 1000, 120)
        answer = harnesses.Correct().answer("1.a", synthetic_items()[0]["question"], [], session)
        self.assertEqual((answer.text, answer.by), ("The answer is 4", "corrector"))  # graded on what it wrote

    def test_reviewer_reads_a_degenerate_or_unfinished_candidate_trimmed_and_marked(self):
        steps = "".join(f"Segment {n}: $h_{{f,{n}}} = \\lambda_{n} \\cdot {n * 1.5:.1f}$ m. " for n in range(60))
        looped = steps + "of the process.**** " * 400
        for proposal, finish, note in ((looped, "stop", "degenerated into repeating itself"),
                                       ("The answer is 4", "time", "cut off here at the time limit")):
            client, calls = self.scripted(
                lambda messages, p=proposal: "Fixed." if "<candidate>" in self.text_of(messages[-1]) else p,
                lambda messages, f=finish: "stop" if "<candidate>" in self.text_of(messages[-1]) else f)
            session = harnesses.Session(client, "fake/solver", "1.a", None, 1000, 120)
            answer = harnesses.Correct().answer("1.a", synthetic_items()[0]["question"], [], session)
            request = self.text_of(calls[1]["messages"][-1])
            self.assertIn(note, request)
            self.assertLess(request.count("of the process."), 60)  # the repetition is left out
            self.assertEqual((answer.text, answer.by), ("Fixed.", "corrector"))

    def test_judge_falls_back_to_the_first_usable_answer_when_its_own_degenerates(self):
        looped = "Judged: " + "la l de L " * 300
        answers = iter(["", looped, "Third."])
        client, _ = self.scripted(lambda messages, a=answers: looped if "<candidate>" in self.text_of(
            messages[-1]) else next(a))
        session = harnesses.Session(client, "fake/solver", "1.a", None, 1000, 120)
        answer = harnesses.Judge().answer("1.a", synthetic_items()[0]["question"], [], session)
        self.assertEqual((answer.text, answer.by), ("Third.", "answerer 3"))

    def test_judge_sees_every_answer_and_falls_back_to_the_first_written_one(self):
        for judge, expected in (("Judged: 42.", ("Judged: 42.", "judge")), ("", ("Second.", "answerer 2"))):
            answers = iter(["", "Second.", "Third."])
            client, calls = self.scripted(lambda messages, j=judge, a=answers: j if "<candidate>" in self.text_of(
                messages[-1]) else next(a))
            session = harnesses.Session(client, "fake/solver", "1.a", None, 1000, 120)
            answer = harnesses.Judge().answer("1.a", synthetic_items()[0]["question"], [], session)
            self.assertEqual((answer.text, answer.by), expected)
            request = self.text_of(calls[3]["messages"][-1])
            self.assertIn("3 candidate answers", request)
            self.assertIn("Candidate 1:\n<candidate>\n(empty", request)
            self.assertTrue(all(text in request for text in ("Second.", "Third.")))
            self.assertEqual(len(session.trace), 4)

    def test_judge_hands_in_its_cut_off_answer_when_no_answer_has_text(self):
        # the three answerers are cut off before they write anything, the judge while it writes
        client, _ = self.scripted(lambda messages: "Judged: 4" if "<candidate>" in self.text_of(messages[-1]) else "",
                                  lambda messages: "time")
        session = harnesses.Session(client, "fake/solver", "1.a", None, 1000, 120)
        answer = harnesses.Judge().answer("1.a", synthetic_items()[0]["question"], [], session)
        self.assertEqual((answer.text, answer.by), ("Judged: 4", "judge"))  # graded on what it wrote

    def test_figures_an_answer_hands_in_reach_the_grader_and_its_fingerprint(self):
        graded = []

        def chat(self_, model, messages, task, meta=None, **kwargs):
            if task == "grade":
                graded.append(messages)
                return llm._fake_reply(model, task, meta or {}), reply_info()
            last = Harnesses.text_of(messages[-1])
            reply = ("## Final answer\nThe beam carries 42 kN.\n[figure: moment.png]" if "Images saved" in last
                     or "<candidate>" in last else
                     "```python\nimport matplotlib.pyplot as plt\nplt.plot([0, 1], [0, 1])\n"
                     "plt.savefig('moment.png')\n```")
            return reply, reply_info()

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pipeline.LLM, "chat", chat):
            results = Path(tmp) / "results"
            solved = self.run_pipeline(results, "solve", str(SYNTHETIC), "--models", "fake/solver", "--items",
                                       str(self.one_item(tmp)), "--harness", "correct", "--sandbox",
                                       "--sandbox-backend", "local")
            folder = results / EXAM_ID / "answers" / "fake_solver~correct+sandbox" / "run1"
            answer = json.loads((folder / "1.a.json").read_text())
            blind = self.run_pipeline(results, "grade", str(SYNTHETIC), "--model", "fake/grader")
            self.run_pipeline(results, "grade", str(SYNTHETIC), "--model", "fake/grader", "--images")
            self.run_pipeline(results, "report", str(SYNTHETIC), "--harness", "correct", "--sandbox")
            report = results / "_reports" / f"{EXAM_ID}~correct+sandbox"
            fresh = Reports.read_csv(report / "items.csv")
            (folder / answer["figures"][0]).write_bytes(images.number_png(7))  # the figure changes after grading
            self.run_pipeline(results, "report", str(SYNTHETIC), "--harness", "correct", "--sandbox")
            changed = Reports.read_csv(report / "items.csv")
        self.assertIn("not isolated", solved)
        self.assertEqual((answer["harness"], answer["submitted_by"]), ("correct+sandbox", "corrector"))
        self.assertEqual(answer["figures"], ["1.a.figures/moment.png"])
        self.assertEqual(set(answer["agents"]), {"proposer", "corrector"})
        self.assertEqual([run["agent"] for run in answer["code_runs"]], ["proposer"])  # the corrector wrote at once
        self.assertIn("1 answer(s) hand in figures and were left out", blind)
        note = graded[0][1]["content"][-1]["text"]
        self.assertIn("1 figure(s) of the answer (moment.png)", note)
        self.assertEqual(sum(part["type"] == "image_url" for part in graded[0][1]["content"]), 1)
        self.assertEqual([row["stale"] for row in fresh], [""])
        self.assertEqual([row["stale"] for row in changed], ["answer"])

    @staticmethod
    def one_item(tmp):
        path = Path(tmp) / "items.txt"
        path.write_text(f"{EXAM_ID}/1.a\n")
        return path


class Continuations(PipelineTest):
    """The continuation (harness 1): a request cut off at the time limit is continued in a new request handed the
    model's reasoning so far, with the budget of a bare answer, and a rerun resumes after a failed request."""

    @staticmethod
    def slow():
        """A stand-in for LLM.chat that answers as the fake backend does (fake/slow is cut off at the time limit until
        it is handed its reasoning) and records what each request was given."""
        calls = []

        def chat(self_, model, messages, task, meta=None, **kwargs):
            calls.append({"messages": messages, **kwargs})
            return llm._fake_chat(model, messages, task, meta or {})

        return calls, chat

    @staticmethod
    def question():
        return [{"role": "system", "content": "Exam."}, {"role": "user", "content": "Question?"}]

    def test_a_cut_off_answer_is_continued_with_the_request_of_harness_1(self):
        calls, chat = self.slow()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pipeline.LLM, "chat", chat):
            exam, results = exam_with_figures(tmp), Path(tmp) / "results"
            output = self.run_pipeline(results, "solve", str(exam), "--models", "fake/slow", "--images",
                                       "--max-tokens", "48000", "--time-limit", "590", "--continuations", "1")
            folder = results / EXAM_ID / "answers" / "fake_slow~bare+continue-images" / "run1"
            answer = json.loads((folder / "1.a.json").read_text())
            left = sorted(path.name for path in folder.glob("*.partial.json"))
            figure = images.file_url(exam / "figures" / "1_fig1.png")
            item = next(i for i in synthetic_items(exam) if i["item_id"] == "1.a")
        first, second = calls[0], calls[1]
        handover = prompts.continue_text("Scratch work on item 1.a, not finished.", "", "conclude")
        text = prompts.figures_note(1) + prompts.solve_user("1.a", item["question"])
        # as in harness 1: the question with its figures again, the handover added to its text
        self.assertEqual(second["messages"], [first["messages"][0],
                                              {"role": "user", "content": prompts.with_figures(text + handover,
                                                                                               [figure])}])
        self.assertEqual((second["max_tokens"], second["time_limit"], second["thinking"]), (48000, 590, False))
        self.assertNotIn("thinking", first)  # the first request is the bare one
        self.assertEqual((answer["answer"], answer["finish_reason"], answer["first_finish_reason"]),
                         ("Synthetic answer by fake/slow to item 1.a.", "stop", "time"))
        self.assertEqual((answer["harness"], answer["harness_version"], answer["requests"]),
                         ("bare+continue", f"bare 1, continue 1 (prompt {prompts.CONTINUE_PROMPT_VERSION})", 2))
        self.assertEqual([request.get("continuation") for request in answer["trace"]], [None, 1])
        self.assertEqual(left, [])  # the partial files are removed once the answers are saved
        self.assertIn("2 requests", output)

    def test_only_a_request_cut_off_at_the_time_limit_is_continued(self):
        for finish, requests in (("stop", 1), ("length", 1), ("time", 2)):
            client, calls = Harnesses.scripted(lambda messages: "Some work.", lambda messages, f=finish: f)
            session = harnesses.Session(client, "fake/solver", "1.a", None, 1000, 600,
                                        continuation=harnesses.Continuation())
            harnesses.agent.respond(session, "answer", self.question())
            self.assertEqual(len(calls), requests, finish)  # cut off again, the one continuation is not repeated

    def test_think_goes_on_reasoning_and_each_continuation_hands_over_the_one_before(self):
        given = []

        def chat(model, messages, task, meta=None, max_tokens=0, time_limit=None, **kwargs):
            given.append({"messages": messages, **kwargs})
            number = len(given)
            return f"Begun {number}.", {"usage": {}, "finish_reason": "time", "reasoning_chars": 9,
                                        "reasoning": f"thought {number}", "seconds": 600.0}

        session = harnesses.Session(SimpleNamespace(chat=chat), "fake/solver", "1.a", None, 1000, 600,
                                    continuation=harnesses.Continuation(2, "think"))
        answer = harnesses.agent.respond(session, "answer", self.question())
        last = Harnesses.text_of(given[2]["messages"][-1])
        self.assertEqual([call.get("thinking") for call in given], [None, True, True])
        self.assertIn("<previous_reasoning>\nthought 2\n</previous_reasoning>", last)
        self.assertIn("<previous_answer>\nBegun 2.\n</previous_answer>", last)
        self.assertNotIn("thought 1", last)  # each continuation starts again from the question
        self.assertTrue(last.endswith(prompts.CONTINUE_ENDINGS["think"]))
        self.assertEqual(answer.text, "Begun 3.")  # the last reply, cut off again, is handed in as written
        self.assertEqual(session.used["answer"][1], 1800.0)  # each continuation came on top of the agent's budget

    def test_each_setting_of_the_continuation_has_a_name_of_its_own(self):
        names = [harnesses.harness("bare", ["concise"], continuation=harnesses.Continuation(count, mode)).name
                 for count, mode in ((1, "conclude"), (2, "conclude"), (1, "think"), (2, "think"))]
        self.assertEqual(names, ["bare+continue+concise", "bare+continue2+concise", "bare+continue-think+concise",
                                 "bare+continue2-think+concise"])
        self.assertEqual(harnesses.harness("correct", [], "local", continuation=harnesses.Continuation()).name,
                         "correct+sandbox+continue")
        for wrong in ((0, "conclude"), (1, "later")):
            with self.assertRaises(ValueError):
                harnesses.Continuation(*wrong)

    def test_a_corrector_cut_off_at_the_time_limit_is_continued_and_hands_in_its_answer(self):
        def text(messages):
            return " ".join(Harnesses.text_of(message) for message in messages)

        def reply(messages):
            if "<previous_reasoning>" in text(messages):
                return "Corrected answer."
            return "" if "<candidate>" in text(messages) else "Proposal."

        def finish(messages):
            return "time" if "<candidate>" in text(messages) and "<previous_reasoning>" not in text(messages) else "stop"

        client, _ = Harnesses.scripted(reply, finish)
        session = harnesses.Session(client, "fake/solver", "1.a", None, 1000, 600,
                                    continuation=harnesses.Continuation())
        answer = harnesses.Correct().answer("1.a", synthetic_items()[0]["question"], [], session)
        self.assertEqual((answer.text, answer.by), ("Corrected answer.", "corrector"))  # not the proposal
        self.assertEqual([(request["agent"], request.get("continuation")) for request in session.trace],
                         [("proposer", None), ("corrector", None), ("corrector", 1)])

    def test_the_sandbox_closing_request_takes_the_reasoning_and_the_budget_of_a_bare_answer(self):
        given = []

        def chat(model, messages, task, meta=None, max_tokens=0, time_limit=None, **kwargs):
            given.append({"messages": messages, "max_tokens": max_tokens, "time_limit": time_limit, **kwargs})
            if len(given) == 1:
                return "", {"usage": {}, "finish_reason": "time", "reasoning_chars": 15,
                            "reasoning": "long derivation", "seconds": 600.0}
            return "## Final answer\nN = 120 kN.", {"usage": {"completion_tokens": 40}, "finish_reason": "stop",
                                                    "reasoning_chars": 0, "reasoning": "", "seconds": 30.0}

        session = harnesses.Session(SimpleNamespace(chat=chat), "fake/solver", "1.a", None, 10000, 600,
                                    sandbox=harnesses.Sandbox([], "local", timeout=30),
                                    continuation=harnesses.Continuation())
        try:
            answer = harnesses.agent.respond(session, "answer", self.question())
        finally:
            session.close()
        closing = given[1]
        request = Harnesses.text_of(closing["messages"][-1])
        self.assertEqual((closing["max_tokens"], closing["time_limit"], closing["thinking"]), (10000, 600, False))
        self.assertIn("<previous_reasoning>\nlong derivation\n</previous_reasoning>", request)
        self.assertIn("Stop working now and hand in your answer", request)
        self.assertEqual(answer.text, "## Final answer\nN = 120 kN.")
        self.assertEqual(session.trace[-1]["continuation"], 1)

    def resumed(self, *second_run):
        """Two runs of fake/slow with one continuation on the invented exam, the continuations of the first failing;
        returns the requests sent (item, whether it was a continuation), the partial files left after the first run,
        the output of the second and the answer to 1.a."""
        sent, fail = [], [True]

        def chat(self_, model, messages, task, meta=None, **kwargs):
            continued = any("<previous_reasoning>" in Harnesses.text_of(message) for message in messages)
            sent.append((meta["item_id"], continued))
            if continued and fail[0]:
                raise llm.IncompleteReply("the server ended the stream")
            return llm._fake_chat(model, messages, task, meta or {})

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pipeline.LLM, "chat", chat):
            results = Path(tmp) / "results"
            args = ("solve", str(SYNTHETIC), "--models", "fake/slow", "--time-limit", "590", "--continuations", "1")
            first = self.run_pipeline(results, *args)
            folder = results / EXAM_ID / "answers" / "fake_slow~bare+continue" / "run1"
            waiting = len(list(folder.glob("*.partial.json")))
            fail[0] = False
            second = self.run_pipeline(results, *(second_run or args))
            answer = json.loads((folder / "1.a.json").read_text())
            left = len(list(folder.glob("*.partial.json")))
        self.assertIn("0 answered, 0 already there, 3 failed", first)
        self.assertIn("3 answered", second)
        self.assertEqual((waiting, left), (3, 0))
        return sent, answer, second

    def test_a_failed_continuation_is_resumed_without_sending_the_first_request_again(self):
        sent, answer, output = self.resumed()
        self.assertEqual(sum(not continued for _, continued in sent), 3)  # each first request was sent once
        self.assertEqual([request.get("replayed") for request in answer["trace"]], [True, None])
        self.assertEqual(answer["first_finish_reason"], "time")
        self.assertIn("2 requests (1 from an earlier attempt)", output)

    def test_a_partial_file_from_other_settings_is_not_used(self):
        sent, answer, _ = self.resumed("solve", str(SYNTHETIC), "--models", "fake/slow", "--time-limit", "300",
                                       "--continuations", "1")
        self.assertEqual(sum(not continued for _, continued in sent), 6)  # asked again with the new limit
        self.assertNotIn("replayed", json.dumps(answer["trace"]))

    def test_solve_can_answer_a_single_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            results = Path(tmp) / "results"
            self.run_pipeline(results, "solve", str(SYNTHETIC), "--models", "fake/solver", "--run", "2")
            answers = results / EXAM_ID / "answers" / "fake_solver"
            runs = sorted(path.name for path in answers.iterdir())
            answer = json.loads((answers / "run2" / "1.a.json").read_text())
        self.assertEqual(runs, ["run2"])
        self.assertEqual((answer["run"], answer["harness"], answer["first_finish_reason"]), (2, "bare", "stop"))

    def test_report_holds_the_continued_answers(self):
        with tempfile.TemporaryDirectory() as tmp:
            results = Path(tmp) / "results"
            self.run_pipeline(results, "solve", str(SYNTHETIC), "--models", "fake/slow", "--continuations", "1")
            self.run_pipeline(results, "grade", str(SYNTHETIC), "--model", "fake/grader")
            self.run_pipeline(results, "report", str(SYNTHETIC), "--continuations", "1")
            report = results / "_reports" / (EXAM_ID + "~bare+continue")
            selection = json.loads((report / "selection.json").read_text())
            summary = Reports.read_csv(report / "summary.csv")
        self.assertEqual(selection["harness"], "bare+continue")
        self.assertEqual([(row["solver_model"], row["answers"]) for row in summary], [("fake/slow", "3/3")])


class GraderPanel(PipelineTest):
    """graders.py and analysis.py --grader: several graders of the same answers."""

    COLUMNS = ("grader_model", "grader_images", "solver_model", "solver_images", "run", "exam_id", "item_id",
               "problem", "answer_type", "figures", "question_figures", "solution_figures", "points", "max_points",
               "max_tokens", "finish_reason", "answer_chars", "flag_for_review", "stale", "grade_attempts",
               "grade_seconds", "grade_tokens")

    def handmade_report(self, tmp, grades):
        """A report folder whose items.csv holds the grades, each a dict with grader, item and points, and where they
        differ from the defaults: solver, max, chars (the answer's length) and images (whether the grader saw the
        figures)."""
        folder = Path(tmp) / "report"
        folder.mkdir()
        with (folder / "items.csv").open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=self.COLUMNS)
            writer.writeheader()
            for grade in grades:
                chars = grade.get("chars", 50)
                writer.writerow({"grader_model": grade["grader"], "grader_images": grade.get("images", False),
                                 "solver_model": grade.get("solver", "x/solver"), "solver_images": True, "run": 1,
                                 "exam_id": "exam", "item_id": grade["item"], "problem": grade["item"],
                                 "answer_type": "derivation", "figures": 0, "question_figures": 0,
                                 "solution_figures": 0, "points": grade["points"], "max_points": grade.get("max", 2),
                                 "max_tokens": 48000, "finish_reason": "stop", "answer_chars": chars,
                                 "flag_for_review": False, "stale": "", "grade_attempts": 1 if chars else 0,
                                 "grade_seconds": 5, "grade_tokens": 100})
        return folder

    def test_alpha_matches_krippendorffs_example(self):
        # Krippendorff (2011), "Computing Krippendorff's alpha-reliability": four coders, twelve units, some missing
        units = [[1, 1, 1], [2, 2, 3, 2], [3, 3, 3, 3], [3, 3, 3, 3], [2, 2, 2, 2], [1, 2, 3, 4], [4, 4, 4, 4],
                 [1, 1, 2, 1], [2, 2, 2, 2], [5, 5, 5], [1, 1], [3]]
        self.assertAlmostEqual(graders.krippendorff(units), 0.849, places=3)
        self.assertEqual(graders.krippendorff([[1, 1], [2, 2], [3, 3]]), 1.0)

    def test_a_strict_and_a_lenient_grader(self):
        grades = [{"grader": grader, "item": item, "points": points, "max": top, "chars": chars}
                  for grader, item, points, top, chars in
                  [("p/strict", "1", 2, 4, 50), ("p/strict", "2", 1, 2, 30), ("p/strict", "3", 0, 2, 0),
                   ("q/lenient", "1", 4, 4, 50), ("q/lenient", "2", 1, 2, 30), ("q/lenient", "3", 0, 2, 0)]]
        with tempfile.TemporaryDirectory() as tmp:
            report = self.handmade_report(tmp, grades)
            with redirect_stdout(StringIO()):
                graders.main([str(report)])
            agreement = Reports.read_csv(report / "graders" / "agreement.csv")
            disputed = Reports.read_csv(report / "graders" / "disagreements.csv")
            costs = {row["grader"]: row for row in Reports.read_csv(report / "graders" / "costs.csv")}
        row = next(r for r in agreement if r["parts"] == "all")
        # the empty answer to 3 is left out; on 1 they are 2 of 4 points apart, on 2 they agree
        self.assertEqual((row["grader A"], row["grader B"], row["answers"]), ("lenient", "strict", "2"))
        self.assertEqual((row["mean difference, points"], row["mean difference, % of the part"],
                          row["A minus B, % of the part"], row["same points, %"]), ("1.0", "25.0", "25.0", "50.0"))
        # shares 0.5 and 1 on 1: a standard deviation of 0.25 and a spread of 0.5
        self.assertEqual([(r["item_id"], r["panel SD, % of the part"], r["panel spread, % of the part"])
                          for r in disputed], [("1", "25.0", "50.0"), ("2", "0.0", "0.0")])
        strict = costs["strict"]
        self.assertEqual((strict["graded with a request"], strict["empty answers, graded 0 without a request"],
                          strict["not graded"]), ("2", "1", "0"))

    def test_own_family_is_compared_on_the_same_part(self):
        # two outside graders give every answer half the points; the DeepSeek grader gives its own family's answers
        # full marks and Gemma's half, so it leans +50 on its own family's answers and 0 on the others'
        grades = [{"grader": f"g/{name}-grader", "solver": f"s/{solver}-solver", "item": item, "points": points}
                  for item in ("1", "2") for solver in ("deepseek", "gemma")
                  for name, points in (("kimi", 1), ("qwen", 1), ("deepseek", 2 if solver == "deepseek" else 1))]
        grades += [{"grader": "g/kimi-grader", "images": True, "solver": grade["solver"], "item": grade["item"],
                    "points": grade["points"]} for grade in grades if grade["grader"] == "g/kimi-grader"]
        with tempfile.TemporaryDirectory() as tmp:
            report = self.handmade_report(tmp, grades)
            with redirect_stdout(StringIO()):
                graders.main([str(report)])
            bias = Reports.read_csv(report / "graders" / "bias.csv")
            images = Reports.read_csv(report / "graders" / "images.csv")
            charts = sorted(path.name for path in (report / "graders").glob("*.png"))
        self.assertEqual(charts, ["consensus.png", "family.png", "images.png", "ranking.png"])
        own = {r["others gave"]: r["points above the others, % of the part"] for r in bias
               if r["grader"] == "deepseek-grader" and r["kind"] == "own family"}
        self.assertEqual(own, {"anything": "50.0", "part": "50.0"})
        lean = {r["model"]: r["points above the others, % of the part"] for r in bias
                if r["grader"] == "deepseek-grader" and r["kind"] == "lean"}
        self.assertEqual(lean, {"deepseek-solver": "50.0", "gemma-solver": "0.0"})
        # no figure in these parts, so the grader shown the figures sent the same request: a second grading
        self.assertEqual([(r["grader"], r["parts"], r["same points, %"]) for r in images],
                         [("kimi-grader", "no figures", "100.0")])
        self.assertEqual(images[0]["note"], graders.SAME_REQUEST)

    def test_identical_graders_agree_fully_and_a_second_grading_is_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            results, retest = Path(tmp) / "results", Path(tmp) / "retest"
            self.run_pipeline(results, "solve", str(SYNTHETIC), "--models", "fake/a,fake/b")
            empty = results / EXAM_ID / "answers" / common.model_folder("fake/a", False) / "run1" / "1.b.json"
            edit_json(empty, lambda answer: answer.update(answer="", finish_reason="length"))
            shutil.copytree(results / EXAM_ID / "answers", retest / EXAM_ID / "answers")
            for grader in ("fake/one", "fake/two"):
                self.run_pipeline(results, "grade", str(SYNTHETIC), "--model", grader)
            self.run_pipeline(retest, "grade", str(SYNTHETIC), "--model", "fake/one")
            for folder in (results, retest):
                self.run_pipeline(folder, "report", str(SYNTHETIC))
            report = results / "_reports" / EXAM_ID
            with redirect_stdout(StringIO()) as out:
                graders.main([str(report), "--retest", str(retest / "_reports" / EXAM_ID)])
            agreement = {(r["grader A"], r["grader B"]): r for r in Reports.read_csv(report / "graders" /
                                                                                       "agreement.csv")
                         if r["parts"] == "all"}
            alpha = Reports.read_csv(report / "graders" / "alpha.csv")
            ranks = Reports.read_csv(report / "graders" / "leaderboard.csv")
        # six answers, one of them empty and left out; the fake graders give the same points
        self.assertEqual((agreement[("one", "two")]["answers"], agreement[("one", "two")]["same points, %"]),
                         ("5", "100.0"))
        self.assertEqual(agreement[("one", "one, second grading")]["same points, %"], "100.0")
        overall = next(r for r in alpha if r["parts"] == "all")
        self.assertEqual((overall["graders"], overall["alpha"], overall["who"]), ("text graders", "1.0", "one, two"))
        self.assertEqual({r["grader"] for r in ranks}, {"one", "two", "one, second grading"})
        self.assertIn("3 graders, 18 grades of 6 answers (5 written)", out.getvalue())

    def test_analysis_reads_one_grader_of_several(self):
        with tempfile.TemporaryDirectory() as tmp:
            results = Path(tmp) / "results"
            self.run_pipeline(results, "solve", str(SYNTHETIC), "--models", "fake/a,fake/b")
            for grader in ("fake/one", "fake/two"):
                self.run_pipeline(results, "grade", str(SYNTHETIC), "--model", grader)
            self.run_pipeline(results, "report", str(SYNTHETIC))
            report = results / "_reports" / EXAM_ID
            with self.assertRaises(SystemExit) as caught, redirect_stdout(StringIO()):
                analysis.main([str(report)])
            with redirect_stdout(StringIO()):
                analysis.main([str(report), "--grader", "two"])
            charts = report / "analysis" / common.model_folder("fake/two", False)
            files = sorted(p.name for p in charts.iterdir())
            coverage = Reports.read_csv(charts / "coverage.csv")
        self.assertIn('"one", "two"', str(caught.exception.code))
        self.assertIn("overall.png", files)
        # three parts in one run: the other grader's grades are not counted as a second run
        self.assertEqual({row["answers asked"] for row in coverage}, {"3"})

    def test_an_answer_the_grader_failed_to_grade_is_left_out(self):
        with tempfile.TemporaryDirectory() as tmp:
            results = Path(tmp) / "results"
            self.run_pipeline(results, "solve", str(SYNTHETIC), "--models", "fake/a,fake/b")
            for grader in ("fake/one", "fake/two"):
                self.run_pipeline(results, "grade", str(SYNTHETIC), "--model", grader)
            failed = min((results / EXAM_ID / "grades" / common.model_folder("fake/two", False)
                          / common.model_folder("fake/a", False) / "run1").glob("*.json"))
            failed.unlink()  # as if every request for this grade had failed
            self.run_pipeline(results, "report", str(SYNTHETIC))
            report = results / "_reports" / EXAM_ID
            answers = Reports.read_csv(report / "answers.csv")
            r = analysis.Report(report, grader="two")
            model = analysis.short("fake/a")
            o = r.outcome(model, list(r.parts))
            top = sum(part["max"] for part in r.parts.values())
            failed_max = next(part["max"] for (exam, item), part in r.parts.items()
                              if common.slug(item) == failed.stem)
        self.assertEqual(len(answers), 6)  # two models, three parts, one run: graded or not
        self.assertEqual((o["not graded"], o["missing"]), (1, 0))
        self.assertEqual(o["max"], top - failed_max)  # left out of the maximum, not counted as 0
        self.assertEqual(r.missing_label, "never received")


class FailureModes(unittest.TestCase):
    """failures.py: where on the rubric an answer lost points, and the regression on the features of a part."""

    def test_where_on_the_rubric(self):
        cases = [([1, 1, 1], ""), ([0], ""), ([0, 0, 0], "nothing right"), ([1, 1, 0.5], "only the last step lost"),
                 ([1, 0, 1], "one earlier step lost"), ([0, 1, 1], "one earlier step lost"),
                 ([0, 0.5, 1], "the first step and more lost"), ([1, 0, 0], "lost from a later step on"),
                 ([1, 0.5, 0, 0], "lost from a later step on"), ([1, 0, 1, 0], "steps lost here and there")]
        for shares, expected in cases:
            self.assertEqual(failures.profile(shares), expected, shares)
        self.assertEqual({failures.profile(s) for s, _ in cases} - {""}, set(failures.PROFILES))

    def test_kinds_of_answer(self):
        cases = {"derivation": "a calculation", "derivation+explanation": "a calculation",
                 "explanation": "an explanation only", "choice": "multiple choice", "drawing": "a drawing",
                 "derivation+drawing+explanation": "a drawing"}
        for answer_type, kind in cases.items():
            self.assertEqual(failures.answer_kind(answer_type), kind, answer_type)

    def test_ways_split_every_point(self):
        a = SimpleNamespace(parts={("e", "1"): {"max": 4.0}, ("e", "2"): {"max": 2.0}})
        answers = [{"exam_id": "e", "item_id": "1", "outcome": "some points", "points": 1.0, "share": 0.25},
                   {"exam_id": "e", "item_id": "1", "outcome": "empty", "points": 0.0, "share": 0.0},
                   {"exam_id": "e", "item_id": "2", "outcome": "full marks", "points": 2.0, "share": 1.0},
                   {"exam_id": "e", "item_id": "2", "outcome": "not graded", "points": "", "share": ""}]
        row = failures.ways(a, answers)
        shares = [row[f"{way}, %"] for way in failures.WAYS]  # of 12 points: 3 earned, 3 wrong, 4 empty, 2 missing
        for share, expected in zip(shares, (25.0, 25.0, 100 / 3, 100 / 6)):
            self.assertAlmostEqual(share, expected)
        self.assertEqual((row["answers"], row["parts"]), (4, 2))
        self.assertEqual((row["full marks, % of answers"], row["failed though written, % of answers"],
                          row["empty, % of answers"]), (25.0, 25.0, 25.0))

    def test_regression_finds_the_effects(self):
        # without noise, every draw of the problems gives the same coefficients, so the interval is the point itself
        rng = np.random.default_rng(0)
        a, b = rng.integers(0, 2, 200).astype(float), rng.normal(size=200)
        y = 0.8 - 0.3 * a + 0.1 * b
        clusters = [n // 4 for n in range(200)]
        rows = [{} for _ in range(200)]
        found = failures.regression(rows, [("a", a), ("b", b)], y, clusters, np.random.default_rng(1))
        for (name, coef, low, high), expected in zip(found, (-0.3, 0.1)):
            self.assertAlmostEqual(coef, expected, places=9, msg=name)
            self.assertAlmostEqual(low, expected, places=9, msg=name)
            self.assertAlmostEqual(high, expected, places=9, msg=name)

    def test_bootstrap_interval_covers_the_effect(self):
        # with noise shared within each cluster, the draws over clusters give an interval around the true effect
        rng = np.random.default_rng(2)
        clusters = [n // 4 for n in range(400)]
        a = rng.integers(0, 2, 400).astype(float)
        y = 0.5 - 0.2 * a + np.repeat(rng.normal(scale=0.1, size=100), 4) + rng.normal(scale=0.1, size=400)
        [(_, coef, low, high)] = failures.regression([{}] * 400, [("a", a)], y, clusters, np.random.default_rng(3))
        self.assertLess(low, -0.2)
        self.assertGreater(high, -0.2)
        self.assertTrue(low < coef < high)
        self.assertLess(high - low, 0.2)


class FailuresReport(PipelineTest):
    """failures.py on a report of the invented exam: every table, and both charts."""

    def test_every_table_and_both_charts(self):
        with tempfile.TemporaryDirectory() as tmp:
            results = Path(tmp) / "results"
            self.run_pipeline(results, "solve", str(SYNTHETIC), "--models", "fake/a,fake/b", "--runs", "2")
            self.run_pipeline(results, "grade", str(SYNTHETIC), "--model", "fake/grader")
            self.run_pipeline(results, "report", str(SYNTHETIC))
            report = results / "_reports" / EXAM_ID
            with mock.patch.object(failures, "STRONG", 0.0), redirect_stdout(StringIO()):
                failures.main([str(report)])
                a = failures.Answers(report, None)
            out = report / "failures"
            tables = {path.stem for path in out.glob("*.csv")}
            # the fake models give the same answers, so the charts' strong and other groups are made by hand
            a.strong = a.order[:1]
            failures.ways_charts(a, failures.ways_table(a), out)
            charts = {path.name for path in out.glob("*.png")}
        self.assertLessEqual({"answers", "ways", "rubric", "parts", "runs", "chain"}, tables)
        self.assertEqual(charts, {"ways_types.png", "ways_exams.png"})
