"""Resolve lexical references for conservative, coordinated teaching-example renames."""

import ast
import builtins
import keyword
import re
from collections import defaultdict
from dataclasses import dataclass, field


@dataclass(eq=False)
class Scope:
    parent: "Scope | None"
    label: str
    names: set = field(default_factory=set)
    class_body: bool = False
    parameters: set[str] = field(default_factory=set)
    accepts_kwargs: bool = False


class Bindings(ast.NodeVisitor):
    """Collect declarations first, then resolve loads (including closures and comprehensions)."""

    def __init__(self, tree):
        self.scope = Scope(None, "module")
        self.sites = []
        self.functions = {}
        self.calls = []
        self.scopes = []
        self.protected = set(dir(builtins))
        self.occupied = set(self.protected)
        self.refs = defaultdict(list)
        self.free = set()
        self.visit(tree)
        # Reflection, unpacked namespaces and postponed type strings cannot be
        # rewritten safely from lexical occurrences alone.
        if any(
            isinstance(n, ast.Name)
            and n.id in {"globals", "locals", "vars", "getattr", "setattr"}
            or isinstance(n, ast.alias)
            and n.name == "*"
            for n in ast.walk(tree)
        ):
            self.protected.update(self.occupied)
        for scope, node, attr in self.sites:
            name = getattr(node, attr)
            owner = self.resolve(scope, name)
            if owner:
                self.refs[owner, name].append((node, attr))
                if scope.class_body:
                    self.protected.add(name)
            else:
                self.free.add(name)
        self.invalid_keywords = set()
        for scope, call in self.calls:
            if not isinstance(call.func, ast.Name):
                continue
            key = self.resolve(scope, call.func.id), call.func.id
            inner = self.functions.get(key)
            if inner:
                for kw in call.keywords:
                    if kw.arg is None:
                        self.protected.update(inner.parameters)
                    if (
                        kw.arg
                        and kw.arg not in inner.parameters
                        and not inner.accepts_kwargs
                        and len(
                            [
                                n
                                for n, _ in self.refs[key]
                                if isinstance(n, ast.FunctionDef)
                                or isinstance(getattr(n, "ctx", None), ast.Store)
                            ]
                        )
                        == 1
                    ):
                        self.invalid_keywords.add((key[1], kw.arg))
                    if kw.arg in inner.parameters:
                        self.refs[inner, kw.arg].append((kw, "arg"))
        direct = {call.func for _, call in self.calls}
        for key, inner in self.functions.items():
            sites = self.refs[key]
            if sum(isinstance(n, ast.FunctionDef) for n, _ in sites) > 1 or any(
                isinstance(n, ast.Name) and n not in direct for n, _ in sites
            ):
                self.protected.update(inner.parameters)
        self.bindings = {
            f"{scope.label}/{name}": sites
            for (scope, name), sites in self.refs.items()
            if name not in self.protected and not name.startswith("__") and not scope.class_body
        }

    @staticmethod
    def resolve(scope, name):
        while scope:
            if name in scope.names:
                return scope
            scope = scope.parent
        return None

    def site(self, node, attr, declare=False):
        name = getattr(node, attr)
        self.occupied.add(name)
        if declare:
            self.scope.names.add(name)
        self.sites.append((self.scope, node, attr))

    def child(self, node):
        parent = self.scope
        scope = Scope(
            parent.parent if parent.class_body else parent,
            f"{parent.label}/{type(node).__name__}{len(self.scopes)}",
        )
        self.scopes.append(scope)
        return scope

    def visit_Name(self, node):
        self.site(node, "id", not isinstance(node.ctx, ast.Load))

    def visit_alias(self, node):
        name = node.asname or node.name.split(".")[0]
        self.scope.names.add(name)
        self.occupied.add(name)
        self.protected.add(name)

    def visit_FunctionDef(self, node):
        self.site(node, "name", True)
        for part in [*node.decorator_list, node.returns]:
            if part:
                self.visit(part)
        self.function_body(node)

    visit_AsyncFunctionDef = visit_FunctionDef

    def function_body(self, node):
        args = node.args
        params = [*args.posonlyargs, *args.args, *args.kwonlyargs, args.vararg, args.kwarg]
        for part in [*args.defaults, *args.kw_defaults, *(p.annotation for p in params if p)]:
            if part:
                self.visit(part)
        outer = self.scope
        self.scope = self.child(node)
        self.scope.parameters = {p.arg for p in params if p}
        self.scope.accepts_kwargs = args.kwarg is not None
        if isinstance(node, ast.Lambda) or outer.class_body or node.decorator_list:
            self.protected.update(self.scope.parameters)
        else:
            key = (outer, node.name)
            if key in self.functions:
                self.protected.update(self.functions[key].parameters)
                self.protected.update(self.scope.parameters)
            self.functions[key] = self.scope
        for param in params:
            if param:
                self.site(param, "arg", True)
        for stmt in node.body if isinstance(node.body, list) else [node.body]:
            self.visit(stmt)
        self.scope = outer

    visit_Lambda = function_body

    def visit_ClassDef(self, node):
        self.site(node, "name", True)
        for part in [*node.bases, *node.keywords, *node.decorator_list]:
            self.visit(part)
        outer = self.scope
        self.scope = self.child(node)
        self.scope.class_body = True
        for stmt in node.body:
            self.visit(stmt)
        self.scope = outer

    def visit_ListComp(self, node):
        outer = self.scope
        self.visit(node.generators[0].iter)
        self.scope = self.child(node)
        for index, gen in enumerate(node.generators):
            if index:
                self.visit(gen.iter)
            self.visit(gen.target)
            for cond in gen.ifs:
                self.visit(cond)
        for part in [node.key, node.value] if isinstance(node, ast.DictComp) else [node.elt]:
            self.visit(part)
        self.scope = outer

    visit_DictComp = visit_SetComp = visit_GeneratorExp = visit_ListComp

    def visit_Call(self, node):
        self.calls.append((self.scope, node))
        self.generic_visit(node)

    def generic_visit(self, node):
        # These constructs bind through strings, dynamic lookup or a different scope.
        # Reserve their names instead of publishing a partially resolvable rename.
        if isinstance(node, (ast.Global, ast.Nonlocal)):
            self.protected.update(node.names)
            self.occupied.update(node.names)
        if isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar, ast.MatchMapping)):
            field = "rest" if isinstance(node, ast.MatchMapping) else "name"
            name = getattr(node, field)
            if name:
                self.scope.names.add(name)
        if isinstance(node, ast.NamedExpr):
            self.protected.add(node.target.id)
        for field in ("name", "rest", "attr", "arg"):
            name = getattr(node, field, None)
            if isinstance(name, str):
                self.occupied.add(name)
                if not isinstance(node, ast.keyword):
                    self.protected.add(name)
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            self.protected.update(re.findall(r"\w+", node.value))
        super().generic_visit(node)

    def rename(self, mapping):
        used = self.occupied.copy()
        for key, new in mapping.items():
            if (
                key not in self.bindings
                or not isinstance(new, str)
                or not new.isascii()
                or not new.isidentifier()
                or keyword.iskeyword(new)
                or new.startswith("__")
                or new in used
            ):
                raise ValueError("Choose a distinct unused identifier for each published binding.")
            used.add(new)
        for key, new in mapping.items():
            for node, attr in self.bindings[key]:
                setattr(node, attr, new)
