"""MDX script handling: statement splitting, classification, CREATE MEMBER parsing and a
deterministic translator for the simple subset of MDX expressions (arithmetic over measures,
IIF / IsEmpty guards, tuples with key-member slicers).

Anything outside the subset raises Unsupported; the caller emits a placeholder measure and a
work item for an agent (class B) or a human (class C).
"""
import re

# ---------------------------------------------------------------- lexing


class Unsupported(Exception):
    def __init__(self, reason, functions=None):
        super().__init__(reason)
        self.reason = reason
        self.functions = sorted(set(functions or []))


def strip_comments(src):
    out, i, n = [], 0, len(src)
    while i < n:
        c = src[i]
        if c in "\"'":
            j = i + 1
            while j < n:
                if src[j] == c:
                    if j + 1 < n and src[j + 1] == c:
                        j += 2
                        continue
                    break
                j += 1
            out.append(src[i:j + 1])
            i = j + 1
        elif c == "[":
            j = i + 1
            while j < n:
                if src[j] == "]":
                    if j + 1 < n and src[j + 1] == "]":
                        j += 2
                        continue
                    break
                j += 1
            out.append(src[i:j + 1])
            i = j + 1
        elif src.startswith("--", i) or src.startswith("//", i):
            j = src.find("\n", i)
            i = n if j < 0 else j
        elif src.startswith("/*", i):
            j = src.find("*/", i + 2)
            i = n if j < 0 else j + 2
            out.append(" ")
        else:
            out.append(c)
            i += 1
    return "".join(out)


def split_statements(script):
    """Split an MDX script into top-level statements (';' outside strings/brackets)."""
    s = strip_comments(script)
    stmts, buf, i, n = [], [], 0, len(s)
    while i < n:
        c = s[i]
        if c in "\"'[":
            close = "]" if c == "[" else c
            j = i + 1
            while j < n:
                if s[j] == close:
                    if j + 1 < n and s[j + 1] == close:
                        j += 2
                        continue
                    break
                j += 1
            buf.append(s[i:j + 1])
            i = j + 1
        elif c == ";":
            st = "".join(buf).strip()
            if st:
                stmts.append(st)
            buf = []
            i += 1
        else:
            buf.append(c)
            i += 1
    st = "".join(buf).strip()
    if st:
        stmts.append(st)
    return stmts


KIND_PATTERNS = [
    ("calculate", re.compile(r"^CALCULATE$", re.I)),
    ("create_member", re.compile(r"^CREATE\s+(HIDDEN\s+)?MEMBER\b", re.I)),
    ("create_set", re.compile(r"^CREATE\s+(HIDDEN\s+|DYNAMIC\s+|STATIC\s+)*SET\b", re.I)),
    ("create_kpi", re.compile(r"^CREATE\s+KPI\b", re.I)),
    ("create_cell_calculation", re.compile(r"^CREATE\s+CELL\s+CALCULATION\b", re.I)),
    ("scope", re.compile(r"^SCOPE\b", re.I)),
    ("end_scope", re.compile(r"^END\s+SCOPE$", re.I)),
    ("freeze", re.compile(r"^FREEZE\b", re.I)),
    ("alter_cube", re.compile(r"^ALTER\s+CUBE\b", re.I)),
    ("assignment", re.compile(r"^(THIS|[({\[]|[A-Z_]+\s*\(|\w+\s*\.).*?=", re.I | re.S)),
]


def classify(stmt):
    for kind, rx in KIND_PATTERNS:
        if rx.search(stmt):
            return kind
    return "other"


def parse_script(script):
    """Return list of statement dicts with kind, text, scope depth and (for members) parsed parts."""
    out, depth = [], 0
    for idx, st in enumerate(split_statements(script or "")):
        kind = classify(st)
        if kind == "end_scope":
            depth = max(0, depth - 1)
        item = {"index": idx, "kind": kind, "text": st, "scope_depth": depth}
        if kind == "create_member":
            item.update(parse_create_member(st))
        if kind == "create_set":
            m = re.match(r"CREATE\s+(?:HIDDEN\s+|DYNAMIC\s+|STATIC\s+)*SET\s+(?:CURRENTCUBE\s*\.\s*)?(\[(?:[^\]]|\]\])*\]|\w+)\s+AS\s+(.*)$",
                         st, re.I | re.S)
            if m:
                item["name"] = unbracket(m.group(1))
                item["expression"] = m.group(2).strip()
        out.append(item)
        if kind == "scope":
            depth += 1
    return out


