"""MDX -> DAX mapping for MDX script objects: calculated members, SCOPE blocks, named sets and KPIs.

The deterministic subset in mdx.py translates plain arithmetic. This module covers the next layer:
dimensional navigation (CurrentMember / Parent / PrevMember / ParallelPeriod / Level.Ordinal / IS),
period-to-date sets, member properties, CASE, calculated members on non-measure dimensions
(calculation items), named sets (flag columns, flag measures, calculated tables), SCOPE blocks and KPIs.

Every result carries an automation class, a target Tabular object, the DAX, and the semantic
differences between the MDX original and the DAX output. Nothing is invented: what cannot be mapped
with a known pattern is returned as class C with the reason.

Classes: A = deterministic; equal results except documented engine edge cases listed in the notes
(e.g. a zero denominator), B = known pattern, verify with numbers
(compare.py), C = manual redesign (no equivalent DAX construct).

The model is described by a plain dict ("spec") so the mapper can be tested without a generator;
spec_from_generator() builds it from md2tab's Generator. Spec shape:

    {"measures": {md_name: {"name": model_name, "aggregate": "Sum"}},
     "dimensions": {cube_dim_name: {
         "tables": [table, ...],
         "attributes": {attr_name: {"table", "column", "key_column", "value_column", "key_numeric",
                                    "usage" (Key|Regular|Parent), "type", "overwrite": [columns] | "table",
                                    "path_column" (parent-child only)}},
         "hierarchies": {hier_name: {"levels": [{"name", "attribute"}], "parent_child": bool,
                                     "attribute": parent attribute (parent-child only)}}}},
     "date": {"dimension", "table", "column", "fiscal_year_end": "6/30" | None},
     "kpis": {kpi_name: {"value": dax, "goal": dax}}}
"""
import collections
import re

import mdx

LEVEL_A, LEVEL_B, LEVEL_C = "A", "B", "C"
CURRENT_MEASURE = "[__md2tab_current_measure__]"  # placeholder in custom member formulas
OWN_FORMULA = "[__md2tab_own_formula__]"  # placeholder in assignments: the measure as its CREATE MEMBER defines it

# MD attribute Type -> (DATEADD interval, multiplier) for shifting one member of that level
TIME_UNITS = {
    "years": ("YEAR", 1), "fiscalyears": ("YEAR", 1), "reportingyears": ("YEAR", 1),
    "manufacturingyears": ("YEAR", 1), "iso8601years": ("YEAR", 1),
    "halfyears": ("MONTH", 6), "fiscalhalfyears": ("MONTH", 6),
    "quarters": ("QUARTER", 1), "fiscalquarters": ("QUARTER", 1),
    "months": ("MONTH", 1), "fiscalmonths": ("MONTH", 1),
    "weeks": ("DAY", 7), "fiscalweeks": ("DAY", 7),
    "date": ("DAY", 1), "days": ("DAY", 1),
}

# MD KPI graphic names that exist with the same name in Tabular are not verified here; we carry the
# name over and flag it (see kpi mapping).


class Unsupported(mdx.Unsupported):
    pass


# MDX member/level/hierarchy properties that may follow a member path (`.CurrentMember`, `.Parent`, ...). A bare
# (unbracketed) name after a dot that is NOT in this set is a path part: `Measures.SalesInCountry`, `Product.Product`.
MEMBER_PROPS = {"CURRENTMEMBER", "PARENT", "PREVMEMBER", "NEXTMEMBER", "LEVEL", "LEVELS", "CHILDREN", "MEMBERS",
                "ALLMEMBERS", "FIRSTCHILD", "LASTCHILD", "FIRSTSIBLING", "LASTSIBLING", "SIBLINGS", "DEFAULTMEMBER",
                "HIERARCHY", "DIMENSION", "ORDINAL", "NAME", "UNIQUENAME", "CAPTION", "PROPERTIES", "MEMBERVALUE",
                "VALUE", "LOOKUPCUBE", "COUNT", "ITEM", "CURRENT", "DATAMEMBER", "ISLEAF",
                "UNIQUE_NAME", "MEMBER_CAPTION", "MEMBER_NAME", "MEMBER_VALUE", "LEVEL_NUMBER", "LEVEL_NAME",
                "PARENT_UNIQUE_NAME", "ISANCESTOR", "ISGENERATION", "PARALLELPERIOD", "LAG", "LEAD", "ANCESTOR",
                "ANCESTORS", "COUSIN", "DESCENDANTS"}


# ---------------------------------------------------------------- lexer / parser (AST)

TOKEN_RX = re.compile(r"""
    (?P<ws>\s+)
  | (?P<ident>\[(?:[^\]]|\]\])*\])
  | (?P<key>&\s*\[(?:[^\]]|\]\])*\])
  | (?P<string>"(?:[^"]|"")*"|'(?:[^']|'')*')
  | (?P<number>\d+\.\d*|\.\d+|\d+)
  | (?P<op><>|<=|>=|[-+*/=<>(),.{}:^!])
  | (?P<name>[A-Za-z_][A-Za-z0-9_]*)
""", re.X)


def tokenize(expr):
    toks, pos = [], 0
    while pos < len(expr):
        m = TOKEN_RX.match(expr, pos)
        if not m:
            raise Unsupported(f"lexer: unexpected character {expr[pos]!r}")
        pos = m.end()
        if m.lastgroup != "ws":
            toks.append((m.lastgroup, m.group(m.lastgroup)))
    return toks


class Node:
    __slots__ = ("t", "a")

    def __init__(self, t, *a):
        self.t = t
        self.a = a

    def __repr__(self):
        return f"{self.t}{self.a!r}"


class Parser:
    """MDX value / set expression -> AST of Node(type, *args).

    Node types: num, str, null, bool, path(parts), call(name, args), prop(base, name, args),
    bin(op, l, r), un(op, x), tuple(items), set(items), case(operand, whens, else), range(a, b), is(l, r).
    """

    def __init__(self, text):
        self.t = tokenize(text)
        self.i = 0

    def peek(self, k=0):
        return self.t[self.i + k] if self.i + k < len(self.t) else (None, None)

    def up(self, k=0):
        v = self.peek(k)[1]
        return v.upper() if v else None

    def take(self, val=None):
        tok = self.peek()
        if val is not None and (tok[1] is None or tok[1].upper() != val.upper()):
            raise Unsupported(f"parser: expected {val!r}, got {tok[1]!r}")
        self.i += 1
        return tok

    def parse(self):
        n = self.expr()
        if self.peek()[0] is not None:
            raise Unsupported(f"parser: trailing tokens from {self.peek()[1]!r}")
        return n

    def expr(self):
        left = self.and_expr()
        while self.up() in ("OR", "XOR"):
            op = self.take()[1].upper()
            left = Node("bin", op, left, self.and_expr())
        return left

    def and_expr(self):
        left = self.not_expr()
        while self.up() == "AND":
            self.take()
            left = Node("bin", "AND", left, self.not_expr())
        return left

    def not_expr(self):
        if self.up() == "NOT":
            self.take()
            return Node("un", "NOT", self.not_expr())
        return self.cmp_expr()

    def cmp_expr(self):
        left = self.range_expr()
        if self.peek()[1] in ("=", "<>", "<", ">", "<=", ">="):
            op = self.take()[1]
            return Node("bin", op, left, self.range_expr())
        if self.up() == "IS":
            self.take()
            return Node("is", left, self.range_expr())
        return left

    def range_expr(self):
        left = self.add_expr()
        if self.peek()[1] == ":":
            self.take()
            return Node("range", left, self.add_expr())
        return left

    def add_expr(self):
        left = self.mul_expr()
        while self.peek()[1] in ("+", "-"):
            op = self.take()[1]
            left = Node("bin", op, left, self.mul_expr())
        return left

    def mul_expr(self):
        left = self.unary()
        while self.peek()[1] in ("*", "/", "^"):
            op = self.take()[1]
            left = Node("bin", op, left, self.unary())
        return left

    def unary(self):
        if self.peek()[1] in ("-", "+"):
            op = self.take()[1]
            return Node("un", op, self.unary())
        return self.postfix(self.primary())

    def postfix(self, node):
        while self.peek()[1] == ".":
            self.take(".")
            kind, val = self.peek()
            if kind in ("ident", "key"):
                if node.t != "path":
                    raise Unsupported("member path after a function")
                self.take()
                node = Node("path", node.a[0] + [(kind, mdx.unbracket(val if kind == "ident" else val[1:].strip()))])
                continue
            if kind != "name":
                raise Unsupported(f"parser: unexpected token after '.': {val!r}")
            if node.t == "path" and val.upper() not in MEMBER_PROPS and self.peek(1)[1] != "(":
                self.take()   # bare path part, e.g. Measures.SalesInCountry or Product.Product
                node = Node("path", node.a[0] + [("ident", val)])
                continue
            self.take()
            args = None
            if self.peek()[1] == "(":
                args = self.arglist()
            node = Node("prop", node, val.upper(), args)
        return node

    def arglist(self):
        self.take("(")
        args = []
        if self.peek()[1] != ")":
            while True:
                if self.peek()[1] in (",", ")"):
                    args.append(Node("empty"))  # omitted argument, e.g. Descendants(m, , SELF)
                else:
                    args.append(self.expr())
                if self.peek()[1] == ",":
                    self.take()
                    continue
                break
        self.take(")")
        return args

    def primary(self):
        kind, val = self.peek()
        if kind is None:
            raise Unsupported("parser: unexpected end")
        if kind == "number":
            self.take()
            return Node("num", val)
        if kind == "string":
            self.take()
            return Node("str", val[1:-1].replace(val[0] * 2, val[0]))
        if val == "(":
            self.take()
            first = self.expr()
            if self.peek()[1] == ",":
                items = [first]
                while self.peek()[1] == ",":
                    self.take()
                    items.append(self.expr())
                self.take(")")
                return Node("tuple", items)
            self.take(")")
            return Node("paren", first)
        if val == "{":
            self.take()
            items = []
            if self.peek()[1] != "}":
                items.append(self.expr())
                while self.peek()[1] == ",":
                    self.take()
                    items.append(self.expr())
            self.take("}")
            return Node("set", items)
        if kind in ("ident", "key"):
            self.take()
            return Node("path", [(kind, mdx.unbracket(val if kind == "ident" else val[1:].strip()))])
        if kind == "name":
            up = val.upper()
            if up == "NULL":
                self.take()
                return Node("null")
            if up in ("TRUE", "FALSE"):
                self.take()
                return Node("bool", up)
            if up == "CASE":
                return self.case()
            if self.peek(1)[1] == "!":  # VBA!Abs, Excel!Round
                self.take()
                self.take("!")
                fname = self.take()[1].upper()
                if up != "VBA":
                    fname = f"{up}!{fname}"  # e.g. Excel!Log is base 10, VBA Log is natural: not mapped
                return Node("call", fname, self.arglist())
            if self.peek(1)[1] == "(":
                self.take()
                return Node("call", up, self.arglist())
            if self.peek(1)[1] == "." and (self.peek(2)[0] in ("ident", "key") or (
                    self.peek(2)[0] == "name" and self.peek(2)[1].upper() not in MEMBER_PROPS)):
                self.take()   # bare dimension / `Measures` start of a member path
                return Node("path", [("ident", val)])
            self.take()
            return Node("name", up)
        raise Unsupported(f"parser: unsupported token {val!r}")

    def case(self):
        self.take("CASE")
        operand = None
        if self.up() != "WHEN":
            operand = self.expr()
        whens = []
        while self.up() == "WHEN":
            self.take()
            c = self.expr()
            self.take("THEN")
            whens.append((c, self.expr()))
        other = None
        if self.up() == "ELSE":
            self.take()
            other = self.expr()
        self.take("END")
        return Node("case", operand, whens, other)


def parse(text):
    return Parser(mdx.strip_comments(text)).parse()


# ---------------------------------------------------------------- model spec helpers


def dq(name):
    return "'" + name.replace("'", "''") + "'"


def dc(table, column):
    return f"{dq(table)}[{column.replace(']', ']]')}]"


def lit(value, numeric):
    if numeric and re.fullmatch(r"-?\d+(\.\d+)?", value):
        return value
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})(T00:00:00)?", value)
    if m:
        return f"DATE({int(m.group(1))}, {int(m.group(2))}, {int(m.group(3))})"
    return '"' + value.replace('"', '""') + '"'


def _ci(d, key):
    if not d:
        return None
    if key in d:
        return d[key]
    low = key.lower()
    return next((v for k, v in d.items() if k.lower() == low), None)


def mref(name):
    """DAX measure reference."""
    return "[" + name.replace("]", "]]") + "]"


def mref_name(dax):
    """The measure name when the DAX is nothing but one measure reference (the reverse of mref), else None."""
    m = re.fullmatch(r"\[((?:[^\]]|\]\])+)\]", dax)
    return m.group(1).replace("]]", "]") if m else None


def name_lit(attr, name):
    """Literal for a member name compared with the attribute's visible column."""
    if attr.get("discretized"):
        raise Unsupported(f"member name '{name}' of a discretized attribute (bucket names exist only in MD)")
    if attr.get("name_numeric"):
        if not re.fullmatch(r"-?\d+(\.\d+)?", name):
            raise Unsupported(f"member name '{name}' does not match the numeric column {attr['column']}")
        return name
    return lit(name, False)


HELD = "KEEPFILTERS(VAR Held"     # start of the filter of Translator.held()
DATE_FUNCTIONS = ("DATEADD(", "DATESYTD(", "DATESQTD(", "DATESMTD(")
MOVED = "TREATAS(\n    VAR Target = "    # start of the filter of Translator.moved_to(): one member in hierarchy order
# functions of a formula that only looks at the values of its arguments (Translator.only_reads_rows)
ROW_FUNCTIONS = {"IIF", "ISEMPTY", "DIVIDE", "ROUND", "COALESCEEMPTY", "ABS", "INT", "EXP", "SQRT", "SQR", "LOG", "POWER"}


class Ref:
    """Resolved MDX object reference."""

    def __init__(self, kind, **kw):
        self.kind = kind  # measure | dim | hier | level | member | current
        self.__dict__.update(kw)


class Coord:
    """A tuple coordinate: static filters or a level ladder (list of (condition, filters))."""

    def __init__(self, filters=None, ladder=None, gate=None, choice=None, otherwise=None, hier=None):
        self.filters = filters or []
        self.ladder = ladder
        self.choice = choice        # (condition, filters when it holds, filters when not); works beside a ladder
        self.otherwise = otherwise  # -> filters without the condition, with a note (too many choices in one tuple)
        self.gate = gate  # condition under which the coordinate exists (else BLANK())
        self.hier = hier  # the hierarchy a date function (DATEADD, DATESYTD) among the filters moves along


# ---------------------------------------------------------------- translator


def any_sort(a):
    """Sort column of an attribute for a list of columns to clear: a visual groups by it, whatever its type."""
    return a.get("sort_column") or a.get("other_sort")


