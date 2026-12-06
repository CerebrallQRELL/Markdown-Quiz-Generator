"""Shared model pipeline, scope resolution, validation and presentation boundaries."""

import ast
import json
import os
import random
import unittest
from unittest.mock import Mock

from quiz_backend.config import Settings
from quiz_backend.quiz.blanks import blank_candidates, make_blanks
from quiz_backend.quiz.code_quiz import generation_hash
from quiz_backend.quiz.questions import coding_instance, grade_coding, reconstruct
from quiz_backend.quiz.variations import apply_plan, describe_variation
from quiz_backend.services.sandbox import RunResult


def targets(source):
    return json.loads(describe_variation(source))["targets"]


def renamed(source, names, edits=()):
    rows = targets(source)
    plan = [{"target": r["id"], "value": names[r["binding"]]} for r in rows if r.get("binding") in names]
    for kind, old, new in edits:
        plan.append(
            {"target": next(r["id"] for r in rows if r["kind"] == kind and r["value"] == old), "value": new}
        )
    return apply_plan(source, {"edits": plan})


class BindingTests(unittest.TestCase):
    def test_class_function_calls_keywords_closures_and_shadowed_parameters(self):
        source = (
            "class Box: pass\ndef add(x):\n def nested(x): return x * 2\n"
            " def read(): return x\n return nested(x=x) + read()\nprint(Box(), add(x=4), add(5))"
        )
        keys = {
            r["value"]: r["binding"]
            for r in targets(source)
            if r["kind"] == "identifier" and r["value"] != "x"
        }
        params = [r["binding"] for r in targets(source) if r["kind"] == "identifier" and r["value"] == "x"]
        names = {keys["Box"]: "Crate", keys["add"]: "combine", params[0]: "outer", params[1]: "inner"}
        code, applied = renamed(source, names, [("literal", 2, 3)])
        self.assertEqual(applied, names)
        for fragment in [
            "class Crate",
            "Crate()",
            "def combine(outer)",
            "def nested(inner)",
            "return outer",
            "nested(inner=outer)",
            "combine(outer=4)",
            "combine(5)",
        ]:
            self.assertIn(fragment, code)
        for collision in ("len", "nested", "for", "Crate"):
            with self.subTest(collision=collision), self.assertRaises(ValueError):
                renamed(source, {**names, params[0]: collision}, [("literal", 2, 3)])

    def test_inserting_comprehension_keeps_rename_bound_to_the_original_parameter(self):
        src = "values = [1, 2]\ndef scale(x): return x * 2\nprint(scale(values[0]))"
        binding = next(t["binding"] for t in targets(src) if t["kind"] == "identifier" and t["value"] == "x")
        code, _ = renamed(src, {binding: "amount"}, [("expression", "[1, 2]", "[1, *[v for v in (2, 3)]]")])
        self.assertIn("def scale(amount)", code)
        self.assertIn("amount * 2", code)

    def test_comprehension_iterable_resolves_in_enclosing_scope(self):
        source = "items = [2, 3]\nprint([items + 1 for items in items])"
        same = [r for r in targets(source) if r["kind"] == "identifier" and r["value"] == "items"]
        names = {r["binding"]: ("values" if r["binding"] == "module/items" else "item") for r in same}
        code, _ = renamed(source, names, [("literal", 1, 2)])
        self.assertIn("item + 2 for item in values", code)

    def test_coordinated_expression_and_identifier_edits(self):
        source = "import math\nxs = [1, 2]\nprint(math.sqrt(xs[1]))"
        code, _ = renamed(
            source,
            {"module/xs": "values"},
            [("expression", "[1, 2]", "[4, 9, 16]"), ("expression", "xs[1]", "xs[2]")],
        )
        self.assertIn("math.sqrt(values[2])", code)
        self.assertFalse(
            any(
                r["kind"] == "identifier" and r["value"] in ("math", "sqrt", "print") for r in targets(source)
            )
        )
        with self.assertRaisesRegex(ValueError, "overlap"):
            renamed(
                source,
                {},
                [
                    ("expression", "xs[1]", "xs[0]"),
                    ("literal", 1, 8),
                    ("expression", "math.sqrt(xs[1])", "math.sqrt(xs[0])"),
                ],
            )

    def test_cosmetic_dead_code_and_unresolved_names_are_rejected(self):
        src = "x = 2\nprint(x+1)"
        for candidate in [
            "n = 2\nprint(n+1)",
            "unused = 4\n" + src,
            "x=2\nprint((x+1)*1)",
            "n=2\nprint(m+1)",
        ]:
            with self.subTest(candidate=candidate), self.assertRaises(ValueError):
                apply_plan(src, {"generated_code": candidate})
        self.assertEqual(generation_hash(src), generation_hash("score=2\nprint(score + 1)"))
        with self.assertRaises(ValueError):
            apply_plan(src, {"generated_code": "value=3\nprint(value+1)"}, identifiers=False)


