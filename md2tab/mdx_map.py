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
import re

import mdx

LEVEL_A, LEVEL_B, LEVEL_C = "A", "B", "C"
CURRENT_MEASURE = "[__md2tab_current_measure__]"  # placeholder in custom member formulas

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


def name_lit(attr, name):
    """Literal for a member name compared with the attribute's visible column."""
    if attr.get("discretized"):
        raise Unsupported(f"member name '{name}' of a discretized attribute (bucket names exist only in MD)")
    if attr.get("name_numeric"):
        if not re.fullmatch(r"-?\d+(\.\d+)?", name):
            raise Unsupported(f"member name '{name}' does not match the numeric column {attr['column']}")
        return name
    return lit(name, False)


class Ref:
    """Resolved MDX object reference."""

    def __init__(self, kind, **kw):
        self.kind = kind  # measure | dim | hier | level | member | current
        self.__dict__.update(kw)


class Coord:
    """A tuple coordinate: static filters or a level ladder (list of (condition, filters))."""

    def __init__(self, filters=None, ladder=None, gate=None):
        self.filters = filters or []
        self.ladder = ladder
        self.gate = gate  # condition under which the coordinate exists (else BLANK())


# ---------------------------------------------------------------- translator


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
        if rest[0] == ("ident", "(All)") and len(rest) <= 2:
            return Ref("all", dim=d, hier=h, hier_name=hname)
        level = None
        if rest[0][0] == "ident":
            level = next((lv for lv in h["levels"] if lv["name"].lower() == rest[0][1].lower()), None)
            if level is None and h.get("parent_child") and len(rest) > 1:
                level = {"name": rest[0][1], "attribute": h["attribute"]}  # naturalized PC level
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
        return Ref("member", dim=d, attr=attr, by=kind, value=val, pc=bool(h.get("parent_child")))

    # -- member -> filter list
    def member_filters(self, ref):
        a = ref.attr
        if ref.pc:
            if ref.by != "key":
                raise Unsupported("parent-child member by name")
            self.use("parent-child member -> PATHCONTAINS", LEVEL_B,
                     "Parent-child member = the member and all its descendants (PATHCONTAINS); unary operators "
                     "and custom rollups are not applied.")
            return [f"REMOVEFILTERS({dq(a['table'])})",
                    f"PATHCONTAINS({dc(a['table'], a['path_column'])}, {lit(ref.value, a.get('key_numeric'))})"]
        if a.get("usage") == "CalcItem":
            return [f"{dc(a['table'], a['column'])} = {lit(ref.value, False)}"]
        out = []
        ow = a.get("overwrite")
        if ow == "table" or a.get("usage") == "Key":
            out.append(f"REMOVEFILTERS({dq(a['table'])})")
        else:
            own = [a["column"], a["key_column"], a.get("sort_column")]
            cols = [c for c in dict.fromkeys(own + list(ow or [])) if c]
            out.append("REMOVEFILTERS(" + ", ".join(dc(a["table"], c) for c in cols) + ")")
        self.use("attribute overwrite -> REMOVEFILTERS of the attribute and related attributes", LEVEL_A)
        if ref.by == "key":
            out.append(f"{dc(a['table'], a['key_column'])} = {lit(ref.value, a.get('key_numeric'))}")
        else:
            out.append(f"{dc(a['table'], a['column'])} = {name_lit(a, ref.value)}")
            self.use("member by name -> name column filter", LEVEL_A,
                     "Member referenced by name: DAX filters every row with that name; MDX resolves the first "
                     "member with that name. Equal when names are unique.")
        return out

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
                     "CurrentMember also follows the WHERE clause).")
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

    def level_cond(self, a):
        """The level of attribute a is the current member's level (see ladder_conditions)."""
        col = dc(a["table"], a["column"])
        if self.grouping_only():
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
        return self.hoist(f"(ISINSCOPE({col}) || ({filtered} && HASONEVALUE({col})))",
                          "At" + re.sub(r"\W", "", a["column"].title()))

    def coord(self, node):
        """Translate a tuple member component to a Coord."""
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
            r = self.resolve(node.a[0])
            if r.kind == "member":
                return Coord(self.member_filters(r))
            if r.kind == "hier":
                return Coord()  # implicit CurrentMember = identity
            if r.kind == "all":
                return Coord([self.all_filter(Ref("hier", dim=r.dim, hier=r.hier, hier_name=r.hier_name))])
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

    def all_filter(self, hier):
        """All member of one hierarchy: remove filters of its levels and of the attributes below them."""
        if hier.hier.get("parent_child"):
            a = _ci(hier.dim["attributes"], hier.hier["attribute"])
            return f"REMOVEFILTERS({dq(a['table'])})"
        cols = []
        table = None
        for lv, a in self.level_columns(hier):
            table = a["table"]
            cols += [c for c in (a["column"], a["key_column"], a.get("sort_column")) if c] + list(a.get("below") or [])
        self.use("All member -> REMOVEFILTERS of the hierarchy", LEVEL_A)
        return "REMOVEFILTERS(" + ", ".join(dc(table, c) for c in dict.fromkeys(cols)) + ")"

    def parent_coord(self, hier):
        levels = self.level_columns(hier)
        ladder = []
        for cond, i, a in self.ladder_conditions(hier):
            # parent = (i == 0) the All member of this hierarchy, else the member of level i-1
            pa = levels[i - 1][1] if i else None
            cols = []
            for lv, la in levels[i:]:
                cols += [la["column"], la["key_column"], la.get("sort_column")] + (la.get("below") or [])
            cols = [c for c in cols if c]
            if pa:
                cols += pa.get("below") or []
            cols = [dc(a["table"], c) for c in dict.fromkeys(cols) if not pa or c != pa["column"]]
            filters = ["REMOVEFILTERS(" + ", ".join(cols) + ")"]
            if pa:
                filters.append(f"VALUES({dc(pa['table'], pa['column'])})")
            ladder.append((cond, filters))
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
            ladder.append((cond, [f"DATEADD({date}, {n * mult}, {unit})"]))
        self.use("PrevMember/Lag on time -> DATEADD per level", LEVEL_B,
                 "MDX PrevMember/Lag is positional (previous member of the level); DATEADD shifts dates. Equal for "
                 "complete calendar periods; differs for partial periods at the edges of the date table, for "
                 "levels that are not whole months/quarters/years, and when members are missing.")
        return Coord(ladder=ladder)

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

    def overwrite_filter(self, a, extra=()):
        """REMOVEFILTERS for a tuple that sets a member of attribute a (own, key, sort and related columns)."""
        if a.get("usage") == "Key":
            return f"REMOVEFILTERS({dq(a['table'])})"
        cols = [a["column"], a["key_column"], a.get("sort_column")] + list(a.get("below") or [])
        if isinstance(a.get("overwrite"), list):
            cols += a["overwrite"]
        refs = [dc(a["table"], c) for c in dict.fromkeys(cols) if c] + list(extra)
        return "REMOVEFILTERS(" + ", ".join(dict.fromkeys(refs)) + ")"

    def position_shift(self, hier, n):
        """PrevMember / NextMember / Lag / Lead: the member n positions away on the same level, in hierarchy
        order, across parent boundaries (MDX semantics). Lag(0) is the member itself."""
        if n == 0:
            return Coord()
        levels = self.level_columns(hier)
        ladder = []
        for cond, k, a in self.ladder_conditions(hier):
            P = self.position_col(hier, levels, k)
            target = (f"VAR c = SELECTEDVALUE({P})\n"
                      f"VAR t = c + ({n})\n"
                      f"RETURN IF(NOT ISBLANK(c) && t >= 1 && t <= MAXX(ALL({P}), {P}), t)")
            tgt = "\n    ".join(target.splitlines())
            ladder.append((cond, [self.overwrite_filter(a, [P]), f"TREATAS({{\n    {tgt}}}, {P})"]))
        self.use("PrevMember/Lag -> member n positions away in hierarchy order", LEVEL_B,
                 "PrevMember/Lag/NextMember take the member n positions away on the same level in hierarchy order "
                 "(position column per level: ancestors' order, then the level's own OrderBy, key as tie-breaker), "
                 "across parent boundaries, like MDX. Unlike DATEADD this needs no marked date table and follows "
                 "irregular (fiscal) calendars; filters on attributes unrelated to the level stay, as in MDX.")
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
        ladder = []
        PY = self.position_col(hier, levels, idx)
        for cond, k, a in self.ladder_conditions(hier):
            if k < idx:
                continue
            Pk = self.position_col(hier, levels, k)
            if k == idx:
                members = f"VALUES({Pk})"
            else:
                members = (f"VAR cy = SELECTEDVALUE({PY})\n"
                           f"VAR ck = SELECTEDVALUE({Pk})\n"
                           f"RETURN SELECTCOLUMNS(FILTER(ALL({PY}, {Pk}),\n"
                           f"    {PY} = cy && {Pk} <= ck), \"@p\", {Pk})")
            tgt = "\n    ".join(members.splitlines())
            ladder.append((cond, [self.overwrite_filter(a, [Pk]), f"TREATAS(\n    {tgt}, {Pk})"]))
        gate = " || ".join(self.level_cond(a) for lv, a in levels[idx:])
        self.use("PeriodsToDate -> members up to the current one in hierarchy order", LEVEL_B,
                 "Period-to-date = the members of the current level from the first one under the same ancestor up "
                 "to the current member, in hierarchy order (MDX PeriodsToDate). No fiscal year end and no marked "
                 "date table needed; follows irregular fiscal calendars. Above the period level the set is empty.")
        return Coord(ladder=ladder, gate=gate)

    def parallel_position(self, hier, levels, idx, n, gate):
        """ParallelPeriod(level, n, CurrentMember) = Cousin(member, Ancestor(member, level).Lag(n)): the member
        with the same relative position under its parent at every level below the ancestor n positions back
        (children of one parent have consecutive positions)."""
        if n == 0:
            return Coord(gate=gate)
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
            tgt = "\n    ".join(lines)
            ladder.append((cond, [self.overwrite_filter(a, [P[k]]), f"TREATAS({{\n    {tgt}}}, {P[k]})"]))
        self.use("ParallelPeriod -> cousin in hierarchy order", LEVEL_B,
                 "ParallelPeriod takes the member with the same relative position at every level under the ancestor "
                 "n positions back, like MDX Cousin(member, Ancestor(member, level).Lag(n)); no marked date table "
                 "needed, follows irregular calendars. Above the ParallelPeriod level the result is empty, as in MDX "
                 "(ISINSCOPE gate).")
        return Coord(ladder=ladder, gate=gate)

    def parallel_period(self, args):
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
                 "(measured on Packt Sales).")
        return Coord([f"DATEADD({self.date_column()}, {-n * mult}, {unit})"], gate=gate)

    # -- tuples
    def tuple_value(self, items):
        measures, coords = [], []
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
            coords.append(self.coord(it))
        if len(measures) > 1:
            raise Unsupported("tuple with more than one measure")
        base = measures[0] if measures else self.current_measure()
        return self.apply_coords(base, coords)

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
        static, ladder, gates = [], None, []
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
            out = f"CALCULATE({base}, {', '.join(filters)})"
            shifts = [f for f in filters if f.startswith("DATEADD(")]
            if shifts and self.mode == "calc_item":
                # MDX: a member outside the calendar is an empty cell; DAX would evaluate the measure on an empty
                # date filter (a calculated measure can return a value there)
                out = f"IF(ISEMPTY({shifts[0]}), BLANK(), {out})"
            return out

        if ladder is None:
            out = calc(static)
        else:
            branches = ",\n    ".join(f"{cond}, {calc(static + f)}" for cond, f in ladder)
            out = f"SWITCH(TRUE(),\n    {branches},\n    BLANK())"
        if gates:
            out = f"IF({' && '.join('(' + g + ')' for g in gates)}, {out})"
        if out == base:
            return out
        return self.hoist(out)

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
                 "context, MDX ends at the current member. Equal for complete periods. A filter on the marked date "
                 "table also removes other filters on that table (e.g. Day Name), where MDX keeps unrelated "
                 "attributes. Above the period level (e.g. the grand total) MDX returns empty; a measure reproduces "
                 "it with the ISINSCOPE gate, elsewhere DATESYTD gives the period-to-date of the last period in "
                 "context. Periods follow the calendar of the date column "
                 "(and --fiscal-year-end); a cube whose period attributes disagree with the dates (irregular or "
                 "mislabelled fiscal periods) gives other numbers - use --time-shift positional there.")
        if self.mode == "measure" and not self.spec.get("_ptd_iterate"):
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
            if pidx is not None:
                self.use("period-to-date only on the period level and below", LEVEL_B,
                         "The ISINSCOPE gate needs one member of the level: a slicer with two months or two years "
                         "returns BLANK, as there is no single current member.")
                return Coord([f], gate=" || ".join(self.level_cond(a) for lv, a in levels[pidx:]))
        return f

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
        return Coord([f"{fn}({shift.filters[0]})"], gate=gate)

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
            if r.kind == "member":  # a member used as a value = (member, current measure)
                return self.tuple_value([node])
            raise Unsupported(f"{r.kind} used as a value")
        if t == "tuple":
            return self.tuple_value(node.a[0])
        if t == "un":
            op, x = node.a
            if op == "NOT":
                return f"NOT ({self.value(x)})"
            return op + self.value(x)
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
                     "(empty * 5 = 0); DAX BLANK() * 5 = BLANK(). Values agree, display of zero vs blank differs.")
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
            return f"ISBLANK({self.value(args[0])})"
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
                return a, "in", [v for v in vals if v not in minus]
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
        mm = re.fullmatch(r"\[(.+)\]", m)
        spec_m = next((v for v in self.spec["measures"].values() if mm and v["name"] == mm.group(1)), None)
        if (spec_m or {}).get("aggregate", "").lower() not in ("sum", "count"):
            raise Unsupported(f"{name}() over members of a measure that is not Sum/Count (needs iteration)")
        col = dc(a["table"], a["key_column"])
        flts = [self.overwrite_filter(a)]
        values = ", ".join(lit(v, a.get("key_numeric")) for v in vals)
        if kind == "in":
            flts.append(f"{col} IN {{{values}}}")
        elif kind == "not_in":
            flts.append(f"NOT {col} IN {{{values}}}")
        self.use("Sum over members -> CALCULATE with the attribute overwritten", LEVEL_B,
                 "Sum/Aggregate over members of one attribute = the measure with that attribute and its related "
                 "attributes set to the members (filters on them are replaced, like the MDX member overwrite). Equal "
                 "for Sum/Count measures.")
        return f"CALCULATE({m}, {', '.join(flts)})"

    def aggregate(self, name, args):
        if args and not (args[0].t == "call" and args[0].a[0] in ("YTD", "QTD", "MTD", "PERIODSTODATE")):
            return self.member_set_aggregate(name, args)
        if not args or args[0].t != "call" or args[0].a[0] not in ("YTD", "QTD", "MTD", "PERIODSTODATE"):
            raise Unsupported(f"{name}() over a set other than a period-to-date set")
        flt = self.time_set_filter(args[0])
        if len(args) > 1:
            m = self.inline(self.value(args[1]))
        else:
            m = self.current_measure()
        if name == "SUM":
            agg = None
            mm = re.fullmatch(r"\[(.+)\]", m)
            if mm:
                spec_m = next((v for v in self.spec["measures"].values() if v["name"] == mm.group(1)), None)
                agg = spec_m.get("aggregate") if spec_m else None
            if (agg or "").lower() not in ("sum", "count"):
                raise Unsupported("Sum() over a period set with a non-additive or calculated measure "
                                  "(Sum iterates members, CALCULATE re-aggregates)")
        if isinstance(flt, Coord):
            return self.inline(self.apply_coords(m, [flt]))
        if self.spec.get("_ptd_iterate"):
            return self.ptd_members(args[0], m, flt)
        return f"CALCULATE({m}, {flt})"

    def ptd_members(self, node, m, flt):
        """Aggregate(PeriodsToDate(...), m) as MD evaluates it: the sum of m over the members of the current level
        from the start of the period (each member a cell of its own level), not one filter over all their dates.
        Used inside utility-dimension calculation items, where it matters for calculated measures and for measures
        assigned at a coarser level."""
        name, args = node.a
        if name in ("YTD", "QTD", "MTD"):
            want = {"YTD": "years", "QTD": "quarters", "MTD": "months"}[name]
            hier = self.current_hier(args[0]) if args else self.default_time_hierarchy(want)
            levels = self.level_columns(hier)
            idx = next(i for i, (lv, a) in enumerate(levels) if (a.get("type") or "").lower() == want)
        else:
            lref = self.resolve(args[0].a[0])
            hier = Ref("hier", dim=lref.dim, hier=lref.hier, hier_name=lref.hier_name)
            levels = self.level_columns(hier)
            idx = next(i for i, (lv, a) in enumerate(levels) if lv is lref.level)
        # the members' cells are aggregated with each stored measure's own function (Max for a Max measure)
        aggs = {}
        if "SELECTEDMEASURE()" in m:
            for v in self.spec.get("measures", {}).values():
                fn = {"max": "MAXX", "min": "MINX"}.get((v.get("aggregate") or "").lower())
                if fn and v.get("group") and v.get("name"):
                    aggs.setdefault(fn, []).append(v["name"])
        branches = []
        for cond, k, a in self.ladder_conditions(hier):
            if k < idx:
                continue
            t, kc = a["table"], dc(a["table"], a["key_column"])

            def over(fn):
                return (f"{fn}(CALCULATETABLE(VALUES({kc}), {flt}),\n"
                        f"        VAR k = {kc}\n"
                        f"        RETURN CALCULATE({m}, REMOVEFILTERS({dq(t)}), {kc} = k))")
            if aggs:
                per = [f"ISSELECTEDMEASURE({', '.join(mref(n) for n in ns)}), {over(fn)}" for fn, ns in aggs.items()]
                branches.append(f"{cond}, SWITCH(TRUE(), " + ", ".join(per) + f", {over('SUMX')})")
            else:
                branches.append(f"{cond}, {over('SUMX')}")
        self.use("PeriodsToDate in a calculation item -> sum over the members of the current level", LEVEL_B,
                 "Inside a utility-dimension item, Aggregate(PeriodsToDate()) sums the cells of the current level's "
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
        body = self.value(parse(text))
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
    try:
        dax, tr = translate(spec, stmt["expression"], mode)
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
                          tmdl=f"column {tmdl_name(name)} = {dax}\n\tdataType: boolean")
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
                          tmdl=f"column {tmdl_name(name)} = {dax}\n\tdataType: boolean")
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
        if any(re.search(r"\[" + re.escape(m["name"]) + r"\]", expr, re.I) or re.search(r"\bTHIS\b", expr, re.I)
               for m in measures):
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


