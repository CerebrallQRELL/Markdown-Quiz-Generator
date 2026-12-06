"""Educational AST spans shared by inline, sidebar and saved single-blank quizzes."""

import ast
from bisect import bisect_right
import logging
import random
import re

from .python_source import node_span, parse_program, source_offsets

log = logging.getLogger(__name__)
LEVELS = ("easy", "medium", "hard")
RANK_SCHEMA = {
    "type": "object",
    "required": ["rankings"],
    "properties": {
        "rankings": {
            "type": "array",
            "maxItems": 96,
            "items": {
                "type": "object",
                "required": ["id", "priority", "difficulty"],
                "properties": {
                    "id": {"type": "string"},
                    "priority": {"type": "integer", "minimum": 1, "maximum": 10},
                    "difficulty": {"enum": list(LEVELS)},
                },
            },
        }
    },
}


def blank_byte_budget(raw):
    """Leave context visible while allowing one literal in a short example."""
    return max(len(raw) * 0.55, min(24, len(raw) * 0.8))


def blank_candidates(code):
    if re.search(r"<BLANK(?:_\d+)?>", code):
        raise ValueError("Source contains a reserved blank marker.")
    tree = parse_program(code)
    raw, starts = source_offsets(code)
    spans = {}
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}

    def add(start, end, role, level, priority):
        if start >= end or end - start > min(360, max(2, blank_byte_budget(raw))):
            return
        if (start, end) not in spans or spans[start, end]["priority"] < priority:
            spans[start, end] = dict(start=start, end=end, role=role, difficulty=level, priority=priority)

    keywords = {ast.If: "if", ast.For: "for", ast.While: "while", ast.Return: "return"}
    for node in ast.walk(tree):
        keyword = keywords.get(type(node))
        if keyword:
            start, end = node_span(node, starts)
            if raw[start:end].startswith(keyword.encode()):
                add(start, start + len(keyword), "control-flow keyword", "easy", 6)
        if not isinstance(node, ast.expr) or not hasattr(node, "lineno"):
            continue
        parent = parents.get(node)
        if isinstance(parent, ast.JoinedStr) or isinstance(node, ast.FormattedValue):
            continue
        if isinstance(getattr(node, "ctx", None), (ast.Store, ast.Del)):
            continue
        start, end = node_span(node, starts)
        if isinstance(node, (ast.BinOp, ast.Compare, ast.BoolOp)):
            operands = (
                [node.left, node.right]
                if isinstance(node, ast.BinOp)
                else [node.left, *node.comparators]
                if isinstance(node, ast.Compare)
                else node.values
            )
            for left, right in zip(operands, operands[1:]):
                a, b = node_span(left, starts)[1], node_span(right, starts)[0]
                gap = raw[a:b]
                match = re.fullmatch(
                    rb"\s*(\*\*|//|[<>!=]=|[+*/%<>@&|^-]|and|or|is(?: not)?|(?:not )?in)\s*", gap
                )
                if match:
                    add(a + match.start(1), a + match.end(1), "operator", "easy", 8)
        is_condition = (
            getattr(parent, "test", None) is node
            or isinstance(parent, ast.comprehension)
            and node in parent.ifs
        )
        is_loop = isinstance(parent, (ast.For, ast.comprehension)) and parent.iter is node
        if isinstance(node, ast.Name):
            if isinstance(parent, ast.Call) and parent.func is node and node.id == "print":
                continue
            role, level, score = "reference", "easy", 4
        elif isinstance(node, ast.Constant):
            if isinstance(parent, ast.Expr):
                continue
            role, level, score = "literal", "easy", 1
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in ("print", "input"):
                continue
            role, level, score = "function call", "medium", 7
        elif isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp, ast.IfExp)):
            role, level, score = "comprehension or conditional expression", "hard", 10
        elif isinstance(
            node,
            (
                ast.BinOp,
                ast.UnaryOp,
                ast.Subscript,
                ast.BoolOp,
                ast.Compare,
                ast.List,
                ast.Dict,
                ast.Tuple,
                ast.Set,
            ),
        ):
            role, level, score = "expression", "medium", 7
        else:
            continue
        if is_condition or is_loop:
            role, score = ("condition" if is_condition else "loop iterable"), 10
            level = "hard" if sum(isinstance(n, ast.expr) for n in ast.walk(node)) >= 4 else "medium"
        elif isinstance(parent, ast.Return) and level != "easy":
            role, score = "return expression", 9
            if sum(isinstance(n, ast.expr) for n in ast.walk(node)) >= 5:
                level = "hard"
        add(start, end, role, level, score)
    result = {}
    for index, item in enumerate(sorted(spans.values(), key=lambda v: (-v["priority"], v["start"]))[:96], 1):
        result[f"c{index}"] = item
    return result


