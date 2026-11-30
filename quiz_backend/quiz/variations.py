"""Publish bounded AST proposals and validate the resulting program without executing it."""

import ast
import io
import json
import builtins
import tokenize
import symtable
from collections import Counter
from dataclasses import dataclass

from .bindings import Bindings
from .python_source import MAX_SOURCE_LENGTH, parse_program

MAX_EDITS = 12
MAX_TARGETS = 100
OPERATORS = {
    "arithmetic": {"+": ast.Add, "-": ast.Sub, "*": ast.Mult, "/": ast.Div, "//": ast.FloorDiv, "%": ast.Mod},
    "comparison": {"<": ast.Lt, "<=": ast.LtE, ">": ast.Gt, ">=": ast.GtE, "==": ast.Eq, "!=": ast.NotEq},
    "boolean": {"and": ast.And, "or": ast.Or},
}
STRUCTURES = (
    ast.FunctionDef,
    ast.AsyncFunctionDef,
    ast.ClassDef,
    ast.For,
    ast.While,
    ast.If,
    ast.IfExp,
    ast.ListComp,
    ast.DictComp,
    ast.SetComp,
    ast.GeneratorExp,
    ast.Match,
    ast.Try,
    ast.List,
    ast.Dict,
    ast.Set,
    ast.Tuple,
    ast.Return,
    ast.BinOp,
    ast.Compare,
    ast.BoolOp,
    ast.Subscript,
    ast.Lambda,
    ast.With,
    ast.Yield,
)
PROPOSAL_SCHEMA = {
    "type": "object",
    "oneOf": [
        {
            "required": ["edits"],
            "additionalProperties": False,
            "properties": {
                "edits": {
                    "type": "array",
                    "minItems": 1,
                    "maxItems": MAX_EDITS,
                    "items": {
                        "type": "object",
                        "required": ["target", "value"],
                        "additionalProperties": False,
                        "properties": {
                            "target": {"type": "string"},
                            "value": {"type": ["string", "number", "boolean"]},
                        },
                    },
                }
            },
        },
        {
            "required": ["generated_code"],
            "additionalProperties": False,
            "properties": {"generated_code": {"type": "string", "maxLength": MAX_SOURCE_LENGTH}},
        },
    ],
}

for alternative in PROPOSAL_SCHEMA["oneOf"]:
    alternative["properties"]["description"] = {"type": "string", "maxLength": 200}


@dataclass
class Target:
    node: ast.AST
    kind: str
    value: object
    index: int = 0
    binding: str = ""

    def describe(self, identity):
        data = dict(id=identity, line=self.node.lineno, kind=self.kind, value=self.value)
        if self.binding:
            data["binding"] = self.binding
        if self.kind in OPERATORS:
            data["choices"] = list(OPERATORS[self.kind])
        return data