def map_script(spec, script):
    stmts = mdx.parse_script(script or "")
    spec = register_calc_items(spec, stmts)
    scoped_text = mdx.value_target_text(stmts)
    results = []
    import mdx_scope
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
    planned = mdx_scope.plan(spec, value_blocks, loose)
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
            elif k == "create_set":
                r = map_named_set(spec, item)
            elif k == "alter_cube":
                r = result("ALTER CUBE", f"statement #{item['index']}", LEVEL_B, "generator", "measure guards",
                           original=item["text"],
                           notes=["Default member: handled by the generator (IF(ISFILTERED(dim), <m>, "
                                  "CALCULATE(<m>, <default member filter>)) in related measures). Tabular has no "
                                  "default member."])
            elif k == "freeze":
                r = result("FREEZE", f"statement #{item['index']}", LEVEL_C, "manual", "ETL or redesign",
                           original=item["text"], reason="FREEZE pins values between script passes")
            elif k == "create_kpi":
                r = result("CREATE KPI", f"statement #{item['index']}", LEVEL_C, "manual", "kpi",
                           original=item["text"], reason="KPI defined in the script; map it like cube KPIs")
            else:
                r = map_assignment(spec, item) | planned["loose"].get(item["index"], {})
        r["index"] = item["index"]
        results.append(r)
    if planned["steps"] or planned["groups"]:
        results.append(result("SCOPE steps", "MDX script assignments", LEVEL_B, "internal", "measure steps",
                              notes=[]) | {"plan": planned, "index": None})
    return results