class Translator:
    """AST -> DAX for one expression. Collects class, patterns and semantic notes."""

    def __init__(self, spec, mode="measure"):
        self.spec = spec
        self.mode = mode  # measure | calc_item | row (calculated column / row condition)
        self.level = LEVEL_A
        self.notes = []
        self.patterns = []
        self.vars = {}
        self.var_hints = {}      # hoisted expression -> readable VAR name
        self.positions = {}      # (table, column) -> DAX of position columns this expression needs
        self.roles_used = {}     # role-playing time dimension (cube dimension name) -> role info, see time_role()
        self.measures_used = []  # spec measures referenced by this expression (checked against the roles used)
        self.always_number = False      # the whole expression is a number in every cell, see member_is_missing()
        self.own_goal = None     # (measure, ParallelPeriod node) of an expression that asks for itself a year back, see goal_shape()
        self.group = None        # member_filters(): Refs of every coordinate on the dimension, around a measure that only
                                 # sums rows; None: held_attributes() writes a note instead of a filter
        self.sole = False        # the same for the All member or .Parent, when it is the only coordinate of its dimension
        self.at = None           # subcube of the assignment the expression belongs to (mdx_scope.step_measure)
        self.review = False      # the DAX states the author's intent, not what the engine returns

    # -- bookkeeping
    def use(self, pattern, level=LEVEL_B, note=None):
        if pattern not in self.patterns:
            self.patterns.append(pattern)
        if level > self.level:
            self.level = level
        if note and note not in self.notes:
            self.notes.append(note)

    # -- reference resolution
    def measure(self, name):
        m = _ci(self.spec.get("measures"), name)
        if m is None:
            raise Unsupported(f"unknown measure [{name}]")
        self.measures_used.append(m)
        return m

    def dim(self, name):
        d = _ci(self.spec.get("dimensions"), name)
        real = None
        if d is None:
            real = (self.spec.get("dim_alias") or {}).get(name.lower())
            d = _ci(self.spec.get("dimensions"), real or "")
        if d is None:
            roles = (self.spec.get("dim_ids") or {}).get(name.lower())
            if roles:
                # measured on LA Crime (empty cell): the script says [Dim Date], the ID of the database dimension behind four cube dimensions;
                # no cube dimension has that ID, so the original cube cannot resolve it either
                raise Unsupported(
                    f"[{name}] is the database dimension behind the cube dimension"
                    f"{'s' if len(roles) > 1 else ''} " + ", ".join(f"[{r}]" for r in roles)
                    + ", not the name or ID of any cube dimension: the original cube does not resolve it "
                    "(an empty cell), so this part of the original shows nothing")
            raise Unsupported(f"unknown dimension [{name}]")
        if real:
            self.use("cube dimension addressed by its ID", LEVEL_B,
                     f"The script says [{name}], the ID of the cube dimension now named [{real}] (renamed after the "
                     "script was written). Resolved to it, which is what the author meant, but not what the engine "
                     "does: measured on WWI, MD reads [Date] as the Date hierarchy of the first role, finds no such "
                     "member in StrToMember and returns an empty cell. The converted measure shows a value where the "
                     "cube shows nothing: decide which one is wanted.")
            self.review = True
        return d

    def resolve(self, parts):
        names = [p[1] for p in parts]
        if parts[0][0] == "ident" and names[0].lower() == "measures":
            if len(parts) == 2:
                return Ref("measure", m=self.measure(names[1]))
            raise Unsupported("measure path")
        if len(parts) == 1:
            if _ci(self.spec.get("measures"), names[0]) is not None:
                return Ref("measure", m=self.measure(names[0]))
            return Ref("dim", dim=self.dim(names[0]), dim_name=names[0])
        d = self.dim(names[0])
        if d.get("inactive_role"):
            raise Unsupported(f"[{names[0]}] is a role-playing dimension on an inactive relationship "
                              "(needs USERELATIONSHIP or its own table)")
        role = self.time_role(d)
        if role is not None:
            self.roles_used[role["name"]] = role   # verified against the measures in translate()
        hname = names[1]
        h = _ci(d.get("hierarchies"), hname)
        attr = None
        if h is None:
            attr = _ci(d.get("attributes"), hname)
            if attr is None:
                raise Unsupported(f"unknown hierarchy [{names[0]}].[{hname}]")
            h = {"levels": [{"name": hname, "attribute": hname}], "attribute_hierarchy": True}
        href = Ref("hier", dim=d, dim_name=names[0], hier=h, hier_name=hname)
        rest = parts[2:]
        if not rest:
            return href
        if rest[0][0] == "ident" and rest[0][1].lower() == "(all)" and len(rest) <= 2:
            known = self.all_names(d, h)
            if not known:
                raise Unsupported(f"[{names[0]}].[{hname}] has no All member (IsAggregatable = false)")
            if len(rest) == 2 and (rest[1][0] != "ident" or rest[1][1].lower() not in known):
                raise Unsupported(f"[{rest[1][1]}] is not the All member of [{names[0]}].[{hname}]")
            return Ref("all", dim=d, hier=h, hier_name=hname)
        level = None
        if rest[0][0] == "ident":
            level = next((lv for lv in h["levels"] if lv["name"].lower() == rest[0][1].lower()), None)
            if level is None and h.get("parent_child") and len(rest) > 1:
                level = {"name": rest[0][1], "attribute": h["attribute"]}  # naturalized PC level
        calc_items = ((self.spec.get("calc_items") or {}).get(f"{names[0]}|{hname}".lower()) or {}).get("items") or []
        if level is None and len(rest) == 1 and rest[0][0] == "ident" \
                and rest[0][1].lower() not in (x.lower() for x in calc_items):    # a level of that name comes first
            said, known = rest[0][1].lower(), self.all_names(d, h)
            if not known and said in ("all", self.own_all_name(d, h)):
                raise Unsupported(f"[{names[0]}].[{hname}] has no All member (IsAggregatable = false)")
            if said in known:
                return Ref("all", dim=d, hier=h, hier_name=hname)
        if level is not None:
            rest = rest[1:]
            if not rest:
                return Ref("level", dim=d, hier=h, level=level, hier_name=hname)
        if len(rest) != 1:
            raise Unsupported("member path with more than one member part")
        kind, val = rest[0]
        ci = (self.spec.get("calc_items") or {}).get(f"{names[0]}|{hname}".lower())
        if kind == "ident" and ci and val.lower() in (x.lower() for x in ci["items"]):
            self.use("reference to a calculated member -> calculation item filter", LEVEL_B)
            return Ref("member", dim=d, attr={"table": ci["table"], "column": ci["column"], "key_column": ci["column"],
                                              "usage": "CalcItem"}, by="name", value=val, pc=False)
        if h.get("parent_child"):
            attr = _ci(d["attributes"], h["attribute"])
        elif level is not None:
            attr = _ci(d["attributes"], level["attribute"])
        elif attr is None:
            if len(h["levels"]) != 1:
                raise Unsupported("member of a user hierarchy without level")
            attr = _ci(d["attributes"], h["levels"][0]["attribute"])
        if attr is None:
            raise Unsupported("member attribute not in model")
        return Ref("member", dim=d, attr=attr, by=kind, value=val, pc=bool(h.get("parent_child")),
                   hier=h)

    def all_names(self, d, h):
        """Lower-cased names under which `[Dim].[Hierarchy].[<name>]` is the All member: "All" and the name the project
        gives it; MD knows both (measured, probe variants al-renamed-*). Empty for a hierarchy without an All member (IsAggregatable = false on its top level)."""
        top = _ci(d.get("attributes"), h["levels"][0]["attribute"]) if h.get("levels") else None
        if top is not None and not top.get("is_aggregatable", True):
            return set()
        own = self.own_all_name(d, h)
        return {"all"} | ({own} if own else set())

    @staticmethod
    def own_all_name(d, h):
        """Lower-cased name the project gives the All member, None without one."""
        own = d.get("all_member") if h.get("attribute_hierarchy") or h.get("parent_child") else h.get("all_member")
        return own.lower() if own else None

    @staticmethod
    def around_tree(dim, a, cols):
        """`cols` = the columns a coordinate on attribute a clears. In a dimension with a parent-child hierarchy MD does not
        set the other attributes from the key: a title or a department leaves the employee of the row alone, and the
        employee, by the key or by the hierarchy, leaves the title (measured, parent-child-tuple-2026-12-28.txt). Only for
        attribute hierarchies and the parent-child one: a user hierarchy down to the key replaces its levels (no_tree_key())."""
        tree = next((x["member_columns"] for x in dim["attributes"].values()
                     if x.get("member_columns") and x["table"] == a["table"]), None)
        if tree is None:
            return list(cols)
        return list(tree) if a.get("usage") in ("Key", "Parent") else [c for c in cols if c not in tree]

    # -- member -> filter list
    def member_filters(self, ref):
        a = ref.attr
        if ref.pc:
            if ref.by != "key":
                raise Unsupported("parent-child member by name")
            self.use("parent-child member -> PATHCONTAINS", LEVEL_B,
                     "Parent-child member = the member and all its descendants (PATHCONTAINS); unary operators "
                     "and custom rollups are not applied.")
            # MD: the member replaces the member and the key, the other attributes stay (measured, parent-child-tuple-2026-12-28.txt)
            return ["REMOVEFILTERS(" + (", ".join(dc(a["table"], c) for c in a["member_columns"]) if a.get("member_columns")
                                        else dq(a["table"])) + ")",
                    f"PATHCONTAINS({dc(a['table'], a['path_column'])}, {lit(ref.value, a.get('key_numeric'))})"]
        if a.get("usage") == "CalcItem":
            return [f"{dc(a['table'], a['column'])} = {lit(ref.value, False)}"]
        if a.get("utility") and ref.by == "key":   # the calculation group has no key column, only the captions
            members = ((self.spec.get("utility") or {}).get(a["utility"]) or {}).get("members") or {}
            caption = members.get(str(ref.value))
            if caption is not None and list(members.values()).count(caption) == 1:
                return [f"{dc(a['table'], a['column'])} = {lit(caption, False)}"]
        out = []
        through = self.user_hierarchy(ref)
        if through:
            self.no_tree_key(through, "a member")
        ow = a.get("overwrite")
        tree = self.around_tree(ref.dim, a, []) if a.get("usage") == "Key" else []
        if tree:
            out.append("REMOVEFILTERS(" + ", ".join(dc(a["table"], c) for c in tree) + ")")
        elif ow == "table" or a.get("usage") == "Key":
            out.append(f"REMOVEFILTERS({dq(a['table'])})")
        else:
            own = [a["column"], a["key_column"], any_sort(a)]
            cols = [c for c in dict.fromkeys(own + list(ow or []) + (self.beside(ref) if self.group else [])) if c]
            cols = self.around_tree(ref.dim, a, cols)
            date = self.typed_date(ref.dim, a["table"])
            if date and date not in cols:
                if self.whole_calendar(ref.dim, a["table"], cols):
                    cols.append(date)
                else:
                    self.note_part_of_calendar(f"A member of [{a['column']}]")
            out.append("REMOVEFILTERS(" + ", ".join(dc(a["table"], c) for c in cols) + ")")
        self.use("attribute overwrite -> REMOVEFILTERS of the attribute and related attributes", LEVEL_A)
        if ref.by == "key":
            out.append(f"{dc(a['table'], a['key_column'])} = {lit(ref.value, a.get('key_numeric'))}")
        else:
            out.append(f"{dc(a['table'], a['column'])} = {name_lit(a, ref.value)}")
            self.use("member by name -> name column filter", LEVEL_A,
                     "Member referenced by name: DAX filters every row with that name; MDX resolves the first "
                     "member with that name. Equal when names are unique.")
        return out + self.held_attributes(ref)

    @staticmethod
    def level_attributes(ref):
        """Attributes of the levels of the user hierarchy a member is addressed through, [] for an attribute hierarchy."""
        hier = getattr(ref, "hier", None)
        if not hier or hier.get("attribute_hierarchy") or hier.get("parent_child"):
            return []
        return [x for x in (_ci(ref.dim["attributes"], lv["attribute"]) for lv in hier["levels"])
                if x and x["table"] == ref.attr["table"]]

    def beside(self, ref):
        """[Date].[Fiscal].[Fiscal Quarter].[Q1 FY 2012] sets the levels above too, so it also clears what is below
        them outside the hierarchy (a fiscal week, which is below the year but not below the quarter)."""
        levels = self.level_attributes(ref)
        above = levels[:next((i for i, x in enumerate(levels) if x is ref.attr), 0)]
        return list(dict.fromkeys(c for x in above for c in x.get("below") or []))

    def held_attributes(self, ref):
        """What a cleared attribute leaves behind. A row [Fiscal Quarter] = Q1 FY 2007 also sets its related attribute
        [Fiscal Quarter of Year] = Q1. The tuple member [Fiscal Year].&[2012] clears the quarter, but not Q1: the two are
        not related to each other. MDX then shows Q1 FY 2012, not the year (measured, held-year-2026-12-25.txt).
        A member of a user hierarchy replaces the whole hierarchy: a row on one of its own levels leaves nothing behind.
        Several members of the dimension ([Fiscal Year].&[2012], [Month of Year].&[3]) act together: what any of them sets
        or clears is not held for another (measured, held-tuple-2026-12-26.txt).
        Attributes that only the key attribute sets (the day of the week) get a note instead of a filter."""
        dim, a, refs = ref.dim, ref.attr, self.group or [ref]
        if any(x.attr.get("overwrite") == "table" or x.attr.get("usage") == "Key" for x in refs):
            return []
        if ref is not refs[-1]:     # one filter for the whole tuple: what one member sets or clears is not held for another
            return []
        beside = [c for x in refs for c in self.beside(x)]
        own = {x.get(k) for y in refs for x in self.level_attributes(y)
               for k in ("column", "key_column", "sort_column", "other_sort")}
        below = [c for c in dict.fromkeys([c for x in refs for c in x.attr.get("below") or []] + beside) if c not in own]
        below = self.around_tree(dim, a, below)
        gone = {c for x in refs for c in (x.attr["column"], x.attr["key_column"], *(x.attr.get("overwrite") or []))} | {*beside}
        sets = [c for x in refs for c in (x.attr["key_column"], x.attr["column"], any_sort(x.attr)) if c]
        return self.held(dim, a["table"], below, gone, a["column"], bool(self.group), sets)

    def held(self, dim, table, below, gone, name, hold, sets=()):
        """The filter of held_attributes(): `below` = the cleared columns that leave something behind, `gone` = every column
        the coordinate sets or clears. `sets`: the attributes the members of the tuple replace. The row does not narrow what
        stays through them: with Q1 and Q3 of 2012 in a slicer, (CY 2012, March) on the row July is March, both quarters stay
        (measured, held-slicer-2026-12-28.txt); an All member replaces nothing, there the row does. Without `hold` (or for the key attribute) a note says it instead."""
        attrs = [x for x in dim["attributes"].values() if x.get("table") == table and x.get("usage") != "Parent"]
        keys = {c for x in attrs if x.get("usage") == "Key" for c in (x["column"], x["key_column"], any_sort(x)) if c}
        # the hidden copy of a date key holds the period of a time function: it stands for a day only when one is left
        copies = {x["copy"] for x in attrs if x.get("copy")}
        tests, day_only = [], []

        def filtered(c):
            c, copied = dc(table, c), c in copies
            return f"ISFILTERED({c})" + (f" && HASONEVALUE({c})" if copied else "")

        def named(columns):
            more = len(columns) - 4
            return ", ".join(f"[{c}]" for c in columns[:4]) + (f" and {more} more" if more > 0 else "")
        for x in attrs:
            by = [c for c in below if c in (x.get("below") or [])]
            if not by or x["column"] in gone or x["key_column"] in gone:
                continue
            if all(c in keys for c in by):
                day_only.append(x["column"])
                continue
            seen = " || ".join(map(filtered, by))
            col = dc(table, x["key_column"])
            replaced = ", ".join(dict.fromkeys(dc(table, c) for c in sets))
            tests.append((col, seen, f"CALCULATETABLE(VALUES({col}), REMOVEFILTERS({replaced}))" if sets else f"VALUES({col})"))
        if day_only:
            self.use("a member above the key attribute of its dimension", LEVEL_A,
                     f"A member of [{name}] clears the key attribute of '{table}'. With members of the key "
                     "attribute on rows MDX still keeps what they set in " + named(day_only) +
                     " and shows the overlap; DAX shows the value without that filter.")
        if not tests:
            return []
        if not hold:
            self.use("a member that clears attributes beside others", LEVEL_A,
                     f"A member of [{name}] clears the attributes below it. With one of those on rows MDX may "
                     "still keep what it set in " + named([c.rsplit("[", 1)[1][:-1] for c, *_ in tests]) + " (a quarter Q1 "
                     "FY 2007 leaves Q1) and show the overlap; the DAX does not follow that and can show another value. "
                     "It is reproduced only for a stored measure that sums or counts rows and no assignment writes, "
                     "without a granularity test, or a calculated measure that is plain arithmetic over such measures, "
                     "with every member of the dimension written out in the tuple and no created member beside it.")
            return []
        self.use("related attributes of a cleared attribute stay", LEVEL_A,
                 f"Related attributes that a member of [{name}] leaves in place are read from the filters of the cell. With "
                 "several members selected in a slicer and another attribute of the dimension on rows, that can still be another "
                 "value than in MDX, or nothing: it holds what every single member of the slicer leaves.")
        tests = list(dict.fromkeys(tests))
        kept = "\n    ".join(f"VAR Held{i} = {v}" for i, (_, _, v) in enumerate(tests))
        cols = ", ".join(dict.fromkeys(c for c, *_ in tests))
        return [f"KEEPFILTERS({kept}\n    RETURN FILTER(ALL({cols}),\n    " + "\n    && ".join(
            f"(NOT ({seen}) || {c} IN Held{i})" for i, (c, seen, _) in enumerate(tests)) + "))"]

    def typed_date(self, dim, table):
        """The date column that carries the filter of a date function (DATEADD, DATESYTD) for the whole calendar, when
        it is a column of its own (the ValueColumn of the date attribute), else None."""
        date = (self.date_info(table) or {}).get("column")
        return date if date and any(a.get("table") == table and a.get("value_column") == date
                                    for a in dim["attributes"].values()) else None

    @staticmethod
    def whole_calendar(dim, table, cols):
        """`cols` hold every attribute of the date table. The date column then goes too: after a date function it is the
        only filter and stands for all of them. With an attribute left out (a fiscal quarter, a week, the month of the
        year) it still holds that one, which MDX keeps, so it stays."""
        return all(a["column"] in cols or a["key_column"] in cols
                   for a in dim["attributes"].values() if a.get("table") == table)

    def note_part_of_calendar(self, what):
        """Information only (LEVEL_A): the DAX is right without a date function around it."""
        if self.positional():    # no DATEADD in that mode
            return
        self.use("a part of the calendar under a date function", LEVEL_A,
                 f"{what} does not replace every attribute of the date table. Under a time shift or a period-to-date "
                 "(DATEADD, DATESYTD) the shifted period is one filter on the date column, which stays: the value is "
                 "then of the overlap of both periods, blank when they have no common day, also where MDX replaces the "
                 "shifted month or quarter.")

    def all_drops_period(self, hier, table, cols):
        """All member of `hier` (`cols` = its columns): does the filter a date function leaves on the typed date column go
        too? It goes with a year of any calendar, or when nothing of the calendar is left out (a fiscal calendar, a year without a
        type). Wider than whole_calendar() alone on purpose: a share of the total read a year back is the common case of
        [All]. The note says when that is too much."""
        whole = self.whole_calendar(hier.dim, table, cols)
        if not whole and not any(TIME_UNITS.get((a.get("type") or "").lower(), ("",))[0] == "YEAR"
                                 for a in hier.dim["attributes"].values() if a.get("table") == table and a["key_column"] in cols):
            return False
        if not whole and not self.positional():
            self.use("All member of one of several calendars", LEVEL_A,
                     f"The All member of [{hier.hier_name}] does not replace every attribute of the date table. Under a "
                     "time shift or a period-to-date (DATEADD, DATESYTD) all of them are one filter on the date "
                     "column, which goes: with an attribute outside the hierarchy shifted or on rows (another "
                     "calendar, the month of the year), which MDX keeps, the total is too high.")
        return True

    def level_columns(self, hier):
        d_levels = []
        for lv in hier.hier["levels"]:
            a = _ci(hier.dim["attributes"], lv["attribute"])
            if a is None:
                raise Unsupported(f"level {lv['name']} not in model")
            d_levels.append((lv, a))
        return d_levels

    def current_hier(self, node):
        """[Dim].[Hier].CurrentMember or bare [Dim].[Hier] -> hierarchy Ref."""
        if node.t == "prop" and node.a[1] == "CURRENTMEMBER" and node.a[0].t == "path":
            r = self.resolve(node.a[0].a[0])
        elif node.t == "path":
            r = self.resolve(node.a[0])
        else:
            return None
        if r.kind == "hier":
            through = self.user_hierarchy(r)
            if through:         # on the row of an employee it has another current member than the employee (measured)
                self.no_tree_key(through, "the current member")
            return r
        return None

    def ladder_conditions(self, hier):
        """[(ISINSCOPE condition, level index, attr)] deepest level first."""
        if hier.hier.get("parent_child"):
            raise Unsupported("CurrentMember navigation on a parent-child hierarchy")
        levels = self.level_columns(hier)
        if self.grouping_only():
            self.use("CurrentMember -> ISINSCOPE ladder", LEVEL_B,
                     "CurrentMember is emulated with ISINSCOPE (option current_member = grouping): it detects the "
                     "level of the grouping columns in the query, not a filter set by a slicer/WHERE clause (MDX "
                     "CurrentMember also follows the WHERE clause)."
                     + ("" if self.at is None else " In an assignment step a filter on one member counts too: another "
                        "measure may read the step on another member.")
                     + (" In a calculation item a filter on one member counts too: a measure under the item may read "
                        "another member." if self.mode == "calc_item" else ""))
        else:
            self.use("CurrentMember -> ISINSCOPE or single-value filter ladder", LEVEL_B,
                     "CurrentMember is emulated per level, deepest first: the level is current when its column is "
                     "grouped (ISINSCOPE) or directly filtered to exactly one value (ISFILTERED && HASONEVALUE), so a "
                     "slicer or page filter on one member behaves like an MDX WHERE member. Differences: a filter "
                     "with several members is treated as the level above (MDX: an aggregate of the members); a "
                     "single-value filter on a deeper level than the grouped one makes the deeper member current; a "
                     "filter that leaves one value only through another column (cross-filter) is not a current "
                     "member.")
        return [(self.level_cond(a), i, a) for i, (lv, a) in reversed(list(enumerate(levels)))]

    def grouping_only(self):
        return self.spec.get("current_member") == "grouping"

    def positional(self):
        """Time navigation in hierarchy order (opt-in, time_shift = positional) instead of date functions."""
        return self.spec.get("time_shift") == "positional"

    def level_cond(self, a, one="column"):
        """The level of attribute a is the current member's level (see ladder_conditions). A filter on one member
        counts also with current_member = grouping in an assignment step or a calculation item, because another measure
        may read it on another member (ParallelPeriod, a tuple), which filters the level and does not group by it.
        `one` = "key_column": the one member left is told by its key; a date range over two years leaves one "Q1"."""
        col = dc(a["table"], a["column"])
        if self.grouping_only() and self.at is None and self.mode != "calc_item":
            return f"ISINSCOPE({col})"
        # a tuple member filters the key column: that also selects one member of the level
        key = f" || ISFILTERED({dc(a['table'], a['key_column'])})" \
            if a.get("key_column") and a["key_column"] != a["column"] else ""
        filtered = f"(ISFILTERED({col}){key})" if key else f"ISFILTERED({col})"
        dt = self.date_info(a["table"])
        if dt is not None and dt.get("column"):
            # a date filter (DATEADD, DATESYTD) on the date table removes the period columns' own filters;
            # one period left by that filter is still the current member
            filtered = f"(ISFILTERED({col}){key} || ISFILTERED({dc(dt['table'], dt['column'])}) && ISCROSSFILTERED({col}))"
        return self.hoist(f"(ISINSCOPE({col}) || ({filtered} && HASONEVALUE({dc(a['table'], a[one])})))",
                          "At" + re.sub(r"\W", "", a[one].title()))

    def coord(self, node, ref=None):
        """Translate a tuple member component to a Coord. `ref`: the member it resolves to, when already known."""
        if node.t == "call" and node.a[0] == "ROOT":
            args = node.a[1]
            if len(args) != 1 or args[0].t != "path":
                raise Unsupported("Root() without a dimension")
            r = self.resolve(args[0].a[0])
            d = r.dim
            self.use("Root() -> REMOVEFILTERS", LEVEL_A)
            role = self.time_role(d)
            if role is not None:
                self.roles_used[role["name"]] = role   # an inactive role is refused in check_roles
            others = [n for n, o in (self.spec.get("dimensions") or {}).items()
                      if o is not d and set(o.get("tables") or ()) & set(d.get("tables") or ())]
            if others:
                self.use("Root() on a role of a shared table", LEVEL_B,
                         "REMOVEFILTERS clears the whole table, which other cube dimensions "
                         + ", ".join(f"[{n}]" for n in others) + " share; in MDX only this dimension's "
                         "coordinates are reset.")
            return Coord([f"REMOVEFILTERS({dq(t)})" for t in d["tables"]])
        if node.t == "call" and node.a[0] == "PARALLELPERIOD":
            return self.parallel_period(node.a[1])
        if node.t == "call" and node.a[0] == "STRTOMEMBER":
            return self.strtomember_now(node.a[1])
        if node.t == "path":
            r = ref or self.resolve(node.a[0])
            if r.kind == "member":
                return Coord(self.member_filters(r))
            if r.kind == "hier":
                self.current_hier(node)     # refuses the hierarchies whose current member is not known
                return Coord()  # implicit CurrentMember = identity
            if r.kind == "all":
                if any(a.get("utility") for lv, a in self.level_columns(Ref("hier", dim=r.dim, hier=r.hier))):
                    raise Unsupported("All member of a utility dimension: a calculation group has no total over its "
                                      "items")
                return self.all_coord(Ref("hier", dim=r.dim, hier=r.hier, hier_name=r.hier_name))
            raise Unsupported(f"{r.kind} in a tuple")
        if node.t == "prop":
            base, name, args = node.a
            hier = self.current_hier(base)
            if name == "CURRENTMEMBER" and self.current_hier(node):
                return Coord()
            if hier is None:
                raise Unsupported(f".{name} on an unsupported base")
            if name == "PARENT":
                return self.parent_coord(hier)
            if name in ("PREVMEMBER", "NEXTMEMBER", "LAG", "LEAD"):
                n = 1
                if args:
                    if len(args) != 1 or args[0].t != "num" or not args[0].a[0].isdigit():
                        raise Unsupported(f".{name}() with a non-integer-literal argument")
                    n = int(args[0].a[0])
                shift = {"PREVMEMBER": -1, "NEXTMEMBER": 1, "LAG": -n, "LEAD": n}[name]
                return self.time_shift(hier, shift)
            raise Unsupported(f"member function .{name}")
        raise Unsupported(f"tuple component {node.t}")

    # StrToMember("[Dim].[Hier].[Level].&[" + Format(<date>, "yyyy") + "]") with <date> relative to Now()
    _DATE_SHIFT_DAYS = {"d": 1, "y": 1, "w": 1, "ww": 7}   # VBA DateAdd intervals: "y" = day of year, "w" = weekday

    def _now_year(self, node):
        """DAX date for an MDX/VBA date expression made of Now() and DateAdd(interval, n, ...)."""
        if node.t == "call" and node.a[0] == "NOW" and not node.a[1]:
            return "TODAY()"
        if node.t == "call" and node.a[0] == "DATEADD" and len(node.a[1]) == 3 and node.a[1][0].t == "str" \
                and node.a[1][1].t in ("num", "un"):
            unit = node.a[1][0].a[0].lower()
            n = node.a[1][1]
            sign = 1
            if n.t == "un":
                if n.a[0] not in ("-", "+") or n.a[1].t != "num":
                    raise Unsupported("DateAdd with a non-literal count")
                sign = -1 if n.a[0] == "-" else 1
                n = n.a[1]
            if not n.a[0].isdigit():
                raise Unsupported("DateAdd with a non-integer count")
            k = sign * int(n.a[0])
            base = self._now_year(node.a[1][2])
            if unit in self._DATE_SHIFT_DAYS:
                if unit in ("y", "w"):
                    self.use("VBA DateAdd interval y/w", LEVEL_B,
                             'VBA DateAdd interval "y" is the day of the year and "w" the weekday, so DateAdd("y", -1, '
                             'Now()) is yesterday, not a year back (that is "yyyy"). Converted as written; for a shift '
                             "of one day the year differs from the current one only on 1 January.")
                days = k * self._DATE_SHIFT_DAYS[unit]
                return f"({base} {'-' if days < 0 else '+'} {abs(days)})" if days else base
            if unit in ("m", "q", "yyyy"):
                months = k * {"m": 1, "q": 3, "yyyy": 12}[unit]
                return f"EDATE({base}, {months})"
            raise Unsupported(f"DateAdd interval {unit!r}")
        raise Unsupported("date expression other than Now() and DateAdd(.., Now())")

    def strtomember_now(self, args):
        """StrToMember(prefix + Format(date, "yyyy") + "]") -> a filter on the year key = YEAR(<date>).
        Same meaning as MDX: the string selects the member whose key is the 4-digit year of the date at query
        time; DAX compares the key column with YEAR() of the same date."""
        if len(args) != 1:
            raise Unsupported("StrToMember with a flag argument")
        parts = []

        def flat(n):
            if n.t == "bin" and n.a[0] == "+":
                flat(n.a[1])
                flat(n.a[2])
            elif n.t == "paren":
                flat(n.a[0])
            else:
                parts.append(n)
        flat(args[0])
        if len(parts) != 3 or parts[0].t != "str" or parts[2].t != "str" or parts[2].a[0] != "]" or not parts[0].a[0].endswith(".&[") or parts[1].t != "call" \
                or parts[1].a[0] != "FORMAT" or len(parts[1].a[1]) != 2 or parts[1].a[1][1].t != "str" \
                or parts[1].a[1][1].a[0].lower() != "yyyy":
            raise Unsupported('StrToMember over a string that is not <member prefix> + Format(date, "yyyy") + ]')
        date_dax = self._now_year(parts[1].a[1][0])
        node = parse(parts[0].a[0] + "0" + parts[2].a[0])
        if node.t != "path":
            raise Unsupported("StrToMember string is not a member path")
        r = self.resolve(node.a[0])
        if r.kind != "member" or r.by != "key" or r.pc or not r.attr.get("key_numeric") \
                or r.attr.get("usage") == "CalcItem":
            raise Unsupported("StrToMember(Format(Now())) needs a member given by a numeric key (.&[yyyy])")
        marker = "__YEAR__"
        r.value = marker
        flt = [f.replace(f'"{marker}"', f"YEAR({date_dax})") for f in self.member_filters(r)]
        if any(marker in f for f in flt):
            raise Unsupported("StrToMember key literal could not be bound")
        self.use('StrToMember(Format(Now(), "yyyy")) -> key = YEAR(TODAY())', LEVEL_B,
                 "The year is taken from the clock when the query runs, as with Now() in MDX: SSAS Tabular uses the "
                 "server clock like multidimensional; Power BI / Fabric services evaluate TODAY() in UTC. When no member "
                 "has that key, DAX returns BLANK; MDX behaviour for a missing member is not documented on Learn "
                 "(typically an error for StrToMember) - not checked here. The attribute key must be the "
                 "4-digit calendar year, which the MDX itself assumes (its string is matched against the key).")
        return Coord(flt)

    def all_coord(self, hier):
        """All member in a tuple. Measured (all-above-attribute-2026-12-26.txt): when the current member is at the attribute or
        below it, MDX also drops the attributes above it (the year of a month, the region of a store); on a row of the
        year or the region alone it does not. Like a member it leaves what the cleared attributes had set beside it."""
        if hier.hier.get("parent_child"):
            return Coord([self.all_filter(hier)])
        a = self.level_columns(hier)[0][1] if hier.hier.get("attribute_hierarchy") else None
        held = self.all_held(hier, self.sole)
        plain = [self.all_filter(hier, note=False), *held]
        if a is None or not set(self.around_tree(hier.dim, a, a["overwrite"]) if isinstance(a.get("overwrite"), list) else ()) - set(self.all_columns(hier)[1]):
            return Coord(plain)
        full = [self.all_filter(hier, above=True), *held]
        return Coord(choice=(self.at_or_below(hier), full, plain), otherwise=lambda: [self.all_filter(hier), *held])

    def all_held(self, hier, hold):
        """held_attributes() of the All member. What lies above an attribute hierarchy is never held: with something below the
        attribute on rows MDX drops it too."""
        a = self.level_columns(hier)[0][1]
        table, cols = self.all_columns(hier, bool(hier.hier.get("attribute_hierarchy")) and isinstance(a.get("overwrite"), list))
        levels = [a for lv, a in self.level_columns(hier)]
        own = set() if hier.hier.get("attribute_hierarchy") else {
            a.get(k) for a in levels for k in ("column", "key_column", "sort_column", "other_sort")}
        below = [c for c in dict.fromkeys(c for a in levels for c in a.get("below") or []) if c not in own]
        if levels[-1].get("usage") != "Key":
            below = self.around_tree(hier.dim, levels[-1], below)
        return self.held(hier.dim, table, below, set(cols), hier.hier_name, hold)

    def all_columns(self, hier, above=False):
        """(table, columns the All member clears): its levels and the attributes below them, `above`: also those above."""
        cols, table = [], None
        for lv, a in self.level_columns(hier):
            table = a["table"]
            cols += self.around_tree(hier.dim, a, [c for c in (a["column"], a["key_column"], any_sort(a), a.get("copy")) if c]
                                     + list(a.get("below") or []))
        first = self.level_columns(hier)[0][1]
        return table, cols + (self.around_tree(hier.dim, first, first["overwrite"]) if above else [])

    def tree_key(self, hier):
        """The key attribute of a dimension with a parent-child hierarchy is a level of this attribute or user hierarchy."""
        return any(a.get("usage") == "Key" and self.around_tree(hier.dim, a, []) for lv, a in self.level_columns(hier))

    def no_tree_key(self, hier, what):
        """Refuse a coordinate on the key attribute, or on a user hierarchy down to the key, that goes up or across: next to a
        parent-child hierarchy MD ends at the parent of the row's member or replaces the levels of the user hierarchy, by
        rules that were measured to differ from every DAX of around_tree() (review of 2026-12-28)."""
        if self.tree_key(hier):
            raise Unsupported(f"{what} of [{hier.hier_name}] in a dimension with a parent-child hierarchy: the hierarchy holds the "
                              "key, and on the row of a member MD goes to its parent or replaces the other levels, which the "
                              "DAX would not follow (measured, tuple-all-key, tuple-user-*)")

    def user_hierarchy(self, ref):
        """The user hierarchy a member or a level is addressed through, as a Ref for no_tree_key(); None for the others."""
        h = getattr(ref, "hier", None)
        if not h or h.get("attribute_hierarchy") or h.get("parent_child") or \
                (getattr(ref, "attr", None) or {}).get("usage") == "CalcItem":
            return None
        name = next((n for n, x in ref.dim["hierarchies"].items() if x is h), "?")
        return Ref("hier", dim=ref.dim, hier=h, hier_name=name)

    def at_or_below(self, hier):
        """The current member of an attribute hierarchy is a member: its own level is current, or one member of it is left by
        a filter on an attribute below it (a month sets its quarter, a store its region). Not on rows of the key attribute
        when that one sets attributes of its own (the day of the week, a color), which MDX keeps and the DAX does not."""
        a = self.level_columns(hier)[0][1]
        below = [c for c in dict.fromkeys(a.get("below") or []) if c]
        if a.get("usage") != "Key":
            below = self.around_tree(hier.dim, a, below)
        if not below:
            return self.level_cond(a)
        test = "ISINSCOPE" if self.grouping_only() and self.at is None and self.mode != "calc_item" else "ISFILTERED"
        attrs = [x for x in hier.dim["attributes"].values() if x.get("table") == a["table"] and x.get("usage") != "Parent"]
        key = next((x for x in attrs if x.get("usage") == "Key"), None)
        keys = {c for c in (key["column"], key["key_column"], any_sort(key)) if c} if key else set()
        gone = {a["column"], *(a["overwrite"] if isinstance(a.get("overwrite"), list) else ())}
        alone = key is not None and any(x is not key and x["column"] not in gone and x.get("below")
                                        and set(x["below"]) <= keys for x in attrs)
        seen = [f"{test}({dc(a['table'], c)})" for c in below if not (alone and c in keys)]
        at = self.level_cond(a)
        if seen:
            at = f"({at} || (HASONEVALUE({dc(a['table'], a['column'])}) && ({' || '.join(seen)})))"
        if alone:
            by = [dc(a["table"], c) for c in dict.fromkeys((key["key_column"], key["column"]))]
            date = self.typed_date(hier.dim, a["table"])
            by += [dc(a["table"], date)] if date else []
            at = f"({at} && NOT ((" + " || ".join(f"ISFILTERED({c})" for c in by) + f") && HASONEVALUE({by[0]})))"
        return self.hoist(at, "AtOrBelow" + re.sub(r"\W", "", a["column"].title())) if at != self.level_cond(a) else at

    def all_filter(self, hier, above=False, note=True):
        """All member of one hierarchy: remove filters of its levels and of the attributes below them, with `above` also
        of the attributes above an attribute hierarchy."""
        if hier.hier.get("parent_child"):
            a = _ci(hier.dim["attributes"], hier.hier["attribute"])
            self.use("All member of a parent-child hierarchy -> REMOVEFILTERS of the member and its levels", LEVEL_A)
            return "REMOVEFILTERS(" + ", ".join(dc(a["table"], c) for c in a["member_columns"]) + ")"
        self.no_tree_key(hier, "[All]")
        table, cols = self.all_columns(hier, above)
        attrs = [a for a in hier.dim["attributes"].values() if a.get("table") == table and a["key_column"] in cols]
        date = (self.date_info(table) or {}).get("column")
        cols += [a["value_column"] for a in attrs if a.get("value_column") and a["value_column"] != date]
        if self.typed_date(hier.dim, table) and any(a.get("value_column") == date for a in attrs):
            # a date function (DATEADD, DATESYTD) around the expression leaves one filter, on this column, for the
            # whole calendar: it goes with the year; below the year it still holds the year, which MDX keeps
            if self.all_drops_period(hier, table, cols):
                cols.append(date)
            elif not self.positional():
                self.use("All member of a part of the calendar", LEVEL_B,
                         f"[{hier.hier_name}].[All] clears a part of the calendar only. Under a time shift or a "
                         "period-to-date (DATEADD, DATESYTD) the shifted period is one filter on the date column, "
                         "which stays: the value is then of the shifted period also where MDX goes up to the period "
                         "above it.")
        if note and not above and hier.hier.get("attribute_hierarchy") and set(
                self.around_tree(hier.dim, self.level_columns(hier)[0][1], self.level_columns(hier)[0][1].get("overwrite") or [])) - set(cols):
            # measured (parent-of-attribute-2026-12-25.txt), reproduced for .Parent and by all_coord()
            self.use("All member of an attribute below others", LEVEL_A,
                     f"On a row or a slicer of [{hier.hier_name}] or below it, MDX also drops the attributes above it (the "
                     "year of a month, the region of a store) and shows the total. The DAX keeps them when they are on "
                     "rows beside it or in a slicer.")
        self.use("All member -> REMOVEFILTERS of the hierarchy", LEVEL_A)
        return "REMOVEFILTERS(" + ", ".join(dc(table, c) for c in dict.fromkeys(cols)) + ")"

    def parent_coord(self, hier):
        self.no_tree_key(hier, ".Parent")
        levels = self.level_columns(hier)
        ladder, kept = [], False
        for cond, i, a in self.ladder_conditions(hier):
            # parent = (i == 0) the All member of this hierarchy, else the member of level i-1
            pa = levels[i - 1][1] if i else None
            cols = []
            for lv, la in levels[i:]:
                cols += self.around_tree(hier.dim, la, [la["column"], la["key_column"], any_sort(la), la.get("copy")]
                                         + (la.get("below") or []))
            cols = [c for c in cols if c]
            if hier.hier.get("attribute_hierarchy"):
                # the parent is the All member; measured: pa-quarter, pa-region on rows of months and stores too
                notes, patterns = list(self.notes), list(self.patterns)
                silent = not self.all_held(hier, True)
                self.notes, self.patterns = notes, patterns
                held = self.all_held(hier, self.sole)
                if self.sole or silent:         # else blank on those rows, as the note says
                    cond = self.at_or_below(hier)
            else:
                held = []
            if pa:
                cols += self.around_tree(hier.dim, pa, pa.get("below") or [])
            else:
                # measured (parent-of-attribute-2026-12-25.txt): from a month or a store up to the All member MDX also
                # drops the attributes above it, the year or the region on rows or in a slicer
                cols += self.around_tree(hier.dim, a, a["overwrite"]) if isinstance(a.get("overwrite"), list) else []
            date = self.typed_date(hier.dim, a["table"])
            sets = cols + ([pa["column"], pa["key_column"]] + list(pa.get("overwrite") or []) if pa else [])
            if date and (self.whole_calendar(hier.dim, a["table"], sets) if pa
                         else self.all_drops_period(hier, a["table"], sets)):
                cols.append(date)
            kept = kept or bool(date) and date not in cols
            clears = (self.date_info(a["table"]) or {}).get("column") in cols
            cols = [dc(a["table"], c) for c in dict.fromkeys(cols) if not pa or c != pa["column"]]
            filters = ["REMOVEFILTERS(" + ", ".join(cols) + ")", *held]
            if pa:
                filters.append(f"VALUES({dc(pa['table'], pa['column'])})")
                if clears and pa["key_column"] != pa["column"]:
                    # the date column held the year: a name such as "Q1" alone would match every year
                    filters.append(f"VALUES({dc(pa['table'], pa['key_column'])})")
            ladder.append((cond, filters))
        if kept and not self.positional():
            # a hierarchy whose top branch drops the period says so in the note of all_drops_period()
            self.use("Parent in a part of the calendar under a date function", LEVEL_A,
                     f"[{hier.hier_name}].CurrentMember.Parent does not replace every attribute of the date table. Under "
                     "a time shift or a period-to-date (DATEADD, DATESYTD) the shifted period is one filter on the date "
                     "column. It stays where the parent is a member, or the All member of a hierarchy without the "
                     "year: the value is then of the shifted member itself, not of its parent, and a share of the "
                     "parent is 100 %.")
        self.use(".Parent -> REMOVEFILTERS of the current level and below + VALUES of the parent level", LEVEL_B,
                 "MDX .Parent resets the levels below the parent; DAX removes filters from those level columns "
                 "(and from attributes below them in the attribute relationships) and keeps the parent level "
                 "value(s) visible in the current context (VALUES), so the parent is found even when only the "
                 "lower level is grouped. Filters on unrelated attributes of the same table stay in both.")
        return Coord(ladder=ladder)

    def time_role(self, dim):
        """Role info when `dim` (a spec dimension) is a role of a Time dimension that is not the marked date
        dimension: the role shares the date table; time navigation on it is only exact for measures whose fact table
        reaches the date table through that role's ACTIVE relationship (checked in translate())."""
        dt = self.spec.get("date") or {}
        marked = _ci(self.spec.get("dimensions"), dt.get("dimension") or "")
        if dim is marked:
            # the marked date dimension is checked against the active relationships of the stored measures too
            # (a fact that reaches the table only through another role would silently use that role)
            return dict(dt, name=dt["dimension"], strict=False)
        for name, role in (self.spec.get("date_roles") or {}).items():
            if _ci(self.spec.get("dimensions"), name) is dim:
                return dict(role, name=name, strict=True)
        return None

    def date_info(self, table):
        """Date table/column the navigation uses for a period column of `table` (marked date table, else the
        shared table of the role-playing time dimensions)."""
        dt = self.spec.get("date")
        if dt and dt["table"] == table:
            return dt
        for role in (self.spec.get("date_roles") or {}).values():
            if role["table"] == table and role.get("column"):
                return role
        return None

    def date_column(self):
        dt = self.spec.get("date")
        timed = [r for r in self.roles_used.values() if r.get("column")]
        if timed:
            tables = {r["table"] for r in timed}
            if len(tables) > 1 or (dt and dt["table"] not in tables):
                raise Unsupported("time navigation over more than one date table")
            dt = timed[0]
        if not dt or not dt.get("column"):
            raise Unsupported("no marked date column in the model (time intelligence needs one)")
        return dc(dt["table"], dt["column"])

    def fiscal_year_end(self):
        dt = self.spec.get("date") or {}
        timed = [r for r in self.roles_used.values() if r.get("column")]
        if timed and not dt:
            dt = timed[0]
        return dt.get("fiscal_year_end")

    def time_unit(self, attr):
        u = TIME_UNITS.get((attr.get("type") or "").lower())
        if u is None:
            raise Unsupported(f"attribute {attr['column']} has no time type ({attr.get('type')})")
        return u

    def check_time_hier(self, hier):
        role = self.time_role(hier.dim)
        if role is None:
            raise Unsupported("time navigation on a hierarchy outside the marked date table "
                              "(role-playing or non-time dimension)")
        if role["strict"] and not role.get("column"):
            raise Unsupported(f"time navigation on [{role['name']}]: the dimension is not of type Time, so the "
                              "model has no date column (and its levels carry no time type: Years, Quarters, "
                              "...); the period boundaries of YTD/ParallelPeriod cannot be derived")
        self.roles_used[role["name"]] = role

    def time_shift(self, hier, n):
        if n == 0:
            return Coord()  # Lag(0) is the member itself
        if self.positional():
            return self.position_shift(hier, n)
        self.check_time_hier(hier)
        date = self.date_column()
        ladder = []
        for cond, i, a in self.ladder_conditions(hier):
            unit, mult = self.time_unit(a)
            ladder.append((self.alone_at(hier, a) if i else cond, [f"DATEADD({date}, {n * mult}, {unit})"]))
        self.use("PrevMember/Lag on time -> DATEADD per level", LEVEL_B,
                 "MDX PrevMember/Lag is positional (previous member of the level); DATEADD shifts dates. Equal for "
                 "complete calendar periods; differs for partial periods at the edges of the date table, for "
                 "levels that are not whole months/quarters/years, and when members are missing.")
        return Coord(ladder=ladder, hier=hier)

    # -- positional navigation in hierarchy order -------------------------------------------------------
    # MDX orders the members of a user-hierarchy level by their ancestors first, then by the level's own
    # OrderBy (key or name; ties broken by key). For every level the navigation needs, the mapping layer adds a
    # hidden calculated column "<Hierarchy> <Level> Position" = dense position 1..N of the member in that order
    # (computed at refresh from the order columns of the level and all levels above). A member's position is
    # unique even when names repeat under different parents, children of one parent have consecutive positions,
    # and the navigation itself is plain arithmetic on positions.

    def order_cols(self, a):
        """Order of one level: MD OrderBy column(s), then the key as a tie-breaker."""
        ob = (a.get("order_by") or "Key").lower()
        if ob == "name":
            first = a["column"]
        elif ob == "key":
            first = a.get("sort_column") or a["key_column"]
        else:  # AttributeKey / AttributeName: the generator's sortBy column points at the other attribute
            first = a.get("sort_column") or a["key_column"]
            self.use("OrderBy another attribute", LEVEL_B,
                     f"{a['column']} is ordered by another attribute in MD; ties are broken by the key, which MD "
                     "does too only when the other attribute is unique.")
        return [dc(a["table"], c) for c in dict.fromkeys([first, a["key_column"]])]

    @staticmethod
    def lex(cols, cvars, op):
        """Lexicographic (cols) <op> (cvars) for op in <, >, <=."""
        strict = op.rstrip("=")
        terms = []
        for j in range(len(cols)):
            eq = [f"{cols[i]} = {cvars[i]}" for i in range(j)]
            last = f"{cols[j]} {strict} {cvars[j]}" if (j < len(cols) - 1 or op in ("<", ">")) else \
                f"{cols[j]} {op} {cvars[j]}"
            terms.append("(" + " && ".join(eq + [last]) + ")")
        return " || ".join(terms)

    def position_col(self, hier, levels, k):
        """Name of the position column of level k (registered for the apply step) as a DAX reference."""
        lv, a = levels[k]
        if len({la["table"] for _, la in levels[:k + 1]}) > 1:
            raise Unsupported("hierarchy levels on several tables (positions need one table)")
        name = f"{hier.hier_name} {lv['name']} Position"
        cols = []
        for j in range(k + 1):
            cols += self.order_cols(levels[j][1])
        cols = list(dict.fromkeys(cols))
        cvars = [f"v{i}" for i in range(len(cols))]
        dax = ("\n".join(f"VAR v{i} = {c}" for i, c in enumerate(cols)) +
               f"\nRETURN COUNTROWS(FILTER(ALL({', '.join(cols)}),\n"
               f"    {self.lex(cols, cvars, '<')})) + 1")
        self.positions[(a["table"], name)] = dax
        if isinstance(self.spec.get("_positions"), dict):
            self.spec["_positions"][(a["table"], name)] = dax
        return dc(a["table"], name)

    def level_filter(self, levels, k, positions, keep, head):
        """The members of level k that `keep` (a test on their position) leaves, as a filter on the columns of that level
        and of the levels above it, the way a row of the hierarchy filters them. A measure read there can look the member
        up or replace it; a filter on the hidden position column would stay out of its sight (measured,
        positional-keys-2026-12-28.txt). `head`: the lines that define what `keep` uses."""
        cols = list(dict.fromkeys(dc(a["table"], c) for lv, a in levels[:k + 1] for c in (a["column"], a["key_column"])))
        picked = ",\n        ".join(f'"@{i}", {c}' for i, c in enumerate(cols))
        return (f"TREATAS(\n    {head}\n    RETURN SELECTCOLUMNS(FILTER(ALL({', '.join([*cols, *positions])}), {keep}),\n"
                f"        {picked}), {', '.join(cols)})")

    def moved_to(self, levels, k, P, lines):
        """level_filter() of the one member whose position the VAR lines return; nothing outside the calendar."""
        body = "\n        ".join(x for line in lines for x in line.splitlines())
        return self.level_filter(levels, k, [P], f"{P} = Target", f"VAR Target = (\n        {body})")

    def overwrite_filter(self, a, extra=()):
        """REMOVEFILTERS for a tuple that sets a member of attribute a (own, key, sort and related columns)."""
        dim = self.resolve_dim(a)
        if a.get("usage") == "Key":
            tree = self.around_tree(dim, a, [])
            return "REMOVEFILTERS(" + (", ".join(dc(a["table"], c) for c in tree) or dq(a["table"])) + ")"
        cols = [a["column"], a["key_column"], any_sort(a)] + list(a.get("below") or [])
        if isinstance(a.get("overwrite"), list):
            cols += a["overwrite"]
        refs = [dc(a["table"], c) for c in dict.fromkeys(self.around_tree(dim, a, cols)) if c] + list(extra)
        return "REMOVEFILTERS(" + ", ".join(dict.fromkeys(refs)) + ")"

    def position_shift(self, hier, n):
        """PrevMember / NextMember / Lag / Lead: the member n positions away on the same level, in hierarchy
        order, across parent boundaries (MDX semantics). Lag(0) is the member itself."""
        if n == 0:
            return Coord()
        self.no_tree_key(hier, "a shifted member")
        levels = self.level_columns(hier)
        ladder = []
        for cond, k, a in self.ladder_conditions(hier):
            P = self.position_col(hier, levels, k)
            target = (f"VAR c = SELECTEDVALUE({P})\n"
                      f"VAR t = c + ({n})\n"
                      f"RETURN IF(NOT ISBLANK(c) && t >= 1 && t <= MAXX(ALL({P}), {P}), t)")
            ladder.append((cond, [self.overwrite_filter(a, [P]), self.moved_to(levels, k, P, [target])]))
        self.use("PrevMember/Lag -> member n positions away in hierarchy order", LEVEL_B,
                 "PrevMember/Lag/NextMember take the member n positions away on the same level in hierarchy order "
                 "(position column per level: ancestors' order, then the level's own OrderBy, key as tie-breaker), "
                 "across parent boundaries, like MDX. Unlike DATEADD this needs no marked date table and follows "
                 "irregular (fiscal) calendars; filters on attributes unrelated to the level stay, as in MDX. "
                 "With an attribute beside the hierarchy on rows (a week under a fiscal year) the current member is read from what the "
                 "row leaves of the levels, MDX has none there: such rows can differ.")
        return Coord(ladder=ladder)

    def default_time_hierarchy(self, want):
        """YTD()/QTD()/MTD() without a member: first hierarchy of the date dimension with a level of that type."""
        dt = self.spec.get("date") or {}
        d = _ci(self.spec.get("dimensions"), dt.get("dimension") or "")
        for hname, h in (d or {}).get("hierarchies", {}).items():
            if h.get("parent_child"):
                continue
            types = [(_ci(d["attributes"], lv["attribute"]) or {}).get("type", "").lower() for lv in h["levels"]]
            if want in types:
                return Ref("hier", dim=d, dim_name=dt["dimension"], hier=h, hier_name=hname)
        return None

    def period_to_date_position(self, name, args):
        """Members of the current level under the same ancestor (level Y) up to the current member, in
        hierarchy order (MDX PeriodsToDate)."""
        if name in ("YTD", "QTD", "MTD"):
            want = {"YTD": "years", "QTD": "quarters", "MTD": "months"}[name]
            if args:
                hier = self.current_hier(args[0])
                if hier is None:
                    raise Unsupported(f"{name}() with a member other than CurrentMember")
                self.check_time_hier(hier)
            else:
                hier = self.default_time_hierarchy(want)
                if hier is None:
                    raise Unsupported(f"{name}() without a member and no date hierarchy with a {want} level")
            levels = self.level_columns(hier)
            idx = next((i for i, (lv, a) in enumerate(levels) if (a.get("type") or "").lower() == want), None)
            if idx is None:
                raise Unsupported(f"{name}() on a hierarchy without a level of type {want.title()} "
                                  "(MDX Ytd does not work with FiscalYears)")
        else:
            if not args or args[0].t != "path":
                raise Unsupported("PeriodsToDate without level")
            lref = self.resolve(args[0].a[0])
            if lref.kind != "level":
                raise Unsupported("PeriodsToDate level argument is not a level")
            if len(args) > 1 and self.current_hier(args[1]) is None:
                raise Unsupported("PeriodsToDate with a member other than CurrentMember")
            hier = Ref("hier", dim=lref.dim, hier=lref.hier, hier_name=lref.hier_name)
            levels = self.level_columns(hier)
            idx = next(i for i, (lv, a) in enumerate(levels) if lv is lref.level)
        self.no_tree_key(hier, name)
        ladder = []
        PY = self.position_col(hier, levels, idx)
        for cond, k, a in self.ladder_conditions(hier):
            if k < idx:
                continue
            Pk = self.position_col(hier, levels, k)
            if k == idx:
                members = self.level_filter(levels, k, [Pk], f"{Pk} = ck", f"VAR ck = SELECTEDVALUE({Pk})")
            else:
                members = self.level_filter(levels, k, [PY, Pk], f"{PY} = cy && {Pk} <= ck",
                                            f"VAR cy = SELECTEDVALUE({PY})\n    VAR ck = SELECTEDVALUE({Pk})")
            ladder.append((cond, [self.overwrite_filter(a, [Pk]), members]))
        gate = " || ".join(self.level_cond(a) for lv, a in levels[idx:])
        self.use("PeriodsToDate -> members up to the current one in hierarchy order", LEVEL_B,
                 "Period-to-date = the members of the current level from the first one under the same ancestor up "
                 "to the current member, in hierarchy order (MDX PeriodsToDate). No fiscal year end and no marked "
                 "date table needed; follows irregular fiscal calendars. Above the period level the set is empty. "
                 "With an attribute beside the hierarchy on rows (a week under a fiscal year) MDX has no current member "
                 "there: such rows can differ.")
        return Coord(ladder=ladder, gate=gate)

    def parallel_position(self, hier, levels, idx, n, gate):
        """ParallelPeriod(level, n, CurrentMember) = Cousin(member, Ancestor(member, level).Lag(n)): the member
        with the same relative position under its parent at every level below the ancestor n positions back
        (children of one parent have consecutive positions)."""
        if n == 0:
            return Coord(gate=gate)
        self.no_tree_key(hier, "ParallelPeriod")
        ladder = []
        P = [self.position_col(hier, levels, j) if j >= idx else None for j in range(len(levels))]
        T = None
        for cond, k, a in self.ladder_conditions(hier):
            if k < idx:
                continue  # above the ParallelPeriod level: empty (gate)
            T = dq(a["table"])
            lines = [f"VAR c{j} = SELECTEDVALUE({P[j]})" for j in range(idx, k + 1)]
            lines.append(f"VAR t{idx} = IF(c{idx} - {n} >= 1, c{idx} - {n})")
            for j in range(idx + 1, k + 1):
                rel = f"ALL({P[j - 1]}, {P[j]})"  # ALL(columns): no dependency on other calculated columns
                lines.append(f"VAR first{j} = MINX(FILTER({rel}, {P[j - 1]} = c{j - 1}), {P[j]})")
                lines.append(f"VAR kids{j} = FILTER({rel}, {P[j - 1]} = t{j - 1})")
                lines.append(f"VAR t{j} = IF(NOT ISBLANK(t{j - 1}) && COUNTROWS(kids{j}) > c{j} - first{j}, "
                             f"MINX(kids{j}, {P[j]}) + c{j} - first{j})")
            lines.append(f"RETURN IF(NOT ISBLANK(c{k}), t{k})")
            ladder.append((cond, [self.overwrite_filter(a, [P[k]]), self.moved_to(levels, k, P[k], lines)]))
        self.use("ParallelPeriod -> cousin in hierarchy order", LEVEL_B,
                 "ParallelPeriod takes the member with the same relative position at every level under the ancestor "
                 "n positions back, like MDX Cousin(member, Ancestor(member, level).Lag(n)); no marked date table "
                 "needed, follows irregular calendars. Above the ParallelPeriod level the result is empty, as in MDX "
                 "(ISINSCOPE gate). "
                 "With an attribute beside the hierarchy on rows (a week under a fiscal year) the current member is read from what the "
                 "row leaves of the levels, MDX has none there: such rows can differ.")
        return Coord(ladder=ladder, gate=gate)

    def parallel_period(self, args, back=None):
        """`back`: a DAX expression for the number of periods instead of the literal index."""
        if len(args) < 1 or args[0].t != "path":
            raise Unsupported("ParallelPeriod without explicit level")
        lref = self.resolve(args[0].a[0])
        if lref.kind != "level":
            raise Unsupported("ParallelPeriod level argument is not a level")
        n = 1
        if len(args) > 1:
            if args[1].t != "num" or not args[1].a[0].isdigit():
                raise Unsupported("ParallelPeriod with a non-integer-literal index")
            n = int(args[1].a[0])
        n = back or n
        if len(args) > 2:
            h = self.current_hier(args[2])
            if h is None or args[2].t != "prop" and args[2].t != "path":
                raise Unsupported("ParallelPeriod member argument other than CurrentMember")
            if args[2].t == "prop" and args[2].a[1] != "CURRENTMEMBER":
                raise Unsupported("ParallelPeriod member argument other than CurrentMember")
        hier = Ref("hier", dim=lref.dim, hier=lref.hier, hier_name=lref.hier_name)
        levels = self.level_columns(hier)
        idx = next(i for i, (lv, a) in enumerate(levels) if lv is lref.level)
        gate = " || ".join(self.level_cond(a) for lv, a in levels[idx:])
        if self.positional():
            return self.parallel_position(hier, levels, idx, n, gate)
        self.check_time_hier(hier)
        attr = _ci(lref.dim["attributes"], lref.level["attribute"])
        unit, mult = self.time_unit(attr)
        self.use("ParallelPeriod -> DATEADD", LEVEL_B,
                 "ParallelPeriod returns the member at the same relative position n periods back; DATEADD shifts "
                 "the dates in context by n periods (not PARALLELPERIOD, which returns whole periods). Above the "
                 "ParallelPeriod level MDX returns an empty member, reproduced by the ISINSCOPE gate. On February 29 "
                 "MDX has no cousin in a common year and returns empty, DATEADD gives February 28 "
                 "(measured on Packt Sales); the same for the 31st where the month a quarter back has 30 days. "
                 "In a first year without all its quarters or months the position and "
                 "the date differ too (measured on AW, fiscal quarters of FY 2006).")
        steps = -n * mult if back is None else f"-{back}" if mult == 1 else f"-{back} * {mult}"
        return Coord([f"DATEADD({self.date_column()}, {steps}, {unit})"], gate=gate, hier=hier)

    def extra_columns(self, a):
        """Columns of the model that follow attribute a and are none of its own: the flag of a named set over its members, the
        hidden level column of a ragged hierarchy. A filter on them is a filter on the attribute."""
        return [*(a.get("level_columns") or ()), *(self.spec.get("_flags") or {}).get((a["table"], a["key_column"]), ())]

    def hierarchy_columns(self, hier):
        """The columns that tell the period of a date function along `hier`: its levels, the date and the key of the table (a
        day in a slicer also when the hierarchy ends above the days)."""
        levels = [a for lv, a in self.level_columns(hier)]
        table = levels[0]["table"]
        key = [x for x in hier.dim["attributes"].values() if x.get("table") == table and x.get("usage") == "Key" and x not in levels]
        return [*dict.fromkeys([c for a in levels + key for c in (a["column"], a["key_column"], *self.extra_columns(a))]
                               + [(self.date_info(table) or {}).get("column")])]

    def alone_at(self, hier, a):
        """level_cond() by the filters of the hierarchy alone. A measure read by another time shift sees one filter on the date
        column and the attributes that stayed beside it: day 45 of the year leaves one date of the shifted year, whose
        level is still the year (measured, S Nested)."""
        levels = [x for lv, x in self.level_columns(hier)]
        table, at = a["table"], self.level_cond(a)
        date = (self.date_info(table) or {}).get("column")
        names = {x["column"] for x in levels}
        if not date or any(x["table"] != table for x in levels) or not any(
                x.get("table") == table and x.get("usage") not in ("Key", "Parent") and x["column"] not in names
                for x in hier.dim["attributes"].values()):
            return at
        cols = ", ".join(dc(table, c) for c in self.hierarchy_columns(hier))
        return self.hoist(f"({at} && CALCULATE(HASONEVALUE({dc(table, a['key_column'])}), ALLEXCEPT({dq(table)}, {cols})))",
                          "CurrentIs" + re.sub(r"\W", "", a["column"].title()))

    def beside_calendar(self, hier, rest=()):
        """(condition, period, filters) for a date function that moves along `hier` while attributes beside the hierarchy
        are filtered (all of them read under REMOVEFILTERS of the date table), None when the date table has none. DATEADD
        and DATESYTD take the dates in context, so a Monday moves to the same dates a year back, which are Sundays, and leave
        one filter on the date column, which drops the Monday.
        MDX moves the member of the hierarchy alone; every attribute that member does not decide stays (measured,
        shift-date-attribute-2026-12-30.txt):
          - an attribute of its own (day name, a fiscal week beside the calendar) stays;
          - one above the current level (month of the year above the month, not above the year) goes with the member;
          - one below a level and outside the hierarchy (a calendar week) goes, what it had set (week 5 of the year) stays;
          - on a date nothing stays, the date decides them all.
        `period(f)`: the dates of f without the attributes beside; `filters`: what stays. `rest`: the other filters of the
        tuple, an attribute they name is replaced by them."""
        levels = [a for lv, a in self.level_columns(hier)]
        table = levels[0]["table"]
        date = (self.date_info(table) or {}).get("column")
        if not date or any(a["table"] != table for a in levels):
            return None

        def own(a):
            return [c for c in dict.fromkeys((a["column"], a["key_column"], any_sort(a), a.get("value_column"), a.get("copy"),
                                                 *self.extra_columns(a))) if c]

        def read(attrs):        # a visual filters the sort column together with the column: that one is enough to read
            return refs(c for a in attrs for c in (a["column"], a["key_column"], *self.extra_columns(a)))

        def above(a):
            return set(a["overwrite"] if isinstance(a.get("overwrite"), list) else ()) - set(a.get("below") or ())

        def refs(cols):
            return ", ".join(dc(table, c) for c in dict.fromkeys(cols))
        attrs = [x for x in hier.dim["attributes"].values() if x.get("table") == table and x.get("usage") != "Parent"]
        key = next((x for x in attrs if x.get("usage") == "Key"), None)
        if key is None:
            return None
        mine = [*dict.fromkeys([c for a in [*levels, key] for c in own(a)] + [date])]
        coarse = [a for a in levels if a is not key]
        others = [x for x in attrs if x is not key and x["column"] not in mine and x["key_column"] not in mine]
        cleared = [x for x in others if any(x["column"] in (a.get("below") or ()) for a in coarse)]
        filters, stay = [], []
        for x in others:
            goes = tuple(i for i, a in enumerate(coarse) if x["column"] in above(a))
            if x in cleared or 0 in goes or any(dc(table, c) in f for c in own(x) for f in rest):
                continue
            stay.append(x)
            # one filter per attribute: a table of all of them has a row for every date, which every cell would carry along
            col, by = dc(table, x["key_column"]), [c for c in cleared if x["column"] in above(c)]
            kept = f"CALCULATETABLE(VALUES({col}), ALLEXCEPT({dq(table)}, {read([x, *by])}))"
            if goes:
                at = " || ".join(self.alone_at(hier, coarse[i]) for i in goes)
                kept = f"(VAR Kept = {kept}\n    RETURN FILTER(ALL({col}), {at} || {col} IN Kept))"
            filters.append(self.hoist(kept, "Kept" + re.sub(r"\W", "", x["column"].title())))
        if not others:
            return None
        # a day in a hierarchy that ends above the days: not a period another shift left on the date column, that is several dates
        on_date = self.alone_at(hier, key) if key in levels else self.hoist(
            "((" + " || ".join(f"ISFILTERED({dc(table, c)})" for c in dict.fromkeys((key["column"], key["key_column"]))) +
            f") && CALCULATE(HASONEVALUE({dc(table, key['key_column'])}), "
            f"ALLEXCEPT({dq(table)}, {refs(self.hierarchy_columns(hier))})))", "CurrentIsDate")
        beside = self.hoist(f"NOT {on_date} && CALCULATE(COUNTROWS({dq(table)}), REMOVEFILTERS({refs(mine)}))\n"
                            f"    < CALCULATE(COUNTROWS({dq(table)}), REMOVEFILTERS({dq(table)}))", "FilteredBesideCalendar")

        def named(xs):
            return ", ".join(f"[{x['column']}]" for x in xs[:6]) + (f" and {len(xs) - 6} more" if len(xs) > 6 else "")
        text = f"DATEADD and DATESYTD move dates, MDX moves the member of [{hier.hier_name}]."
        if stay:
            text += (f" With an attribute beside it on rows or in a slicer ({named(stay)}) the measure takes the period without "
                     "that attribute and applies the attribute to the shifted period, as MDX does (Mondays of the month a year "
                     "back, not the dates of this year's Mondays).")
        if cleared:
            text += (f" A member of {named(cleared)} on rows without a level of the hierarchy beside it gives blank; MDX derives "
                     "the period above it and shows a value.")
        text += (f" A filter on a column added to '{table}' after the conversion (a calculated column in a slicer) does not reach the "
                 "shifted period: name it in the measure.")
        self.use("attributes beside the hierarchy stay under a date function", LEVEL_B, text)

        def period(f):
            alone = f"CALCULATETABLE({f},\n    ALLEXCEPT({dq(table)}, {refs(self.hierarchy_columns(hier))}))"
            return alone if "NthBack" in f else self.hoist(alone, "MovedPeriod")      # goal_is_empty(): inside its own loop
        return beside, period, filters

    def moved(self, read, filters, hier, guard=False, empty="BLANK()", wrap=lambda x: x):
        """CALCULATE(read, filters) with a date function among the filters, also where attributes beside `hier` are filtered.
        `guard`: `empty` when the period has no dates."""
        def calc(shift, fs):
            out = wrap(f"CALCULATE({read}, {', '.join(fs)})")
            return f"IF(ISEMPTY({shift}), {empty}, {out})" if guard else out
        shift = next(f for f in filters if f.startswith(DATE_FUNCTIONS))
        plain = calc(shift, filters)
        found = self.beside_calendar(hier, [f for f in filters if f is not shift]) if hier is not None else None
        if found is None:
            return plain
        beside, period, kept = found
        if any(v.get("group") and v.get("name") and mref(v["name"]) == read
               and (v.get("aggregate") or "").lower() == "distinctcount" for v in self.spec["measures"].values()):
            self.use("a distinct count under a date function", LEVEL_B,
                     f"{read} is a distinct count: beside a week or another date attribute on rows the shifted period can be "
                     "much slower than without it (measured on AW, a year back by month x calendar week: 96 s, 2 s with the "
                     "plain DATEADD that gave other numbers than MDX).")
        table = self.level_columns(hier)[0][1]["table"]
        apart = [f"REMOVEFILTERS({dq(table)})", *(period(f) if f is shift else f for f in filters), *kept]
        return f"IF({beside},\n    {calc(period(shift), apart)},\n    {plain})"

    # -- tuples
    def plain_stored(self, base):
        """`base` is a stored measure that only aggregates rows: no assignment writes it and it does not test which
        columns are filtered (a granularity guard). The filter of held_attributes() marks columns as filtered, so a
        measure that looks for its current member would take them for one (measured: a share of the parent 100 %)."""
        return any(v.get("group") and v.get("name") and mref(v["name"]) == base and not v.get("tests_filters")
                   and (v.get("aggregate") or "").lower() in ("sum", "count", "min", "max", "distinctcount")
                   and v["name"] not in (self.spec.get("_assigned") or ()) for v in self.spec["measures"].values())

    def only_reads_rows(self, base, seen=()):
        """`base` is a plain stored measure or a calculated measure whose formula is arithmetic, IIF or CASE over such
        measures: no member, no tuple, no navigation, so no part of it looks for a current member."""
        if self.plain_stored(base):
            return True
        m = next((v for v in self.spec["measures"].values() if v.get("name") and mref(v["name"]) == base), None)
        if m is None or m.get("group") or m.get("tests_filters") or m["name"] in seen \
                or m["name"] in (self.spec.get("_assigned") or ()):
            return False
        text = (self.spec.get("_calc_mdx") or {}).get(m["name"])
        if not text:
            return False

        def plain(n):
            if isinstance(n, (list, tuple)):
                return all(map(plain, n))
            if not isinstance(n, Node):
                return True             # an operator, a function name, an omitted ELSE
            if n.t == "path":
                r = self.resolve(n.a[0])
                return r.kind == "measure" and bool(r.m.get("name")) \
                    and self.only_reads_rows(mref(r.m["name"]), (*seen, m["name"]))
            if n.t == "call":
                return n.a[0] in ROW_FUNCTIONS and plain(n.a[1])
            return n.t in ("num", "str", "null", "bool", "paren", "bin", "un", "case") and plain(n.a)
        used = list(self.measures_used), dict(self.roles_used)
        try:
            return plain(parse(text))
        except Unsupported:
            return False
        finally:                        # a question about the measure, not a reference of this expression
            self.measures_used, self.roles_used = used

    def blank_without_rows(self, base, seen=()):
        """`base` (a measure only_reads_rows() accepts) is blank when no row is left: a stored measure, a sum or difference
        of such measures, a product or quotient of one."""
        if self.plain_stored(base):
            return True
        m = next((v for v in self.spec["measures"].values() if v.get("name") and mref(v["name"]) == base), {})
        text = (self.spec.get("_calc_mdx") or {}).get(m.get("name"))
        if not text or m["name"] in seen:
            return False

        def blank(n):
            if n.t == "path":
                known = _ci(self.spec["measures"], n.a[0][-1][1]) or {}
                return bool(known.get("name")) and self.blank_without_rows(mref(known["name"]), (*seen, m["name"]))
            if n.t == "bin":
                op, left, right = n.a
                return {"+": blank(left) and blank(right), "-": blank(left) and blank(right),
                        "*": blank(left) or blank(right), "/": blank(left)}.get(op, False)
            return n.t == "null" or n.t == "paren" and blank(n.a[0]) or n.t == "un" and n.a[0] in "+-" and blank(n.a[1])
        return blank(parse(text))

    def coordinate_table(self, node):
        """Table of the dimension a tuple component moves on; None when unknown."""
        while node.t in ("prop", "paren") and hasattr(node.a[0], "t"):
            node = node.a[0]
        if node.t != "path" or len(node.a[0]) < 2:
            return None
        return tuple(self.dim(node.a[0][0][1]).get("tables") or ()) or None

    def tuple_value(self, items):
        measures, coords, others = [], [], []
        for it in items:
            if it.t == "path":
                r = self.resolve(it.a[0])
                if r.kind == "measure":
                    measures.append(mref(r.m['name']))
                    continue
            if it.t == "prop" and it.a[1] == "CURRENTMEMBER" and it.a[0].t == "path" and \
                    [p[1].lower() for p in it.a[0].a[0]] == ["measures"]:
                measures.append(self.current_measure())
                continue
            if it.t == "call" and it.a[0] == "KPIVALUE":
                measures.append(self.kpi_ref(it, "value"))
                continue
            others.append(it)
        if len(measures) > 1:
            raise Unsupported("tuple with more than one measure")
        base = measures[0] if measures or not others else None
        tables = [self.coordinate_table(it) for it in others]
        items = set()       # tables of the dimensions with created members or a calculation group
        for k, e in (self.spec.get("calc_items") or {}).items():
            items |= {e["table"], *((_ci(self.spec["dimensions"], k.split("|")[0]) or {}).get("tables") or [])}
        plain = base is not None and self.mode != "custom_member" and self.only_reads_rows(base) and None not in tables \
            and not any(items & set(t) for t in tables)     # a created member may look for the current member too
        refs = [self.resolve(it.a[0]) if it.t == "path" and len(it.a[0]) > 1 else None for it in others] if plain else []
        for i, (it, t) in enumerate(zip(others, tables)):
            group = [r for r, u in zip(refs, tables) if u == t]
            # only members written out: what PrevMember, a parent or [All] leaves behind is not known here
            if group and all(r is not None and r.kind == "member" and not r.pc for r in group):
                self.group = group
            self.sole = plain and len(group) == 1
            try:
                coords.append(self.coord(it, refs[i] if self.group else None))
            finally:
                self.group, self.sole = None, False
        base = base or self.current_measure()
        return self.apply_coords(base, coords)

    def only_sums_rows(self, base, filters, shift):
        """`base` is a stored measure of a measure group with the date dimension, no assignment writes it and no filter
        picks a created member (a calculation item): without dates in the filter it is blank by itself."""
        groups = [e["table"] for e in (self.spec.get("calc_items") or {}).values()]
        if any(dq(t) + "[" in f for t in groups for f in filters):
            return False
        return any(v.get("group") and v.get("name") and mref(v["name"]) == base and self.has_dates(v, shift)
                   and v["name"] not in (self.spec.get("_assigned") or ()) for v in self.spec["measures"].values())

    def has_dates(self, measure, shift):
        """The measure group has a dimension on the table of the shifted period (not known: yes)."""
        names = measure.get("dimensions")
        if names is None:
            return True
        date = re.search(r"'(?:[^']|'')+'\[(?:[^\]]|\]\])+\]\)$", shift).group() if shift.startswith(MOVED) \
            else self.date_column()
        return any(date.startswith(dq(t) + "[") for n in names
                   for t in (_ci(self.spec["dimensions"], n) or {}).get("tables") or [])

    def current_measure(self):
        if self.mode == "calc_item":
            self.use("[Measures].CurrentMember -> SELECTEDMEASURE()", LEVEL_A)
            return "SELECTEDMEASURE()"
        if self.mode == "custom_member":
            # custom rollup formula of a dimension member: evaluated for the measure being aggregated; the
            # caller substitutes the placeholder with that measure's (non-recursive) rollup measure
            return CURRENT_MEASURE
        raise Unsupported("member or tuple without a measure: the value depends on the current measure of the "
                          "cell, which a DAX measure / KPI expression does not have (only calculation items do)")

    def apply_coords(self, base, coords):
        static, ladder, gates, choices = [], None, [], [c for c in coords if c.choice]
        hier = next((c.hier for c in coords if c.hier is not None), None)
        for c in choices[2:]:       # every choice doubles the branches: past two the rest say it in a note
            static += c.otherwise()
        choices = [c.choice for c in choices[:2]]
        for c in coords:
            static += c.filters
            if c.gate:
                gates.append(c.gate)
            if c.ladder:
                if ladder is not None:
                    raise Unsupported("two navigating coordinates in one tuple")
                ladder = c.ladder

        def calc(filters):
            if not filters:
                return base
            read = base
            if (any(f.startswith(HELD) for f in filters) or self.member_beside_tree(base, filters)) and \
                    not self.blank_without_rows(base):
                # MDX: no member of a dimension is left, an empty cell; a formula such as 1 - a / b has a value over no
                # rows (measured)
                tables = dict.fromkeys(re.findall(r"('(?:[^']|'')+')\[", " ".join(filters)))
                read = f"IF(NOT ({' || '.join(f'ISEMPTY({t})' for t in tables)}), {base})" if len(tables) > 1 else \
                    f"IF(NOT ISEMPTY({next(iter(tables))}), {base})"
            out = f"CALCULATE({read}, {', '.join(filters)})"
            shifts = [f for f in filters if f.startswith(("DATEADD(", MOVED))]
            # MDX: a member outside the calendar is an empty cell; DAX would evaluate the measure on an empty
            # date filter (a calculated or assigned measure can return a value there: a constant, another year)
            guard = bool(shifts) and (self.mode == "calc_item" or (self.mode == "measure" or self.at is not None)
                                      and not self.only_sums_rows(base, filters, shifts[0]))
            if any(f.startswith(DATE_FUNCTIONS) for f in filters):
                return self.moved(read, filters, hier, guard)
            if guard:       # the member is a formula of several lines: written once
                rest = ", ".join("Shifted" if f is shifts[0] else f for f in filters)
                out = (f"(VAR Shifted = {shifts[0]}\nRETURN IF(ISEMPTY(Shifted), BLANK(), "
                       f"CALCULATE({read}, {rest})))")
            return out

        def choose(filters, left):
            if left:
                cond, yes, no = left[0]
                return f"IF({cond},\n    {choose(filters + yes, left[1:])},\n    {choose(filters + no, left[1:])})"
            if ladder is None:
                return calc(filters)
            branches = ",\n    ".join(f"{cond}, {calc(filters + f)}" for cond, f in ladder)
            return f"SWITCH(TRUE(),\n    {branches},\n    BLANK())"

        out = choose(static, choices)
        if gates:
            out = f"IF({' && '.join('(' + g + ')' for g in gates)}, {out})"
        if out == base:
            return out
        return self.hoist(out)

    def member_beside_tree(self, base, filters):
        """A member of a dimension with a parent-child hierarchy leaves the attributes of the row, so there may be nothing
        left of the dimension: an empty cell in MD, whatever the measure is assigned (measured, read-member-title). A stored
        measure no assignment writes is blank there by itself."""
        if any(v.get("group") and v.get("name") and mref(v["name"]) == base and v["name"] not in (self.spec.get("_assigned") or ())
               for v in self.spec["measures"].values()):
            return False
        trees = {dq(a["table"]) + "[" for d in self.spec["dimensions"].values() for a in d["attributes"].values()
                 if a.get("member_columns")}
        return any(t in f and not f.startswith("REMOVEFILTERS(") for f in filters for t in trees)

    def inline(self, s):
        """Resolve hoisting markers in place (for expressions evaluated inside iterators)."""
        for _ in range(len(self.vars) + 1):
            if "\x00" not in s:
                break
            for expr, marker in self.vars.items():
                s = s.replace(marker, expr)
        return s

    def hoist(self, expr, hint=None):
        """Register a tuple value / level condition; translate() turns repeated or multi-line ones into VARs
        (named after the hint when given, else Value<n>)."""
        if expr not in self.vars:
            self.vars[expr] = f"\x00{len(self.vars)}\x00"
            if hint:
                self.var_hints[expr] = hint
        return self.vars[expr]

    # -- level / identity tests
    def level_test(self, node, op, other):
        """H.CurrentMember.Level.Ordinal <op> k   /   H.CurrentMember.Level IS H.[Level]  (node = the .Level)."""
        hier = self.current_hier(node.a[0])
        if hier is None:
            raise Unsupported(".Level on an unsupported base")
        conds = self.ladder_conditions(hier)  # deepest first
        n = len(conds)
        if other.t == "num":
            k = int(float(other.a[0]))
        else:
            r = self.resolve(other.a[0]) if other.t == "path" else None
            if r is None or r.kind != "level":
                raise Unsupported("Level IS <not a level>")
            k = next(i for i, lv in enumerate(hier.hier["levels"]) if lv is r.level) + 1
        if op not in ("=", "IS"):
            raise Unsupported(f"Level.Ordinal {op} k")
        by_ord = {i + 1: c for c, i, a in conds}
        if k == 0:
            return "NOT (" + " || ".join(c for c, i, a in conds) + ")"
        if k > n:
            return "FALSE()"
        if k == n:
            return by_ord[k]
        return f"{by_ord[k]} && NOT (" + " || ".join(by_ord[j] for j in range(k + 1, n + 1)) + ")"

    def member_identity(self, left, right):
        if left.t == "prop" and left.a[1] == "LEVEL":
            return self.level_test(left, "IS", right)
        hier = self.current_hier(left)
        if hier is None or right.t != "path":
            raise Unsupported("IS with unsupported operands")
        r = self.resolve(right.a[0])
        if r.kind == "all":
            raise Unsupported("CurrentMember IS the All member (not measured)")
        if r.kind != "member" or r.pc:
            raise Unsupported("IS against a non-member")
        a = r.attr
        col = dc(a["table"], a["key_column"] if r.by == "key" else a["column"])
        v = lit(r.value, a.get("key_numeric")) if r.by == "key" else name_lit(a, r.value)
        self.use("CurrentMember IS member -> SELECTEDVALUE", LEVEL_B,
                 "CurrentMember IS <member> becomes SELECTEDVALUE(column) == value: true also when a slicer leaves "
                 "exactly that one member, false at levels above the member's attribute.")
        test = f"SELECTEDVALUE({col}) == {v}"
        if not hier.hier.get("attribute_hierarchy"):
            levels = self.level_columns(hier)
            idx = next((i for i, (lv, la) in enumerate(levels) if la is a), None)
            if idx is None:
                raise Unsupported("IS against a member outside the hierarchy")
            deeper = [self.level_cond(la) for lv, la in levels[idx + 1:]]
            if deeper:
                test += " && NOT (" + " || ".join(deeper) + ")"
        return test

    def current_property(self, node):
        """H.CurrentMember.Properties("X") / .MemberValue / .Name -> column or SELECTEDVALUE."""
        base, name, args = node.a
        hier = self.current_hier(base)
        if hier is None:
            raise Unsupported(f".{name} on an unsupported base")
        if name == "PROPERTIES":
            if not args or args[0].t != "str":
                raise Unsupported("Properties() with a non-literal name")
            a = _ci(hier.dim["attributes"], args[0].a[0])
            if a is None:
                raise Unsupported(f"member property {args[0].a[0]} is not an attribute in the model")
            col = dc(a["table"], a["column"])
        else:
            levels = self.level_columns(hier)
            if len(levels) != 1 and not hier.hier.get("parent_child"):
                raise Unsupported(f".{name} on a multi-level hierarchy")
            a = levels[-1][1] if not hier.hier.get("parent_child") else _ci(hier.dim["attributes"], hier.hier["attribute"])
            col = dc(a["table"], a.get("value_column") or a["key_column"] if name == "MEMBERVALUE" else a["column"])
        if self.mode == "row":
            return col
        self.use("CurrentMember property -> SELECTEDVALUE", LEVEL_B,
                 "Member property of CurrentMember becomes SELECTEDVALUE(column): BLANK when the filter context "
                 "has several values (e.g. a parent member whose children differ), where MDX returns the "
                 "property of the parent member itself.")
        return f"SELECTEDVALUE({col})"

    # -- sets over time
    def time_set_filter(self, node):
        """YTD/QTD/MTD/PeriodsToDate(level, CurrentMember) -> positional Coord (default) or DATESYTD/QTD/MTD."""
        name, args = node.a
        if name in ("YTD", "QTD", "MTD") and len(args) == 1 and args[0].t == "call" \
                and args[0].a[0] == "PARALLELPERIOD":
            return self.ptd_of_parallel(name, args[0].a[1])
        if self.positional():
            pos = self.period_to_date_position(name, args)
            if pos is not None:
                return pos
        if name in ("YTD", "QTD", "MTD"):
            if args:
                h = self.current_hier(args[0])
                if h is None:
                    raise Unsupported(f"{name}() with a member other than CurrentMember")
                self.check_time_hier(h)
                want = {"YTD": "years", "QTD": "quarters", "MTD": "months"}[name]
                types = [(a.get("type") or "").lower() for lv, a in self.level_columns(h)]
                if want not in types:
                    raise Unsupported(f"{name}() on a hierarchy without a level of type {want.title()} "
                                      "(MDX Ytd does not work with FiscalYears)")
            unit = {"YTD": "YEAR", "QTD": "QUARTER", "MTD": "MONTH"}[name]
            fiscal = False
        else:  # PERIODSTODATE
            if not args or args[0].t != "path":
                raise Unsupported("PeriodsToDate without level")
            lref = self.resolve(args[0].a[0])
            if lref.kind != "level":
                raise Unsupported("PeriodsToDate level argument is not a level")
            if len(args) > 1 and self.current_hier(args[1]) is None:
                raise Unsupported("PeriodsToDate with a member other than CurrentMember")
            hier = Ref("hier", dim=lref.dim, hier=lref.hier)
            self.check_time_hier(hier)
            attr = _ci(lref.dim["attributes"], lref.level["attribute"])
            u, mult = self.time_unit(attr)
            unit = {("YEAR", 1): "YEAR", ("QUARTER", 1): "QUARTER", ("MONTH", 1): "MONTH"}.get((u, mult))
            if unit is None:
                raise Unsupported(f"PeriodsToDate at a {attr.get('type')} level")
            fiscal = (attr.get("type") or "").lower().startswith("fiscal")
        date = self.date_column()
        if unit == "YEAR":
            ye = self.fiscal_year_end() if fiscal else None
            if fiscal and not ye:
                raise Unsupported("fiscal year-to-date with date functions needs the fiscal year end "
                                  "(--fiscal-year-end, spec date.fiscal_year_end) or the positional option "
                                  "(--time-shift positional)")
            f = f"DATESYTD({date}" + (f', "{ye}")' if ye else ")")
        elif unit == "QUARTER":
            if fiscal:
                fs = self.fiscal_year_end()
                if not fs or int(fs.split("/")[0]) % 3 != 0:
                    raise Unsupported("fiscal quarter-to-date with fiscal quarters not aligned to calendar quarters")
            f = f"DATESQTD({date})"
        else:
            f = f"DATESMTD({date})"
        self.use("PeriodsToDate -> DATESYTD/QTD/MTD", LEVEL_B,
                 "Period-to-date over the marked date column: DATESYTD/QTD/MTD end at the last date in the filter "
                 "context, MDX ends at the current member. Equal for complete periods. Above the period level (e.g. "
                 "the grand total) MDX returns empty; a measure reproduces it with the ISINSCOPE gate, elsewhere DATESYTD gives the period-to-date of the last period in "
                 "context. Periods follow the calendar of the date column "
                 "(and --fiscal-year-end). A filter on a column added to the date table after the conversion does not reach "
                 "the period-to-date. A cube whose period attributes disagree with the dates (irregular or "
                 "mislabelled fiscal periods) gives other numbers - use --time-shift positional there.")
        if (self.mode == "measure" or self.at is not None) and not self.spec.get("_ptd_iterate"):
            # the period-to-date of a member above the period level is empty in MDX, also when the query only slices
            # attributes outside the hierarchy; DATESYTD would answer with the last period in context
            if name == "PERIODSTODATE":
                levels = self.level_columns(Ref("hier", dim=lref.dim, hier=lref.hier, hier_name=lref.hier_name))
                pidx = next(i for i, (lv, a) in enumerate(levels) if lv is lref.level)
            else:
                want = {"YTD": "years", "QTD": "quarters", "MTD": "months"}[name]
                gh = self.current_hier(args[0]) if args else self.default_time_hierarchy(want)
                levels = self.level_columns(gh) if gh is not None else []
                pidx = next((i for i, (lv, a) in enumerate(levels) if (a.get("type") or "").lower() == want), None)
            if pidx is not None and (self.at is None or self.above_period(levels, pidx)):
                self.use("period-to-date only on the period level and below", LEVEL_B,
                         "The ISINSCOPE gate needs one member of the level: a slicer with two months or two years "
                         "returns BLANK, as there is no single current member."
                         + ("" if self.at is None else " This assignment step has the gate too."))
                # another measure may read the step on one period or a shifted one: a filter, no grouping (measured)
                return Coord([f], gate=" || ".join(self.level_cond(a) for lv, a in levels[pidx:]),
                             hier=self.ptd_levels(node)[0])
        return f

    def above_period(self, levels, pidx):
        """An assignment step may run on a cell above the period level: its subcube does not iterate the members of a
        level from the period down. A grain on an attribute beside or above the period (weekday, a fiscal year) has no
        current period in MD (measured). One below the period that is no level of the hierarchy (the day under a
        year-month hierarchy) decides the period through its relationships: no gate, as before (not measured)."""
        below = levels[pidx][1].get("below") or []
        dates = [p.a for p in self.at.parts.values() if p.kind in ("level", "members") and p.a.get("is_aggregatable", True)
                 and p.a["table"] == levels[pidx][1]["table"]]
        return not any(a["column"] in below or any(a is la for lv, la in levels[pidx:]) for a in dates)

    def ptd_of_parallel(self, name, pargs):
        """YTD/QTD/MTD(ParallelPeriod(level, n, CurrentMember)) -> DATESYTD/QTD/MTD(DATEADD(date, -n units)).
        The parallel member is the period n back at the same relative position; its period-to-date runs from the
        start of its year/quarter/month to that member, which is DATESYTD over the shifted dates."""
        if self.positional():
            raise Unsupported(f"{name}() of a ParallelPeriod with --time-shift positional")
        if self.mode != "measure":
            raise Unsupported(f"{name}() of a ParallelPeriod inside a calculation item or custom member")
        if len(pargs) != 3:
            raise Unsupported("ParallelPeriod without all three arguments inside YTD()")
        shift = self.parallel_period(pargs)   # Coord([DATEADD(...)], gate): checks level, CurrentMember, date table
        lref = self.resolve(pargs[0].a[0])
        hier = Ref("hier", dim=lref.dim, hier=lref.hier, hier_name=lref.hier_name)
        want = {"YTD": "years", "QTD": "quarters", "MTD": "months"}[name]
        if want not in [(a.get("type") or "").lower() for lv, a in self.level_columns(hier)]:
            raise Unsupported(f"{name}() on a hierarchy without a level of type {want.title()} "
                              "(MDX Ytd needs it; the model has none, so the period start is not defined)")
        fn = {"YTD": "DATESYTD", "QTD": "DATESQTD", "MTD": "DATESMTD"}[name]
        # the period-to-date of a member above the period level is empty in MDX (PeriodsToDate): the gate of the
        # ParallelPeriod level is narrowed to the levels from the period level down
        levels = self.level_columns(hier)
        pidx = next(i for i, (lv, a) in enumerate(levels) if (a.get("type") or "").lower() == want)
        pgate = " || ".join(self.level_cond(a) for lv, a in levels[pidx:])
        gate = f"({shift.gate}) && ({pgate})" if shift.gate else pgate
        self.use("YTD(ParallelPeriod) -> DATESYTD(DATEADD)", LEVEL_B,
                 "The period-to-date of the parallel member (same position one period back) is the period-to-date "
                 "that ends at the shifted dates; equal for complete calendar periods, as for DATEADD in general.")
        return Coord([f"{fn}({shift.filters[0]})"], gate=gate, hier=hier)

    # -- main dispatch
    def value(self, node):
        t = node.t
        if t == "num":
            return node.a[0]
        if t == "str":
            return '"' + node.a[0].replace('"', '""') + '"'
        if t == "null":
            return "BLANK()"
        if t == "bool":
            return node.a[0] + "()"
        if t == "paren":
            return "(" + self.value(node.a[0]) + ")"
        if t == "path":
            r = self.resolve(node.a[0])
            if r.kind == "measure":
                if self.mode == "row":
                    raise Unsupported("measure inside a row-level (dimension) condition")
                return mref(r.m['name'])
            if r.kind in ("member", "all"):  # a member used as a value = (member, current measure)
                return self.tuple_value([node])
            raise Unsupported(f"{r.kind} used as a value")
        if t == "tuple":
            return self.tuple_value(node.a[0])
        if t == "un":
            op, x = node.a
            if op == "NOT":
                return f"NOT ({self.value(x)})"
            return mdx.signed(op, self.value(x))
        if t == "bin":
            return self.binary(*node.a)
        if t == "is":
            return self.member_identity(*node.a)
        if t == "case":
            return self.case(*node.a)
        if t == "call":
            return self.call(*node.a)
        if t == "prop":
            name = node.a[1]
            if name in ("PROPERTIES", "MEMBERVALUE", "NAME"):
                return self.current_property(node)
            if name == "CURRENTMEMBER" and node.a[0].t == "path" and \
                    [p[1].lower() for p in node.a[0].a[0]] == ["measures"]:
                return self.current_measure()
            if name in ("PARENT", "PREVMEMBER", "NEXTMEMBER", "LAG", "LEAD"):
                # member used as a value = (member, current measure)
                return self.tuple_value([node])
            raise Unsupported(f"member function .{name}")
        raise Unsupported(f"expression node {t}")

    def binary(self, op, left, right):
        if op in ("=", "IS") and left.t == "prop" and left.a[1] == "ORDINAL" and left.a[0].t == "prop" \
                and left.a[0].a[1] == "LEVEL":
            return self.level_test(left.a[0], op, right)
        if op in ("AND", "OR"):
            return f"{self.value(left)} {'&&' if op == 'AND' else '||'} {self.value(right)}"
        if op == "XOR":
            return f"(({self.value(left)}) <> ({self.value(right)}))"
        lv, rv = self.value(left), self.value(right)
        if op == "^":
            return f"POWER({lv}, {rv})"
        if op == "*":
            self.use("multiplication", LEVEL_A,
                     "Empty cells: MDX treats an empty operand as 0 when the other operand is not empty "
                     "(empty * 5 = 0); DAX BLANK() * 5 = BLANK(). Values agree, display of zero vs blank differs."
                     if self.own_goal is None else
                     "Empty cells: a number times an empty value is empty in MDX (measured for this goal) and BLANK() in DAX. The "
                     "goal rests on it: it is empty where the value a year back is.")
        if op == "/":
            num = lv if re.fullmatch(r"[\d.]+", lv) else f"CONVERT({lv}, DOUBLE)"
            return f"{num} / {rv}"
        return f"{lv} {op} {rv}"

    @staticmethod
    def result_type(node):
        return "text" if node.t == "str" else "blank" if node.t == "null" else "num"

    def text_as_blank(self, branches):
        """Results that mix text literals and numbers: the text branches become BLANK() so the measure keeps a
        numeric type (clean Power BI behaviour: sorting, totals, conditional formatting, number format)."""
        types = {self.result_type(r) for r in branches if r is not None}
        if not ("text" in types and "num" in types):
            return set()
        labels = sorted({r.a[0] for r in branches if r is not None and r.t == "str"})
        self.use("text label next to numbers -> BLANK()", LEVEL_B,
                 "The MDX expression returns a text label (" + ", ".join(f'"{x}"' for x in labels) + ") for some "
                 "cells and numbers for others. The DAX measure returns BLANK() for those cells and stays numeric "
                 "(no variant): the cells show empty instead of the label, the measure keeps its number format. If "
                 "the label must be visible, show it in the report (e.g. a card or a tooltip), not in the measure.")
        return {id(r) for r in branches if r is not None and r.t == "str"}

    def case(self, operand, whens, other):
        parts = []
        blank = self.text_as_blank([r for c, r in whens] + [other])
        for c, r in whens:
            cond = self.value(c) if operand is None else f"{self.value(operand)} = {self.value(c)}"
            rv = "BLANK()" if id(r) in blank else self.value(r)
            parts.append(f"{cond}, {rv}")
        tail = "BLANK()" if other is None or id(other) in blank else self.value(other)
        body = ",\n    ".join(parts)
        return f"SWITCH(TRUE(),\n    {body},\n    {tail})"

    def call(self, name, args):
        if name == "IIF":
            if len(args) != 3:
                raise Unsupported("IIF arity")
            blank = self.text_as_blank(args[1:])
            c, a, b = ("BLANK()" if id(x) in blank else self.value(x) for x in args)
            guard = self.zero_guard(args[0], Node("null") if id(args[1]) in blank else args[1], args[2])
            if guard:
                return guard
            return f"IF({c}, {a}, {b})"
        arity = {"ISEMPTY": (1, 1), "COALESCEEMPTY": (2, 99), "ABS": (1, 1), "INT": (1, 1), "EXP": (1, 1),
                 "SQRT": (1, 1), "SQR": (1, 1), "LOG": (1, 1), "POWER": (2, 2), "ROUND": (1, 2)}
        if name in arity and not arity[name][0] <= len(args) <= arity[name][1]:
            raise Unsupported(f"{name}() with {len(args)} arguments")
        if name == "ISEMPTY":
            arg = args[0]
            while self.mode != "measure" and arg.t == "paren":      # `IsEmpty((ParallelPeriod(...)))` is the same guard
                arg = arg.a[0]
            return self.member_is_missing(arg) or f"ISBLANK({self.value(args[0])})"
        if name == "DIVIDE":
            if len(args) not in (2, 3):
                raise Unsupported(f"Divide() with {len(args)} arguments")
            self.use("MDX Divide -> DIVIDE", LEVEL_A,
                     "MDX Divide returns empty (or the alternate result) for a zero or empty denominator, like DAX "
                     "DIVIDE.")
            return f"DIVIDE({', '.join(self.value(a) for a in args)})"
        if name == "ROUND":
            self.use("VBA Round -> ROUND", LEVEL_B,
                     "VBA Round rounds half to even (banker's rounding); DAX ROUND rounds half away from zero. "
                     "Values ending exactly in 5 at the rounding digit can differ.")
            digits = self.value(args[1]) if len(args) > 1 else "0"
            return f"ROUND({self.value(args[0])}, {digits})"
        if name == "COALESCEEMPTY":
            self.use("CoalesceEmpty -> COALESCE", LEVEL_A)
            return f"COALESCE({', '.join(self.value(a) for a in args)})"
        if name in ("ABS", "INT", "EXP", "SQRT", "SQR", "LOG", "POWER"):
            dax = {"SQR": "SQRT", "LOG": "LN"}.get(name, name)
            return f"{dax}({', '.join(self.value(a) for a in args)})"
        if name in ("AGGREGATE", "SUM"):
            return self.aggregate(name, args)
        if name == "KPIVALUE":
            return self.kpi_ref(Node("call", name, args), "value")
        if name == "KPIGOAL":
            return self.kpi_ref(Node("call", name, args), "goal")
        if name in ("PARALLELPERIOD", "ROOT"):
            return self.tuple_value([Node("call", name, args)])
        raise Unsupported(f"function {name}")

    @staticmethod
    def is_always_number(node):
        """Every branch of the expression is a number, so its cell is never empty."""
        n = Translator.is_always_number
        if node.t == "num":
            return True
        if node.t == "paren":
            return n(node.a[0])
        if node.t == "un":
            return node.a[0] in ("-", "+") and n(node.a[1])
        if node.t == "case":
            return node.a[2] is not None and n(node.a[2]) and all(n(r) for _, r in node.a[1])
        return node.t == "call" and node.a[0] == "IIF" and len(node.a[1]) == 3 and all(map(n, node.a[1][1:]))

    def goal_shape(self, tree):
        """(measure, ParallelPeriod node) when the whole expression is a goal of the KPI templates, `IsEmpty(P) ? S : k * (S, P)`: P goes
        one year back on the current member, S is a plain sum no assignment writes, k a number other than 0. None: another
        shape, which stays refused."""
        def bare(n):
            while n.t == "paren":
                n = n.a[0]
            return n
        tree = bare(tree)
        if tree.t == "case" and tree.a[0] is None and len(tree.a[1]) == 1 and tree.a[2] is not None:
            (cond, first), other = tree.a[1][0], tree.a[2]
        elif tree.t == "call" and tree.a[0] == "IIF" and len(tree.a[1]) == 3:
            cond, first, other = tree.a[1]
        else:
            return None
        cond, first, other = bare(cond), bare(first), bare(other)
        if cond.t != "call" or cond.a[0] != "ISEMPTY" or len(cond.a[1]) != 1 or first.t != "path":
            return None
        back = cond.a[1][0]
        if back.t != "call" or back.a[0] != "PARALLELPERIOD" or len(back.a[1]) != 3 or back.a[1][1].t != "num" \
                or back.a[1][1].a[0] != "1":
            return None
        if other.t == "bin" and other.a[0] == "*":
            sides = [bare(x) for x in other.a[1:]]
            factor = next((x for x in sides if x.t == "num" and float(x.a[0])), None)
            if factor is None:
                return None
            other = sides[1] if factor is sides[0] else sides[0]
        if other.t != "tuple" or len(other.a[0]) != 2:
            return None
        shifted = [x for x in other.a[0] if repr(x).lower() == repr(back).lower()]
        read = [x for x in other.a[0] if repr(x).lower() == repr(first).lower()]
        if len(shifted) != 1 or len(read) != 1:
            return None
        used = list(self.measures_used), dict(self.roles_used)
        try:
            r, level = self.resolve(first.a[0]), self.resolve(back.a[1][0].a[0]) if back.a[1][0].t == "path" else None
        except Unsupported:
            return None             # the translation of the expression gives the reason
        finally:
            self.measures_used, self.roles_used = used
        if r.kind != "measure" or level is None or level.kind != "level":
            return None
        writes = self.spec.get("_script_writes")
        if writes and writes(next(k for k, v in self.spec["measures"].items() if v is r.m)):
            raise Unsupported(f"goal that asks for itself a year back over [{r.m['name']}]: the script assigns cells of that measure, "
                              "or of measures it does not name; which years are empty then depends on the assigned cells")
        base = mref(r.m["name"])
        a = _ci(level.dim["attributes"], level.level["attribute"]) or {}
        if TIME_UNITS.get((a.get("type") or "").lower()) != ("YEAR", 1) or not self.plain_stored(base) \
                or (r.m.get("aggregate") or "").lower() != "sum":
            return None
        return base, back

    def goal_is_empty(self, base, back, several):
        """IsEmpty(P) in the goal G = `IsEmpty(P) ? S : k * (S, P)`, where it asks for G itself a year back: G(y) is S(y) when G(y-1) is
        empty, else k * S(y-1). So G(y) is empty when S(y) is empty (after an empty goal) or when S(y-1) is (after another one),
        and G(y-1) follows from the years before it. "G is empty where S is" holds only without a gap in the data: after sales,
        a year without, sales again the goal of the third year is empty (measured, kpi-goal-2026-12-29.txt).
        DAX has no recursion. Two years in a row that both have data, or both have none, settle the goal of the later one,
        and so does the end of the calendar; each year with data between that one and y-1 turns the answer around."""
        c = self.parallel_period(back.a[1], back="NthBack")

        def state(filters):
            shift = next(f for f in filters if f.startswith(("DATEADD(", MOVED)))
            rest = ", ".join("Shifted" if f is shift else f for f in filters)
            if shift.startswith(MOVED):
                return (f"(VAR Shifted = {shift}\nRETURN IF(ISEMPTY(Shifted), -1, "
                        f"IF(ISBLANK(CALCULATE({base}, {rest})), 0, 1)))")
            return self.moved(base, [shift], c.hier, True, "-1", lambda x: f"IF(ISBLANK({x}), 0, 1)")
        if c.ladder:
            now = "SWITCH(TRUE(),\n    " + ",\n    ".join(f"{cond}, {state(f)}" for cond, f in c.ladder) + ",\n    -1)"
            level = self.resolve(back.a[1][0].a[0])
            hier = Ref("hier", dim=level.dim, hier=level.hier, hier_name=level.hier_name)
            levels = self.level_columns(hier)
            P = self.position_col(hier, levels, next(i for i, (lv, a) in enumerate(levels) if lv is level.level))
            years = f"MAXX(ALL({P}), {P})"
        else:
            now = state(c.filters)
            date = self.date_column()
            years = f"YEAR(MAXX(ALL({date}), {date})) - YEAR(MINX(ALL({date}), {date})) + 1"
        self.use("goal that asks for itself a year back -> the years before it", LEVEL_B,
                 "IsEmpty(ParallelPeriod(...)) names no measure, so MDX asks for the goal itself a year back, and that goal for the "
                 "one before it. The measure looks at the data of all years back to the start of the calendar: with "
                 "data in every year the goal is the shifted value, in the first year with data the value of that year; "
                 "after a year without data the goal of the next year can be empty although both have a value, as in MDX. "
                 "It reads the measure once per year of the calendar and cell."
                 + ("" if self.positional() else " The years back are found by dates (--time-shift dateadd), in MDX by the position of the "
                    "member. Where a year of the hierarchy does not hold the same dates every time (years that start on another "
                    "day or have another length, a first or last year with a part of its days), the value a year back differs, and "
                    "so can the answer whether a year has data, which then gives the other branch of the goal. "
                    "--time-shift positional follows the hierarchy."))
        now = now.replace("\n", "\n        ")
        look = (f"VAR YearsBack = ADDCOLUMNS(GENERATESERIES(1, {years}), \"@Data\",\n"      # 1 data, 0 none, -1 no such period
                f"        VAR NthBack = [Value]\n        RETURN {now})\n"
                "    VAR Settled = MINX(FILTER(YearsBack, VAR NthBack = [Value] VAR HasData = [@Data]\n"
                "        RETURN HasData = -1 || HasData = MAXX(FILTER(YearsBack, [Value] = NthBack + 1), [@Data])), [Value])\n"
                "    VAR EmptyThen = MAXX(FILTER(YearsBack, [Value] = Settled), [@Data]) < 1\n"
                "    VAR Turns = COUNTROWS(FILTER(YearsBack, [Value] < Settled && [@Data] = 1))\n"
                "    RETURN EmptyThen <> (MOD(Turns, 2) = 1)")
        return self.hoist(f"IF({c.gate},\n    {look},\n    {several})", "NoGoalYearBack")

    def member_is_missing(self, node):
        """IsEmpty(<shifted member>) without a measure, the guard of the KPI trend templates: `IsEmpty(ParallelPeriod(level, 1,
        CurrentMember))`. The measure of the cell is the expression itself, so MDX asks for its own value in that period. An
        expression that is a number in every branch is empty only where the member does not exist: above the level or before the
        first period, not in a period without data. A goal such as `... Then [Sales] Else 1.1 * ([Sales], <last year>)` is empty
        without data, its guard follows itself back through the years: goal_is_empty() for the shape of the KPI templates, any
        other one is refused (measured, kpi-trend-2026-12-28.txt). None: another shape."""
        moved = node.t == "call" and node.a[0] == "PARALLELPERIOD" or node.t == "prop" and node.a[1] in (
            "PREVMEMBER", "NEXTMEMBER", "LAG", "LEAD")
        if not moved:
            member = node.t == "prop" and node.a[1] in ("PARENT", "FIRSTCHILD", "LASTCHILD", "FIRSTSIBLING", "LASTSIBLING") \
                or node.t == "call" and node.a[0] in ("COUSIN", "ANCESTOR", "OPENINGPERIOD", "CLOSINGPERIOD")
            if member and self.mode != "measure":
                raise Unsupported("IsEmpty() of a member without a measure in an assignment or a calculation item: MDX asks "
                                  "for the value of the assigned cell itself at that member, not converted")
            return None
        if self.mode != "measure":
            # in an assignment MD asks for the value of the assigned cell itself: in an item with one plain statement
            # that is a number wherever the period exists, any other shape differs (measured, tg-item-*)
            if not (self.mode == "calc_item" and self.spec.get("_own_item") and self.always_number):
                raise Unsupported("IsEmpty() of a shifted member without a measure in an assignment or a calculation item: "
                                  "MDX asks for the value of the assigned cell itself in that period. Converted only for an "
                                  "item with one statement, no restriction of the date table and a number in every branch")
        elif self.spec.get("_calc_member") == "assigned" or self.spec.get("_own_scoped"):
            raise Unsupported("IsEmpty() of a shifted member without a measure in a measure whose cells the script or a hint "
                              "sets (SCOPE, FREEZE, NON_EMPTY_BEHAVIOR): MDX asks for the value of the cell in that period, "
                              "not for the formula's")
        elif self.at is not None or not self.always_number and self.own_goal is None:
            return None
        hier = self.current_hier(node.a[1][2] if node.t == "call" and len(node.a[1]) > 2 else node.a[0]) if node.t == "prop" or \
            len(node.a[1]) > 2 else None
        if hier is None:
            return None
        levels = [a for lv, a in self.level_columns(hier)]
        if hier.hier.get("attribute_hierarchy") and levels[0].get("below"):
            # a quarter of 2006 on rows beside the year 2005: no such cell, empty whatever the branches say (measured)
            raise Unsupported(f"IsEmpty() of a shifted member of the attribute hierarchy [{hier.hier_name}]: with an attribute below "
                              "it on rows the cell does not exist in MDX")
        c = self.coord(node)
        several = " || ".join(f"({' || '.join(f'ISFILTERED({dc(a["table"], x)})' for x in dict.fromkeys((a['column'], a['key_column'])))})"
                              f" && NOT HASONEVALUE({dc(a['table'], a['column'])})" for a in levels)
        missing = f"NOT ({several})"        # no period is current: none is selected, or several, and those exist
        if self.own_goal is not None:
            return self.goal_is_empty(*self.own_goal, missing)

        def lost(filters):
            shift = next((f for f in filters if f.startswith(("DATEADD(", MOVED))), None)
            if shift is None:
                raise Unsupported("IsEmpty() of a member that is not a shifted period")
            return f"ISEMPTY({shift})"
        if c.ladder:
            out = "SWITCH(TRUE(),\n    " + ",\n    ".join(f"{cond}, {lost(f)}" for cond, f in c.ladder) + f",\n    {missing})"
        else:
            out = lost(c.filters)
        self.use("IsEmpty(<shifted member>) -> the period is outside the calendar", LEVEL_B,
                 "IsEmpty() of a member without a measure asks for the value of this expression itself in that period. It is a "
                 "number wherever the period exists, also without data. The first period of the date table is taken for the "
                 "first member; a level above the shift counts as missing, as in MDX. With several periods selected in a slicer it "
                 "is not missing, but a branch that reads the shifted period can be empty in MDX and a number here.")
        return f"IF({c.gate}, {out}, {missing})" if c.gate else out

    def kpi_ref(self, node, part):
        args = node.a[1]
        if not args or args[0].t != "str":
            raise Unsupported("KPI function with a non-literal name")
        k = _ci(self.spec.get("kpis"), args[0].a[0])
        if k is None or not k.get(part):
            raise Unsupported(f"KPI {args[0].a[0]} {part} not available")
        self.measures_used.append({"name": f"KPI {args[0].a[0]}", "group": None, "table": None})
        return k[part]

    def member_set(self, node):
        """Set of members of one attribute -> (attribute, kind, values): kind all / in / not_in."""
        if node.t == "call" and node.a[0] == "EXCEPT" and len(node.a[1]) == 2:
            a, kind, vals = self.member_set(node.a[1][0])
            b, kind2, minus = self.member_set(node.a[1][1])
            if a is not b or kind2 != "in":
                raise Unsupported("Except() of sets on different attributes")
            if kind == "all":
                return a, "not_in", minus
            if kind == "in":
                return a, "in", [v for v in dict.fromkeys(vals) if v not in minus]     # Except() drops duplicates
            return a, "not_in", vals + minus
        if node.t == "prop" and node.a[1] in ("MEMBERS", "CHILDREN") and node.a[0].t == "path" and node.a[1] == "MEMBERS":
            r = self.resolve(node.a[0].a[0])
            if r.kind == "level" and not r.hier.get("parent_child"):
                return _ci(r.dim["attributes"], r.level["attribute"]), "all", []
        if node.t == "set":
            attr, vals = None, []
            for it in node.a[0]:
                r = self.resolve(it.a[0]) if it.t == "path" else None
                if r is None or r.kind != "member" or r.pc or r.by != "key":
                    raise Unsupported("set literal with an item other than a member by key")
                if attr is not None and r.attr is not attr:
                    raise Unsupported("set literal mixes attributes")
                attr = r.attr
                vals.append(r.value)
            if attr is None:
                raise Unsupported("empty set")
            return attr, "in", vals
        raise Unsupported("set other than level members, a member list or Except() of them")

    def member_set_aggregate(self, name, args):
        """Sum/Aggregate over members of one attribute = the measure with the attribute (and related attributes)
        overwritten and filtered to the set (MD: each member overwrites the attribute coordinate)."""
        a, kind, vals = self.member_set(args[0])
        if len(args) < 2:
            raise Unsupported(f"{name}() over members without a measure")
        m = self.inline(self.value(args[1]))
        uneven = self.uneven_in(m, self.resolve_dim(a), a)
        if uneven:
            raise Unsupported(f"{name}() over members of " + ", ".join(mref(n) for n in uneven) + ": the "
                              "script gives it values that do not add up, MD adds the members one by one")
        ref = mref_name(m)
        spec_m = next((v for v in self.spec["measures"].values() if ref and v["name"] == ref), None)
        if ((spec_m or {}).get("aggregate") or "").lower() not in ("sum", "count"):   # None: a calculated measure
            raise Unsupported(f"{name}() over members of a measure that is not Sum/Count (needs iteration)")
        col = dc(a["table"], a["key_column"])
        ref = self.set_member(args[0], a)
        through = self.user_hierarchy(ref)
        if through:
            self.no_tree_key(through, f"{name}() over members")
        self.group = [ref] if self.plain_stored(m) else None
        try:
            flts = [self.overwrite_filter(a, [dc(a["table"], c) for c in self.beside(ref)] if self.group else [])]
            held = self.held_attributes(ref)
        finally:
            self.group = None
        values = list(dict.fromkeys(lit(v, a.get("key_numeric")) for v in vals))
        again = [v for v in values if [lit(x, a.get("key_numeric")) for x in vals].count(v) > 1] if kind == "in" else []
        if kind == "in":
            flts.append(f"{col} IN {{{', '.join(values)}}}")
        elif kind == "not_in":
            flts.append(f"NOT {col} IN {{{', '.join(values)}}}")
        self.use("Sum over members -> CALCULATE with the attribute overwritten", LEVEL_B,
                 "Sum/Aggregate over members of one attribute = the measure with that attribute and its related "
                 "attributes set to the members (filters on them are replaced, like the MDX member overwrite). Equal "
                 "for Sum/Count measures.")
        if not again:
            return f"CALCULATE({m}, {', '.join(flts + held)})"
        # MD adds a member as often as the set names it, Aggregate() too (measured): one more term per repetition
        self.use("Sum over a set that names a member more than once", LEVEL_A)
        times = [lit(v, a.get("key_numeric")) for v in vals]
        terms = []
        for n in range(1, max(map(times.count, again)) + 1):
            flts[-1] = f"{col} IN {{{', '.join(v for v in values if times.count(v) >= n)}}}"
            terms.append(f"CALCULATE({m}, {', '.join(flts + held)})")
        return "(" + " + ".join(terms) + ")"

    def set_member(self, node, a):
        """The first member or level a set names, as the member Ref held_attributes() asks for (all of the set are of
        attribute `a`; the hierarchy they are addressed through decides what they replace)."""
        while node.t in ("call", "prop", "set"):
            node = node.a[1][0] if node.t == "call" else node.a[0][0] if node.t == "set" else node.a[0]
        r = self.resolve(node.a[0])
        return Ref("member", dim=r.dim, attr=a, hier=r.hier)

    def aggregate(self, name, args):
        if args and not (args[0].t == "call" and args[0].a[0] in ("YTD", "QTD", "MTD", "PERIODSTODATE")):
            return self.member_set_aggregate(name, args)
        if not args or args[0].t != "call" or args[0].a[0] not in ("YTD", "QTD", "MTD", "PERIODSTODATE"):
            raise Unsupported(f"{name}() over a set other than a period-to-date set")
        m = self.inline(self.value(args[1])) if len(args) > 1 else self.current_measure()
        # after value(): an argument that has no translation at all keeps its own reason
        calculated = self.spec.get("_calc_member")
        if name == "AGGREGATE" and calculated and not (len(args) > 1 and self.stored_measure(args[1])):
            if calculated != "assigned":
                raise Unsupported(AGGREGATE_OF_CALCULATED)
            self.use("Aggregate() of a calculated measure in an assignment -> the formula of the assigned measure", LEVEL_B,
                     AGGREGATE_ASSIGNED)
            return OWN_FORMULA
        hier, levels, idx = self.ptd_levels(args[0])
        # the cell may lie on any level below the period, its members are added there
        uneven = [] if hier is None else sorted({n for lv, a in levels[idx + 1:] or levels[idx:]
                                                 for n in self.uneven_in(m, hier.dim, a)})
        if uneven and not self.spec.get("_ptd_iterate"):
            return self.uneven_period(name, args[0], m, uneven)
        flt = self.time_set_filter(args[0])
        if name == "SUM":
            agg = None
            ref = mref_name(m)
            if ref:
                spec_m = next((v for v in self.spec["measures"].values() if v["name"] == ref), None)
                agg = spec_m.get("aggregate") if spec_m else None
            if (agg or "").lower() not in ("sum", "count"):
                raise Unsupported("Sum() over a period set with a non-additive or calculated measure "
                                  "(Sum iterates members, CALCULATE re-aggregates)")
        if isinstance(flt, Coord):
            out = self.apply_coords(m, [flt])
            # long with attributes beside: its parts stay variables (m has none of its own, see above)
            return out if flt.hier is not None and self.beside_calendar(flt.hier) else self.inline(out)
        if self.spec.get("_ptd_iterate"):
            return self.ptd_members(args[0], m, flt)
        return self.moved(m, [flt], hier)

    def gives_own_formula(self, node):
        """Aggregate(<period-to-date>, anything but a stored measure) in an assignment to a calculated measure."""
        args = node.a[1] if node.t == "call" and node.a[0] == "AGGREGATE" else None
        return bool(args) and self.spec.get("_calc_member") == "assigned" and args[0].t == "call" and \
            args[0].a[0] in ("YTD", "QTD", "MTD", "PERIODSTODATE") and \
            not (len(args) > 1 and self.stored_measure(args[1]))

    def stored_measure(self, node):
        """A measure of a measure group, in any number of parentheses. KPIValue() and KPIGoal() are none, also of a KPI
        whose value is a stored measure (measured, kp-*)."""
        while node.t == "paren":
            node = node.a[0]
        if node.t != "path":
            return False
        r = self.resolve(node.a[0])
        return r.kind == "measure" and bool(r.m.get("group"))

    def resolve_dim(self, a):
        """The dimension of an attribute."""
        return next(d for d in self.spec["dimensions"].values() if any(x is a for x in d["attributes"].values()))

    def ptd_levels(self, node):
        """(hierarchy, its levels, index of the period level) of a period-to-date set; no hierarchy when unknown."""
        name, args = node.a
        if args and args[0].t == "call" and args[0].a[0] == "PARALLELPERIOD":
            args = args[0].a[1][:1]                # YTD(ParallelPeriod(level, ...)): the hierarchy of the level
        if name in ("YTD", "QTD", "MTD"):
            want = {"YTD": "years", "QTD": "quarters", "MTD": "months"}[name]
            hier = self.current_hier(args[0]) if args else self.default_time_hierarchy(want)
            if hier is None and args and args[0].t == "path":
                hier = self.resolve(args[0].a[0])
            if hier is None or hier.kind not in ("hier", "level"):
                return None, [], 0
            levels = self.level_columns(hier)
            idx = next((i for i, (lv, a) in enumerate(levels) if (a.get("type") or "").lower() == want), None)
        else:
            lref = self.resolve(args[0].a[0]) if args and args[0].t == "path" else None
            if lref is None or lref.kind != "level":
                return None, [], 0
            hier = Ref("hier", dim=lref.dim, hier=lref.hier, hier_name=lref.hier_name)
            levels = self.level_columns(hier)
            idx = next(i for i, (lv, a) in enumerate(levels) if lv is lref.level)
        return (hier, levels, idx) if idx is not None else (None, [], 0)

    def uneven_in(self, dax, dim, a):
        """Stored measures the DAX reads, directly or through calculated measures, whose cells do not add up along the
        attribute after the script (mdx_scope.plan: a constant, a ratio): one filter over a set of its members gives
        another number than MD."""
        uneven, reads = self.spec.get("_uneven"), self.spec.get("_calc_reads") or {}
        if uneven is None:
            return []
        refs = mdx.dax_measure_refs(dax)
        todo = [v["name"] for v in self.spec["measures"].values() if v.get("name") in refs]
        found = set()
        while todo:
            n = todo.pop()
            if n not in found:
                found.add(n)
                todo += reads.get(n, ())
        stored = {v["name"] for v in self.spec["measures"].values() if v.get("name") and v.get("group")}
        return sorted(n for n in found & stored if uneven(n, dim, a, self.at if mref(n) == dax else None))

    def uneven_period(self, name, node, m, uneven):
        """Sum / Aggregate over a period-to-date of a measure whose cells do not add up: member by member, as MD
        (measured, probe variants cs-*)."""
        what = f"{name}() over a period-to-date of {', '.join(mref(n) for n in uneven)}, whose values do not add up " \
               "after the script"
        read = next((v for v in self.spec["measures"].values() if v.get("name") and mref(v["name"]) == m), {})
        if not read.get("group"):                 # not one stored measure: its cells cannot be visited
            raise Unsupported(what + ", other than of the stored measure alone")
        if (read.get("aggregate") or "").lower() not in ("sum", "count"):
            raise Unsupported(what + ", other than a Sum or Count measure")
        if self.positional() or node.a[1] and node.a[1][0].t == "call":
            raise Unsupported(what + ", in hierarchy order or of a parallel period")
        spec, self.spec = self.spec, dict(self.spec, _ptd_iterate=True)
        try:
            return self.ptd_members(node, m, self.time_set_filter(node))
        finally:
            self.spec = spec

    def ptd_members(self, node, m, flt):
        """Aggregate(PeriodsToDate(...), m) as MD evaluates it: the sum of m over the members of the current level
        from the start of the period (each member a cell of its own level), not one filter over all their dates.
        Used inside utility-dimension calculation items, where it matters for calculated measures and for measures
        assigned at a coarser level, and for a measure whose cells do not add up (uneven_period)."""
        hier, levels, idx = self.ptd_levels(node)
        # the members' cells are aggregated with each stored measure's own function (Max for a Max measure)
        aggs = {}
        if "SELECTEDMEASURE()" in m:
            for v in self.spec.get("measures", {}).values():
                fn = {"max": "MAXX", "min": "MINX"}.get((v.get("aggregate") or "").lower())
                if fn and v.get("group") and v.get("name"):
                    aggs.setdefault(fn, []).append(v["name"])
        branches, found = [], self.beside_calendar(hier)
        for cond, k, a in self.ladder_conditions(hier):
            if k < idx:
                continue
            cond = self.alone_at(hier, a) if k > idx else cond
            t, kc = a["table"], dc(a["table"], a["key_column"])

            def over(fn):
                def each(period, *stay):
                    return (f"{fn}(CALCULATETABLE(VALUES({kc}), {period}),\n"
                            f"        VAR k = {kc}\n"
                            f"        RETURN CALCULATE({', '.join((m, f'REMOVEFILTERS({dq(t)})', f'{kc} = k', *stay))}))")
                if found is None:
                    return each(flt)
                beside, period, kept = found
                return f"IF({beside},\n        {each(period(flt), *kept)},\n        {each(flt)})"
            if aggs:
                per = [f"ISSELECTEDMEASURE({', '.join(mref(n) for n in ns)}), {over(fn)}" for fn, ns in aggs.items()]
                branches.append(f"{cond}, SWITCH(TRUE(), " + ", ".join(per) + f", {over('SUMX')})")
            else:
                branches.append(f"{cond}, {over('SUMX')}")
        self.use("PeriodsToDate in a calculation item -> sum over the members of the current level"
                 if self.mode == "calc_item" else "PeriodsToDate -> sum over the members of the current level", LEVEL_B,
                 ("Inside a utility-dimension item, " if self.mode == "calc_item" else "The script gives the measure "
                  "values that do not add up: ") + "Aggregate(PeriodsToDate()) sums the cells of the current level's "
                 "members from the period start, like MD (a calculated measure is evaluated per member).")
        return "SWITCH(TRUE(),\n    " + ",\n    ".join(branches) + ",\n    BLANK())"

    def zero_guard(self, cond, a, b):
        """IIF(x = 0 / IsEmpty(x), NULL|k, y / x) -> DIVIDE(y, x[, k]) (same as mdx.py)."""
        if b.t != "bin" or b.a[0] != "/" or a.t not in ("null", "num"):
            return None
        den = b.a[2]
        tests = []

        def walk(c):
            if c.t == "bin" and c.a[0] == "OR":
                return walk(c.a[1]) and walk(c.a[2])
            if c.t == "paren":
                return walk(c.a[0])
            if c.t == "bin" and c.a[0] == "=" and c.a[2].t == "num" and float(c.a[2].a[0]) == 0:
                tests.append(c.a[1])
                return True
            if c.t == "call" and c.a[0] == "ISEMPTY" and len(c.a[1]) == 1:
                tests.append(c.a[1][0])
                return True
            return False

        if not walk(cond):
            return None
        dv = self.value(den.a[0] if den.t == "paren" else den)
        if not tests or not all(self.value(x.a[0] if x.t == "paren" else x) == dv for x in tests):
            return None
        nv = self.value(b.a[1])
        num = nv if re.fullmatch(r"[\d.]+", nv) else f"CONVERT({nv}, DOUBLE)"
        alt = "" if a.t == "null" else f", {a.a[0]}"
        return f"DIVIDE({num}, {self.value(den)}{alt})"

    def check_roles(self):
        """Navigation / members on a role of the date table filter the shared table. That equals the MDX only for
        measures that reach the table through exactly that role's active relationship. The marked date dimension is
        checked for the stored measures it is applied to; a role of a shared table (not marked) is strict: every
        measure involved must be stored (a calculated one hides its facts), at least one must exist, and calculation
        items / custom members (no known measure) are refused."""
        if not self.roles_used:
            return
        active = self.spec.get("active_rel", ())
        for role in self.roles_used.values():
            strict = role.get("strict")
            what = "a role of a shared date table" if role.get("date", True) else "a role of a shared table"
            if strict and self.mode != "measure":
                if not role.get("date", True):
                    # calculation item / custom member over a non-date role: the measure is not known, but a role
                    # that no fact table reaches through an active relationship cannot be right for any measure
                    if not any(k.endswith("|" + role["name"].lower()) for k in active):
                        raise Unsupported(f"[{role['name']}] is {what} that no fact table reaches through an "
                                          "active relationship (a filter on the shared table would act through "
                                          "another role)")
                    continue
                raise Unsupported(f"[{role['name']}] is {what}; inside a calculation item or "
                                  "custom member the measure it applies to is not known")
            if strict and not self.measures_used:
                raise Unsupported(f"[{role['name']}] is {what} and the expression names no "
                                  "stored measure whose relationship to the table could be checked")
            for m in self.measures_used:
                if not m.get("group"):   # calculated measure or KPI: its fact tables are not known here
                    if strict:
                        raise Unsupported(f"[{role['name']}] is {what} and the expression "
                                          f"uses the calculated measure or KPI [{m.get('name')}] (its relationship "
                                          "to the table is not known)")
                    continue
                if f"{m['table'].lower()}|{role['name'].lower()}" not in active:
                    raise Unsupported(f"measure [{m['name']}] does not reach the shared table through the active "
                                      f"relationship of [{role['name']}] (fact table {m['table']}); a filter "
                                      "would act through another role or not at all")
        strict_roles = [r["name"] for r in self.roles_used.values() if r.get("strict") and self.mode == "measure"]
        if strict_roles:
            self.use("time on a role of the shared date table", LEVEL_B,
                     "The cube dimension " + ", ".join(f"[{r}]" for r in strict_roles) + " is a role of the shared "
                     "date table; its relationship from the measure's fact table is the active one, so a filter on "
                     "the date table acts through that role. Filters on other roles of the same table (other cube "
                     "dimensions) share the same columns in the model, in MDX they are independent.")

    def translate(self, text):
        tree = parse(text)
        self.always_number = self.is_always_number(tree)
        self.own_goal = self.goal_shape(tree) if self.mode == "measure" else None
        body = self.value(tree)
        self.check_roles()
        exprs = {marker: expr for expr, marker in self.vars.items()}
        texts = [body] + list(exprs.values())
        defs, names = [], {}
        for marker, expr in exprs.items():  # creation order: inner tuples before the ones using them
            uses = sum(t.count(marker) for t in texts)
            if uses > 1 or (uses == 1 and ("\n" in expr or expr in self.var_hints)):
                hint = self.var_hints.get(expr)
                if hint:
                    names[marker] = hint if hint not in names.values() else f"{hint}{len(defs) + 1}"
                else:
                    names[marker] = f"Value{sum(1 for n, e in defs if e not in self.var_hints) + 1}"
                defs.append((names[marker], expr))

        def resolve(s):
            for _ in range(len(exprs) + 1):
                if "\x00" not in s:
                    break
                for marker, expr in exprs.items():
                    s = s.replace(marker, names.get(marker) or expr)
            return s

        if body in names and sum(t.count(body) for t in texts) == 1:
            names.pop(body)  # the whole expression is one tuple: no VAR needed
            defs = [d for d in defs if d[1] != exprs[body]]
        body = resolve(body)
        if not defs:
            return body
        lines = []
        for name, expr in defs:
            lines.append(f"VAR {name} =\n    " + resolve(expr).replace("\n", "\n    "))
        return "\n".join(lines) + "\nRETURN\n    " + body.replace("\n", "\n    ")


