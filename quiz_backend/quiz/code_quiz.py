"""Compatibility adapters for persisted CLI quizzes with a single <BLANK> marker."""

from .blanks import make_blanks
from .python_source import parse_program
from .questions import coding_instance, grade_coding, prepare_output
from .variations import normalized_structure
from ..notes.parser import digest
from ..services.ollama import request_json
from ..services.sandbox import RunResult, run_in_sandbox

MARKER = "<BLANK>"


def generation_hash(code):
    return digest(normalized_structure(parse_program(code)))


def create_blank(code, difficulty):
    question = make_blanks(code, difficulty, maximum=1)
    return dict(
        generated_code=code,
        blank_code=question["blank_code"].replace("<BLANK_1>", MARKER),
        answer=question["solutions"]["blank_1"],
    )


def single_question(record):
    if record["blank_code"].count(MARKER) != 1:
        raise ValueError("Saved code quiz has an invalid blank; regenerate it.")
    return dict(record, blanks=[dict(id="answer", marker=MARKER)], solutions={"answer": record["answer"]})


def validate_candidate(candidate, record, settings, runner=run_in_sandbox):
    if not isinstance(candidate, dict) or not all(
        isinstance(candidate.get(k), str) and candidate[k].strip()
        for k in ("generated_code", "blank_code", "answer")
    ):
        raise ValueError("Missing or invalid code fields.")
    question = single_question(candidate)
    code = candidate["generated_code"]
    if candidate["blank_code"].replace(MARKER, candidate["answer"]) != code:
        raise ValueError("Inserting the answer must reconstruct generated_code exactly.")
    signature = generation_hash(code)
    if signature in {
        generation_hash(record["original_code"]),
        record.get("generation_hash"),
        *record.get("previous_generation_hashes", []),
    }:
        raise ValueError("Generated code duplicates the source or a previous generation.")
    verified = prepare_output(question, settings, runner=runner, defer_input=False)
    return dict(candidate, generation_hash=signature, expected_output=verified["expected_output"])


def generate_code_quiz(
    record, settings, difficulty="medium", request=request_json, runner=run_in_sandbox, *, fresh=True
):
    question = coding_instance(
        record,
        settings,
        difficulty,
        runner,
        use_model=True,
        request=request,
        require_variation=fresh,
        options={"max_blanks": 1},
    )
    previous = list(record.get("previous_generation_hashes", []))
    if record.get("generation_hash"):
        previous.append(record["generation_hash"])
    record.update(
        generated_code=question["generated_code"],
        blank_code=question["blank_code"].replace("<BLANK_1>", MARKER),
        answer=question["solutions"]["blank_1"],
        difficulty=difficulty,
        expected_output=question["expected_output"],
        test_cases=question["test_cases"],
        generation_hash=generation_hash(question["generated_code"]),
        previous_generation_hashes=list(dict.fromkeys(previous))[-64:],
    )
    return record


def grade_answer(record, answer, settings, runner=run_in_sandbox):
    result = grade_coding(single_question(record), {"answer": answer}, settings, runner)
    return result["correct"], RunResult(
        stdout=result["stdout"],
        stderr=result["stderr"],
        exit_code=result.get("exit_code", -1),
        timed_out=result.get("timed_out", False),
        output_limited=result.get("output_limited", False),
    )