def statement_label(s, width=60):
    """Report name of an unnamed script statement: `statement #N (first words of the text)`."""
    head = " ".join((s.get("text") or "").split())
    if len(head) > width:
        head = head[:width].rstrip() + "..."
    return f"statement #{s['index']} ({head})" if head else f"statement #{s['index']}"


_UNBOUNDED = re.compile(r"(?:\[Measures\]|\bMeasures)\s*\.\s*(?:All)?(?:Members|Children)\b", re.I)
_MGM = re.compile(r"\bMeasureGroupMeasures\s*\(([^)]*)\)", re.I)
_PROPERTY_LHS = re.compile(r"^(?:FORMAT_STRING|LANGUAGE|BACK_COLOR|FORE_COLOR|FONT_NAME|FONT_SIZE|FONT_FLAGS|"
                           r"NON_EMPTY_BEHAVIOR|VISIBLE|CAPTION|DISPLAY_FOLDER|SOLVE_ORDER|"
                           r"ASSOCIATED_MEASURE_GROUP)\s*\(", re.I)


def targets_unbounded_measures(text):
    """Measures.Members / Measures.AllMembers / Measures.Children: a set of measures that cannot be told from the
    text alone. No single measure is marked by it (the caller reports a warning instead)."""
    return bool(_UNBOUNDED.search(text or ""))


def measure_group_names(text):
    """Names in MeasureGroupMeasures("A", "B") calls of `text`, lower-cased."""
    names = set()
    for m in _MGM.finditer(text or ""):
        for q in re.finditer(r"\"((?:[^\"]|\"\")*)\"|'((?:[^']|'')*)'", m.group(1)):
            names.add((q.group(1) if q.group(1) is not None else q.group(2)).replace('""', '"').lower())
    return names


def targets_measure(text, name, groups=None):
    """True when `text` (the target part of a script, see value_target_text) names the measure `name`:
    Measures.X in any bracket form, a bare [X], or - for stored measures - MeasureGroupMeasures("group") of the
    group that holds it. `groups` maps lower-cased group name -> set of its stored measure names; without it
    MeasureGroupMeasures names nothing. Measures.Members and the like name nothing (targets_unbounded_measures)."""
    if not name:
        return False
    if groups and any(name in groups.get(g, ()) for g in measure_group_names(text)):
        return True
    n = re.escape(name).replace("\\]", "]]")
    rx = (r"(?:\[Measures\]|\bMeasures)\s*\.\s*(?:\[" + n + r"\]|" + n + r"(?![\w\]]))"
          r"|(?<![\w\].])\[" + n + r"\](?!\s*\.)")
    return bool(re.search(rx, text or "", re.I))


def _lhs(text):
    """Left side of an assignment (before the first `=` outside brackets, quotes and parentheses)."""
    return split_top_level(text, "=")[0].strip()


def _assignments(text):
    """Assignment texts of a statement: the statement itself, or the branches of IF ... THEN ... END IF.
    The condition only reads and is dropped."""
    m = re.match(r"^\s*IF\b(.*?)\bTHEN\b(.*)\bEND\s+IF\s*$", text, re.I | re.S)
    if not m:
        return [text]
    out = []
    for branch in re.split(r"\bELSE\b", m.group(2), flags=re.I):
        for part in split_top_level(branch, ";"):
            if part.strip():
                out += _assignments(part)
    return out