# ---------------------------------------------------------------- statement mapping


def result(kind, obj, level, status, target, dax=None, notes=None, patterns=None, original=None, tmdl=None,
           reason=None, table=None, measures=None):
    return {"kind": kind, "object": obj, "class": level, "status": status, "target": target, "dax": dax,
            "table": table, "measures": measures,
            "tmdl": tmdl, "reason": reason, "notes": notes or [], "patterns": patterns or [],
            "original": original}


# Aggregate() takes the aggregation function of the current measure; a calculated member has none. Like THIS on the
# right side of an assignment, an error in MD is refused, not converted with `review`.
AGGREGATE_OF_CALCULATED = ("Aggregate() of anything but a stored measure in a calculated measure: MD gives an error in "
                           "those cells (\"Aggregate functions cannot be used on calculated members in the Measures "
                           "dimension\", measured for a tuple, a calculated measure, KPIValue(), arithmetic, "
                           "IIF and no measure at all), so there is no value to reproduce; if the values of a stored measure are meant, "
                           "name that measure alone")
# the same argument in an assignment to a calculated measure: no error cell, but the value of the measure's own formula,
# also when an earlier assignment gave it another value (measured, sa-calc-*, sk-*)
AGGREGATE_ASSIGNED = ("Aggregate() of anything but a stored measure, assigned to a calculated measure, does not aggregate "
                      "in MD: it gives the value of the formula the assigned measure was created with, also after an earlier "
                      "assignment (measured). Converted to that value; the script probably meant something else, a "
                      "stored measure named alone is aggregated.")