CELL_PROPERTY = re.compile(r"(FORMAT_STRING|LANGUAGE|BACK_COLOR|FORE_COLOR|FONT_\w+|NON_EMPTY_BEHAVIOR)\s*\(", re.I)


def masked(text):
    """Same length as text, the inside of strings and of bracketed names blanked: what is left is MDX syntax."""
    out, i, n = list(text), 0, len(text)
    while i < n:
        close = {'"': '"', "'": "'", "[": "]"}.get(text[i])
        if close is None:
            i += 1
            continue
        j = i + 1
        while j < n and (text[j] != close or text[j + 1:j + 2] == close):
            j += 2 if text[j] == close else 1
        out[i + 1:j] = "_" * (min(j, n) - i - 1)
        i = j + 1
    return "".join(out)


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


def assignment_left(text):
    """Left side of the assignment of a statement."""
    body = assignment_body(text)
    i = top_equals(body)
    return body[:i] if i >= 0 else body


def assignment_target(text):
    """What says where a statement assigns: its IF condition with the left side, or the subcube of a cell calculation."""
    m = re.match(r"\s*CREATE\s+CELL\s+CALCULATION\b.*?\bFOR\s+'(.*?)'\s+AS\b", text, re.I | re.S)
    return m.group(1) if m else text[:then_offset(text)] + " " + assignment_left(text)


