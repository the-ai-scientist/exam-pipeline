"""Offline tests on the synthetic exam. They need no key, no network and no real exam data."""

# The tests replace the server client with stand-ins and read generated PDFs through pypdf's loose types, which
# the type checker would flag; these two checks are switched off for this file only.
# pyright: reportAttributeAccessIssue=false, reportIndexIssue=false

import csv
import importlib.util
import json
import re
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from typing import cast
from unittest import mock
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import bench as decomposer_bench  # noqa: E402
import common  # noqa: E402
import exam_items  # noqa: E402
import images  # noqa: E402
import llm  # noqa: E402
import pipeline  # noqa: E402
import prompts  # noqa: E402
import tools  # noqa: E402

FIXTURES = ROOT / "examples" / "synthetic_exam"
HAS_PDFIUM = importlib.util.find_spec("pypdfium2") is not None


def blank_pdf(path, pages=2):
    """Write a PDF with blank pages of 1 x 2 inches."""
    from pypdf import PdfWriter
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=72, height=144)
    with open(path, "wb") as f:
        writer.write(f)


def reply_info(finish="stop"):
    """What LLM.chat returns next to the reply text, for a reply that ended as given and had no token count."""
    return {"usage": {}, "finish_reason": finish, "reasoning_chars": 0}


def parsed_fixture():
    data, problems = exam_items.parse_items_text((FIXTURES / "items.txt").read_text(encoding="utf-8"))
    assert not problems, problems
    return data


class ItemsFormat(unittest.TestCase):
    def test_fixture_is_valid(self):
        data = parsed_fixture()
        self.assertEqual(exam_items.check_items(data), [])
        self.assertEqual([item["id"] for item in data["items"]], ["1a", "1b", "2"])
        self.assertEqual(data["items"][2]["context"], "")
        self.assertIn(r"\frac{1}{n}", data["items"][0]["solution"])  # LaTeX backslashes survive

    def test_question_view_has_no_solution_or_rubric(self):
        view = exam_items.question_view(cast(exam_items.ExamItems, parsed_fixture()))  # the fixture passes check_items
        for item in view["items"]:
            self.assertEqual(set(item), set(exam_items.QUESTION_FIELDS))

    def test_points_mismatch_and_review_flag_are_reported(self):
        data = parsed_fixture()
        data["items"][0]["rubric"][0]["points"] = 2
        data["items"][1]["needs_review"] = True
        problems = exam_items.check_items(data)
        self.assertTrue(any("item 1a" in p and "add up" in p for p in problems))
        self.assertTrue(any("item 1b" in p and "needs_review" in p for p in problems))

    def test_planted_answers_fit_the_rubric(self):
        items = {item["id"]: item for item in parsed_fixture()["items"]}
        totals = {}
        for path in sorted((FIXTURES / "planted_answers").glob("*/run*/*.json")):
            answer = json.loads(path.read_text(encoding="utf-8"))
            maxima = [step["points"] for step in items[answer["item_id"]]["rubric"]]
            self.assertEqual(len(answer["expected_steps"]), len(maxima), path.name)
            self.assertTrue(all(0 <= e <= m for e, m in zip(answer["expected_steps"], maxima)), path.name)
            self.assertTrue(answer["answer"] and answer["model"] == path.parent.parent.name, path.name)
            totals[answer["model"]] = totals.get(answer["model"], 0) + sum(answer["expected_steps"])
        self.assertEqual(totals, {"planted-errors": 5, "planted-self-correction": 3, "planted-unsupported-result": 1})

    def test_notes_before_the_draft_are_removed(self):
        fixture = (FIXTURES / "items.txt").read_text(encoding="utf-8")
        body = fixture[fixture.index("=== item "):]
        reply = ("Let me analyze the exam.\nRubrics:\n3 | a rubric line that is not part of the draft\n"
                 "needs_review: no for all.exam: SYNTHETIC_ML\ntotal_points: 8\n\n" + body)
        draft, removed = pipeline.drop_notes(reply)
        self.assertNotIn("Let me", draft)
        self.assertGreater(removed, 0)
        data, problems = exam_items.parse_items_text(draft)
        self.assertEqual(problems + exam_items.check_items(data), [])
        self.assertEqual((data["exam_id"], data["total_points"]), ("SYNTHETIC_ML", 8))

    def test_total_points_are_required(self):
        data = parsed_fixture()
        data["total_points"] = None
        self.assertTrue(any("total_points is missing" in p for p in exam_items.check_items(data)))
        data["total_points"] = 8
        data["items"][0]["rubric"].pop()  # a dropped step: the item stays consistent, the total does not
        data["items"][0]["max_points"] = 2
        self.assertIn("items add up to 7 points, not total_points 8", exam_items.check_items(data))

    def test_characters_from_another_script_are_reported(self):
        data = parsed_fixture()
        data["items"][2]["rubric"][0]["description"] = "follow-throughيthrough"  # Arabic letter yeh
        data["items"][0]["question"] += r" $\mu$ µ Σ"  # Greek letters and math symbols are fine
        problems = exam_items.check_items(data)
        self.assertEqual(problems, ["item 2: characters from another writing system (arabic) in the rubric, "
                                    "probably a generation glitch"])

    def test_items_of_other_exercises_are_left_out(self):
        fixture = (FIXTURES / "items.txt").read_text(encoding="utf-8")
        body = fixture[fixture.index("=== item "):]
        draft = body + "\n=== item 10a ===\nmax_points: 1\n"
        kept, ignored = common.items_of_exercise(draft, "1")
        self.assertEqual(re.findall(r"=== item (\S+)", kept), ["1a", "1b"])
        self.assertEqual(ignored, ["2", "10a"])
        self.assertEqual(re.findall(r"=== item (\S+)", common.items_of_exercise(draft, "2")[0]), ["2"])

    def test_item_headers_in_any_case(self):
        text = (FIXTURES / "items.txt").read_text(encoding="utf-8").replace("=== item", "=== Item")
        text = text.replace("--- rubric ---", "--- Rubric ---")
        data, problems = exam_items.parse_items_text(text)
        self.assertEqual(problems + exam_items.check_items(data), [])
        self.assertEqual(len(data["items"]), 3)

    def test_context_repeating_the_question_is_reported(self):
        data = parsed_fixture()
        data["items"][2]["context"] = data["items"][2]["question"]
        self.assertTrue(any("item 2" in p and "repeats" in p for p in exam_items.check_items(data)))

    def test_problems_never_quote_exam_text(self):
        text = (FIXTURES / "items.txt").read_text(encoding="utf-8").replace("max_points: 3", "max_points: SECRET")
        text += "\n=== item 9 ===\nSECRET line\n--- rubric ---\nSECRET | x\n"
        data, problems = exam_items.parse_items_text(text)
        problems += exam_items.check_items(data)
        self.assertTrue(problems)
        self.assertFalse(any("SECRET" in p for p in problems))


class GradeCheck(unittest.TestCase):
    """Which grader replies check_grade in exam_items.py accepts."""

    def setUp(self):
        self.item = parsed_fixture()["items"][0]  # three rubric steps of 1 point each

    @staticmethod
    def grade(*awarded, reason="fine"):
        return {
            "steps": [{"index": n, "awarded": a, "reason": reason} for n, a in enumerate(awarded, 1)],
            "total": sum(a for a in awarded if exam_items.is_number(a)),
            "flag_for_review": False,
            "comment": "",
        }

    def test_valid_grade_is_accepted(self):
        self.assertEqual(exam_items.check_grade(self.grade(1, 0.5, 0), self.item), [])

    def test_step_above_its_maximum_is_rejected(self):
        self.assertTrue(exam_items.check_grade(self.grade(2, 1, 0), self.item))

    def test_negative_points_are_rejected(self):
        self.assertTrue(exam_items.check_grade(self.grade(-1, 1, 1), self.item))

    def test_wrong_number_of_steps_is_rejected(self):
        self.assertTrue(exam_items.check_grade(self.grade(1, 1), self.item))

    def test_points_must_be_numbers(self):
        self.assertTrue(exam_items.check_grade(self.grade("1", 1, 1), self.item))

    def test_total_must_match_the_steps(self):
        grade = self.grade(1, 1, 0)
        grade["total"] = 3
        self.assertTrue(exam_items.check_grade(grade, self.item))

    def test_points_come_in_halves(self):
        self.assertTrue(exam_items.check_grade(self.grade(0.3, 1, 1), self.item))

    def test_problems_never_quote_the_reason(self):
        problems = exam_items.check_grade(self.grade(5, 1, 1, reason="SECRET"), self.item)
        self.assertFalse(any("SECRET" in p for p in problems))

    def test_schema_describes_the_reply_that_is_checked(self):
        schema = exam_items.GRADE_SCHEMA["json_schema"]["schema"]
        reply = self.grade(1, 0.5, 0)
        self.assertEqual(set(schema["required"]), set(reply))
        self.assertEqual(set(schema["properties"]["steps"]["items"]["required"]), set(reply["steps"][0]))