def targets_for(tree, identifiers=True):
    targets = []
    if identifiers:
        for key, sites in Bindings(tree).bindings.items():
            node, field = next(
                (
                    (n, attr)
                    for n, attr in sites
                    if isinstance(n, (ast.arg, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                    or isinstance(getattr(n, "ctx", None), ast.Store)
                ),
                sites[0],
            )
            targets.append(Target(node, "identifier", getattr(node, field), binding=key))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and type(node.value) in (str, int, float, bool):
            targets.append(Target(node, "literal", node.value))
        elif isinstance(node, ast.expr) and isinstance(
            node,
            (
                ast.Call,
                ast.BinOp,
                ast.UnaryOp,
                ast.BoolOp,
                ast.Compare,
                ast.IfExp,
                ast.Subscript,
                ast.List,
                ast.Tuple,
                ast.Set,
                ast.Dict,
                ast.ListComp,
            ),
        ):
            if isinstance(getattr(node, "ctx", None), (ast.Store, ast.Del)):
                continue
            targets.append(Target(node, "expression", ast.unparse(node)))
            ops = node.ops if isinstance(node, ast.Compare) else [getattr(node, "op", None)]
            for idx, op in enumerate(ops):
                for kind, choices in OPERATORS.items():
                    for symbol, cls in choices.items():
                        if isinstance(op, cls):
                            targets.append(Target(node, kind, symbol, idx))
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            targets.append(Target(node, "expression", node.id))
    return {str(i): t for i, t in enumerate(targets[:MAX_TARGETS], 1)}


def describe_variation(source, identifiers=True):
    return json.dumps(
        dict(
            source=source,
            targets=[t.describe(i) for i, t in targets_for(parse_program(source), identifiers).items()],
        )
    )


def concepts(tree):
    counts = Counter(type(n).__name__ for n in ast.walk(tree) if isinstance(n, STRUCTURES))
    families = {
        "sorted": "sorting",
        "sort": "sorting",
        "sum": "aggregation",
        "min": "aggregation",
        "max": "aggregation",
        "any": "predicate reduction",
        "all": "predicate reduction",
        "range": "iteration range",
        "enumerate": "indexed iteration",
        "zip": "paired iteration",
        "input": "program input",
        "print": "printed output",
        "items": "dictionary traversal",
        "keys": "dictionary traversal",
        "values": "dictionary traversal",
    }
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
            if name in families:
                counts[families[name]] += 1
    return counts


class MeaningfulExpressions(ast.NodeTransformer):
    """Ignore arithmetic identity operations for the pedagogical similarity check."""

    def visit_BinOp(self, node):
        self.generic_visit(node)
        if isinstance(node.right, ast.Constant) and type(node.right.value) is int:
            if node.right.value == 0 and isinstance(node.op, (ast.Add, ast.Sub)):
                return node.left
            if node.right.value == 1 and isinstance(node.op, ast.Mult):
                return node.left
        return node


def normalized_structure(tree):
    """Ignore spelling, formatting and standalone inert statements for diversity checks."""
    tree = ast.parse(ast.unparse(tree))
    read_names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    # A change confined to an unused standalone literal assignment adds no exercise value.
    if any(isinstance(n, ast.Call) for n in ast.walk(tree)):
        tree.body = [
            n
            for n in tree.body
            if not (
                isinstance(n, ast.Assign)
                and isinstance(n.value, ast.Constant)
                and all(isinstance(t, ast.Name) and t.id not in read_names for t in n.targets)
            )
        ]
    for i, sites in enumerate(Bindings(tree).refs.values()):
        for n, field in sites:
            setattr(n, field, f"binding_{i}")
    for node in ast.walk(tree):
        for _, items in ast.iter_fields(node):
            if isinstance(items, list):
                items[:] = [
                    s
                    for s in items
                    if not isinstance(s, ast.Pass)
                    and not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))
                ]
        if (
            isinstance(node, ast.BinOp)
            and isinstance(node.op, (ast.Add, ast.Mult))
            and all(
                isinstance(x, ast.Constant) and type(x.value) in (int, float) for x in (node.left, node.right)
            )
            and repr(node.left.value) > repr(node.right.value)
        ):
            node.left, node.right = node.right, node.left
    return ast.dump(MeaningfulExpressions().visit(tree))


def preserve_layout(source, result):
    """Retain note comments and spacing for token-for-token substitutions."""

    def tokens(code):
        ignored = {tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.ENCODING}
        return [t for t in tokenize.generate_tokens(io.StringIO(code).readline) if t.type not in ignored]

    old, new = tokens(source), tokens(result)
    if len(old) != len(new):
        return result
    lines = source.splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))
    text = source
    for a, b in reversed(list(zip(old, new))):
        if a.type != b.type:
            return result
        if a.string != b.string and a.type != tokenize.INDENT:
            text = (
                text[: offsets[a.start[0] - 1] + a.start[1]]
                + b.string
                + text[offsets[a.end[0] - 1] + a.end[1] :]
            )
    try:
        if ast.dump(ast.parse(text)) == ast.dump(ast.parse(result)):
            return text
    except SyntaxError:
        pass
    return result