def assigns_cells(s):
    """A statement that changes cell values, however it is written: a path, tuple, set or THIS on the left of =. A
    function on the left is a property (Format_String, Visible, Caption), which changes no number."""
    if s.get("kind") == "create_cell_calculation":
        return True
    if s.get("kind") not in ("assignment", "other"):
        return False
    body = assignment_body(s["text"])
    return top_equals(body) >= 0 and bool(re.match(r"(THIS\b|[(\[{]|[A-Za-z_]\w*\s*\.)", masked(body), re.I))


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
    results = map_script(spec, cube.get("mdx_script"))
    spec = register_calc_items(spec, mdx.parse_script(cube.get("mdx_script") or ""))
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
                                                       "SCOPE", "KPI"):
                continue
            cells = reads_refused(spec, r.get("original"), refused)
            if cells:
                block(r, f"may read cells of [{cells}] that a refused SCOPE assigns")
                changed = True
                continue
            touched = set(r["reads"]) | (set(r["writes"]) if r["kind"] == "SCOPE" else set())
            hit = sorted(touched & missing)
            if hit or r["kind"] == "SCOPE" and touched & partial & set(r["writes"]):
                hit = hit or sorted(touched & partial & set(r["writes"]))
                block(r, "depends on " + ", ".join(f"[{h}]" for h in hit) + ", which is not converted")
                changed = True
                continue
            soft = sorted(touched & partial - set(r["writes"]))
            note = ("Reads " + ", ".join(f"[{h}]" for h in soft) + ", whose MDX script assignments are not "
                    "(fully) converted: the numbers differ wherever those assignments apply.")
            if soft and note not in r["notes"]:
                r["notes"].append(note)
    for md in missing | partial:  # no measure steps for a measure whose script logic is not fully converted
        plan["steps"].pop((spec["measures"].get(md) or {}).get("name") or md, None)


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
                return list(dict.fromkeys(out))
            below = with_keys(b for b, ab in above.items() if a["id"] in ab)
            ab = with_keys(above[a["id"]])
            vc = next((c for c in t.columns if c == f"{col} ValueColumn"), None)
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
        key_attr = next((a for a in dim["attributes"] if a["usage"] == "Key"), None)
        for a in dim["attributes"]:
            path = next((c for c in t.columns if c == f"{a['name']} Path"), None)
            if a["usage"] != "Parent" or key_attr is None or path is None:
                continue
            kc = keycols.get(key_attr["id"]) or cols.get(key_attr["id"])
            attrs[a["name"]] = {"table": t.name, "column": cols.get(key_attr["id"]), "key_column": kc,
                                "value_column": None, "usage": "Parent", "type": a["type"], "below": [],
                                "overwrite": "table", "path_column": path,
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
                for cand in (f"{c} ValueColumn", keycols.get(key["id"]), c):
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
                for cand in (f"{c} ValueColumn", keycols.get(key["id"]), c):
                    if cand in t.columns and t.columns[cand].datatype == "dateTime":
                        dcol = cand
                        break
            spec["date"] = {"dimension": cd["name"], "table": t.name, "column": dcol,
                            "fiscal_year_end": fiscal_year_end}
    # active relationships (fact table, cube dimension): a date filter reaches a measure only through these
    spec["active_rel"] = sorted({f"{r.from_table.lower()}|{(r.origin or '').lower()}" for r in gen.relationships if r.active})
    # MDX may address a cube dimension by its ID when the name was changed later (WWI: ID Date, name Transaction Date)
    names = {k.lower() for k in spec["dimensions"]}
    spec["dim_alias"] = {}
    for cd in gen.cube_dims.values():
        key = (cd.get("id") or "").lower()
        if key and key not in names and cd["name"] in spec["dimensions"]:
            spec["dim_alias"][key] = cd["name"]
            names.add(key)
    return spec