def value_target_text(stmts):
    """The part of an MDX script that names cells whose VALUE a statement changes, as one text:
    the SCOPE header (only if its body assigns a value of any shape: `THIS = `, `(THIS) = `, `(THIS, tuple) = `,
    `tuple = `, inside IF ... THEN or not; property assignments such as FORMAT_STRING(THIS) do not count),
    the left side of explicit assignments (`Measures.X = 5`), FREEZE subcubes and the FOR clause of
    CREATE CELL CALCULATION. The right side of an assignment and the condition of an IF only read: not part of it."""
    parts, stack = [], []   # stack: [header_text, value_changed]
    for s in stmts:
        k, text = s["kind"], s["text"]
        if k == "scope":
            stack.append([re.sub(r"^\s*SCOPE\b", "", text, flags=re.I), False])
        elif k == "end_scope":
            if stack:
                head, changed = stack.pop()
                if changed:
                    parts.append(head)
        elif k == "freeze":
            parts.append(re.sub(r"^\s*FREEZE\b", "", text, flags=re.I))
            for fr in stack:
                fr[1] = True
        elif k == "create_cell_calculation":
            m = re.search(r"\bFOR\s+(?:'((?:[^']|'')*)'|\"((?:[^\"]|\"\")*)\")", text, re.I)
            parts.append((m.group(1) or m.group(2)) if m else text)
        elif k in ("assignment", "other"):
            for a in _assignments(text):
                if "=" not in a:
                    continue
                lhs = _lhs(a)
                if _PROPERTY_LHS.match(lhs) or not re.match(r"^[({\s]*[\[\w]", lhs):
                    continue
                for fr in stack:
                    fr[1] = True
                if not re.fullmatch(r"\(?\s*THIS\s*\)?", lhs, re.I):
                    parts.append(lhs)
    for head, changed in stack:   # unterminated SCOPE
        if changed:
            parts.append(head)
    return "\n".join(parts)


def _literal_values(text):
    """Cell values an MDX literal shows, or None when `text` is not a literal. TRUE is a number in a cell; which one
    the engine shows is not assumed (Packt 2026-11-04 returned 1), so 1 and -1 both count."""
    t = text.strip().upper()
    if t == "TRUE":
        return (1.0, -1.0)
    if t == "FALSE":
        return (0.0,)
    if t == "NULL":
        return (None,)
    return (float(t),) if re.fullmatch(r"-?\d+(\.\d+)?", t) else None


def _all_member_dim(item):
    """Lower-cased dimension of `Dim.Hierarchy.[All]`, or None for anything else."""
    m = re.fullmatch(r"\s*(\[[^\]]+\]|\w+)\s*\.\s*(?:\[[^\]]+\]|\w+)\s*\.\s*\[All\]\s*", item, re.I)
    return unbracket(m.group(1)).lower() if m else None


def _plain_measures(item, groups=None):
    """Names of the measures `item` is, when it is nothing but Measures.X or MeasureGroupMeasures("g"); else None.
    A tuple, set or function that merely mentions a measure is not plain: it may restrict other dimensions too."""
    t = item.strip()
    m = re.fullmatch(r"(?:\[Measures\]|Measures)\s*\.\s*(?:\[((?:[^\]]|\]\])*)\]|(\w+))", t, re.I)
    if m and (m.group(2) or "").lower() in ("members", "allmembers", "children", "currentmember", "defaultmember",
                                            "firstchild", "lastchild", "firstsibling", "lastsibling", "siblings",
                                            "unknownmember", "parent", "datamember"):
        return None     # a set function of the Measures dimension, not a measure
    if m:
        return {(m.group(1) or m.group(2)).replace("]]", "]").lower()}
    m = re.fullmatch(r"MeasureGroupMeasures\s*\(\s*[\"']([^\"']+)[\"']\s*\)", t, re.I)
    if m and groups and m.group(1).lower() in groups:
        return {n.lower() for n in groups[m.group(1).lower()]}
    return None