class OutlineFormat(unittest.TestCase):
    """The format of outline.txt and the outlines that check_outline in exam_items.py accepts."""

    @staticmethod
    def outline(*parts, total=None):
        """An outline from (label, first page, last page, points) tuples."""
        return {"total_points": total, "exercises": [
            {"label": label, "first_page": first, "last_page": last, "points": points}
            for label, first, last, points in parts]}

    def test_outline_survives_writing_and_reading(self):
        outline = self.outline(("1", 2, 3, 12), ("A1", 4, 4, None), ("A2", 4, 6, 8), total=20)
        text = exam_items.format_outline(outline)
        self.assertEqual(text, "total_points: 20\n1=2-3:12\nA1=4\nA2=4-6:8\n")
        parsed, problems = exam_items.parse_outline_text("# drafted by a model\n" + text)
        self.assertEqual((parsed, problems), (outline, []))
        self.assertEqual(exam_items.check_outline(parsed, 6), [])

        thirds = self.outline(("1", 1, 1, 10 / 3), ("2", 2, 2, 10 / 3), ("3", 3, 3, 10 / 3), total=10)
        self.assertEqual(exam_items.check_outline(thirds, 3), [])
        parsed, _ = exam_items.parse_outline_text(exam_items.format_outline(thirds))
        self.assertEqual(exam_items.check_outline(parsed, 3), [])  # no rounding in the file

    def test_lines_that_are_no_exercise_are_reported(self):
        parsed, problems = exam_items.parse_outline_text("total_points: many\n1=2-3\nexercise 2 on page 4\n")
        self.assertEqual(len(parsed["exercises"]), 1)
        self.assertEqual([problem.split(":")[0] for problem in problems], ["line 1", "line 3"])

    def test_wrong_outlines_are_reported(self):
        cases = [
            (self.outline(("1", 2, 9, None)), "exercise 1: pages 2 to 9 are not a range within the exam's 6 pages"),
            (self.outline(("1", 4, 2, None)), "exercise 1: pages 4 to 2 are not a range"),
            (self.outline(("1", 4, 5, None), ("2", 2, 3, None)), "exercise 2: starts on page 2, before"),
            (self.outline(("1", 2, 3, None), ("1", 4, 5, None)), "exercise 1: the label occurs twice"),
            (self.outline(("Aufgabe 1", 2, 3, None)), "exercise number 1: the label must be"),
            (self.outline(("Eigenwertproblem", 2, 3, None)), "exercise number 1: the label must be"),
            (self.outline((["1"], 2, 3, None)), "exercise number 1: the label must be"),  # unhashable, no crash
            (self.outline(("1", 2, 3, None), total=float("nan")), "total_points must be a positive number"),
            (self.outline(("1", 2.0, 3, None)), "exercise 1: first_page and last_page must be whole numbers"),
            (self.outline(("1", 2, 3, 0)), "exercise 1: points must be a positive number"),
            (self.outline(("1", 2, 3, 10), ("2", 4, 5, 5), total=20),
             "the exercises add up to 15 points, not total_points 20"),
            (self.outline(), "the outline lists no exercises"),
        ]
        for outline, expected in cases:
            problems = exam_items.check_outline(outline, 6)
            self.assertTrue(any(expected in problem for problem in problems), (expected, problems))

    def test_schema_describes_the_outline_that_is_checked(self):
        schema = exam_items.OUTLINE_SCHEMA["json_schema"]["schema"]
        self.assertEqual(set(schema["required"]), set(exam_items.Outline.__annotations__))
        self.assertEqual(set(schema["properties"]["exercises"]["items"]["required"]),
                         set(exam_items.Part.__annotations__))


    def test_part_values_are_parsed(self):
        self.assertEqual(pipeline.exercise_part("2=5-9"),
                         {"label": "2", "first_page": 5, "last_page": 9, "points": None})
        self.assertEqual(pipeline.exercise_part("3=10"),
                         {"label": "3", "first_page": 10, "last_page": 10, "points": None})
        self.assertEqual(pipeline.exercise_part("A1=8-9:12.5")["points"], 12.5)
        for wrong in ("2", "2=", "=5-9", "2=9-5", "2=a-b", "two words=1-2", "2=0", "2=5-9:x"):
            with self.assertRaises(pipeline.argparse.ArgumentTypeError, msg=wrong):
                pipeline.exercise_part(wrong)


class Helpers(unittest.TestCase):
    """The helpers in common.py that clean up model replies, turn names into file names and write JSON files."""

    def test_thinking_blocks_are_removed(self):
        reply = "<think>first idea\nsecond idea</think>\nThe answer is 4.<think>check</think>"
        self.assertEqual(common.strip_thinking(reply), "The answer is 4.")

    def test_code_fence_is_removed(self):
        self.assertEqual(common.strip_fence("```text\n=== item 1\nquestion:\n```"), "=== item 1\nquestion:")
        self.assertEqual(common.strip_fence("=== item 1\nquestion:"), "=== item 1\nquestion:")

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


    def test_workspace_in_documents_is_refused(self):
        with self.assertRaises(SystemExit):
            common.open_workspace(Path.home() / "Documents" / "exam_workspace", fake=False)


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

    @unittest.skipUnless(HAS_PDFIUM, "pypdfium2 is not installed")
    def test_extract_renders_each_page(self):
        import struct
        with tempfile.TemporaryDirectory() as tmp:
            blank_pdf(Path(tmp) / "exam.pdf")
            workspace = Path(tmp) / "workspace"
            with redirect_stdout(StringIO()):
                pipeline.main(["--fake", "extract", str(workspace), "--pdf", str(Path(tmp) / "exam.pdf"),
                               "--images", "--dpi", "72"])
            files = sorted((workspace / "pages").iterdir())
            self.assertEqual([f.name for f in files], ["page_01.png", "page_02.png"])
            self.assertEqual(struct.unpack(">II", files[0].read_bytes()[16:24]), (72, 144))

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