def translate(spec, text, mode="measure"):
    tr = Translator(spec, mode)
    dax = tr.translate(text)
    return dax, tr


def _arithmetic(node):
    import mdx_scope
    return mdx_scope.has_arithmetic(node)


def map_calculated_member(spec, stmt, scoped_text=""):
    name = stmt.get("name")
    props = stmt.get("properties", {})
    if stmt.get("parse_error"):
        return result("calculated member", "?", LEVEL_C, "manual", "none", reason=stmt["parse_error"],
                      original=stmt["text"])
    measure = stmt.get("is_measure")
    mode = "measure" if measure else "calc_item"
    in_scope = bool(measure and name and mdx.targets_measure(scoped_text, name))
    # its cells are not always what the formula says: assigned, also by a target that names no measure, or left empty by a hint
    writes = spec.get("_script_writes")
    changed = in_scope or bool(measure and name and writes and writes(name)) or bool(props.get("NON_EMPTY_BEHAVIOR"))
    try:
        dax, tr = translate(dict(spec, _calc_member=True, _own_scoped=changed) if measure else spec, stmt["expression"], mode)
    except Unsupported as e:
        return result("calculated member" if measure else "calculated member (non-measure)",
                      "[" + "].[".join(stmt["member_path"]) + "]", LEVEL_C,
                      "manual", "measure" if measure else "calculation item", reason=e.reason,
                      original=stmt["expression"])
    notes, level = list(tr.notes), tr.level
    if props.get("NON_EMPTY_BEHAVIOR"):
        notes.append("NON_EMPTY_BEHAVIOR dropped: a performance hint of the MD engine, no Tabular property.")
    if props.get("SOLVE_ORDER"):
        notes.append("SOLVE_ORDER dropped: DAX measures do not have a solve order (calculation groups have "
                     "precedence). Check measures that combine calculated members.")
        level = max(level, LEVEL_B)
    for p in ("BACK_COLOR", "FORE_COLOR", "FONT_FLAGS"):
        if props.get(p):
            notes.append(f"{p} dropped: cell colors are report-level conditional formatting in Tabular.")
    fmt = props.get("FORMAT_STRING")
    if measure:
        if in_scope:
            notes.append("The measure is also targeted by SCOPE/assignment statements: values may differ.")
            level = max(level, LEVEL_B)
        target = "measure"
        mname = (_ci(spec.get("measures"), name) or {}).get("name") or name
        tmdl = tmdl_expr(f"measure {tmdl_name(mname)}", dax, 1)
    else:
        target = "calculation item"
        level = max(level, LEVEL_B)
        notes.append("Calculated member on a non-measure dimension -> calculation item. A calculation group "
                     "requires explicit measures (discourageImplicitMeasures) and turns measures into variant "
                     "data type in Power BI reports; the original dimension members stay plain rows. The item "
                     "references explicit measures (like the MDX); how other calculation groups apply to those "
                     "references is not documented on Learn - test with more than one calculation group.")
        texts = sorted(spec.get("_text_measures") or [])
        if texts and _arithmetic(parse(stmt["expression"])):
            dax = f"IF(ISSELECTEDMEASURE({', '.join(mref(n) for n in texts)}), BLANK(),\n    {dax})"
            notes.append("Text measures return BLANK() in this item: the arithmetic is an error cell in MD and "
                         "would fail the whole DAX query.")
        tmdl = tmdl_expr(f"calculationItem {tmdl_name(name)}", dax, 2)
    status = "converted" if level == LEVEL_A else "pattern"
    r = result("calculated member" if measure else "calculated member (non-measure)",
               "[" + "].[".join(stmt["member_path"]) + "]", level, status, target, dax=dax, notes=notes,
               patterns=tr.patterns, original=stmt["expression"], tmdl=tmdl)
    r["format_string"] = fmt
    r["scope_targeted"] = in_scope or tr.review   # values changed by SCOPE, or not as in MD: never better than `review`
    r["name"] = name
    r["dimension"] = None if measure else stmt["member_path"][:2]
    return r