def constant_assignment(stmts, name, groups=None):
    """What the script finally assigns to the measure `name`, when that can be read without an engine:
    {"values": cell values of the literal, "all_dims": dimensions the SCOPE pins to their [All] member}.
    None unless the last value statement that may touch the measure is `THIS = <literal>` under SCOPEs made only of
    the measure and `Dim.Hierarchy.[All]` members. A later statement is ignored only when it plainly belongs to other
    measures; anything else, including a SCOPE or assignment that names no measure (it may cover every measure on its
    cells), gives None: then nothing can be said about the value."""
    last, stack = None, []
    for s in stmts:
        k, text = s["kind"], s["text"]
        if k == "scope":
            head = re.sub(r"^\s*SCOPE\b", "", text, flags=re.I).strip()
            stack.append(head[1:-1] if head.startswith("(") and head.endswith(")") else head)
        elif k == "end_scope":
            if stack:
                stack.pop()
        elif k in ("freeze", "create_cell_calculation", "calculate"):
            last = None
        elif k in ("assignment", "other"):
            changes = [a for a in _assignments(text) if "=" in a and not _PROPERTY_LHS.match(_lhs(a))
                       and re.match(r"^[({\s]*[\[\w]", _lhs(a))]
            if not changes:
                continue
            heads = "\n".join(stack)
            names_it = targets_measure(heads + "\n" + "\n".join(_lhs(a) for a in changes), name, groups)
            def other_only(change):
                items = [i for h in stack for i in split_top_level(h)] + split_top_level(_lhs(change).strip("() "))
                named = [i for i in items if re.search(r"\bMeasures\b|MeasureGroupMeasures", i, re.I)]
                return bool(named) and all(name.lower() not in (_plain_measures(i, groups) or {name.lower()})
                                           for i in named)
            if not names_it and all(other_only(a) for a in changes):
                continue    # plainly about other measures, in every branch
            last = None
            if not names_it or len(changes) != 1 or changes[0].strip() != text.strip():
                continue
            parts = split_top_level(text, "=")
            values = _literal_values("=".join(parts[1:]))
            if values is None or not re.fullmatch(r"\s*\(?\s*THIS\s*\)?\s*", parts[0], re.I):
                continue
            items = [i for h in stack for i in split_top_level(h)]
            dims = {_all_member_dim(i) for i in items if name.lower() not in (_plain_measures(i, groups) or ())}
            if None not in dims:
                last = {"values": values, "all_dims": dims}
    return last


def unbracket(s):
    s = s.strip()
    if s.startswith("[") and s.endswith("]"):
        return s[1:-1].replace("]]", "]")
    return s


MEMBER_PROPS = {"FORMAT_STRING", "VISIBLE", "NON_EMPTY_BEHAVIOR", "ASSOCIATED_MEASURE_GROUP",
                "DISPLAY_FOLDER", "SOLVE_ORDER", "SCOPE_ISOLATION", "LANGUAGE", "BACK_COLOR",
                "FORE_COLOR", "FONT_FLAGS", "FONT_NAME", "FONT_SIZE", "CAPTION", "DESCRIPTION"}


def split_top_level(s, sep=","):
    parts, buf, depth, i, n = [], [], 0, 0, len(s)
    while i < n:
        c = s[i]
        if c in "\"'[":
            close = "]" if c == "[" else c
            j = i + 1
            while j < n:
                if s[j] == close:
                    if j + 1 < n and s[j + 1] == close:
                        j += 2
                        continue
                    break
                j += 1
            buf.append(s[i:j + 1])
            i = j + 1
            continue
        if c in "({":
            depth += 1
        elif c in ")}":
            depth -= 1
        if c == sep and depth == 0:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(c)
        i += 1
    parts.append("".join(buf))
    return parts