class Probe(unittest.TestCase):
    def test_number_pdf_has_the_number_as_text_or_only_as_an_image(self):
        from io import BytesIO
        from pypdf import PdfReader
        text_page = PdfReader(BytesIO(images.number_pdf(4821)), strict=True).pages[0]
        self.assertIn("4821", text_page.extract_text())
        image_page = PdfReader(BytesIO(images.number_pdf(4821, as_image=True)), strict=True).pages[0]
        self.assertNotIn("4821", image_page.extract_text())
        self.assertIn("/Im1", image_page["/Resources"]["/XObject"])

    @unittest.skipUnless(HAS_PDFIUM, "pypdfium2 is not installed")
    def test_number_pdfs_render_black_on_white(self):
        import pypdfium2 as pdfium
        for as_image in (False, True):
            pdf = pdfium.PdfDocument(images.number_pdf(4821, as_image=as_image))
            try:
                pixels = memoryview(pdf[0].render().buffer).cast("B").tobytes()
            finally:
                pdf.close()
            self.assertLess(min(pixels), 50, f"as_image={as_image}: nothing dark was drawn")
            self.assertEqual(max(pixels), 255)

    def test_pdfs_are_sent_as_the_toolkit_sends_them(self):
        requests = {name: (interface, content) for name, interface, content, _ in tools.probe_requests(1234)}
        self.assertEqual(len(requests), 6)
        interface, content = requests["Responses interface, PDF with text"]
        self.assertEqual(interface, "responses")
        self.assertEqual(content[0]["type"], "input_file")
        self.assertTrue(content[0]["file_data"].startswith("data:application/pdf;base64,"))
        interface, content = requests["chat interface, PDF with the number as an image"]
        self.assertEqual((interface, content[0]["type"]), ("chat", "file"))

    def test_probe_runs_six_requests_per_model(self):
        with redirect_stdout(StringIO()) as out:
            pipeline.main(["--fake", "probe", "--models", "fake/reader"])
        lines = out.getvalue().splitlines()
        self.assertEqual(len(lines), 6)
        self.assertTrue(all("works" in line for line in lines[:5]), lines)
        self.assertTrue(lines[5].endswith("chat interface, JSON schema: follows the schema"), lines[5])

    def test_server_errors_are_reported_per_request(self):
        with mock.patch.object(llm.LLM, "probe", side_effect=RuntimeError("Error code: 404")), \
                redirect_stdout(StringIO()) as out:
            pipeline.main(["--fake", "probe", "--models", "fake/reader"])
        lines = out.getvalue().splitlines()
        self.assertEqual(len(lines), 6)
        self.assertTrue(all(line.endswith("error (RuntimeError: Error code: 404)") for line in lines), lines)

    def test_verdicts(self):
        self.assertIn("works", tools.probe_verdict("<think>easy</think>4821", 4821, False))
        self.assertIn("did not answer 4821", tools.probe_verdict("I cannot see any file.", 4821, False))
        self.assertEqual(tools.probe_verdict("", 4821, False), "no answer")
        self.assertEqual(tools.probe_verdict('{"number": 4821}', 4821, True), "follows the schema")
        self.assertIn("does not follow", tools.probe_verdict("4821", 4821, True))

    def test_requests_reach_the_client(self):
        client = llm.LLM(ROOT / "ollama.env")
        responses = mock.Mock(return_value=SimpleNamespace(output_text="4821"))
        chat = mock.Mock(return_value=SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content='{"number": 4821}'))]))
        client.client = SimpleNamespace(responses=SimpleNamespace(create=responses),
                                        chat=SimpleNamespace(completions=SimpleNamespace(create=chat)))
        part = [{"type": "input_text", "text": "hi"}]

        self.assertEqual(client.probe("some-model", "responses", part), "4821")
        self.assertEqual(responses.call_args.kwargs["input"], [{"role": "user", "content": part}])
        self.assertEqual(client.probe("some-model", "chat", part, response_format=tools.PROBE_SCHEMA),
                         '{"number": 4821}')
        self.assertEqual(chat.call_args.kwargs["response_format"], tools.PROBE_SCHEMA)
        self.assertFalse(chat.call_args.kwargs.get("stream", False))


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
        self.assertEqual(info, {"usage": usage, "finish_reason": "stop", "reasoning_chars": len("let me think")})
        self.assertTrue(create.call_args.kwargs["stream"])
        self.assertNotIn("temperature", create.call_args.kwargs)
        self.assertNotIn("extra_body", create.call_args.kwargs)
        self.assertNotIn("response_format", create.call_args.kwargs)

    def test_stream_that_stops_without_a_finish_reason_is_not_a_reply(self):
        chunks = [self.chunk(reasoning="let me think"), self.chunk(content="=== item 1f ===\nSECRET")]  # no finish
        client, create = self.client(chunks)

        with self.assertRaises(llm.IncompleteReply) as caught:
            client.chat("some-model", [], "decompose")
        self.assertIn("12 characters of reasoning and 22 of answer, no finish reason and no token count",
                      str(caught.exception))
        self.assertNotIn("SECRET", str(caught.exception))

    def test_reply_stopped_by_the_server_is_not_a_reply(self):
        usage = {"prompt_tokens": 10, "completion_tokens": 5}
        chunks = [self.chunk(content="partial", finish="abort"),
                  SimpleNamespace(choices=[], usage=SimpleNamespace(model_dump=lambda: usage))]
        client, create = self.client(chunks)

        with self.assertRaises(llm.IncompleteReply) as caught:
            client.chat("some-model", [], "solve")
        self.assertIn("finish reason 'abort' and 5 tokens counted by the server", str(caught.exception))

    def test_response_format_reaches_the_server(self):
        client, create = self.client([self.chunk(content="{}", finish="stop")])

        client.chat("some-model", [], "grade", response_format=exam_items.GRADE_SCHEMA)

        self.assertEqual(create.call_args.kwargs["response_format"], exam_items.GRADE_SCHEMA)

    def test_thinking_can_be_switched_off(self):
        client, create = self.client([self.chunk(content="draft", finish="stop")])

        client.chat("some-model", [], "decompose", thinking=False)

        self.assertEqual(create.call_args.kwargs["extra_body"],
                         {"chat_template_kwargs": {"enable_thinking": False}})


class WorkspaceTest(unittest.TestCase):
    """Helpers that build workspaces from the invented exam and run commands with fake models; no tests."""

    @staticmethod
    def run_pipeline(*args):
        with redirect_stdout(StringIO()) as out:
            pipeline.main(["--fake", *args])
        return out.getvalue()

    @staticmethod
    def extracted_workspace(tmp, extra=""):
        """A workspace with the invented exam's extracted.txt, plus extra text at its end."""
        workspace = Path(tmp) / "synthetic"
        workspace.mkdir()
        text = (FIXTURES / "extracted.txt").read_text(encoding="utf-8") + extra
        (workspace / "extracted.txt").write_text(text, encoding="utf-8")
        return workspace

    @staticmethod
    def planted_workspace(tmp):
        """A workspace with the reviewed synthetic items and the five planted answers, ready for check and grade."""
        workspace = Path(tmp) / "synthetic"
        workspace.mkdir()
        (workspace / "items.txt").write_text((FIXTURES / "items.txt").read_text(encoding="utf-8"), encoding="utf-8")
        shutil.copytree(FIXTURES / "planted_answers", workspace / "answers")
        return workspace

    def bench_exam(self, tmp):
        """An exam workspace for bench: the invented exam's text, page images, outline and reviewed items."""
        exam = self.extracted_workspace(tmp)
        shutil.copyfile(FIXTURES / "items.txt", exam / "items.txt")
        (exam / "pages").mkdir()
        for n in (1, 2):
            (exam / "pages" / f"page_{n:02d}.png").write_bytes(images.number_png(n))
        self.run_pipeline("outline", str(exam), "--model", "fake/decomposer")
        return exam