def tmdl_expr(head, dax, indent):
    """`head = dax` on one line, or a fenced multi-line expression indented under the object."""
    if "\n" not in dax:
        return f"{head} = {dax}"
    pad = "\t" * (indent + 1)
    return f"{head} = ```\n" + "\n".join(pad + line for line in dax.splitlines()) + f"\n{pad}```"


def tmdl_name(name):
    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
        return name
    return "'" + name.replace("'", "''") + "'"


# -- named sets


def set_level(tr, node):
    """<Level>.Members / <Level> / [Dim].[Attr].[Attr].Members -> (attr, dim) or None."""
    if node.t == "prop" and node.a[1] in ("MEMBERS", "ALLMEMBERS") and node.a[0].t == "path":
        node = node.a[0]
    if node.t != "path":
        return None
    r = tr.resolve(node.a[0])
    if r.kind == "level":
        a = _ci(r.dim["attributes"], r.level["attribute"])
        return (a, r.dim) if a else None
    return None


def row_condition(tr, node, dim):
    """Row-level condition on the dimension table for Exists(set, <member | Filter(...)>)."""
    if node.t == "path":
        r = tr.resolve(node.a[0])
        if r.kind != "member" or r.pc:
            raise Unsupported("Exists second argument is not an attribute member")
        a = r.attr
        if r.by == "key":
            return f"{dc(a['table'], a['key_column'])} = {lit(r.value, a.get('key_numeric'))}"
        return f"{dc(a['table'], a['column'])} = {name_lit(a, r.value)}"
    if node.t == "call" and node.a[0] == "FILTER":
        rt = Translator(tr.spec, "row")
        return rt.inline(rt.value(node.a[1][1]))
    raise Unsupported("Exists second argument is neither a member nor Filter()")