def parse_create_member(st):
    # [Cube].[Measures].[Name]: the cube may be named instead of CURRENTCUBE. Only before Measures, where the first part
    # can be nothing else; the parser does not know the name of the cube, so a dimension path stays as written
    st = re.sub(r"^(\s*CREATE\s+(?:HIDDEN\s+)?MEMBER\s+)(?:\[(?:[^\]]|\]\])*\]|\w+)\s*\.\s*(?=(?:\[Measures\]|Measures)\s*\.)",
                r"\1", st, flags=re.I)
    # CURRENTCUBE.Measures.Name: brackets are optional in MDX, the patterns below expect them
    st = re.sub(r"^(\s*CREATE\s+(?:HIDDEN\s+)?MEMBER\s+(?:CURRENTCUBE\s*\.\s*)?)Measures\s*\.\s*(\w+)(\s+AS\b)",
                r"\1[Measures].[\2]\3", st, flags=re.I)
    m = re.match(r"CREATE\s+(HIDDEN\s+)?MEMBER\s+(?:CURRENTCUBE\s*\.\s*)?((?:Measures\s*\.\s*)?(?:\[(?:[^\]]|\]\])*\]\s*\.?\s*)+)\s*AS\s+(.*)$",
                 st, re.I | re.S)
    if not m:
        return {"parse_error": "unrecognized CREATE MEMBER"}
    path = [unbracket(p) for p in re.findall(r"\[(?:[^\]]|\]\])*\]", m.group(2))]
    if m.group(2).lstrip()[:1] != "[":  # CURRENTCUBE.Measures.[X]: the prefix may come without brackets
        path.insert(0, "Measures")
    parts = split_top_level(m.group(3))
    expr_parts, props = [parts[0]], {}
    for p in parts[1:]:
        km = re.match(r"\s*([A-Z_]+)\s*=\s*(.*)$", p, re.S | re.I)
        if km and km.group(1).upper() in MEMBER_PROPS:
            props[km.group(1).upper()] = km.group(2).strip()
        elif not props:
            expr_parts.append(p)  # comma inside an unparenthesised expression (rare)
        else:
            props[list(props)[-1]] += "," + p
    expr = ",".join(expr_parts).strip()
    if len(expr) >= 2 and expr[0] == "'" and expr[-1] == "'":
        expr = expr[1:-1].replace("''", "'")
    for k, v in list(props.items()):
        v = v.strip()
        if len(v) >= 2 and v[0] in "\"'" and v[-1] == v[0]:
            v = v[1:-1]
        props[k] = v
    return {
        "hidden": bool(m.group(1)),
        "member_path": path,
        "is_measure": bool(path) and path[0].lower() == "measures",
        "name": path[-1] if path else None,
        "expression": expr,
        "properties": props,
    }


# ---------------------------------------------------------------- expression translator

TOKEN_RX = re.compile(r"""
    (?P<ws>\s+)
  | (?P<ident>\[(?:[^\]]|\]\])*\])
  | (?P<key>&\s*\[(?:[^\]]|\]\])*\])
  | (?P<string>"(?:[^"]|"")*"|'(?:[^']|'')*')
  | (?P<number>\d+\.\d*|\.\d+|\d+)
  | (?P<op><>|<=|>=|[-+*/=<>(),.{}:^])
  | (?P<name>[A-Za-z_][A-Za-z0-9_]*)
""", re.X)


def tokenize(expr):
    toks, pos = [], 0
    while pos < len(expr):
        m = TOKEN_RX.match(expr, pos)
        if not m:
            raise Unsupported(f"lexer: unexpected character {expr[pos]!r}")
        pos = m.end()
        kind = m.lastgroup
        if kind == "ws":
            continue
        toks.append((kind, m.group(kind)))
    return toks


# MDX functions/members that indicate dimensional navigation => not in the deterministic subset
NAVIGATION = {"CURRENTMEMBER", "PARENT", "PARALLELPERIOD", "PERIODSTODATE", "YTD", "QTD", "MTD", "WTD",
              "ANCESTOR", "CHILDREN", "LAG", "LEAD", "PREVMEMBER", "NEXTMEMBER", "SUM", "AGGREGATE",
              "AVG", "COUNT", "NONEMPTY", "TOPCOUNT", "BOTTOMCOUNT", "RANK", "ORDER", "FILTER",
              "DESCENDANTS", "LASTPERIODS", "OPENINGPERIOD", "CLOSINGPERIOD", "COUSIN", "MEMBERS",
              "LEVEL", "ORDINAL", "CROSSJOIN", "EXISTING", "EXISTS", "MAX", "MIN", "STRTOMEMBER",
              "STRTOSET", "LINKMEMBER", "ISLEAF", "ISANCESTOR", "DATAMEMBER", "UNARYOPERATOR",
              "KPIVALUE", "KPIGOAL", "ROOT", "DIMENSION", "HIERARCHY", "NAME", "UNIQUENAME",
              "MEMBERVALUE", "PROPERTIES", "LASTCHILD", "FIRSTCHILD", "SIBLINGS", "ITEM",
              "CALCULATIONCURRENTPASS", "IIF_SET", "VALIDMEASURE", "LOOKUPCUBE", "COALESCEEMPTY"}