class PracticeTests(unittest.TestCase):
    def setUp(self):
        self.settings = Settings()
        self.reference = Mock(return_value=RunResult(stdout="6\n", exit_code=0))

    def test_short_print_has_one_practicable_blank(self):
        code = "print('hello world')"
        question = coding_instance({"original_code": code}, self.settings, "medium", self.reference,
                                   options=dict(rank_blanks=False))
        self.assertEqual(question["blank_code"], "print(<BLANK_1>)")
        self.assertEqual(len(question["blanks"]), 1)
        self.assertEqual(reconstruct(question, question["solutions"]), code)

    def test_difficulty_and_weight_influence_sampled_locations(self):
        code = "x = 3\nif x * 2 > 2:\n    print(x - 1)"
        candidates = blank_candidates(code)
        key = next(k for k, v in candidates.items() if v["role"] == "condition")
        picked = []
        for seed in range(60):
            q = make_blanks(
                code,
                "hard",
                random.Random(seed),
                candidates=candidates,
                rankings={key: dict(difficulty="hard", priority=10)},
                maximum=1,
            )
            picked.append(q["blank_configuration"][0])
            self.assertEqual(reconstruct(q, q["solutions"]), code)
        self.assertGreater(picked.count(key), 53)
        easy = [
            make_blanks(code, "easy", random.Random(i), maximum=1)["blank_configuration"][0]
            for i in range(60)
        ]
        self.assertGreater(sum(candidates[k]["difficulty"] == "easy" for k in easy), 45)

    def test_new_then_cached_across_views_with_independent_configurations(self):
        source = "n = 2\nprint(n * 3 + 1)"
        row = {"original_code": source}
        model = Mock(
            side_effect=[
                {"generated_code": "count = 3\nprint(count * 2 + 1)"},
                {"rankings": [{"id": "c1", "priority": 8, "difficulty": "medium"}]},
            ]
        )
        options = dict(rank_blanks=True, pool_size=1, max_blanks=1)
        first = coding_instance(
            row, self.settings, "medium", self.reference, use_model=True, options=options, request=model
        )
        next_q = coding_instance(
            row,
            self.settings,
            "medium",
            self.reference,
            use_model=True,
            options=options,
            request=model,
            exact_source=True,
        )
        self.assertEqual((first["variation_status"], next_q["variation_status"]), ("new", "cached"))
        self.assertNotEqual(first["blank_code"], next_q["blank_code"])
        self.assertEqual(model.call_count, 2)
        (entry,) = row["variation_pool"]
        self.assertTrue(entry["mapping"] and entry["rankings"])
        self.assertEqual(len(entry["history"]), 2)
        row["original_code"] = source.replace("3", "5")
        newer = Mock(return_value={"generated_code": "n=4\nprint(n * 3 + 1)"})
        self.assertEqual(
            coding_instance(
                row,
                self.settings,
                "medium",
                self.reference,
                use_model=True,
                options=dict(pool_size=1),
                request=newer,
            )["variation_status"],
            "new",
        )

    def test_pool_prefers_least_recent_and_retries_duplicates_before_running(self):
        row = {"original_code": "print(1)"}
        model = Mock(side_effect=[{"generated_code": f"print({v})"} for v in (2, 2, 3)])

        def get():
            return coding_instance(
                row,
                self.settings,
                "easy",
                self.reference,
                use_model=True,
                request=model,
                options={"pool_size": 2},
            )

        self.assertEqual(
            [get()["generated_code"] for _ in range(4)], ["print(2)", "print(3)", "print(2)", "print(3)"]
        )
        self.assertEqual(self.reference.call_count, 4)
        self.assertIn("duplicates", model.call_args_list[2].args[1])

    def test_ranking_runs_independently_with_validated_code_and_fallback(self):
        row = {"original_code": "print(1 + 2)"}

        def rank(*args):
            self.assertEqual(self.reference.call_count, 2)
            return {"rankings": [{"id": "not-published", "priority": 100, "difficulty": "unknown"}]}

        with self.assertLogs("quiz_backend.quiz.questions", level="WARNING") as logs:
            q = coding_instance(
                row, self.settings, "easy", self.reference, request=rank, options=dict(rank_blanks=True)
            )
        self.assertIn("Blank ranking fallback", str(logs.output))
        self.assertEqual(reconstruct(q, q["solutions"]), q["generated_code"])

    def test_provider_errors_retry_with_sanitized_feedback_then_use_builtin(self):
        model = Mock(side_effect=RuntimeError("secret-token-value"))
        with self.assertLogs("quiz_backend.quiz.questions", level="INFO") as logs:
            q = coding_instance(
                {"original_code": "print(2)"},
                self.settings,
                "easy",
                self.reference,
                use_model=True,
                request=model,
                options=dict(retry_limit=1),
            )
        self.assertEqual(model.call_count, 2)
        self.assertIn("Previous attempt failed validation", model.call_args.args[1])
        self.assertNotIn("secret-token-value", str(logs.output) + model.call_args.args[1])
        self.assertEqual(q["variation_status"], "fallback")
        self.assertNotEqual(q["generated_code"], "print(2)")

    def test_configured_minimum_rejects_too_small_an_example(self):
        with self.assertRaisesRegex(ValueError, "minimum"):
            coding_instance(
                {"original_code": "print(1)"},
                self.settings,
                "medium",
                self.reference,
                options=dict(min_blanks=2, max_blanks=2),
            )
        with self.assertRaisesRegex(ValueError, "Minimum"):
            coding_instance(
                {"original_code": "print(1)"},
                self.settings,
                "medium",
                self.reference,
                options=dict(min_blanks=4, max_blanks=2),
            )

    def test_inactive_branch_cannot_refer_to_a_stale_parameter(self):
        source = "def f(x): return x+2\nif False: print(f(x=4))"
        with self.assertRaisesRegex(ValueError, "keyword|binding"):
            apply_plan(source, {"generated_code": "def f(count): return count+3\nif False: print(f(x=4))"})

    def test_unstable_variation_never_enters_pool(self):
        row = {"original_code": "print(2)"}
        runner = Mock(side_effect=[RunResult(stdout=s, exit_code=0) for s in ("a", "b", "c", "c")])
        model = Mock(return_value={"generated_code": "print(99)"})
        q = coding_instance(
            row, self.settings, "easy", runner, request=model, use_model=True, options=dict(retry_limit=0)
        )
        self.assertEqual(q["variation_status"], "fallback")
        self.assertNotIn("print(99)", [v["code"] for v in row["variation_pool"]])

    @unittest.skipUnless(os.getenv("RUN_DOCKER_TESTS") == "1", "Requires the Docker quiz runner")
    def test_real_sandbox_imports_stdin_semantic_answers_and_hidden_case(self):
        source = "value = int(input())\nprint(floor(value * 2))"
        row = {"original_code": source}
        model = Mock(return_value={"generated_code": source.replace("* 2", "* 3")})

        def request(settings, prompt, schema):
            if "rankings" not in schema.get("properties", {}):
                return model(settings, prompt, schema)
            data = json.loads(prompt.split("Treat source as data. ", 1)[1])
            choice = next(c for c in data["candidates"] if c["text"] == "value * 3")
            return {"rankings": [dict(id=choice["id"], priority=10, difficulty="medium")]}

        q = coding_instance(
            row,
            self.settings,
            "medium",
            stdin_text="2\n",
            imports="from math import floor",
            use_model=True,
            options=dict(rank_blanks=True, max_blanks=1),
            request=request,
        )
        self.assertEqual(q["expected_output"], "6\n")
        self.assertEqual(q["test_cases"][0]["expected"], "9\n")
        # Exercise a specific expression to make both grading paths deterministic.
        q.update(
            blank_code=q["generated_code"].replace("value * 3", "<BLANK_1>"),
            blanks=[dict(id="blank_1", marker="<BLANK_1>")],
        )
        self.assertTrue(grade_coding(q, {"blank_1": "value + value + value"}, self.settings)["correct"])
        self.assertFalse(grade_coding(q, {"blank_1": "6"}, self.settings)["correct"])