def map_named_set(spec, stmt):
    tr = Translator(spec)
    r = _map_named_set(spec, stmt, tr)
    if r["status"] != "manual":
        try:
            tr.check_roles()   # a set over a role of a shared date table: same rule as for measures
        except Unsupported as e:
            return result(r["kind"], r["object"], LEVEL_C, "manual", "none", reason=e.reason,
                          original=r["original"],
                          notes=["Named sets have no Tabular object; DrillDownMember-style layout sets belong to "
                                 "the report (bookmarks / visual hierarchy)."])
        for n in tr.notes:
            if n not in r["notes"]:
                r["notes"].append(n)
        for pat in tr.patterns:
            if pat not in r["patterns"]:
                r["patterns"].append(pat)
    return r


def set_flags(spec, stmts):
    """{(table, key column of an attribute): [flag columns the apply step adds for named sets over its members]}."""
    flags, taken = {}, {t: set(names) for t, names in (spec.get("date_column_names") or {}).items()}
    for s in stmts:
        r = map_named_set(spec, s) if s["kind"] == "create_set" else {}
        if r.get("flag_of"):
            table, used = r["table"], taken.setdefault(r["table"], set())
            name = first = r["object"][1:-1]
            n = 2
            while name.lower() in used:         # as UniqueNames.get()
                name, n = f"{first} ({n})", n + 1
            used.add(name.lower())
            flags.setdefault((table, r["flag_of"]), []).append(name)
    return flags


def _map_named_set(spec, stmt, tr):
    name = stmt.get("name", "?")
    text = stmt["text"]
    dynamic = bool(re.match(r"CREATE\s+(?:HIDDEN\s+|STATIC\s+)*DYNAMIC\b", text, re.I))
    expr = stmt.get("expression", "")
    body = mdx.split_top_level(expr)[0].strip()
    obj = f"[{name}]"
    try:
        node = parse(body)
        if node.t == "call" and node.a[0] in ("TOPCOUNT", "BOTTOMCOUNT") and len(node.a[1]) == 3:
            lv = set_level(tr, node.a[1][0])
            if lv is None or node.a[1][1].t != "num" or not node.a[1][1].a[0].isdigit():
                raise Unsupported("TopCount over a set that is not a level")
            a, d = lv
            n = node.a[1][1].a[0]
            m = tr.inline(tr.value(node.a[1][2]))
            col = dc(a["table"], a["column"])
            order = "DESC" if node.a[0] == "TOPCOUNT" else "ASC"
            notes = ["TopCount returns exactly N members; TOPN and RANKX keep ties, so the flag can mark "
                     "more than N members. Members with an empty measure rank as 0."]
            # a member is its key: when the caption sits in another column, members sharing a caption (SCD versions,
            # same city in two states) must be ranked apart, as TopCount does, not merged by name
            key = dc(a["table"], a["key_column"]) if a.get("key_column") and a["key_column"] != a["column"] else None
            # a report groups by the sort-by column too: it must leave the context with the caption
            sort = f", {dc(a['table'], a['sort_column'])}" if a.get("sort_column") else ""
            if key:
                notes.append(f"Ranked by member key {key}: members that share a caption stay separate, so the set can "
                             "show fewer captions than N. A key with two captions would split into two rows.")
            if dynamic:
                notes.append("A filter on another column of the table stays in context: rows of Category -> Product "
                             "give the top N per category, the MDX set is global.")
            if dynamic and key:
                dax = (f"IF(ISINSCOPE({col}) && NOT ISEMPTY(FILTER(TOPN({n}, ALLSELECTED({key}, {col}{sort}), {m}, {order}), "
                       f"{col} = SELECTEDVALUE({col}))), 1)")
                notes.insert(0, "Dynamic set -> flag measure used as a visual-level filter (= 1). ALLSELECTED "
                                "stands for the query context of a dynamic set; the measure is evaluated per cell, "
                                "the MDX set once per query.")
                return result("named set (dynamic)", obj, LEVEL_B, "pattern", "flag measure", dax=dax,
                              notes=notes, patterns=["TopCount -> TOPN flag measure over member keys"], original=expr,
                              tmdl=f"measure {tmdl_name(name + ' Flag')} = {dax}")
            if dynamic:
                dax = (f"IF(ISINSCOPE({col}) && RANKX(ALLSELECTED({col}{sort}), {m}, , {order}) <= {n}, 1)")
                notes.insert(0, "Dynamic set -> flag measure used as a visual-level filter (= 1). ALLSELECTED "
                                "stands for the query context of a dynamic set; the measure is evaluated per cell, "
                                "the MDX set once per query.")
                return result("named set (dynamic)", obj, LEVEL_B, "pattern", "flag measure", dax=dax,
                              notes=notes, patterns=["TopCount -> RANKX flag measure"], original=expr,
                              tmdl=f"measure {tmdl_name(name + ' Flag')} = {dax}")
            dax = f"TOPN({n}, ALL({key + ', ' if key else ''}{col}), {m}, {order})"
            notes.insert(0, "Static set (evaluated once when the script runs) -> calculated table evaluated "
                            "at refresh.")
            return result("named set", obj, LEVEL_B, "pattern", "calculated table", dax=dax, notes=notes,
                          patterns=["TopCount -> TOPN calculated table"], original=expr,
                          tmdl=f"table {tmdl_name(name)}\n\tpartition {tmdl_name(name)} = calculated\n\t\tsource = {dax}")
        if node.t == "call" and node.a[0] == "FILTER" and len(node.a[1]) == 2:
            lv = set_level(tr, node.a[1][0])
            if lv is None:
                raise Unsupported("Filter over a set that is not a level")
            a, d = lv
            cond = tr.inline(tr.value(node.a[1][1]))
            if not dynamic:
                raise Unsupported("static Filter() set with a measure condition (value frozen at script time)")
            col = dc(a["table"], a["column"])
            dax = f"IF(ISINSCOPE({col}) && {cond}, 1)"
            return result("named set (dynamic)", obj, LEVEL_B, "pattern", "flag measure", dax=dax,
                          notes=["Dynamic set -> flag measure used as a visual-level filter (= 1) on "
                                 f"{col}. Members that share a caption are evaluated together."] + tr.notes, patterns=["Filter -> flag measure"] + tr.patterns,
                          original=expr, tmdl=f"measure {tmdl_name(name + ' Flag')} = {dax}")
        if node.t == "call" and node.a[0] == "EXISTS" and len(node.a[1]) == 2:
            lv = set_level(tr, node.a[1][0])
            if lv is None:
                raise Unsupported("Exists over a set that is not a level")
            a, d = lv
            cond = row_condition(tr, node.a[1][1], d)
            if a.get("usage") == "Key":
                dax = cond
                note = "Set on the key attribute: the flag is the row condition itself (exact)."
            else:
                kc = dc(a["table"], a["key_column"])
                dax = f"{kc} IN SELECTCOLUMNS(FILTER(ALL({dq(a['table'])}), {cond}), \"@k\", {kc})"
                note = ("Set on a non-key attribute: a row is flagged when its attribute member co-exists with "
                        "the condition in any dimension row (Exists without a measure group = dimension rows).")
            return result("named set", obj, LEVEL_B, "pattern", "calculated column (flag)", dax=dax, table=a["table"],
                          notes=[note, "Target choice: a boolean column usable in slicers and filters; "
                                       "MD sets also fix member order, which a flag does not."],
                          patterns=["Exists -> flag column"], original=expr,
                          tmdl=f"column {tmdl_name(name)} = {dax}\n\tdataType: boolean") | {"flag_of": a["key_column"]}
        if node.t == "path":
            node = Node("set", [node])  # a single member is a one-member set
        if node.t == "set":
            refs = []
            for it in node.a[0]:
                if it.t != "path":
                    raise Unsupported("set literal with a non-member item")
                r = tr.resolve(it.a[0])
                if r.kind != "member":
                    raise Unsupported("set literal with a non-member item")
                refs.append(r)
            attrs = {id(r.attr) for r in refs}
            if len(attrs) != 1:
                raise Unsupported("set literal mixes attributes")
            a = refs[0].attr
            if refs[0].pc or any(r.by != "key" for r in refs):
                if not all(r.by == "key" for r in refs):
                    raise Unsupported("parent-child set literal by name")
                rows = ", ".join(f"{{{lit(r.value, a.get('key_numeric'))}, {i + 1}}}" for i, r in enumerate(refs))
                ktype = "INTEGER" if a.get("key_numeric") else "STRING"
                kname = a["key_column"].replace('"', '""')
                dax = f'DATATABLE("{kname}", {ktype}, "Sort Order", INTEGER, {{{rows}}})'
                return result("named set", obj, LEVEL_B, "pattern", "calculated table", dax=dax,
                              notes=["Ordered member list of a parent-child hierarchy (mixed levels) -> "
                                     "calculated table with the member keys and their order. Each key stands "
                                     "for the member's subtree (PATHCONTAINS) when used in measures; a flag "
                                     "column cannot represent non-leaf members."],
                              patterns=["set literal -> DATATABLE"], original=expr,
                              tmdl=f"table {tmdl_name(name)}\n\tpartition {tmdl_name(name)} = calculated\n\t\tsource = {dax}")
            vals = ", ".join(lit(r.value, a.get("key_numeric")) for r in refs)
            dax = f"{dc(a['table'], a['key_column'])} IN {{{vals}}}"
            return result("named set", obj, LEVEL_B, "pattern", "calculated column (flag)", dax=dax, table=a["table"],
                          notes=["Member list -> boolean flag column; the set order is not kept."],
                          patterns=["set literal -> flag column"], original=expr,
                          tmdl=f"column {tmdl_name(name)} = {dax}\n\tdataType: boolean") | {"flag_of": a["key_column"]}
        raise Unsupported(f"set expression {node.a[0] if node.t == 'call' else node.t}")
    except Unsupported as e:
        return result("named set (dynamic)" if dynamic else "named set", obj, LEVEL_C, "manual", "none",
                      reason=e.reason, original=expr,
                      notes=["Named sets have no Tabular object; DrillDownMember-style layout sets belong to the "
                             "report (bookmarks / visual hierarchy)."])


# -- SCOPE blocks and assignments


def scope_blocks(stmts):
    """Group statements into top-level items: plain statements and SCOPE blocks (with children)."""
    out, stack = [], []
    for s in stmts:
        if s["kind"] == "scope":
            blk = {"kind": "scope_block", "scope": s, "children": [], "index": s["index"]}
            (stack[-1]["children"] if stack else out).append(blk)
            stack.append(blk)
        elif s["kind"] == "end_scope":
            if stack:
                stack.pop()
        else:
            (stack[-1]["children"] if stack else out).append(s)
    return out


def flatten(block):
    for c in block["children"]:
        if c.get("kind") == "scope_block":
            yield c
            yield from flatten(c)
        else:
            yield c


def scope_subcube(tr, scope_text):
    """Parse SCOPE(<set list>) -> (measures, [member refs], [level refs], other parts)."""
    m = re.match(r"SCOPE\s*\((.*)\)\s*$", scope_text, re.I | re.S)
    if not m:
        raise Unsupported("unrecognized SCOPE")
    measures, members, levels = [], [], []
    for part in mdx.split_top_level(m.group(1)):
        node = parse(part.strip())
        items = node.a[0] if node.t == "set" else [node]
        for it in items:
            if it.t == "prop" and it.a[1] in ("MEMBERS", "ALLMEMBERS") and it.a[0].t == "path":
                it = it.a[0]
            if it.t != "path":
                raise Unsupported("SCOPE subcube part is not a member, level or measure")
            r = tr.resolve(it.a[0])
            if r.kind == "measure":
                measures.append(r.m)
            elif r.kind == "member":
                members.append(r)
            elif r.kind in ("level", "hier"):
                levels.append(r)
            else:
                raise Unsupported(f"SCOPE subcube part {r.kind}")
    return measures, members, levels


def in_scope_condition(tr, members):
    """Cell is inside the subcube of these members (each parent-child member = its subtree)."""
    conds = []
    for r in members:
        a = r.attr
        if r.pc:
            conds.append(f"PATHCONTAINS({dc(a['table'], a['path_column'])}, {lit(r.value, a.get('key_numeric'))})")
        else:
            col = a["key_column"] if r.by == "key" else a["column"]
            conds.append(f"{dc(a['table'], col)} = " + (lit(r.value, a.get('key_numeric')) if r.by == 'key'
                                                          else name_lit(a, r.value)))
    table = members[0].attr["table"]
    col = members[0].attr.get("path_column") if members[0].pc else members[0].attr["key_column"]
    return (f"ISEMPTY(FILTER(VALUES({dc(table, col)}), NOT ({' || '.join(conds)})))",
            len({r.attr['table'] for r in members}) == 1)