class OutlineSteps(WorkspaceTest):
    """outline: finding the exercises, its checks and what it reports."""

    def test_outline_feeds_decompose(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = self.extracted_workspace(tmp)
            output = self.run_pipeline("outline", str(workspace), "--model", "fake/decomposer")
            self.assertIn("2 exercises -> outline.txt", output)
            lines = (workspace / "outline.txt").read_text(encoding="utf-8").splitlines()
            self.assertTrue(lines[0].startswith("# Drafted by fake/decomposer"))
            self.assertEqual(lines[1:], ["total_points: 8", "1=1:5", "2=2:3"])
            with redirect_stdout(StringIO()), self.assertRaises(SystemExit):
                pipeline.main(["--fake", "outline", str(workspace), "--model", "fake/decomposer"])  # needs --force

            output = self.run_pipeline("decompose", str(workspace), "--model", "fake/decomposer")
            self.assertIn("2 exercises from outline.txt", output)
            self.assertNotIn("add up to", output)  # each exercise's items match its points
            data, problems = exam_items.parse_items_text((workspace / "items.draft.txt").read_text(encoding="utf-8"))
            self.assertEqual(problems + exam_items.check_items(data), [])
            self.assertEqual(data["total_points"], 8)  # taken from the outline

    def test_outline_with_problems_is_asked_again(self):
        wrong = {"total_points": 8, "exercises": [{"label": "1", "first_page": 1, "last_page": 7, "points": 5},
                                                  {"label": "2", "first_page": 2, "last_page": 2, "points": 3}]}
        replies = iter([json.dumps(wrong), llm._fake_reply("fake/decomposer", "outline", {})])
        sent = []

        def chat(self_, model, messages, task, meta=None, **kwargs):
            sent.append((messages, kwargs.get("response_format")))
            return next(replies), reply_info()

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pipeline.LLM, "chat", chat):
            workspace = self.extracted_workspace(tmp)
            output = self.run_pipeline("outline", str(workspace), "--model", "fake/decomposer")
            self.assertEqual(len(sent), 2)
            self.assertIn("pages 1 to 7 are not a range within the exam's 2 pages", sent[1][0][-1]["content"])
            self.assertTrue(all(schema is exam_items.OUTLINE_SCHEMA for _, schema in sent))
            self.assertNotIn("to fix", output)

            replies = iter([llm._fake_reply("fake/decomposer", "outline", {})])
            self.run_pipeline("outline", str(workspace), "--model", "fake/decomposer", "--force", "--no-schema")
            self.assertIsNone(sent[-1][1])

    def test_outline_with_remaining_problems_is_written_for_correction(self):
        wrong = {"total_points": 10, "exercises": [{"label": "1", "first_page": 1, "last_page": 1, "points": 5},
                                                   {"label": "2", "first_page": 2, "last_page": 2, "points": 3}]}
        reply = (json.dumps(wrong), reply_info())
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(pipeline.LLM, "chat", return_value=reply) as chat:
            workspace = self.extracted_workspace(tmp)
            output = self.run_pipeline("outline", str(workspace), "--model", "fake/decomposer")
            self.assertEqual(chat.call_count, 3)
            self.assertIn("to fix: the exercises add up to 8 points, not total_points 10", output)
            with redirect_stdout(StringIO()), self.assertRaises(SystemExit) as caught:
                pipeline.main(["--fake", "decompose", str(workspace), "--model", "fake/decomposer"])
            self.assertIn("1 problem(s) in outline.txt", str(caught.exception.code))

    def test_reply_without_an_outline_is_kept_for_diagnosis(self):
        reply = ("I could not find any exercises.", reply_info())
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pipeline.LLM, "chat", return_value=reply):
            workspace = self.extracted_workspace(tmp)
            with redirect_stdout(StringIO()), self.assertRaises(SystemExit) as caught:
                pipeline.main(["--fake", "outline", str(workspace), "--model", "fake/decomposer"])
            self.assertIn("No outline: reply is not a JSON object", str(caught.exception.code))
            self.assertTrue((workspace / "outline.failed.txt").exists())
            self.assertFalse((workspace / "outline.txt").exists())

    def test_outline_reports_pages_that_belong_to_no_exercise(self):
        appendix = "\n===== page 3 =====\n" + "A formula sheet with enough text to count as a page. " * 2
        with tempfile.TemporaryDirectory() as tmp:
            workspace = self.extracted_workspace(tmp, appendix)
            output = self.run_pipeline("outline", str(workspace), "--model", "fake/decomposer")
            self.assertIn("Pages [3] have text but belong to no exercise", output)

    def test_pages_without_text_near_the_exercises_are_reported(self):
        fixture = pipeline.split_pages((FIXTURES / "extracted.txt").read_text(encoding="utf-8"))
        sheet = "A formula sheet with enough text to count as a page. " * 2
        bodies = [fixture[1], "", fixture[2], "", sheet, ""]  # page 2 could hold a figure of exercise 1 or 2
        outline = {"total_points": 8, "exercises": [{"label": "1", "first_page": 1, "last_page": 1, "points": 5},
                                                    {"label": "2", "first_page": 3, "last_page": 3, "points": 3}]}
        reply = (json.dumps(outline), reply_info())
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pipeline.LLM, "chat", return_value=reply):
            workspace = Path(tmp)
            text = "".join(f"\n===== page {n} =====\n{body}" for n, body in enumerate(bodies, 1))
            (workspace / "extracted.txt").write_text(text, encoding="utf-8")
            output = self.run_pipeline("outline", str(workspace), "--model", "fake/decomposer")
            self.assertIn("Pages [5] have text but belong to no exercise", output)
            self.assertIn("Pages [2, 4] have almost no text", output)  # not 6, which is far from every exercise

    def test_exam_without_text_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pipeline.LLM, "chat") as chat:
            workspace = self.extracted_workspace(tmp, "".join(f"\n===== page {n} =====\n" for n in (3, 4, 5)))
            with redirect_stdout(StringIO()), self.assertRaises(SystemExit) as caught:
                pipeline.main(["--fake", "outline", str(workspace), "--model", "fake/decomposer"])
            self.assertIn("Only 2 of 5 pages have text, so the exam is probably scanned", str(caught.exception.code))
            chat.assert_not_called()

    def test_text_in_a_label_never_reaches_the_console(self):
        wrong = {"total_points": 8, "exercises": [
            {"label": "Aufgabe 1 (Eigenwerte der Matrix A)", "first_page": 1, "last_page": "Seite eins", "points": 5},
            {"label": "2", "first_page": 2, "last_page": 2, "points": 3}]}
        reply = (json.dumps(wrong), reply_info())
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pipeline.LLM, "chat", return_value=reply):
            workspace = self.extracted_workspace(tmp)
            output = self.run_pipeline("outline", str(workspace), "--model", "fake/decomposer")
            self.assertNotIn("Eigenwerte", output)
            self.assertNotIn("Seite", output)
            self.assertIn("#1=1-?:5", output)
            self.assertIn("Eigenwerte", (workspace / "outline.txt").read_text(encoding="utf-8"))  # to be corrected

    def test_a_later_reply_without_exercises_keeps_the_outline(self):
        wrong_total = {"total_points": 10, "exercises": [{"label": "1", "first_page": 1, "last_page": 1, "points": 5},
                                                         {"label": "2", "first_page": 2, "last_page": 2, "points": 3}]}
        replies = iter([json.dumps(wrong_total), json.dumps(wrong_total), json.dumps({"exercises": []})])
        info = reply_info()
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(pipeline.LLM, "chat", side_effect=lambda *a, **k: (next(replies), info)):
            workspace = self.extracted_workspace(tmp)
            output = self.run_pipeline("outline", str(workspace), "--model", "fake/decomposer")
            self.assertIn("to fix: the exercises add up to 8 points, not total_points 10", output)
            self.assertTrue((workspace / "outline.txt").exists())

    def test_failed_requests_leave_no_empty_reply_file(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(pipeline.LLM, "chat", side_effect=RuntimeError("server unavailable")):
            workspace = self.extracted_workspace(tmp)
            with redirect_stdout(StringIO()), self.assertRaises(SystemExit) as caught:
                pipeline.main(["--fake", "outline", str(workspace), "--model", "fake/decomposer"])
            self.assertIn("No outline: request failed (RuntimeError: server unavailable)", str(caught.exception.code))
            self.assertNotIn("outline.failed.txt", str(caught.exception.code))
            self.assertFalse((workspace / "outline.failed.txt").exists())

    def test_text_pages_before_the_first_exercise_are_reported(self):
        outline = {"total_points": None, "exercises": [{"label": "2", "first_page": 3, "last_page": 3, "points": None}]}
        reply = (json.dumps(outline), reply_info())
        sheet = "\n===== page 3 =====\n" + "Problem 2 again, with enough text to count as a page. " * 2
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pipeline.LLM, "chat", return_value=reply):
            workspace = self.extracted_workspace(tmp, sheet)
            output = self.run_pipeline("outline", str(workspace), "--model", "fake/decomposer")
            self.assertIn("Pages [2] have text but come before the first exercise", output)  # page 1 is the cover

    def test_outline_records_what_it_cost(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = self.extracted_workspace(tmp)
            self.run_pipeline("outline", str(workspace), "--model", "fake/decomposer")
            record = json.loads((workspace / "outline.json").read_text(encoding="utf-8"))
            self.assertEqual((record["model"], record["written"], record["requests"], record["problems"]),
                             ("fake/decomposer", True, 1, 0))
            self.assertEqual(record["prompt_version"], prompts.PREPARE_PROMPT_VERSION)


class DecomposeSteps(WorkspaceTest):
    """decompose: one request per exercise, retries, the saved drafts and their cost."""

    def test_decompose_one_exercise_per_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp) / "synthetic"
            workspace.mkdir()
            (workspace / "extracted.txt").write_text((FIXTURES / "extracted.txt").read_text(encoding="utf-8"))
            parts = ["--part", "1=1", "--part", "2=1-2", "--total-points", "8"]  # page 1 belongs to both requests
            self.run_pipeline("decompose", str(workspace), "--model", "fake/decomposer", *parts)

            folder = workspace / "draft_parts" / "fake_decomposer"
            self.assertEqual(sorted(p.name for p in folder.iterdir()),
                             ["exercise_1.json", "exercise_1.txt", "exercise_2.json", "exercise_2.txt"])
            cost = json.loads((folder / "exercise_2.json").read_text(encoding="utf-8"))
            self.assertEqual((cost["model"], cost["first_page"], cost["last_page"], cost["requests"], cost["images"]),
                             ("fake/decomposer", 1, 2, 1, False))
            draft = (workspace / "items.draft.txt").read_text(encoding="utf-8")
            data, problems = exam_items.parse_items_text(draft)
            self.assertEqual(problems + exam_items.check_items(data), [])
            self.assertEqual([item["id"] for item in data["items"]], ["1a", "1b", "2"])

            rerun = self.run_pipeline("decompose", str(workspace), "--model", "fake/decomposer", *parts, "--force")
            self.assertEqual(rerun.count("reusing"), 2)

            structure = self.run_pipeline("drafts", str(workspace))
            self.assertIn("fake_decomposer / exercise_1: 2 items, 5 points", structure)
            self.assertRegex(structure, r"1a: 3 points, rubric 1\+1\+1 \(\d+ characters\), review no")
            self.assertNotIn("likelihood", structure)  # structure only, no exam text

    def test_decompose_from_page_images(self):
        sent = []

        def chat(self_, model, messages, task, meta=None, **kwargs):
            sent.append(messages)
            return llm._fake_reply(model, task, meta or {}), reply_info()

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pipeline.LLM, "chat", chat):
            workspace = Path(tmp)  # no extracted.txt: image mode only needs the page images
            (workspace / "pages").mkdir()
            for n in (1, 2):  # stand-ins for rendered pages
                (workspace / "pages" / f"page_{n:02d}.png").write_bytes(images.number_png(n))
            self.run_pipeline("decompose", str(workspace), "--model", "fake/reader", "--images",
                              "--part", "1=1", "--part", "2=1-2", "--total-points", "8")

            self.assertEqual(sent[0][0]["content"], prompts.DECOMPOSE_IMAGES_SYSTEM)
            self.assertEqual([part["type"] for part in sent[1][1]["content"]], ["image_url", "image_url", "text"])
            self.assertTrue(sent[1][1]["content"][0]["image_url"]["url"].startswith("data:image/png;base64,"))
            self.assertTrue((workspace / "draft_parts" / "fake_reader-images" / "exercise_2.txt").exists())
            data, problems = exam_items.parse_items_text((workspace / "items.draft.txt").read_text(encoding="utf-8"))
            self.assertEqual(problems + exam_items.check_items(data), [])

    def test_exercises_come_from_part_or_outline(self):
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(StringIO()):
            with self.assertRaises(SystemExit) as caught:
                pipeline.main(["--fake", "decompose", tmp, "--model", "fake/reader"])
            self.assertIn("Run outline to write outline.txt, or give each exercise with --part",
                          str(caught.exception.code))

    def test_part_values_are_checked_like_an_outline(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pipeline.LLM, "chat") as chat:
            workspace = self.extracted_workspace(tmp)
            for parts in (["--part", "1=1", "--part", "1=2"], ["--part", "1=1:5", "--part", "2=2:3", "--total-points", "9"],
                          ["--part", "1=1", "--part", "2=3"]):
                with redirect_stdout(StringIO()), self.assertRaises(SystemExit) as caught:
                    pipeline.main(["--fake", "decompose", str(workspace), "--model", "fake/decomposer", *parts])
                self.assertIn("problem(s) in the --part values", str(caught.exception.code), parts)
            chat.assert_not_called()

    def test_part_and_total_points_replace_the_outline(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = self.extracted_workspace(tmp)
            (workspace / "outline.txt").write_text("total_points: 8\n1=1\n2=2\n", encoding="utf-8")
            output = self.run_pipeline("decompose", str(workspace), "--model", "fake/decomposer", "--total-points", "9")
            self.assertIn("2 exercises from outline.txt", output)
            self.assertIn("total_points: 9", (workspace / "items.draft.txt").read_text(encoding="utf-8"))

            output = self.run_pipeline("decompose", str(workspace), "--model", "fake/decomposer", "--force",
                                       "--part", "1=1")
            self.assertNotIn("outline.txt", output)
            data, _ = exam_items.parse_items_text((workspace / "items.draft.txt").read_text(encoding="utf-8"))
            self.assertEqual([item["id"] for item in data["items"]], ["1a", "1b"])

    def test_exercise_points_are_compared_after_decomposing(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = self.extracted_workspace(tmp)
            output = self.run_pipeline("decompose", str(workspace), "--model", "fake/decomposer",
                                       "--part", "1=1:4", "--part", "2=1-2:3")
            self.assertIn("exercise 1: the items add up to 5 points, not the exercise's 4", output)
            self.assertNotIn("exercise 2: the items", output)

    def test_reply_that_ends_without_items_is_asked_again(self):
        replies = iter([
            ("Please upload the images.", reply_info()),
            (llm._fake_reply("fake/reader", "decompose", {"exercise": "1"}),
             reply_info()),
        ])
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(pipeline.LLM, "chat", side_effect=lambda *a, **k: next(replies)) as chat:
            workspace = Path(tmp)
            (workspace / "extracted.txt").write_text((FIXTURES / "extracted.txt").read_text(encoding="utf-8"))
            output = self.run_pipeline("decompose", str(workspace), "--model", "fake/reader", "--part", "1=1")
            self.assertEqual(chat.call_count, 2)
            self.assertIn("asking again", output)
            self.assertTrue((workspace / "draft_parts" / "fake_reader" / "exercise_1.txt").exists())

    def test_reply_without_items_is_kept_for_diagnosis(self):
        looping = ("The same line again.\n" * 3, {"usage": {"completion_tokens": 30}, "finish_reason": "length",
                                                  "reasoning_chars": 0})
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(pipeline.LLM, "chat", return_value=looping) as chat:
            workspace = Path(tmp)
            (workspace / "extracted.txt").write_text((FIXTURES / "extracted.txt").read_text(encoding="utf-8"))
            out = StringIO()
            with redirect_stdout(out), self.assertRaises(SystemExit):
                pipeline.main(["--fake", "decompose", str(workspace), "--model", "fake/decomposer", "--part", "1=1"])
            self.assertEqual(chat.call_count, 1)  # cut off at the token limit: not asked again
            self.assertIn("3 non-empty lines, 1 of them distinct", out.getvalue())
            self.assertTrue((workspace / "draft_parts" / "fake_decomposer" / "exercise_1.failed.txt").exists())
            self.assertFalse((workspace / "items.draft.txt").exists())

    def test_reply_cut_off_while_thinking_writes_no_draft(self):
        reply = ("<think>wait, let me reconsider</think>", reply_info("length"))
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pipeline.LLM, "chat", return_value=reply):
            workspace = Path(tmp)
            (workspace / "extracted.txt").write_text((FIXTURES / "extracted.txt").read_text(encoding="utf-8"))
            out = StringIO()
            with redirect_stdout(out), self.assertRaises(SystemExit) as caught:
                pipeline.main(["--fake", "decompose", str(workspace), "--model", "fake/decomposer", "--part", "1=1"])
            self.assertIn("used all 16000 tokens before answering", out.getvalue())
            self.assertNotIn("no complete reply", out.getvalue())  # complete, just empty: kept for diagnosis
            self.assertIn("No items for exercise(s) 1", str(caught.exception.code))
            self.assertFalse((workspace / "items.draft.txt").exists())
            self.assertTrue((workspace / "draft_parts" / "fake_decomposer" / "exercise_1.failed.txt").exists())

    def test_incomplete_reply_is_asked_again_and_never_saved(self):
        complete = (llm._fake_reply("fake/reader", "decompose", {"exercise": "1"}),
                    reply_info())
        replies = iter([llm.IncompleteReply("the reply stopped after 300s"), complete])

        def chat(*args, **kwargs):
            reply = next(replies)
            if isinstance(reply, Exception):
                raise reply
            return reply

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pipeline.LLM, "chat", side_effect=chat):
            workspace = self.extracted_workspace(tmp)
            output = self.run_pipeline("decompose", str(workspace), "--model", "fake/reader", "--part", "1=1")
            self.assertIn("request failed (IncompleteReply: the reply stopped after 300s)", output)
            self.assertIn("exercise 1: asking again", output)
            draft = (workspace / "draft_parts" / "fake_reader" / "exercise_1.txt").read_text(encoding="utf-8")
            self.assertEqual(re.findall(r"=== item (\S+)", draft), ["1a", "1b"])
            self.assertFalse((workspace / "draft_parts" / "fake_reader" / "exercise_1.failed.txt").exists())

    def test_exercise_with_only_incomplete_replies_saves_nothing(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(pipeline.LLM, "chat", side_effect=llm.IncompleteReply("stopped")) as chat:
            workspace = self.extracted_workspace(tmp)
            stale = workspace / "draft_parts" / "fake_reader" / "exercise_1.failed.txt"
            stale.parent.mkdir(parents=True)
            stale.write_text("a reply from an earlier run", encoding="utf-8")  # must not pass for this run's
            out = StringIO()
            with redirect_stdout(out), self.assertRaises(SystemExit) as caught:
                pipeline.main(["--fake", "decompose", str(workspace), "--model", "fake/reader", "--part", "1=1"])
            self.assertEqual(chat.call_count, 2)
            self.assertIn("exercise 1: no complete reply, nothing saved", out.getvalue())
            self.assertIn("No items for exercise(s) 1", str(caught.exception.code))
            folder = workspace / "draft_parts" / "fake_reader"
            self.assertEqual([p.name for p in folder.iterdir()], ["exercise_1.json"])  # what the failure cost
            cost = json.loads((folder / "exercise_1.json").read_text(encoding="utf-8"))
            self.assertEqual((cost["saved"], cost["requests"], cost["finish_reason"]), (False, 2, None))

    def test_cost_of_every_run_adds_up(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(pipeline.LLM, "chat", side_effect=llm.IncompleteReply("stopped")):
            workspace = self.extracted_workspace(tmp)
            for _ in range(2):
                with redirect_stdout(StringIO()), self.assertRaises(SystemExit):
                    pipeline.main(["--fake", "decompose", str(workspace), "--model", "fake/reader", "--part", "1=1"])
            cost = json.loads((workspace / "draft_parts" / "fake_reader" / "exercise_1.json").read_text())
            self.assertEqual((cost["requests"], cost["runs"]), (4, 2))

    def test_cost_record_adds_up_the_attempts_of_one_run(self):
        first = ("no items here", {"usage": {"completion_tokens": 5}, "finish_reason": "stop", "reasoning_chars": 7})
        second = (llm._fake_reply("fake/reader", "decompose", {"exercise": "1"}),
                  {"usage": {"completion_tokens": 11}, "finish_reason": "stop", "reasoning_chars": 3})
        replies = iter([first, second])
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(pipeline.LLM, "chat", side_effect=lambda *a, **k: next(replies)):
            workspace = self.extracted_workspace(tmp)
            self.run_pipeline("decompose", str(workspace), "--model", "fake/reader", "--parts-only", "--part", "1=1")
            cost = json.loads((workspace / "draft_parts" / "fake_reader" / "exercise_1.json").read_text())
            self.assertEqual((cost["requests"], cost["completion_tokens"], cost["reasoning_chars"], cost["saved"]),
                             (2, 16, 10, True))
            self.assertEqual(cost["prompt_version"], prompts.PREPARE_PROMPT_VERSION)

    def test_draft_from_other_pages_is_requested_again(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = self.extracted_workspace(tmp)
            self.run_pipeline("decompose", str(workspace), "--model", "fake/reader", "--parts-only", "--part", "1=1")
            output = self.run_pipeline("decompose", str(workspace), "--model", "fake/reader", "--parts-only",
                                       "--part", "1=1-2")  # the range was corrected since
            self.assertIn("made from pages 1-1, not 1-2; requesting it again", output)
            self.assertNotIn("reusing", output)
            cost = json.loads((workspace / "draft_parts" / "fake_reader" / "exercise_1.json").read_text())
            self.assertEqual((cost["first_page"], cost["last_page"], cost["runs"]), (1, 2, 1))

    def test_parts_only_keeps_the_drafts_without_combining_them(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = self.extracted_workspace(tmp)
            output = self.run_pipeline("decompose", str(workspace), "--model", "fake/decomposer", "--parts-only",
                                       "--part", "1=1", "--part", "2=2")
            self.assertIn("items.draft.txt not written (--parts-only)", output)
            self.assertFalse((workspace / "items.draft.txt").exists())
            self.assertTrue((workspace / "draft_parts" / "fake_decomposer" / "exercise_2.json").exists())


class LaterSteps(WorkspaceTest):
    """The guard for solutions, check, solve, grade, report and view, and a run of every step."""

    def test_steps_that_send_solutions_refuse_models_not_run_by_cscs(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pipeline.LLM, "chat") as chat:
            env = Path(tmp) / "remote.env"
            env.write_text("API_BASE_URL=https://serving.example.org/v1\nSWISSAI_RESEARCH_API_KEY=x\n")
            workspace = self.planted_workspace(tmp)
            (workspace / "extracted.txt").write_text((FIXTURES / "extracted.txt").read_text(encoding="utf-8"))
            self.run_pipeline("check", str(workspace))
            for step in (["outline"], ["decompose", "--part", "1=1"], ["grade"]):
                with redirect_stdout(StringIO()), self.assertRaises(SystemExit) as caught:
                    pipeline.main(["--env", str(env), step[0], str(workspace), "--model", "RCP-AIaaS/some-model",
                                   *step[1:]])
                self.assertIn("RCP-AIaaS/some-model is not run by CSCS", str(caught.exception.code), step)
            chat.assert_not_called()

    def test_a_model_on_this_mac_may_receive_solutions(self):
        outline = (llm._fake_reply("fake/x", "outline", {}), reply_info())
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pipeline.LLM, "chat", return_value=outline):
            workspace = self.extracted_workspace(tmp)
            with redirect_stdout(StringIO()):
                pipeline.main(["--env", str(ROOT / "ollama.env"), "outline", str(workspace), "--model", "qwen3:8b"])
            self.assertTrue((workspace / "outline.txt").exists())

    def test_steps_without_their_input_say_which_step_comes_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            for step, extra in (("solve", ["--models", "fake/a", "--course", "X"]), ("grade", ["--model", "fake/g"]),
                                ("report", []), ("view", ["--solver", "fake/a"])):
                with redirect_stdout(StringIO()), self.assertRaises(SystemExit) as caught:
                    pipeline.main(["--fake", step, tmp, *extra])
                self.assertIn("not found. Run check first.", str(caught.exception.code), step)

    def test_grader_gets_the_schema_unless_switched_off(self):
        sent, limits = [], set()

        def chat(self_, model, messages, task, meta=None, **kwargs):
            sent.append(kwargs.get("response_format"))
            limits.add(kwargs.get("max_tokens"))
            info = {"usage": {"completion_tokens": 7}, "finish_reason": "stop", "reasoning_chars": 42}
            return llm._fake_reply(model, task, meta or {}), info

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pipeline.LLM, "chat", chat):
            workspace = self.planted_workspace(tmp)
            self.run_pipeline("check", str(workspace))
            self.run_pipeline("grade", str(workspace), "--model", "fake/grader")
            self.run_pipeline("grade", str(workspace), "--model", "fake/other-grader", "--no-schema")

            self.assertEqual(sent, [exam_items.GRADE_SCHEMA] * 5 + [None] * 5)
            self.assertEqual(limits, {16000})  # room for the grader's reasoning by default
            grade = json.loads((workspace / "grades" / "fake_grader" / "planted-errors" / "run1" / "1a.json").read_text())
            self.assertEqual((grade["schema"], grade["reasoning_chars"], grade["usage"]),
                             (True, 42, {"completion_tokens": 7}))

    def test_grades_of_two_graders_are_kept_apart(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = self.planted_workspace(tmp)
            self.run_pipeline("check", str(workspace))
            self.run_pipeline("grade", str(workspace), "--model", "fake/grader")
            second = self.run_pipeline("grade", str(workspace), "--model", "fake/other-grader")
            self.run_pipeline("report", str(workspace))

            self.assertIn("5 graded, 0 already there", second)
            self.assertEqual(sorted(p.name for p in (workspace / "grades").iterdir()),
                             ["fake_grader", "fake_other-grader"])
            with (workspace / "report_summary.csv").open(encoding="utf-8") as f:
                summary = list(csv.DictReader(f))
            solvers = ["planted-errors", "planted-self-correction", "planted-unsupported-result"]
            self.assertEqual(sorted((row["grader_model"], row["solver_model"]) for row in summary),
                             [(grader, solver) for grader in ("fake/grader", "fake/other-grader") for solver in solvers])

    def test_report_gives_no_percentage_for_incomplete_gradings(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = self.planted_workspace(tmp)
            self.run_pipeline("check", str(workspace))
            self.run_pipeline("grade", str(workspace), "--model", "fake/grader")
            output = self.run_pipeline("report", str(workspace))

            with (workspace / "report_summary.csv").open(encoding="utf-8") as f:
                summary = {row["solver_model"]: row for row in csv.DictReader(f)}
            # planted-errors answered all three items; the other two planted solvers answered only item 1a.
            self.assertEqual((summary["planted-errors"]["items_graded"], summary["planted-errors"]["percent"]),
                             ("3/3", "62.5"))
            self.assertEqual((summary["planted-self-correction"]["items_graded"],
                              summary["planted-self-correction"]["percent"]), ("1/3", ""))
            self.assertIn("planted-self-correction run1, graded by fake/grader: incomplete", output)

    def test_a_second_grader_can_check_one_solver(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = self.planted_workspace(tmp)
            self.run_pipeline("check", str(workspace))
            output = self.run_pipeline("grade", str(workspace), "--model", "fake/grader",
                                       "--solvers", "planted-self-correction")

            self.assertIn("1 graded, 0 already there", output)
            self.assertEqual([p.name for p in (workspace / "grades" / "fake_grader").iterdir()],
                             ["planted-self-correction"])

            self.run_pipeline("grade", str(workspace), "--model", "fake/grader")  # the other models' answers
            again = self.run_pipeline("grade", str(workspace), "--model", "fake/grader",
                                      "--solvers", "planted-self-correction")
            self.assertIn("0 graded, 1 already there", again)  # not the other models' grades as well

    def test_view_shows_answers_and_hides_grades_unless_asked(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = self.planted_workspace(tmp)
            self.run_pipeline("check", str(workspace))
            self.run_pipeline("grade", str(workspace), "--model", "fake/grader")
            path = workspace / "answers" / "planted-errors" / "run1" / "1b.json"
            answer = json.loads(path.read_text(encoding="utf-8"))
            answer["answer"] += " Note: <b>x</b> < y."
            path.write_text(json.dumps(answer), encoding="utf-8")
            self.run_pipeline("view", str(workspace), "--solver", "planted-errors")
            self.run_pipeline("view", str(workspace), "--solver", "planted-errors", "--grades")

            blind = (workspace / "view" / "planted-errors-run1.html").read_text(encoding="utf-8")
            graded = (workspace / "view" / "planted-errors-run1-grades.html").read_text(encoding="utf-8")
            self.assertEqual(re.findall(r"<h2>Item (\S+) ", blind), ["1a", "1b", "2"])
            self.assertIn("mathjax@3.2.2", blind)
            self.assertIn("&lt;b&gt;x&lt;/b&gt; &lt; y.", blind)
            self.assertNotIn("Grade by", blind)
            self.assertIn("Grade by fake/grader", graded)

    def test_synthetic_exam_runs_through_every_step(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp) / "synthetic"
            workspace.mkdir()
            (workspace / "extracted.txt").write_text((FIXTURES / "extracted.txt").read_text(encoding="utf-8"))

            self.run_pipeline("outline", str(workspace), "--model", "fake/decomposer")
            self.run_pipeline("decompose", str(workspace), "--model", "fake/decomposer")  # exercises from the outline
            draft = (workspace / "items.draft.txt").read_text(encoding="utf-8")
            (workspace / "items.txt").write_text(draft, encoding="utf-8")  # the review step, done by a person
            self.run_pipeline("check", str(workspace))
            self.run_pipeline("solve", str(workspace), "--models", "fake/solver-a,fake/solver-b",
                              "--runs", "2", "--course", "Synthetic ML")
            rerun = self.run_pipeline("solve", str(workspace), "--models", "fake/solver-a,fake/solver-b",
                                      "--runs", "2", "--course", "Synthetic ML")
            self.run_pipeline("grade", str(workspace), "--model", "fake/grader")
            self.run_pipeline("report", str(workspace))

            self.assertIn("0 answered, 12 already there", rerun)
            self.assertEqual(len(list((workspace / "answers").glob("*/run*/*.json"))), 12)
            self.assertEqual(len(list((workspace / "grades" / "fake_grader").glob("*/run*/*.json"))), 12)
            answer = json.loads((workspace / "answers" / "fake_solver-a" / "run1" / "1a.json").read_text())
            self.assertNotIn("<think>", answer["answer"])
            with (workspace / "report_summary.csv").open(encoding="utf-8") as f:
                summary = list(csv.DictReader(f))
            self.assertEqual(len(summary), 4)
            # The fake grader withholds the last step of each item, which loses 3 of the 8 points.
            self.assertEqual({row["points"] for row in summary}, {"5"})


class DecomposerBench(WorkspaceTest):
    """decomposer-bench and decomposer-report: comparing models as decomposer."""

    def test_decomposer_bench_compares_models_and_continues_where_it_stopped(self):
        with tempfile.TemporaryDirectory() as tmp:
            exam, bench = self.bench_exam(tmp), Path(tmp) / "decomposer-bench"
            models = ["--models", "fake/reader", "--text-models", "fake/texter"]
            output = self.run_pipeline("decomposer-bench", str(bench), "--exams", str(exam), *models)
            self.assertIn("fake/reader: complete", output)
            self.assertIn("fake/texter: complete", output)
            copy = bench / "synthetic"
            self.assertTrue((copy / "reference.txt").exists() and (copy / "pages").is_symlink())
            self.assertTrue((copy / "outlines" / "fake_reader" / "outline.json").exists())
            self.assertEqual(sorted(p.name for p in (copy / "draft_parts").iterdir()),
                             ["fake_reader-images", "fake_texter"])
            with (bench / "results" / "outline.csv").open(encoding="utf-8") as f:
                self.assertEqual({row["usable"] for row in csv.DictReader(f)}, {"1.0"})
            for chart in ("decompose.svg", "decompose_cost.svg", "outline.svg"):
                svg = (bench / "results" / chart).read_text(encoding="utf-8")
                ElementTree.fromstring(svg)  # well-formed, so that browsers and GitHub show it
                self.assertIn("reader", svg)
                self.assertNotIn("likelihood", svg)  # names and numbers only
            self.assertIn("reader (images)", (bench / "results" / "decompose.svg").read_text(encoding="utf-8"))

            # A draft whose items no longer add up to the exercise's 5 points.
            draft = copy / "draft_parts" / "fake_texter" / "exercise_1.txt"
            text = draft.read_text(encoding="utf-8").replace("max_points: 3", "max_points: 2", 1)
            draft.write_text(text.replace("1 | Writes down the log-likelihood\n", "", 1), encoding="utf-8")
            report = self.run_pipeline("decomposer-report", str(bench))
            self.assertNotIn("likelihood", report)  # names and numbers only
            with (bench / "results" / "decompose_exercises.csv").open(encoding="utf-8") as f:
                rows = {(row["model"], row["exercise"]): row for row in csv.DictReader(f)}
            self.assertEqual((rows["fake_texter", "1"]["status"], rows["fake_texter", "1"]["points"],
                              rows["fake_texter", "1"]["same_structure_as_reference"]), ("points differ", "4", "no"))
            self.assertEqual(rows["fake_reader", "1"]["status"], "ok")
            with (bench / "results" / "decompose.csv").open(encoding="utf-8") as f:
                usable = {row["model"]: row["usable"] for row in csv.DictReader(f)}
            self.assertEqual(usable, {"fake_reader": "2", "fake_texter": "1"})

            # A draft cut off at the token limit is kept, but not counted as usable.
            cost_file = copy / "draft_parts" / "fake_reader-images" / "exercise_2.json"
            cost = json.loads(cost_file.read_text(encoding="utf-8"))
            cost_file.write_text(json.dumps(cost | {"finish_reason": "length"}), encoding="utf-8")
            self.run_pipeline("decomposer-report", str(bench))
            with (bench / "results" / "decompose.csv").open(encoding="utf-8") as f:
                reader = {row["model"]: row for row in csv.DictReader(f)}["fake_reader"]
            self.assertEqual((reader["usable"], reader["cut_off"]), ("1", "1"))

            # The pages link is made again when the exam's workspace has moved, instead of failing.
            (copy / "pages").unlink()
            (copy / "pages").symlink_to(Path(tmp) / "gone", target_is_directory=True)
            self.run_pipeline("decomposer-bench", str(bench), "--exams", str(exam), *models)  # nothing left to request
            self.assertEqual((copy / "pages").readlink(), (exam / "pages").resolve())  # /tmp is a link on macOS
            log = (bench / "logs" / "fake_reader.log").read_text(encoding="utf-8")
            self.assertEqual(log.count("outline of synthetic"), 1)
            self.assertEqual(log.count("reusing"), 2)

    def test_a_model_that_never_ran_counts_as_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            exam, bench = self.bench_exam(tmp), Path(tmp) / "decomposer-bench"
            self.run_pipeline("decomposer-bench", str(bench), "--exams", str(exam), "--models", "fake/reader")
            plan = json.loads((bench / "bench.json").read_text(encoding="utf-8"))
            plan["synthetic"]["fake/stopped"] = ["images"]  # as if its thread had stopped before this exam
            (bench / "bench.json").write_text(json.dumps(plan), encoding="utf-8")
            self.run_pipeline("decomposer-report", str(bench))
            with (bench / "results" / "decompose.csv").open(encoding="utf-8") as f:
                rows = {row["model"]: row for row in csv.DictReader(f)}
            self.assertEqual((rows["fake_stopped"]["drafted"], rows["fake_stopped"]["exercises"]), ("0", "2"))
            with (bench / "results" / "outline.csv").open(encoding="utf-8") as f:
                self.assertEqual({row["model"]: row["written"] for row in csv.DictReader(f)},
                                 {"fake_reader": "yes", "fake_stopped": "no"})

    def test_outline_models_only_outline(self):
        with tempfile.TemporaryDirectory() as tmp:
            exam, bench = self.bench_exam(tmp), Path(tmp) / "decomposer-bench"
            output = self.run_pipeline("decomposer-bench", str(bench), "--exams", str(exam), "--models", "fake/reader",
                                       "--outline-models", "fake/outliner")
            self.assertIn("fake/outliner: complete", output)
            self.assertTrue((bench / "synthetic" / "outlines" / "fake_outliner" / "outline.txt").exists())
            self.assertEqual([p.name for p in (bench / "synthetic" / "draft_parts").iterdir()], ["fake_reader-images"])
            with (bench / "results" / "outline.csv").open(encoding="utf-8") as f:
                self.assertEqual({row["model"] for row in csv.DictReader(f)}, {"fake_reader", "fake_outliner"})
            with (bench / "results" / "decompose.csv").open(encoding="utf-8") as f:
                self.assertEqual({row["model"] for row in csv.DictReader(f)}, {"fake_reader"})

    def test_models_count_only_on_the_exams_they_were_given(self):
        with tempfile.TemporaryDirectory() as tmp:
            first, bench = self.bench_exam(tmp), Path(tmp) / "decomposer-bench"
            second = Path(tmp) / "other" / "second"
            shutil.copytree(first, second)
            self.run_pipeline("decomposer-bench", str(bench), "--exams", str(first), "--models", "fake/one")
            self.run_pipeline("decomposer-bench", str(bench), "--exams", str(second), "--models", "fake/two")
            with (bench / "results" / "decompose.csv").open(encoding="utf-8") as f:
                self.assertEqual(sorted((row["exam"], row["model"]) for row in csv.DictReader(f)),
                                 [("second", "fake_two"), ("synthetic", "fake_one")])

            # A bench.json of the first version, which paired every model with every exam, is still read.
            (bench / "bench.json").write_text(json.dumps({"exams": ["synthetic"], "models": {"fake/one": ["images"]}}))
            self.assertEqual(decomposer_bench.read_bench_plan(bench), {"synthetic": {"fake/one": ["images"]}})

    def test_ranking_counts_each_exam_once(self):
        # Model a: all of a one-exercise exam and none of a ten-exercise one; b: half of each. Pooled over all
        # exercises b would lead (5/12 against 1/11), but per exam a does (mean 0.5 against 0.45).
        rows = [{"exam": exam, "model": model, "mode": "images", "exercises": n, "usable": usable, "drafted": n,
                 "tokens": 0, "minutes": 0.0}
                for model, exam, n, usable in (("a", "small", 1, 1), ("a", "large", 10, 0),
                                               ("b", "small", 2, 1), ("b", "large", 10, 4))]
        ranking = decomposer_bench.rank_decomposers(rows)
        self.assertEqual([(entry["model"], entry["mean_share"]) for entry in ranking], [("a", 0.5), ("b", 0.45)])
        self.assertEqual(decomposer_bench.rank_decomposers([]), [])

    def test_reference_items_go_to_the_longest_matching_exercise(self):
        block = ("=== item {} ===\nmax_points: 1\ntype: explanation\nneeds_review: no\n--- question ---\nq\n"
                 "--- solution ---\ns\n--- rubric ---\n1 | r\n")
        text = "".join(block.format(item_id) for item_id in ("I", "Ia", "IIa", "IIIb", "IV", "10a", "1b", "Q2"))
        found, unmatched = decomposer_bench.reference_by_exercise(text, ["I", "II", "III", "IV", "1", "10", "7"])
        self.assertEqual({label: [item["id"] for item in items] for label, items in found.items()},
                         {"I": ["I", "Ia"], "II": ["IIa"], "III": ["IIIb"], "IV": ["IV"], "1": ["1b"], "10": ["10a"]})
        self.assertEqual(unmatched, 1)  # Q2; exercise 7 has no reviewed items and is left out

    def test_decomposer_bench_refuses_models_not_run_by_cscs(self):
        with tempfile.TemporaryDirectory() as tmp:
            exam, bench = self.bench_exam(tmp), Path(tmp) / "decomposer-bench"
            for option in ("--models", "--text-models", "--outline-models"):
                with redirect_stdout(StringIO()), self.assertRaises(SystemExit) as caught:
                    pipeline.main(["decomposer-bench", str(bench), "--exams", str(exam), option, "RCP-AIaaS/some-model"])
                self.assertIn("RCP-AIaaS/some-model refused", str(caught.exception.code))
            self.assertFalse((bench / "logs").exists())

    def test_decomposer_bench_refuses_exams_with_the_same_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = self.bench_exam(tmp)
            second = Path(tmp) / "other" / "synthetic"
            shutil.copytree(first, second)
            with redirect_stdout(StringIO()), self.assertRaises(SystemExit) as caught:
                pipeline.main(["--fake", "decomposer-bench", str(Path(tmp) / "decomposer-bench"),
                               "--exams", str(first), str(second),
                               "--models", "fake/reader"])
            self.assertIn("the names must differ", str(caught.exception.code))

    def test_decomposer_bench_refuses_an_exam_without_a_checked_outline(self):
        with tempfile.TemporaryDirectory() as tmp:
            exam, bench = self.extracted_workspace(tmp), Path(tmp) / "decomposer-bench"
            for outline, expected in ((None, "no outline.txt"), ("1=1:5\n2=9:3\n", "outline.txt has 1 problem(s)")):
                if outline:
                    (exam / "outline.txt").write_text(outline, encoding="utf-8")
                with redirect_stdout(StringIO()), self.assertRaises(SystemExit) as caught:
                    pipeline.main(["--fake", "decomposer-bench", str(bench), "--exams", str(exam),
                                   "--text-models", "fake/x"])
                self.assertIn(expected, str(caught.exception.code))
            self.assertFalse((bench / "logs").exists())


if __name__ == "__main__":
    unittest.main()