SIMPLE_FUNCS = {"ABS": "ABS", "INT": "INT", "ROUND": "ROUND", "SQR": "SQRT", "SQRT": "SQRT",
                "LOG": "LN", "EXP": "EXP", "POWER": "POWER", "CDBL": "CONVERT_DOUBLE"}


class _Parser:
    """Recursive-descent parser producing DAX text for the supported subset."""

    def __init__(self, toks, ctx):
        self.t = toks
        self.i = 0
        self.ctx = ctx
        self.used = set()

    def peek(self, k=0):
        return self.t[self.i + k] if self.i + k < len(self.t) else (None, None)

    def take(self, val=None):
        tok = self.peek()
        if val is not None and (tok[1] is None or tok[1].upper() != val.upper()):
            raise Unsupported(f"parser: expected {val!r}, got {tok[1]!r}")
        self.i += 1
        return tok

    def parse(self):
        v = self.or_expr()
        if self.peek()[0] is not None:
            raise Unsupported(f"parser: trailing tokens from {self.peek()[1]!r}", self.used)
        return v

    def or_expr(self):
        left = self.and_expr()
        while self.peek()[1] and self.peek()[1].upper() in ("OR", "XOR"):
            op = self.take()[1].upper()
            right = self.and_expr()
            left = ("bool", f"{left[1]} || {right[1]}" if op == "OR" else f"XOR({left[1]}, {right[1]})")
        return left

    def and_expr(self):
        left = self.not_expr()
        while self.peek()[1] and self.peek()[1].upper() == "AND":
            self.take()
            right = self.not_expr()
            left = ("bool", f"{left[1]} && {right[1]}")
        return left

    def not_expr(self):
        if self.peek()[1] and self.peek()[1].upper() == "NOT":
            self.take()
            v = self.not_expr()
            return ("bool", f"NOT ({v[1]})")
        return self.cmp_expr()

    def cmp_expr(self):
        left = self.add_expr()
        if self.peek()[1] in ("=", "<>", "<", ">", "<=", ">="):
            op = self.take()[1]
            right = self.add_expr()
            return ("cmp", f"{left[1]} {op} {right[1]}", left, right, op)
        if self.peek()[1] and self.peek()[1].upper() == "IS":
            raise Unsupported("IS comparison (member identity)", self.used | {"IS"})
        return left

    def add_expr(self):
        left = self.mul_expr()
        while self.peek()[1] in ("+", "-"):
            op = self.take()[1]
            right = self.mul_expr()
            left = ("num", f"{left[1]} {op} {right[1]}")
        return left

    def mul_expr(self):
        left = self.unary()
        while self.peek()[1] in ("*", "/", "^"):
            op = self.take()[1]
            right = self.unary()
            if op == "^":
                left = ("num", f"POWER({left[1]}, {right[1]})")
            elif op == "/":
                # MDX arithmetic is double; DAX currency / x stays currency (4 decimals) -> force double
                left = ("num", f"{self._double(left)} / {right[1]}", left, right, op)
            else:
                left = ("num", f"{left[1]} {op} {right[1]}", left, right, op)
        return left

    def unary(self):
        if self.peek()[1] in ("-", "+"):
            op = self.take()[1]
            v = self.unary()
            return ("num", signed(op, v[1]))
        return self.primary()

    def primary(self):
        kind, val = self.peek()
        if kind is None:
            raise Unsupported("parser: unexpected end")
        if kind == "number":
            self.take()
            return ("num", val)
        if kind == "string":
            self.take()
            inner = val[1:-1].replace(val[0] * 2, val[0])
            return ("str", '"' + inner.replace('"', '""') + '"')
        if val == "(":
            self.take()
            first = self.or_expr()
            if self.peek()[1] == ",":
                return self.tuple_rest(first)
            self.take(")")
            return (first[0], f"({first[1]})") + tuple(first[2:])
        if kind == "name":
            up = val.upper()
            if up == "NULL":
                self.take()
                return ("null", "BLANK()")
            if up in ("TRUE", "FALSE"):
                self.take()
                return ("bool", up + "()")
            if self.peek(1)[1] == "(":
                return self.func_call()
            self.used.add(up)
            raise Unsupported(f"bare name {val}", self.used)
        if kind == "ident":
            return self.member_ref()
        raise Unsupported(f"parser: unsupported token {val!r}", self.used)

    def member_ref(self):
        parts = []
        while True:
            kind, val = self.peek()
            if kind == "ident":
                parts.append(("ident", unbracket(val)))
                self.take()
            elif kind == "key":
                parts.append(("key", unbracket(val[1:].strip())))
                self.take()
            else:
                break
            if self.peek()[1] == ".":
                nxt = self.peek(1)
                if nxt[0] == "name":
                    self.used.add(nxt[1].upper())
                    raise Unsupported(f"member function .{nxt[1]}", self.used)
                self.take(".")
            else:
                break
        return self.ctx.resolve_member(parts, self.used)

    def tuple_rest(self, first):
        items = [first]
        while self.peek()[1] == ",":
            self.take()
            items.append(self.or_expr())
        self.take(")")
        measures = [x for x in items if x[0] == "measure"]
        slicers = [x for x in items if x[0] == "slicer"]
        if len(measures) > 1 or len(measures) + len(slicers) != len(items):
            raise Unsupported("tuple with non-member components", self.used | {"TUPLE"})
        base = measures[0][1] if measures else self.ctx.default_measure_ref()
        filters = ", ".join(s[1] for s in slicers)
        return ("num", f"CALCULATE({base}, {filters})")

    def func_call(self):
        name = self.take()[1]
        up = name.upper()
        self.used.add(up)
        self.take("(")
        if up == "ROOT" and self.peek()[0] == "ident" and self.peek(1)[1] == ")":
            dim = unbracket(self.take()[1])
            self.take(")")
            table = self.ctx.dimension_table(dim)
            if table is None:
                raise Unsupported(f"Root() of unknown dimension [{dim}]", self.used)
            return ("slicer", f"REMOVEFILTERS({dax_table(table)})")
        args = []
        if self.peek()[1] != ")":
            args.append(self.or_expr())
            while self.peek()[1] == ",":
                self.take()
                args.append(self.or_expr())
        self.take(")")
        if up == "IIF":
            if len(args) != 3:
                raise Unsupported("IIF arity", self.used)
            return self.translate_iif(*args)
        if up == "ISEMPTY":
            return ("bool", f"ISBLANK({args[0][1]})")
        if up in SIMPLE_FUNCS:
            dax = SIMPLE_FUNCS[up]
            if dax == "CONVERT_DOUBLE":
                return ("num", f"CONVERT({args[0][1]}, DOUBLE)")
            return ("num", f"{dax}({', '.join(a[1] for a in args)})")
        if up == "DIVIDE":
            return ("num", f"DIVIDE({', '.join(a[1] for a in args)})")
        raise Unsupported(f"function {name}", self.used)

    @staticmethod
    def _double(operand):
        if operand[0] == "num" and re.fullmatch(r"[\d.]+", operand[1]):
            return operand[1]
        return f"CONVERT({operand[1]}, DOUBLE)"

    @staticmethod
    def _is_zero_guard(cond):
        """Return the denominator text if cond is `x = 0`, `IsEmpty(x)`, or an OR of those."""
        c = cond[1]
        m = re.fullmatch(r"\(?(.+?) = 0\)?", c)
        if m:
            return {m.group(1).strip()}
        m = re.fullmatch(r"\(?ISBLANK\((.+)\)\)?", c)
        if m:
            return {m.group(1).strip()}
        if " || " in c:
            dens = set()
            for part in c.split(" || "):
                g = _Parser._is_zero_guard(("bool", part.strip()))
                if g is None:
                    return None
                dens |= g
            return dens
        return None

    def translate_iif(self, cond, a, b):
        # a text label next to a number -> BLANK(): the measure stays numeric (by design)
        if a[0] == "str" and b[0] not in ("str", "null"):
            a = ("null", "BLANK()")
        elif b[0] == "str" and a[0] not in ("str", "null"):
            b = ("null", "BLANK()")
        dens = self._is_zero_guard(cond)
        if dens is not None and a[0] in ("null", "num") and len(b) >= 5 and b[4] == "/":
            num, den = b[2][1], b[3][1]
            den_core = den.strip("()")
            if den_core in dens or den in dens:
                alt = "" if a[0] == "null" else f", {a[1]}"
                return ("num", f"DIVIDE({self._double(b[2])}, {den}{alt})")
        return ("num", f"IF({cond[1]}, {a[1]}, {b[1]})")