def map_scope_block(spec, blk):
    tr = Translator(spec)
    original = blk["scope"]["text"] + ";\n" + ";\n".join(
        (c["scope"]["text"] if c.get("kind") == "scope_block" else c["text"]) for c in flatten(blk)) + ";\nEND SCOPE"
    obj = f"SCOPE #{blk['index']}"
    inner = [c for c in blk["children"]]
    nested = [c for c in inner if c.get("kind") == "scope_block"]
    stmts = [c for c in flatten(blk) if c.get("kind") != "scope_block"]
    kinds = {c["kind"] for c in stmts}
    texts = [c["text"] for c in stmts]
    try:
        measures, members, levels = scope_subcube(tr, blk["scope"]["text"])
    except Unsupported as e:
        return result("SCOPE", obj, LEVEL_C, "manual", "none", reason=e.reason, original=original)
    # 1) cell property only
    props = [re.match(r"(FORMAT_STRING|LANGUAGE|BACK_COLOR|FORE_COLOR|FONT_\w+)\s*\(\s*THIS\s*\)\s*=\s*(.+)$", t, re.I | re.S)
             for t in texts]
    if stmts and all(props) and not nested:
        names = {p.group(1).upper() for p in props}
        if names == {"FORMAT_STRING"} and len(props) == 1 and measures and members and not levels:
            fmt = props[0].group(2).strip()
            if not (fmt[0] in "\"'" and fmt[-1] == fmt[0]):
                return result("SCOPE", obj, LEVEL_C, "manual", "none",
                              reason="FORMAT_STRING assignment with an expression", original=original)
            cond, single_table = in_scope_condition(tr, members)
            if not single_table:
                return result("SCOPE", obj, LEVEL_C, "manual", "none",
                              reason="SCOPE members on several dimensions", original=original)
            fmt_lit = '"' + fmt[1:-1].replace('"', '""') + '"'
            base_fmts = {m.get("format") for m in measures}
            if len(base_fmts) != 1 or None in base_fmts:
                return result("SCOPE", obj, LEVEL_C, "manual", "format string expression", original=original,
                              reason="FORMAT_STRING scope over measures without one known static format string")
            base = '"' + base_fmts.pop().replace('"', '""') + '"'
            dax = f"IF({cond}, {fmt_lit}, {base})"
            return result("SCOPE", obj, LEVEL_B, "pattern", "format string expression (" + ", ".join(m["name"] for m in measures) + ")",
                          measures=[m["name"] for m in measures],
                          dax=dax, original=original, patterns=["SCOPE FORMAT_STRING -> dynamic format string"],
                          notes=["Format string assignment over a subcube -> dynamic format string of the measure. "
                                 "The cell is in the subcube when every row in the filter context belongs to the "
                                 "scoped members (subtrees for parent-child).",
                                 "Format strings of .NET/VBA style are copied verbatim; check the Tabular "
                                 "rendering of MDX-specific sections."])
        if names <= {"LANGUAGE"}:
            return result("SCOPE", obj, LEVEL_C, "dropped", "none", original=original,
                          reason="Cell LANGUAGE (locale for currency formatting) has no Tabular equivalent.",
                          notes=["Use per-culture format strings or a currency-format column with a dynamic "
                                 "format string."])
        return result("SCOPE", obj, LEVEL_C, "manual", "none", original=original,
                      reason="cell property assignment " + ", ".join(sorted(names)))
    # 2) value assignments
    has_freeze = "freeze" in kinds or any(re.match(r"FREEZE\b", t, re.I) for t in texts)
    this_assign = [t for t in texts if re.match(r"THIS\s*=", t, re.I)]
    if has_freeze or nested or len(this_assign) > 1:
        return result("SCOPE", obj, LEVEL_C, "manual", "ETL or redesign", original=original,
                      reason=("multi-pass assignment (" + ", ".join(
                          x for x, f in (("FREEZE", has_freeze), ("nested SCOPE", bool(nested)),
                                         ("several THIS assignments", len(this_assign) > 1)) if f) + ")"),
                      notes=["MD evaluates assignments in script order (passes); every DAX measure is evaluated "
                             "independently. Allocations like this are materialized in ETL (fact rows at the "
                             "allocated grain) or rewritten as one measure that computes the final value "
                             "directly."])
    if len(this_assign) == 1 and measures and not members and not levels:
        expr = re.match(r"THIS\s*=\s*(.+)$", this_assign[0], re.I | re.S).group(1)
        if len(stmts) != 1:
            return result("SCOPE", obj, LEVEL_C, "manual", "measure", original=original,
                          reason="SCOPE on measures with more than one statement")
        if names_this(expr):
            return result("SCOPE", obj, LEVEL_C, "manual", "measure", original=original, reason=THIS_IN_EXPRESSION)
        if any(re.search(r"\[" + re.escape(m["name"]) + r"\]", expr, re.I) for m in measures):
            return result("SCOPE", obj, LEVEL_C, "manual", "measure", original=original,
                          reason="THIS assignment references the scoped measure itself (circular in DAX)",
                          notes=["Keep the stored aggregation as a hidden base measure and point the expression "
                                 "at it."])
        try:
            dax = tr.translate(expr)
        except Unsupported as e:
            return result("SCOPE", obj, LEVEL_C, "manual", "measure", reason=e.reason, original=original)
        return result("SCOPE", obj, LEVEL_B, "pattern", "measure (" + ", ".join(m["name"] for m in measures) + ")", dax=dax,
                      original=original, patterns=["SCOPE on measures only -> measure redefinition"] + tr.patterns,
                      notes=["THIS assignment over whole measures replaces their expression; keep the base "
                             "aggregation as a hidden measure if the new expression references it."] + tr.notes)
    if len(this_assign) == 1:
        return result("SCOPE", obj, LEVEL_C, "manual", "measure", original=original,
                      reason="THIS assignment on a subcube of dimension members",
                      notes=["An assignment at leaf granularity rolls up to the parents in MD; in DAX the "
                             "measure must iterate the scoped grain (SUMX over the leaf members with "
                             "IF(<in scope>, <new>, <base>)) and is only equal for additive measures. "
                             "Redesign and validate per level."])
    return result("SCOPE", obj, LEVEL_C, "manual", "none", original=original, reason="unrecognized SCOPE body")


def map_assignment(spec, s):
    """Assignments outside SCOPE: tuple = value, IF ... THEN FORMAT_STRING(member) = ... END IF."""
    t = s["text"]
    tr = Translator(spec, "calc_item")
    m = re.match(r"IF\s+(.+?)\s+THEN\s+FORMAT_STRING\s*\(\s*(.+?)\s*\)\s*=\s*(\"[^\"]*\"|'[^']*')\s*END\s+IF$",
                 t, re.I | re.S)
    if m:
        try:
            cond = tr.translate(m.group(1))
            target = tr.resolve(parse(m.group(2)).a[0])
        except Unsupported as e:
            return result("assignment", f"statement #{s['index']}", LEVEL_C, "manual", "none", reason=e.reason,
                          original=t)
        fmt = '"' + m.group(3)[1:-1].replace('"', '""') + '"'
        if target.kind == "measure":
            base = target.m.get("format")
            if not base:
                return result("assignment", f"FORMAT_STRING({m.group(2).strip()})", LEVEL_C, "manual",
                              "format string expression", original=t,
                              reason="measure without a static format string to fall back to")
            fallback = '"' + base.replace('"', '""') + '"'
        elif target.kind == "member" and target.attr.get("usage") == "CalcItem":
            fallback = "SELECTEDMEASUREFORMATSTRING()"  # only valid in calculation items (Learn)
        else:
            return result("assignment", f"FORMAT_STRING({m.group(2).strip()})", LEVEL_C, "manual",
                          "format string expression", original=t,
                          reason="FORMAT_STRING target is neither a measure nor a calculated member")
        dax = f"IF({cond}, {fmt}, {fallback})"
        notes = ["Conditional FORMAT_STRING -> dynamic format string (formatStringDefinition) of the target "
                 "calculation item / measure."]
        if ";" in fmt:
            notes.append("The MDX format string has sections (positive;negative;zero;null). Whether Tabular "
                         "clients render the 4th (null) section for BLANK values is not verified: a BLANK cell "
                         "may show nothing instead of the text.")
        return result("assignment", f"FORMAT_STRING({m.group(2).strip()})", LEVEL_B, "pattern",
                      "format string expression", dax=dax, original=t, notes=notes + tr.notes,
                      patterns=["IF ... FORMAT_STRING -> dynamic format string"] + tr.patterns)
    m = re.match(r"(\(.*\))\s*=\s*(.+)$", t, re.S)
    if m:
        val = m.group(2).strip()
        reason = "value assignment to a tuple"
        notes = ["Cell assignment changes stored values for one subcube; in DAX the measure itself must test "
                 "the coordinate (IF(<in subcube>, <value>, <base>))."]
        if val[0] in "\"'":
            reason = "text assigned to a numeric cell"
            notes = ["A measure cannot keep a number type and return text for some cells. Options: dynamic "
                     "format string that displays the text (value stays a number), or return BLANK() for those "
                     "cells."]
        return result("assignment", f"statement #{s['index']}", LEVEL_C, "manual", "measure", reason=reason,
                      original=t, notes=notes)
    return result("assignment", f"statement #{s['index']}", LEVEL_C, "manual", "none",
                  reason="unrecognized assignment", original=t)


# -- KPIs


def map_kpi(spec, k):
    """Cube KPI -> Tabular KPI on the value measure + hidden goal measure."""
    spec = dict(spec, _calc_member=True)        # MD evaluates the KPI expressions as calculated measures
    name = k["name"]
    notes, patterns, level = [], [], LEVEL_B
    model_names = {m["name"].lower() for m in (spec.get("measures") or {}).values() if m.get("name")}
    value = mdx.strip_comments(k.get("value") or "").strip()
    vm = re.fullmatch(r"\[Measures\]\.\[((?:[^\]]|\]\])+)\]", value, re.I)
    parts = {}
    tr = Translator(spec)
    try:
        if vm:
            parts["value_measure"] = tr.measure(mdx.unbracket("[" + vm.group(1) + "]"))["name"]
        else:
            parts["value_expr"] = tr.translate(value)
            parts["value_measure"] = name if name.lower() not in model_names else f"{name} KPI Value"
            notes.append(f"Value is an expression: new measure '{parts['value_measure']}' carries it and the KPI "
                         "is attached to it.")
            patterns += tr.patterns
            notes += tr.notes
    except Unsupported as e:
        return result("KPI", name, LEVEL_C, "manual", "kpi", reason="value: " + e.reason, original=json_kpi(k))
    goal_measure = f"{name} Goal"
    if goal_measure.lower() in model_names:
        goal_measure = f"{name} KPI Goal"
    kspec = dict(spec)
    kspec["kpis"] = dict(spec.get("kpis") or {})
    kspec["kpis"][name] = {"value": mref(parts["value_measure"]), "goal": None}
    goal = mdx.strip_comments(k.get("goal") or "").strip()
    if goal:
        t2 = Translator(kspec)
        try:
            parts["goal"] = t2.translate(goal)
            kspec["kpis"][name]["goal"] = mref(goal_measure)
            patterns += [p for p in t2.patterns if p not in patterns]
            notes += [n for n in t2.notes if n not in notes]
        except Unsupported as e:
            notes.append(f"goal: not translated ({e.reason}).")
            level = LEVEL_C
    for part in ("status", "trend"):
        text = mdx.strip_comments(k.get(part) or "").strip()
        if not text:
            continue
        t2 = Translator(kspec)
        try:
            parts[part] = t2.translate(text)
        except Unsupported as e:
            notes.append(f"{part}: not translated ({e.reason}).")
            if part == "status":
                level = LEVEL_C
            continue
        patterns += [p for p in t2.patterns if p not in patterns]
        notes += [n for n in t2.notes if n not in notes]
    if parts.get("goal"):
        notes.append(f"KPIGoal() inside status/trend references the hidden helper measure '{goal_measure}' that "
                     "carries the goal expression; the KPI targetExpression references it too.")
    if k.get("status_graphic") or k.get("trend_graphic"):
        notes.append(f"Graphics carried by name (status '{k.get('status_graphic')}', trend "
                     f"'{k.get('trend_graphic')}'): check that the Tabular client knows the name.")
    if k.get("parent_kpi") or k.get("weight"):
        notes.append("Parent KPI / weight dropped: Tabular KPIs are flat.")
    if k.get("current_time_member"):
        notes.append("CurrentTimeMember dropped: Tabular KPIs have no time member; the report filter decides.")
    L = []
    if parts.get("goal"):
        L.append(tmdl_expr(f"measure {tmdl_name(goal_measure)}", parts["goal"], 1))
        L.append("\tisHidden")
        L.append("")
    head = f"measure {tmdl_name(parts['value_measure'])}"
    L.append(tmdl_expr(head, parts["value_expr"], 1) if "value_expr" in parts else head)
    L.append("\tkpi")
    if parts.get("goal"):
        L.append(f"\t\ttargetExpression = {mref(goal_measure)}")
    if parts.get("status"):
        L.append(tmdl_expr("\t\tstatusExpression", parts["status"], 3))
        if k.get("status_graphic"):
            L.append(f"\t\tstatusGraphic: {k['status_graphic']}")
    if parts.get("trend"):
        L.append(tmdl_expr("\t\ttrendExpression", parts["trend"], 3))
        if k.get("trend_graphic"):
            L.append(f"\t\ttrendGraphic: {k['trend_graphic']}")
    r = result("KPI", name, level, "pattern" if level == LEVEL_B else "manual", "kpi", dax=parts.get("status"),
               notes=notes, patterns=patterns, original=json_kpi(k), tmdl="\n".join(L),
               reason=None if level == LEVEL_B else "goal or status not translatable")
    r["parts"] = parts
    r["goal_measure"] = goal_measure if parts.get("goal") else None
    r["status_graphic"], r["trend_graphic"] = k.get("status_graphic"), k.get("trend_graphic")
    return r


def json_kpi(k):
    return "\n".join(f"{p.upper()}: {' '.join((k.get(p) or '').split())}" for p in ("value", "goal", "status", "trend")
                     if k.get(p))


# -- whole cube


def calc_group_names(dim, hier):
    """Naming convention for the calculation group that receives calculated members of [dim].[hier]."""
    return f"{hier} Calculations", f"{hier} Calculation"


def register_calc_items(spec, stmts):
    """Calculated members on non-measure dimensions become calculation items; other expressions that
    reference them must filter the calculation group column."""
    spec = dict(spec)
    items = dict(spec.get("calc_items") or {})
    for s in stmts:
        if s["kind"] == "create_member" and not s.get("is_measure") and len(s.get("member_path", [])) >= 3:
            dim, hier = s["member_path"][0], s["member_path"][1]
            key = f"{dim}|{hier}".lower()
            table, column = calc_group_names(dim, hier)
            entry = items.setdefault(key, {"table": table, "column": column, "items": []})
            entry["items"] = entry["items"] + [s["member_path"][-1]]
    spec["calc_items"] = items
    return spec


# functions of the Measures dimension: which measure they give is not in the text
MEASURES_FUNCTION = {"measures", "measureslevel", "members", "allmembers", "children", "currentmember", "defaultmember", "firstchild",
                     "lastchild", "levels", "item", "unknownmember"}
MEASURE_PATH = re.compile(r"(?P<inner>\.\s*)?(?:\[measures\]|(?<![\w\[&])measures(?![\w\]]))\s*\.\s*(?:\[(?P<name>(?:[^\]]|\]\])*)\]|(?P<bare>\w+))", re.I)
MEMBER_KEY = re.compile(r"&\s*\[(?:[^\]]|\]\])*\]")


def names_measures(text, known):
    """The target of a statement says which measures it writes. The word alone does not: [Measures].CurrentMember and
    DefaultMember name none, and a key, caption or attribute may be called Measures. `known`: lower-cased measure names."""
    if re.search(r"\bmeasuregroupmeasures\s*\(", text, re.I):
        return True
    for m in MEASURE_PATH.finditer(text):
        name = (m["name"] or m["bare"] or "").replace("]]", "]").lower()
        inner = m["inner"] and not re.search(r"\bcurrentcube\s*$", text[:m.start()], re.I)      # [Product].[Measures].[X]
        if name in known or not inner and name not in MEASURES_FUNCTION:
            return True
    return any(mm.group(1).replace("]]", "]").lower() in known
               for mm in re.finditer(r"(?<![.\]&\w])\[((?:[^\]]|\]\])+)\](?!\s*\.)", text))


def built_name(text):
    """StrToSet("[Measures].[" + ... + "]"): a string put together that speaks of measures may give any of them. One literal
    is read as the MDX it holds."""
    import mdx_scope
    bare = masked(text)
    for m in mdx_scope.FROM_STRING.finditer(bare):
        b, e = mdx_scope.call_arguments(bare, m.end())[0]
        arg = text[b:e].strip()
        if "measures" in arg.lower() and not re.fullmatch(r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"", arg):
            return True
    return False


def writes_stored_measures(stmts, measures, cube=None):
    """-> f(cube name of a stored measure): some statement writes it through [Measures].Members or Children, also in a named set."""
    found = [w for w in cell_writes(stmts, measures, cube) if w.stored and w.statement["kind"] != "freeze"]
    return lambda name: any(w.writes(name) for w in found)


# statement; text of its target; unnamed: it may write a calculated measure it does not name; stored: every stored measure, by no
# name; writes: f(cube name of a measure)
Write = collections.namedtuple("Write", "statement text unnamed stored writes")


def cell_writes(stmts, measures, cube=None):
    """[Write] of every statement that changes or pins cell values, in a SCOPE or outside.
    The text holds the heads of the SCOPEs around it and the named sets it reaches, without conditions (Filter, IIF, HAVING) and
    member keys. A measure is written by name, by its measure group, in a set or range of measures, or because the target names
    none. The innermost part that speaks of measures decides: ([Measures].[X], ...) = 5 in SCOPE([Measures].AllMembers) writes [X].
    `cube`: name of the cube, for a named set written as [Cube].[Set]."""
    import mdx_scope
    calculated = {s["name"].lower() for s in stmts if s["kind"] == "create_member" and s.get("is_measure") and s.get("name")}
    known = {k.lower() for k in measures} | calculated
    cubes = {"currentcube"} | {c.lower() for c in [cube, *(s.get("cube") for s in stmts)] if c}
    groups = {}
    for k, m in measures.items():
        if m.get("group"):
            groups.setdefault(m["group"].lower(), set()).add(k)

    def plain(text):
        return MEMBER_KEY.sub("&[]", mdx_scope.subject(text))
    sets = {n: [plain(mdx_scope.unquoted_set(text)).lower()] for n, text in script_sets(stmts).items()}

    def kind(text):
        """What one target says about measures: `every` (any of them, the calculated too), `stored`, `named`, None."""
        own = plain(text)
        full = mdx_scope.followed(own, sets)
        if mdx.targets_other_measures(full, known) or mdx_scope.adds_calculated_measures(full) or built_name(full) or \
                re.search(r"\bmeasures\]?\s*\.\s*(?:defaultmember\b|\*)", full, re.I) or mdx_scope.leaves_the_measure(full, known):
            return "every"
        sure = mdx_scope.followed(mdx_scope.without_members(own, cubes), sets)
        if mdx.targets_stored_measures(sure):
            return "stored"
        return "named" if names_measures(sure, known) else None

    def reach(s, heads):
        """(every, stored, names left out) of one assignment under the SCOPEs around it."""
        own = mdx.value_target_parts([s])
        for text in ["\n".join(own)] + [re.sub(r"^\s*SCOPE\b", "", h["text"], flags=re.I) for h in reversed(heads)]:
            rest, out = mdx_scope.all_measures_but(text)
            if out and kind(rest) != "named":       # something else in it speaks of every measure
                out = None
            found = kind(text)
            if found:
                return found == "every", found == "stored", out or ()
        return not (s["kind"] == "freeze" and heads), False, ()

    result_, heads = [], []
    for s in stmts:
        if s["kind"] == "scope":
            heads.append(s)
        elif s["kind"] == "end_scope":
            heads = heads[:-1]
        elif s["kind"] == "freeze" or assigns_cells(s):
            text = mdx_scope.followed("\n".join(plain(p) for p in mdx.value_target_parts(heads + [s])), sets)
            several = s["kind"] in ("assignment", "other") and len(mdx.branches(s["text"])) > 1      # IF ... THEN ... ELSE ...
            found = [reach(b, heads) for b in ([dict(s, text=t) for t in writing_branches(s["text"])] if several else [s])]

            def writes(name, found=found, text=text):
                n = name.lower()
                return any((every or stored and n not in calculated) and n not in out for every, stored, out in found) \
                    or mdx.targets_measure(text, name, groups)
            result_.append(Write(s, text, any(f[0] for f in found), any(f[1] for f in found), writes))
    return result_


def script_writes(stmts, measures, cube=None):
    """-> f(cube name of a measure): the script assigns cells of it, converted or not, see cell_writes()."""
    found = cell_writes(stmts, measures, cube)
    return lambda name: any(w.writes(name) for w in found)


def unconverted_writes(stmts, measures, idle=(), cube=None):
    """{cube name of a calculated measure: why its formula must not stand for it}: an assignment writes its cells that does not
    convert, and nothing in the model would show the assigned values: outside SCOPE, to a range of measures, or in a SCOPE over
    every measure (it names none, AllMembers, AddCalculatedMembers). A SCOPE that names the measure is planned by mdx_scope.
    `idle`: indexes of statements that write no cell the measures show (another member of a utility dimension) or only cells
    of a member nothing rolls up from."""
    known = {k.lower() for k in measures}
    names = [s["name"] for s in stmts if s["kind"] == "create_member" and s.get("is_measure") and s.get("name")]
    found = []
    for w in cell_writes(stmts, measures, cube):
        s = w.statement
        ranged = mdx.targets_measure_range(w.text, known | {n.lower() for n in names})
        if s["kind"] != "freeze" and (ranged or s["index"] not in idle and (w.unnamed or not s["scope_depth"])):
            found.append((w.writes, (
                f"{mdx.statement_label(s)} assigns a range of measures: which ones lie in it follows from the order of the cube, "
                "so it may be one of them" if ranged else
                f"{mdx.statement_label(s)} assigns its cells " + ("in a SCOPE over every measure" if s["scope_depth"] else "outside SCOPE"))
                + ", which is not converted: MD shows the assigned value there, the formula another one"))
    out = {n: next((why for writes, why in found if writes(n)), None) for n in names}
    return {n: why for n, why in out.items() if why}


def map_script(spec, script):
    stmts = mdx.parse_script(script or "")
    spec = register_calc_items(spec, stmts)
    import mdx_scope
    scoped_text = mdx_scope.value_subjects(stmts)
    spec["_flags"] = set_flags(spec, stmts)
    spec["_script_writes"] = script_writes(stmts, spec.get("measures") or {}, spec.get("_cube"))   # read by goal_shape(), map_calculated_member()
    results = []
    model = {k.lower(): (v.get("name") or k) for k, v in spec.get("measures", {}).items()}
    spec["_calc_reads"] = {
        model.get(s["name"].lower(), s["name"]): {model[r] for r in measure_names_in(s.get("expression"), model)}
        for s in stmts if s["kind"] == "create_member" and s.get("is_measure") and s.get("name")}
    # calculated measures that navigate time themselves (directly or through other calculated measures)
    ddim = re.escape(((spec.get("date") or {}).get("dimension")) or "Date")
    nav = re.compile(r"\.(PrevMember|NextMember|Lag|Lead|FirstChild|LastChild)\b|ParallelPeriod|PeriodsToDate|"
                     r"LastPeriods|Cousin|OpeningPeriod|ClosingPeriod|Ancestor\s*\(|\b[YQM]TD\s*\(|"
                     r"\[" + ddim + r"\]\.[^,()]*\.Parent\b", re.I)
    timed = {model.get(s["name"].lower(), s["name"]) for s in stmts if s["kind"] == "create_member"
             and s.get("is_measure") and s.get("name") and nav.search(s.get("expression") or "")}
    changed = True
    while changed:
        more = {n for n, rs in spec["_calc_reads"].items() if n not in timed and rs & timed}
        timed |= more
        changed = bool(more)
    spec["_time_calc"] = timed
    # default members the script sets: a SCOPE on another member of a non-aggregatable attribute stays on its own cells
    spec["_script_defaults"] = [m.group(1) for s in stmts if s["kind"] == "alter_cube" for m in re.finditer(
        r"DEFAULT_MEMBER\s*=\s*(.+?)\s*(?=,\s*(?:UPDATE|DEFAULT_MEMBER)\b|$)", s["text"], re.I | re.S)]
    spec["_script_alters"] = [s["text"] for s in stmts if s["kind"] == "alter_cube"]
    spec["_script_members"] = {(calc_group_names(s["member_path"][0], s["member_path"][1])[0].lower(),
                                s["member_path"][-1].lower()) for s in stmts if s["kind"] == "create_member"
                               and not s.get("is_measure") and len(s.get("member_path", [])) >= 3}
    # cube dimension -> members the script creates on it, through any hierarchy
    spec["_created_members"] = {}
    for s in stmts:
        if s["kind"] == "create_member" and not s.get("is_measure") and len(s.get("member_path", [])) >= 2:
            spec["_created_members"].setdefault(s["member_path"][0].lower(), []).append(
                (s["member_path"][-1], s.get("expression") or ""))
    spec["_set_mdx"] = script_sets(stmts)
    spec["_calc_mdx"] = {model.get(s["name"].lower(), s["name"]): s.get("expression") or "" for s in stmts
                         if s["kind"] == "create_member" and s.get("is_measure") and s.get("name")}
    spec["_text_measures"] = set()
    for s in stmts:  # calculated measures whose every result is a text literal (CASE / IIF labels)
        if s["kind"] == "create_member" and s.get("is_measure") and s.get("name"):
            try:
                node = parse(s.get("expression") or "")
            except Unsupported:
                continue
            res = ([r for c, r in node.a[1]] + [node.a[2]]) if node.t == "case" else \
                node.a[1][1:] if node.t == "call" and node.a[0] == "IIF" and len(node.a[1]) == 3 else []
            if res and all(r is not None and r.t == "str" for r in res):
                spec["_text_measures"].add(model.get(s["name"].lower(), s["name"]))
    value_blocks = [b for b in scope_blocks(stmts) if b.get("kind") == "scope_block" and assigns_values(spec, b)]
    loose = [s for s in scope_blocks(stmts) if assigns_cells(s)]
    loose_freezes = [s for s in scope_blocks(stmts) if s.get("kind") == "freeze"]
    planned = mdx_scope.plan(spec, value_blocks, loose, loose_freezes, stmts)
    planned["calc_reads"] = spec["_calc_reads"]            # for the KPIs, which map_cube translates later
    for item in scope_blocks(stmts):
        if item.get("kind") == "scope_block":
            r = planned["results"].get(item["index"]) or map_scope_block(spec, item)
            r["statements"] = [item["index"]] + [c["index"] for c in flatten(item)]
        else:
            k = item["kind"]
            if k == "calculate":
                r = result("CALCULATE", f"statement #{item['index']}", LEVEL_A, "dropped", "none",
                           original=item["text"], notes=["Default aggregation pass; Tabular measures aggregate "
                                                         "by themselves."])
            elif k == "create_member":
                r = map_calculated_member(spec, item, scoped_text)
                mname = item.get("name") if item.get("is_measure") else None
                held = planned["stale_calc"].get((spec["measures"].get(mname) or {}).get("name") or mname)
                if held:    # MD shows the frozen or the assigned value, the formula another one
                    r |= {"class": LEVEL_C, "status": "manual", "reason": held, "stale_freeze": held,
                          "name": mname, "dax": None, "patterns": []}
            elif k == "create_set":
                r = map_named_set(spec, item)
            elif k == "alter_cube":
                r = result("ALTER CUBE", f"statement #{item['index']}", LEVEL_B, "generator", "measure guards",
                           original=item["text"],
                           notes=["Default member: handled by the generator (IF(ISFILTERED(dim), <m>, "
                                  "CALCULATE(<m>, <default member filter>)) in related measures). Tabular has no "
                                  "default member."])
            elif k == "freeze":
                r = planned["freezes"].get(item["index"]) or result(
                    "FREEZE", f"statement #{item['index']}", LEVEL_C, "manual", "ETL or redesign",
                    original=item["text"], reason="FREEZE pins values between script passes")
            elif k == "create_kpi":
                r = result("CREATE KPI", f"statement #{item['index']}", LEVEL_C, "manual", "kpi",
                           original=item["text"], reason="KPI defined in the script; map it like cube KPIs")
            else:
                r = map_assignment(spec, item) | planned["loose"].get(item["index"], {})
        r["index"] = item["index"]
        doubts = {mdx.statement_label(s): planned["doubts"][s["index"]]
                  for s in ([item] if item.get("kind") != "scope_block" else flatten(item)) if planned["doubts"].get(s.get("index"))}
        if doubts:
            r["doubts"] = doubts        # read by apply_mdx_map.mark_assigned()
        results.append(r)
    if any(planned[k] for k in ("steps", "groups", "groups_refused")):
        results.append(result("SCOPE steps", "MDX script assignments", LEVEL_B, "internal", "measure steps",
                              notes=[]) | {"plan": planned, "index": None})
    return results