def validate_rankings(response, candidates):
    rows = response.get("rankings") if isinstance(response, dict) else None
    if not isinstance(rows, list) or not 1 <= len(rows) <= len(candidates):
        raise ValueError("Expected rankings for published blank IDs.")
    rankings = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Invalid blank ranking.")
        identity, score, level = row.get("id"), row.get("priority"), row.get("difficulty")
        if (
            not isinstance(identity, str)
            or identity not in candidates
            or identity in rankings
            or type(score) is not int
            or not 1 <= score <= 10
            or level not in LEVELS
        ):
            raise ValueError("Invalid blank ID, priority or difficulty.")
        rankings[identity] = dict(priority=score, difficulty=level)
    return rankings


def minimum_configuration(candidates, count, byte_budget):
    """Find the smallest combined span for an exact count of disjoint intervals."""
    ordered = sorted((v["start"], v["end"], key) for key, v in candidates.items())
    ordered.sort(key=lambda span: span[1])
    ends = [end for _, end, _ in ordered]
    rows = [[(0, [])] + [(float("inf"), [])] * count]
    for index, (start, end, key) in enumerate(ordered):
        compatible = rows[bisect_right(ends, start, hi=index)]
        row = list(rows[-1])
        for size in range(1, count + 1):
            cost, spans = compatible[size - 1]
            if cost + end - start < row[size][0]:
                row[size] = cost + end - start, spans + [(start, end, key)]
        rows.append(row)
    cost, spans = rows[-1][count]
    if cost > byte_budget:
        raise ValueError("This block has too few independent blank locations for the configured minimum.")
    return spans


def make_blanks(
    code,
    difficulty,
    rng=None,
    *,
    candidates=None,
    rankings=None,
    minimum=1,
    maximum=6,
    previous_answers=(),
    history=(),
    contextual=False,
):
    if difficulty not in LEVELS:
        raise ValueError("Difficulty must be easy, medium, or hard.")
    rng = rng or random
    candidates = blank_candidates(code) if candidates is None else candidates
    raw = code.encode()
    target = min(maximum, max(minimum, LEVELS.index(difficulty) + 1 + (len(code.splitlines()) - 1) // 5))
    options = []
    for key, span in candidates.items():
        rank = (rankings or {}).get(key, span)
        distance = abs(LEVELS.index(rank["difficulty"]) - LEVELS.index(difficulty))
        weight = rank["priority"] ** 2 / 12**distance
        if rankings and key not in rankings:
            weight *= 0.15
        options.append((key, span, weight))
    if not options:
        raise ValueError("This block has no suitable editable expressions.")
    best = None
    # Sample several legal configurations and prefer fresh configurations of the requested size.
    for attempt in range(36):
        spans = []
        ordered = sorted(options, key=lambda option: rng.random() ** (1 / option[2]), reverse=True)
        if attempt and target == 1:
            ordered.sort(
                key=lambda option: [option[0]] in history
                or (raw[option[1]["start"] : option[1]["end"]].decode(),) == tuple(previous_answers)
            )
        for key, item, _weight in ordered:
            a, b = item["start"], item["end"]
            if any(a < end and b > start for start, end, _ in spans):
                continue
            if spans and sum(end - start for start, end, _ in spans) + b - a > blank_byte_budget(raw):
                continue
            spans.append((a, b, key))
            if len(spans) == target:
                break
        spans.sort()
        config = [key for _, _, key in spans]
        answers = [raw[a:b].decode() for a, b, _ in spans]
        score = (
            len(spans) >= minimum,
            tuple(answers) != tuple(previous_answers),
            config not in history,
            len(spans),
            -list(history).index(config) if config in history else 0,
        )
        if best is None or score > best[0]:
            best = score, spans
        if all(score[:3]) and len(spans) == target:
            break
    chosen = best[1]
    if len(chosen) < minimum:
        chosen = minimum_configuration(candidates, minimum, blank_byte_budget(raw))
    pieces, blanks, solutions, cursor = [], [], {}, 0
    for index, (a, b, key) in enumerate(chosen, 1):
        identity, marker = f"blank_{index}", f"<BLANK_{index}>"
        answer = raw[a:b].decode()
        solutions[identity] = answer
        blanks.append(dict(id=identity, marker=marker, multiline="\n" in answer))
        pieces.extend((raw[cursor:a].decode(), marker))
        cursor = b
    pieces.append(raw[cursor:].decode())
    config = [key for _, _, key in chosen]
    log.info("Selected blank candidates %s at %s difficulty", config, difficulty)
    return dict(blank_code="".join(pieces), blanks=blanks, solutions=solutions, blank_configuration=config)