def dax_name(name):
    """[name] of a DAX measure or column reference; a closing bracket inside the name is doubled."""
    return "[" + name.replace("]", "]]") + "]"


def signed(op, operand):
    """Unary sign before a DAX operand; a second minus is set apart, because `--` starts a comment in DAX."""
    return f"{op} {operand}" if operand.startswith(op) else op + operand


def dax_table(name):
    return "'" + name.replace("'", "''") + "'"


_DAX_NAMES = re.compile(r"""
    "(?:[^"]|"")*"                                   # a string
  | /\*.*?\*/ | (?://|--)[^\n]*                      # a comment
  | '(?:[^']|'')*'(?:\[(?:[^\]]|\]\])*\])?          # 'table' or 'table'[column]
  | \[(?P<name>(?:[^\]]|\]\])+)\]
""", re.X | re.S)


def dax_measure_refs(expr):
    """Names of the [measure] references of a DAX text, read as whole names: [Sales [USD]]] does not name [USD]."""
    return {m.group("name").replace("]]", "]") for m in _DAX_NAMES.finditer(expr or "") if m.group("name")}


class TranslationContext:
    """Resolves MDX member references to DAX; supplied by the generator."""

    def __init__(self, measure_names, attribute_lookup=None, default_measure=None, dimension_lookup=None):
        self.measure_names = {n.lower(): n for n in measure_names}
        self.attribute_lookup = attribute_lookup or (lambda dim, hier: None)
        self.default_measure = default_measure
        self.dimension_table = dimension_lookup or (lambda dim: None)

    def default_measure_ref(self):
        if not self.default_measure:
            raise Unsupported("tuple without measure and no default measure")
        return dax_name(self.default_measure)

    def resolve_member(self, parts, used):
        names = [p[1] for p in parts]
        if len(parts) == 2 and names[0].lower() == "measures" and parts[1][0] == "ident":
            return self._measure(names[1], used)
        if len(parts) == 1 and parts[0][0] == "ident":
            return self._measure(names[0], used)
        # [Dim].[Hierarchy].&[key]  or [Dim].[Hierarchy].[Member name]
        if len(parts) == 3 and parts[0][0] == "ident" and parts[1][0] == "ident":
            col = self.attribute_lookup(names[0], names[1])
            if col is None:
                raise Unsupported(f"unknown attribute [{names[0]}].[{names[1]}]", used)
            table, column, key_is_numeric, match_on = col
            val = parts[2][1]
            if parts[2][0] == "key" or match_on == "name":
                lit = val if (key_is_numeric and re.fullmatch(r"-?\d+(\.\d+)?", val)) else '"' + val.replace('"', '""') + '"'
                return ("slicer", f"{dax_table(table)}{dax_name(column)} = {lit}")
            raise Unsupported("member reference by name on a key-bound attribute", used | {"MEMBER_BY_NAME"})
        raise Unsupported(f"member reference {'.'.join('[' + n + ']' for n in names)}", used)

    def _measure(self, name, used):
        real = self.measure_names.get(name.lower())
        if real is None:
            raise Unsupported(f"unknown measure [{name}]", used)
        return ("measure", dax_name(real))


def translate_expression(expr, ctx):
    """Translate an MDX value expression to DAX. Raises Unsupported."""
    p = _Parser(tokenize(expr), ctx)
    res = p.parse()
    if res[0] == "slicer":
        raise Unsupported("expression is a bare member (not a value)")
    return res[1], sorted(p.used)


def functions_used(expr):
    """Cheap scan of MDX function / member-function names for reporting."""
    names = set()
    for kind, val in tokenize_loose(expr):
        if kind == "name":
            names.add(val.upper())
    return sorted(n for n in names if n not in ("AND", "OR", "NOT", "NULL", "AS", "IS"))


def tokenize_loose(expr):
    try:
        return tokenize(expr)
    except Unsupported:
        return [("name", m) for m in re.findall(r"\b[A-Za-z_]\w*\b", re.sub(r"\[[^\]]*\]", "", expr))]