CELL_PROPERTY = re.compile(r"(FORMAT_STRING|LANGUAGE|BACK_COLOR|FORE_COLOR|FONT_\w+|NON_EMPTY_BEHAVIOR)\s*\(", re.I)


masked = mdx.masked


THIS_IN_EXPRESSION = ("the right side names THIS: MD gives an error in those cells (\"The THIS statement cannot be used in an "
                      "expression\"), for a stored measure also in every total above them, so there is no value to reproduce; if the value "
                      "before the assignment is meant, write [Measures].CurrentMember or the measure itself")


def names_this(expr):
    """The keyword THIS in an expression, not in a string, a bracketed name or after a dot. MD accepts the script, but
    a cell that evaluates it is an error (measured, tools/freeze_probe.py variants tr-*, docs/this-right-side.md)."""
    return bool(re.search(r"(?<![\w.&])THIS\b", masked(mdx.strip_comments(expr or "")), re.I))


def assigns_this(text):
    """An assignment (also in IF ... THEN) whose right side names THIS."""
    body = assignment_body(text)
    i = top_equals(body)
    return i >= 0 and names_this(body[i + 1:])


def then_offset(text):
    """Where the assignment of IF ... THEN ... END IF starts (a CASE in the condition has its own THEN), 0 without IF."""
    t = masked(text)
    if not re.match(r"\s*IF\b", t, re.I):
        return 0
    depth = 0
    for w in re.finditer(r"\b(CASE|END|THEN)\b", t, re.I):
        word = w.group(1).upper()
        if word == "THEN" and depth == 0:
            return w.end()
        depth += {"CASE": 1, "END": -1}.get(word, 0)
    return 0


def assignment_body(text):
    """The assignment of a statement: what follows THEN in IF ... THEN ... END IF, else the statement."""
    return re.sub(r"\s+END\s+IF\s*$", "", text[then_offset(text):], flags=re.I).strip()


def top_equals(body):
    """Position of the = of an assignment (outside brackets, not part of <= or >=), -1 without one."""
    t, depth = masked(body), 0
    for i, c in enumerate(t):
        depth += {"(": 1, "{": 1, ")": -1, "}": -1}.get(c, 0)
        if c == "=" and depth == 0 and t[i - 1:i] not in ("<", ">"):
            return i
    return -1


def holds_branches(text):
    """IF with an ELSE, or with another IF as its THEN: its assignments are in mdx.branches(), not in assignment_body()."""
    found = mdx.branches(text)
    return len(found) > 1 or found != [text] and bool(re.match(r"\s*IF\b", assignment_body(text), re.I))


def assignment_left(text):
    """Left side of the assignment of a statement; of IF ... THEN ... ELSE ... those of the branches that write cells, joined to
    a text that is no subcube: each of them says where cells change."""
    if holds_branches(text):
        return " ELSE ".join(assignment_left(b) for b in writing_branches(text) or mdx.branches(text))
    body = assignment_body(text)
    i = top_equals(body)
    return body[:i] if i >= 0 else body


def assignment_target(text):
    """What says where a statement assigns: its IF condition with the left side, or the subcube of a cell calculation."""
    cells = mdx.cell_calculation_target(text) if mdx.CELL_CALCULATION.match(text) else None
    return cells if cells is not None else text[:then_offset(text)] + " " + assignment_left(text)


def writing_branches(text):
    """The branches of IF ... THEN ... ELSE ... END IF that change cell values; one that sets a property (Format_String) does not."""
    return [b for b in mdx.branches(text) if assigns_cells({"kind": "assignment", "text": b})]


def assigns_cells(s):
    """A statement that changes cell values, however it is written: a path, tuple, set, * (every cell), set function (Descendants,
    Leaves, Root) or THIS on the left of =. A property on the left (Format_String, Visible, Caption) changes no number."""
    if s.get("kind") == "create_cell_calculation":
        return True
    if s.get("kind") not in ("assignment", "other"):
        return False
    if holds_branches(s["text"]):
        return bool(writing_branches(s["text"]))
    body = assignment_body(s["text"])
    i = top_equals(body)
    return i >= 0 and not mdx.assigns_property(body) and \
        bool(re.match(r"(THIS\b|[(\[{*]|[A-Za-z_]\w*\s*(?:[.(]|$))", masked(body[:i]), re.I))


def script_sets(stmts):
    return {s["name"].lower(): s["text"] for s in stmts if s["kind"] == "create_set" and s.get("name")}


def with_sets(spec, text):
    """Lower-cased text followed by the MDX of the named sets it reaches (a set may name another set)."""
    text, todo = text.lower(), dict(spec.get("_set_mdx") or {})
    while True:
        hit = [k for k in todo if names_identifier(text, k)]
        if not hit:
            return text
        text += " " + " ".join(todo.pop(k).lower() for k in hit)


def names_identifier(text, name):
    """`name` (lower-case) occurs in lower-case MDX text in brackets, or bare when it can be written without them."""
    if f"[{name}]" in text:
        return True
    return " " not in name and bool(re.search(r"(?<![\w&])" + re.escape(name) + r"(?!\w)",
                                              re.sub(r"\[[^\]]*\]", " ", text)))


def mentioned_utility(spec, text):
    """Utility dimensions an MDX fragment names, also through named sets. Decided on the text: a false hit only leaves
    the dimension unconverted."""
    text = with_sets(spec, text or "")
    return {d for d in spec.get("utility") or {} if names_identifier(text, d.lower())}


def key_text(key):
    """Member key as compared across script texts: no case, numbers without leading zeros."""
    key = str(key).lower()
    return str(int(key)) if key.isdecimal() else key


def reads_refused(spec, text, refused):
    """First utility dimension of `refused` ({dimension: key_text() of members, None = any cell}) whose refused cells
    the text may read, else None. A reader that names the dimension only through other members of its key attribute
    stays clear; anything else (a caption, another attribute, CurrentMember) may land on those cells: a false hit only
    keeps the reader unconverted."""
    text = with_sets(spec, text or "")
    for dname in sorted(refused):
        if not names_identifier(text, dname.lower()):
            continue
        attr = ((spec.get("utility") or {}).get(dname) or {}).get("attribute", "")
        rx = r"\[" + re.escape(dname.lower()) + r"\]\.\[" + re.escape(attr.lower()) + r"\]\.&\[([^\]]*)\]"
        if refused[dname] is None or {key_text(k) for k in re.findall(rx, text)} & set(refused[dname]) or \
                names_identifier(re.sub(rx, " ", text), dname.lower()):
            return dname
    return None


def assigns_values(spec, blk):
    """SCOPE block with value assignments (THIS = or any other target), FREEZE, a utility-dimension member anywhere in
    it, or a subcube or assignment target that names a utility dimension in any other way (-> mdx_scope). The right side
    of a cell property outside those cases only reads the dimension."""
    texts = [c["scope"]["text"] if c.get("kind") == "scope_block" else c["text"] for c in flatten(blk)]
    texts.append(blk["scope"]["text"])
    if any(re.match(r"(THIS\s*=|FREEZE\b)", t.strip(), re.I) for t in texts):
        return True
    if any(assigns_cells(c) for c in flatten(blk)):
        return True
    for dname, u in (spec.get("utility") or {}).items():
        rx = r"\[" + re.escape(dname) + r"\]\.\[" + re.escape(u["attribute"]) + r"\]\.&\["
        if any(re.search(rx, t, re.I) for t in texts):
            return True
    heads = [blk["scope"]["text"]] + [c["scope"]["text"] for c in flatten(blk) if c.get("kind") == "scope_block"]
    targets = [c["text"].split("=", 1)[0] for c in flatten(blk) if c.get("kind") != "scope_block"]
    return any(mentioned_utility(spec, t) for t in heads + targets)


def map_cube(spec, cube, positions=None):
    """Map every MDX script object and KPI. `positions` (dict) receives the position columns
    {(table, column): DAX} that the generated DAX references (the apply step adds them to the model)."""
    spec = dict(spec)
    spec["_positions"] = positions if positions is not None else {}
    spec["_cube"] = cube.get("name")
    results = map_script(spec, cube.get("mdx_script"))
    planned = next((r["plan"] for r in results if r["kind"] == "SCOPE steps"), {})
    spec["_uneven"], spec["_calc_reads"] = planned.get("uneven"), planned.get("calc_reads")
    spec["_assigned"] = planned.get("assigned")
    stmts = mdx.parse_script(cube.get("mdx_script") or "")
    spec["_script_writes"] = script_writes(stmts, spec.get("measures") or {}, spec.get("_cube"))       # read by goal_shape()
    spec["_flags"] = set_flags(spec, stmts)
    spec = register_calc_items(spec, stmts)
    for k in cube.get("kpis", []):
        r = map_kpi(spec, k)
        r["index"] = None
        results.append(r)
    script_dependencies(spec, results)
    return results


def measure_names_in(text, known):
    """Measures an MDX text reads: [Measures].[X], Measures.[X], Measures.X and a bare [X] that names a measure
    (not part of a member path). `known` maps lower-case names to anything; returns the lower-case names found."""
    text = mdx.strip_comments(text or "")
    out = set()
    for a, b in re.findall(r"\bMeasures\s*\]?\s*\.\s*(?:\[((?:[^\]]|\]\])+)\]|([A-Za-z_]\w*))", text, re.I):
        n = (a or b).replace("]]", "]").lower()
        if n in known:
            out.add(n)
    for mm in re.finditer(r"(?<![.\]&\w])\[((?:[^\]]|\]\])+)\](?!\s*\.)", text):
        n = mm.group(1).replace("]]", "]").lower()
        if n in known and n != "measures":
            out.add(n)
    return out


def script_dependencies(spec, results):
    """Reads / writes of every script object, in script order, and the dependency rule: an object that reads a
    measure which is not converted (class C, or every assignment of it refused) cannot give the cube's numbers
    either - it becomes class C, status `blocked`, with the chain in the reason (repeated until nothing changes)."""
    known = {k.lower(): k for k in spec.get("measures", {})}
    plan = next((r["plan"] for r in results if r["kind"] == "SCOPE steps"), {"steps": {}})
    by_model = {v.get("name"): k for k, v in spec.get("measures", {}).items()}
    for r in results:
        text = r.get("original") or ""
        reads = {known[m] for m in measure_names_in(text, known)}
        writes = set()
        if r["kind"] == "calculated member" and r["object"].lower().startswith("[measures]."):
            writes.add(r["object"][len("[Measures].["):-1])
        # only value assignments write (a FORMAT_STRING / BACK_COLOR scope does not change numbers)
        if r["kind"] == "FREEZE":   # a converted FREEZE pins cells of the measures whose steps carry it
            writes |= {by_model.get(n, n) for n in r.get("pinned", ())}
        if r["kind"] == "SCOPE" and re.search(r"\bTHIS\s*=|\bFREEZE\b", text, re.I):
            writes |= {by_model.get(n, n) for n, c in plan["steps"].items()
                       if any(s["top"] == r.get("index") for s in c["steps"])}
            for sc in re.findall(r"SCOPE\s*\(([^;]*)\)", text, re.I):
                writes |= {known[m] for m in measure_names_in(sc, known)}
        writes |= {by_model.get(n, n) for n in r.get("refused_writes", ())}
        r["writes"] = sorted(writes)
        r["reads"] = sorted(reads - writes)
    # missing: calculated measures without DAX (placeholders); partial: stored measures whose script assignments
    # are (partly) refused - they still have their stored values, wrong only in the assigned cells
    missing, partial = set(), set()
    for r in results:
        if r["class"] == "C" and r["status"] in ("manual", "placeholder", "blocked"):
            for w in r["writes"]:
                (partial if (spec["measures"].get(w) or {}).get("group") else missing).add(w)
    # refused statements on a utility dimension name no measure: their cells are known from the plan, and whatever
    # reads those cells or a measure they may assign has no right number anywhere the reader looks
    refused = {}
    for r in results:
        for d, keys in (r.get("refused_dims") or {}).items():
            refused[d] = None if keys is None or refused.get(d, ()) is None else set(refused.get(d, ())) | set(keys)
    missing |= {by_model.get(n, n) for r in results for n in r.get("refused_measures", ())}

    def block(r, reason):
        """The object gives no right number: what it writes is not converted, and an item of a calculation group fails
        the group, as a refused statement on one of its members does (no group: the members stay empty in the model)."""
        r["class"], r["status"], r["reason"] = LEVEL_C, "blocked", reason
        for w in r["writes"]:
            (partial if (spec["measures"].get(w) or {}).get("group") else missing).add(w)
        for g in [g for g in plan.get("groups", []) if any(r.get("index") in it["tops"] for it in g["items"])]:
            if g not in plan["groups"]:
                continue  # the recursion below already failed it
            plan["groups"].remove(g)
            plan.setdefault("groups_refused", {})[g["dimension"]] = f"[{g['dimension']}] is not converted: {reason}"
            default = key_text(spec["utility"][g["dimension"]]["default"])
            keys = {key_text(it["key"]) for it in g["items"] if it["assigned"]} - {default}
            if refused.get(g["dimension"], ()) is not None:
                refused[g["dimension"]] = set(refused.get(g["dimension"], ())) | keys
            tops = {t for it in g["items"] for t in it["tops"]}
            for other in results:
                if other.get("index") in tops and other["kind"] == "SCOPE" and other["class"] != "C":
                    block(other, f"[{g['dimension']}] is not converted: {reason}")

    changed = True
    while changed:
        changed = False
        for r in results:
            if r["class"] == "C" or r["kind"] not in ("calculated member", "calculated member (non-measure)",
                                                       "SCOPE", "FREEZE", "KPI"):
                continue
            cells = reads_refused(spec, r.get("original"), refused)
            if cells:
                block(r, f"may read cells of [{cells}] that a refused SCOPE assigns")
                changed = True
                continue
            touched = set(r["reads"]) | (set(r["writes"]) if r["kind"] in ("SCOPE", "FREEZE") else set())
            hit = sorted(touched & missing)
            if hit or r["kind"] in ("SCOPE", "FREEZE") and touched & partial & set(r["writes"]):
                hit = hit or sorted(touched & partial & set(r["writes"]))
                block(r, "depends on " + ", ".join(f"[{h}]" for h in hit) + ", which is not converted")
                changed = True
                continue
            soft = sorted(touched & partial - set(r["writes"]))
            note = ("Reads " + ", ".join(f"[{h}]" for h in soft) + ", whose MDX script assignments are not "
                    "(fully) converted: the numbers differ wherever those assignments apply.")
            if soft and note not in r["notes"]:
                r["notes"].append(note)
    for md in sorted(missing | partial):  # no measure steps for a measure whose script logic is not fully converted
        name = (spec["measures"].get(md) or {}).get("name") or md
        lost = {s["top"] for s in (plan["steps"].pop(name, None) or {"steps": ()})["steps"]}
        for r in results:
            if r["kind"] == "SCOPE" and r.get("index") in lost:
                r.setdefault("doubts", {}).setdefault(r["object"], []).append(name)


# ---------------------------------------------------------------- spec from the md2tab generator


def spec_from_generator(gen, fiscal_year_end=None, time_shift=None, current_member=None):
    ir, cube = gen.ir, gen.cube
    spec = {"measures": {}, "dimensions": {}, "date": None, "kpis": {}, "time_shift": time_shift or "dateadd",
            "current_member": current_member or "slicer"}
    for mdname, (t, m) in gen.measure_by_mdname.items():
        agg = None
        for g in cube["measure_groups"]:
            for mm in g["measures"]:
                if mm["name"] == mdname:
                    agg = mm["aggregate_function"]
        g = next((g for g in cube["measure_groups"] for mm in g["measures"] if mm["name"] == mdname), None)
        dims = sorted(gen.cube_dims[md["cube_dimension"]]["name"] for md in (g or {}).get("dimensions", [])
                      if md["cube_dimension"] in gen.cube_dims)
        spec["measures"][mdname] = {"name": m.name, "aggregate": agg, "table": t.name, "format": m.format,
                                    "group": g["name"] if g else None, "dimensions": dims}
        if re.search(r"(ISFILTERED|ISCROSSFILTERED|ISINSCOPE|HASONEVALUE|SELECTEDVALUE)\('[^']*'\[", m.expr or ""):
            spec["measures"][mdname]["tests_filters"] = True
    for s in mdx.parse_script(cube.get("mdx_script") or ""):
        if s["kind"] == "create_member" and s.get("is_measure") and s["name"] not in spec["measures"]:
            spec["measures"][s["name"]] = {"name": gen.model_measure_names.get(s["name"]), "aggregate": None}
    for cd in gen.cube_dims.values():
        dim = ir["dimensions"].get(cd["dimension_id"])
        t = gen.dim_tables.get(cd["dimension_id"])
        if dim is None or t is None:
            continue
        cols = gen.dim_attr_cols[dim["id"]]
        keycols = gen.dim_attr_keycols[dim["id"]]
        # attribute relationships: child attribute -> related (parent) attributes
        rel = {a["id"]: [r["attribute"] for r in a.get("relationships", [])] for a in dim["attributes"]}
        copy = gen.date_copies.get(dim["id"])
        date_key = next((a["id"] for a in dim["attributes"] if a["usage"] == "Key"), None)
        above = {}
        for aid in rel:
            seen, stack = set(), list(rel[aid])
            while stack:
                x = stack.pop()
                if x not in seen:
                    seen.add(x)
                    stack += rel.get(x, [])
            above[aid] = seen
        attrs = {}
        for a in dim["attributes"]:
            col = cols.get(a["id"])
            if col is None:
                continue
            kc = keycols.get(a["id"]) or col
            def with_keys(ids):
                out = []
                for x in ids:
                    vis = cols.get(x)
                    out += [c for c in (vis, keycols.get(x), t.columns[vis].sort_by if vis else None) if c]
                    out += [copy] if copy and x == date_key else []     # cleared like the key it repeats
                return list(dict.fromkeys(out))
            below = with_keys(b for b, ab in above.items() if a["id"] in ab)
            ab = with_keys(above[a["id"]])
            vc = next((c for c in t.columns if c == f"{col} ValueColumn" and c != copy), None)
            info = {"table": t.name, "column": col, "key_column": kc, "value_column": vc,
                    "sort_column": t.columns[col].sort_by
                    if t.columns[col].sort_by and t.columns[t.columns[col].sort_by].datatype in ("int64", "double", "decimal")
                    else None,
                    "key_numeric": t.columns[kc].datatype in ("int64", "double", "decimal"),
                    "name_numeric": t.columns[col].datatype in ("int64", "double", "decimal"),
                    "discretized": bool(a.get("discretization_method") and a["discretization_method"] != "None"),
                    "usage": a["usage"], "type": a["type"], "below": below, "order_by": a.get("order_by"),
                    "overwrite": sorted(set(below + ab) - {col, kc}),
                    "is_aggregatable": a.get("is_aggregatable", True),
                    "default_key": (re.search(r"&\[([^\]]+)\]\s*$", a.get("default_member") or "") or
                                    [None, None])[1]}
            if t.columns[col].sort_by and not info["sort_column"]:
                info["other_sort"] = t.columns[col].sort_by    # a date or a text: no order for navigation, still cleared
            if copy and a["id"] == date_key:
                info["copy"] = copy
            hidden = [c for rt, lc, rc, _ in gen.ragged_copies if rt is t and rc.name == col for c in (lc.name, lc.sort_by) if c]
            if hidden:      # level columns of ragged hierarchies
                info["level_columns"] = hidden
            if cd["name"] in getattr(gen, "utility", {}) and a["usage"] == "Key":
                info["utility"] = cd["name"]
            if a["usage"] == "Parent":
                info["path_column"] = next((c for c in t.columns if c == f"{a['name']} Path"), None)
            attrs[a["name"]] = info
        hiers = {}
        for h in dim["hierarchies"]:
            levels = []
            for lv in h["levels"]:
                src = next((x for x in dim["attributes"] if x["id"] == lv["source_attribute"]), None)
                if src is not None:
                    levels.append({"name": lv["name"], "attribute": src["name"]})
            hiers[h["name"]] = {"levels": levels}
            if h.get("all_member_name"):
                hiers[h["name"]]["all_member"] = h["all_member_name"]
        key_attr = next((a for a in dim["attributes"] if a["usage"] == "Key"), None)
        for a in dim["attributes"]:
            path = next((c for c in t.columns if c == f"{a['name']} Path"), None)
            if a["usage"] != "Parent" or key_attr is None or path is None or (t.name, a["name"]) not in gen.pc_columns:
                continue
            kc = keycols.get(key_attr["id"]) or cols.get(key_attr["id"])
            name = cols.get(key_attr["id"])       # its sort column is final only now (ordered by key or by attribute)
            value = next((c for c in t.columns if c == f"{name} ValueColumn"), None)
            attrs[a["name"]] = {"table": t.name, "column": cols.get(key_attr["id"]), "key_column": kc,
                                "value_column": None, "usage": "Parent", "type": a["type"], "below": [],
                                "overwrite": "table", "path_column": path,
                                # MD: its All member drops the member and the key, the other attributes stay (measured)
                                "member_columns": [c for c in dict.fromkeys([name, kc, t.columns[name].sort_by, value,
                                                                              *gen.pc_columns[(t.name, a["name"])]]) if c],
                                "is_aggregatable": a.get("is_aggregatable", True),
                                "key_numeric": t.columns[kc].datatype in ("int64", "double", "decimal")}
            hiers[a["name"]] = {"levels": [{"name": a["name"], "attribute": a["name"]}], "parent_child": True,
                                "attribute": a["name"]}
        u = getattr(gen, "utility", {}).get(cd["name"])
        if u:
            key_attr = next(a for a in dim["attributes"] if a["usage"] == "Key")
            members = u.get("members") or {}
            spec.setdefault("utility", {})[cd["name"]] = dict(u, table=t.name, column=cols[key_attr["id"]],
                                                             members=members)
            spec.setdefault("calc_items", {})[f"{cd['name']}|{key_attr['name']}".lower()] = {
                "table": t.name, "column": cols[key_attr["id"]], "items": list(members.values())}
        spec["dimensions"][cd["name"]] = {"tables": [t.name], "attributes": attrs, "hierarchies": hiers,
                                          "inactive_role": cd["name"] != t.name and any(
                                              c["name"] == t.name for c in gen.cube_dims.values())}
        if dim.get("all_member_name"):
            spec["dimensions"][cd["name"]]["all_member"] = dim["all_member_name"]
        key0 = next((a for a in dim["attributes"] if a["usage"] == "Key"), None)
        key_is_date = key0 is not None and any(
            cand in t.columns and t.columns[cand].datatype == "dateTime"
            for cand in (f"{cols.get(key0['id'])} ValueColumn", keycols.get(key0["id"]), cols.get(key0["id"])))
        shared = sum(1 for c in gen.cube_dims.values() if gen.dim_tables.get(c["dimension_id"]) is t) > 1
        if dim["type"] == "Time" or shared:
            # a role of a dimension table shared by several cube dimensions (role-playing), date table or not: a
            # filter on the shared table reaches a measure only through that role's active relationship.
            # `column` = the date column when the dimension is a Time dimension (time navigation needs it)
            key = next((a for a in dim["attributes"] if a["usage"] == "Key"), None)
            dcol = None
            if key is not None and dim["type"] == "Time":
                c = cols.get(key["id"])
                for cand in (copy or f"{c} ValueColumn", keycols.get(key["id"]), c):
                    if cand in t.columns and t.columns[cand].datatype == "dateTime":
                        dcol = cand
                        break
            spec.setdefault("date_roles", {})[cd["name"]] = {
                "table": t.name, "column": dcol, "fiscal_year_end": fiscal_year_end, "id": cd["id"],
                "date": dim["type"] == "Time" or key_is_date}
        if dim["type"] == "Time" and spec["date"] is None and cd["name"] == dim["name"]:
            key = next((a for a in dim["attributes"] if a["usage"] == "Key"), None)
            dcol = None
            if key is not None:
                c = cols.get(key["id"])
                for cand in (copy or f"{c} ValueColumn", keycols.get(key["id"]), c):
                    if cand in t.columns and t.columns[cand].datatype == "dateTime":
                        dcol = cand
                        break
            spec["date_column_names"] = {t.name: sorted(t.names.used)}
            spec["date"] = {"dimension": cd["name"], "table": t.name, "column": dcol,
                            "fiscal_year_end": fiscal_year_end}
    # active relationships (fact table, cube dimension): a date filter reaches a measure only through these
    spec["active_rel"] = sorted({f"{r.from_table.lower()}|{(r.origin or '').lower()}" for r in gen.relationships if r.active})
    # many-to-one between dimension tables (snowflake, reference dimension): the one side filters the many side
    one_side = sorted({(r.from_table, r.to_table) for r in gen.relationships if r.active and not r.many_to_many})
    if one_side:
        spec["table_rels"] = [list(x) for x in one_side]
    # MDX may address a cube dimension by its ID when the name was changed later (WWI: ID Date, name Transaction Date)
    names = {k.lower() for k in spec["dimensions"]}
    spec["dim_alias"] = {}
    for cd in gen.cube_dims.values():
        key = (cd.get("id") or "").lower()
        if key and key not in names and cd["name"] in spec["dimensions"]:
            spec["dim_alias"][key] = cd["name"]
            names.add(key)
    # database dimension IDs that no cube dimension answers to (several roles of one dimension, none named like it)
    dim_ids = {}
    for cd in gen.cube_dims.values():
        db_dim = gen.ir["dimensions"].get(cd.get("dimension_id")) or {}
        key = (db_dim.get("copy_of") or cd.get("dimension_id") or "").lower()   # copy_of: --role-playing copy
        if key and key not in names and cd["name"] in spec["dimensions"]:
            dim_ids.setdefault(key, []).append(cd["name"])
    if dim_ids:   # only when present: the spec fixtures of the older cubes stay as they are
        spec["dim_ids"] = dim_ids
    return spec