def validate_structure(original, proposed, allowed_names=()):
    before, after = Bindings(original), Bindings(proposed)
    unknown = after.free - set(dir(builtins)) - set(allowed_names)
    if "*" in allowed_names or any(isinstance(n, ast.alias) and n.name == "*" for n in ast.walk(original)):
        unknown -= before.free
    if after.invalid_keywords:
        raise ValueError("A keyword argument does not match its local function parameter.")
    if unknown:
        raise ValueError("The proposed program contains unresolved identifiers.")
    old_names = {(s.label, n) for s, n in before.refs}
    for scope, name in after.refs:
        if (scope.label, name) not in old_names and (
            name in allowed_names or name in dir(builtins) or Bindings.resolve(scope.parent, name)
        ):
            raise ValueError("The proposal introduces a shadowed binding.")
    counts, updated = concepts(original), concepts(proposed)
    if set(counts) - set(updated) or sum((updated - counts).values()) > max(4, sum(counts.values()) // 2):
        raise ValueError("Preserve the source programming concepts and approximate complexity.")
    if normalized_structure(original) == normalized_structure(proposed):
        raise ValueError("Generated code duplicates the source. Provide a meaningful variation.")
    if len(ast.unparse(proposed).splitlines()) > max(12, len(ast.unparse(original).splitlines()) + 5):
        raise ValueError("Generated program is too long compared with the source.")


def apply_plan(source, proposal, identifiers=True, allowed_names=()):
    original = parse_program(source)
    if not isinstance(proposal, dict):
        raise ValueError("Expected a structured coding proposal.")
    proposal = dict(proposal)
    description = proposal.pop("description", "")
    if not isinstance(description, str) or len(description) > 200:
        raise ValueError("Use a short program description.")
    mapping = {}
    if set(proposal) == {"edits"}:
        tree = parse_program(source)
        edits = proposal["edits"]
        if not isinstance(edits, list) or not 1 <= len(edits) <= MAX_EDITS:
            raise ValueError("Supply a bounded list of targeted edits.")
        targets = targets_for(tree, identifiers)
        used, replacements, touched = set(), {}, set()
        for edit in edits:
            if not isinstance(edit, dict) or set(edit) != {"target", "value"}:
                raise ValueError("Each edit must specify a target and value.")
            key, value = edit["target"], edit["value"]
            if not isinstance(key, str) or key not in targets or key in used:
                raise ValueError("Proposal contains an unknown or repeated target.")
            used.add(key)
            target = targets[key]
            node = target.node
            if target.kind == "identifier":
                mapping[target.binding] = value
                continue
            touched.add(node)
            if target.kind == "expression":
                if not isinstance(value, str) or len(value) > 600:
                    raise ValueError("Provide a short Python expression.")
                replacements[node] = ast.parse(value, mode="eval").body
            elif target.kind == "literal":
                if (
                    type(value) is not type(target.value)
                    or (isinstance(value, str) and len(value) > 200)
                    or (type(value) in (float, int) and not -10000 <= value <= 10000)
                ):
                    raise ValueError("Use a bounded literal of the original type.")
                node.value = value
            else:
                if not isinstance(value, str) or value not in OPERATORS[target.kind]:
                    raise ValueError("Choose an advertised operator.")
                op = OPERATORS[target.kind][value]()
                if isinstance(node, ast.Compare):
                    node.ops[target.index] = op
                else:
                    node.op = op
        for node in replacements:
            if touched.intersection(list(ast.walk(node))[1:]) or any(
                targets[key].node is node and targets[key].kind in OPERATORS for key in used
            ):
                raise ValueError("Expression edits must not overlap other edits.")

        class Replace(ast.NodeTransformer):
            def visit(self, node):
                return replacements[node] if node in replacements else super().visit(node)

        tree = Replace().visit(tree)
        if mapping:
            # Expression edits can insert a scope before a declaration and change its
            # published ordinal. Follow the original declaration object across edits.
            updated = Bindings(tree)
            owners = {node: key for key, sites in updated.bindings.items() for node, _ in sites}
            current_mapping = {}
            for target in targets.values():
                if target.binding in mapping:
                    if target.node not in owners:
                        raise ValueError("An expression edit removed the binding selected for renaming.")
                    current_mapping[owners[target.node]] = mapping[target.binding]
            updated.rename(current_mapping)
        result = ast.unparse(tree)
    elif "generated_code" in proposal and not set(proposal) - {"generated_code", "answer", "blank_code"}:
        result = proposal["generated_code"]
        tree = parse_program(result)
        old, new = Bindings(original), Bindings(tree)
        # Renames in full programs must correspond to real lexical bindings.
        old_keys, new_keys = list(old.refs), list(new.refs)
        removed = {(s.label, n) for s, n in old_keys} - {(s.label, n) for s, n in new_keys}
        reordered = len(old_keys) == len(new_keys) and [(s.label, n) for s, n in old_keys] != [
            (s.label, n) for s, n in new_keys
        ]
        if removed or reordered:
            if len(old_keys) != len(new_keys) or not identifiers:
                raise ValueError("Use published binding IDs for coordinated identifier changes.")
            for (scope, name), (other, updated) in zip(old_keys, new_keys):
                if scope.label != other.label:
                    raise ValueError("Use targeted edits when changing multiple scopes.")
                if name != updated:
                    mapping[f"{scope.label}/{name}"] = updated
            old.rename(mapping)

            # Align lexical occurrences after replaying the rename. When the full
            # rewrite changes their order, use targeted edits so identity is provable.
            def occurrences(program):
                return [
                    (type(n).__name__, n.id if isinstance(n, ast.Name) else n.arg)
                    for n in ast.walk(program)
                    if isinstance(n, (ast.Name, ast.arg, ast.keyword))
                ]

            if occurrences(original) != occurrences(tree):
                raise ValueError("Full-program identifier changes must preserve all binding references.")
    else:
        raise ValueError("Return a list of edits or one complete program.")
    proposed = parse_program(result)
    symtable.symtable(result, "<variation>", "exec")
    validate_structure(parse_program(source), proposed, allowed_names)
    return preserve_layout(source, result), mapping


def apply_proposal(source, proposal):
    code, _ = apply_plan(source, proposal)
    return code, "edits" in proposal
