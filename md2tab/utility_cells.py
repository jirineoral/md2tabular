"""What the stored measures show on the non-default members of a utility dimension (measured on MD, probe variants
pv-none and us-* of tools/freeze_probe.py, docs/utility-dimension-scope.md).

The facts carry only the default member, so a stored measure is empty on every other member until the script fills
it. Two kinds of statements do: the assignments of the member itself, which become its calculation item, and an
assignment of the measure that names no member of the utility dimension: MD applies it to all of them
(SCOPE([Measures].[Quantity]); THIS = 7 shows 7 on every member). A calculation item gives a measure back as it is on
the default member (SELECTEDMEASURE()) or nothing, so only two states convert: "empty" and "constant" (the same
number in every cell of the measure). Everything else is a reason to refuse the calculation group."""
import re

import mdx_map
from mdx_map import Translator, Unsupported, parse

EMPTY, CONSTANT = "empty", "constant"
NUMBER = re.compile(r"-?\d+(?:\.\d+)?")


def bare(expr):
    """Expression text without the parentheses around all of it."""
    text = expr.strip()
    while text.startswith("(") and text.endswith(")"):
        try:
            node = parse(text)
        except Unsupported:
            break
        if node.t != "paren":
            break
        text = text[1:-1].strip()
    return text


class MemberCells:
    """The cells of one non-default member of utility dimension `dname`. `items`: the value assignments of the member
    in script order; `chains`: {stored or calculated measure: its assignments} of the converted measures only."""

    def __init__(self, spec, dname, items, chains):
        self.spec, self.dname, self.items, self.chains = spec, dname, items, chains
        self.known = {m["name"]: m for m in spec["measures"].values() if m.get("name")}
        self.memo, self.path = {}, []

    # -- which cells the member's own assignments fill

    def parts(self, s):
        """Restrictions of an item statement besides the utility member."""
        return [p for p in s["sc"].parts.values() if p.a.get("utility") != self.dname]

    @staticmethod
    def names(s):
        """Measure names of an item statement, None = every measure."""
        return None if s["sc"].measures is None else {m.get("name") for m in s["sc"].measures}

    def fills(self, s, name):
        return self.names(s) is None or name in self.names(s)

    def filled(self, name):
        """An assignment of the member writes every cell of the measure: what was there before does not matter."""
        return any(self.fills(s, name) and not self.parts(s) for s in self.items)

    def related(self, m):
        return self.dname in (m.get("dimensions") or [self.dname])

    # -- what the other cells show

    def state(self, name):
        """EMPTY, CONSTANT or the reason why it is neither, for the cells of a measure the items leave alone."""
        if name in self.memo:
            return self.memo[name]
        if name in self.path:
            return "its assignments reference each other"
        self.path.append(name)
        state = EMPTY
        for s in self.chains.get(name, ()):
            state = self.after(name, state, s)
        self.path.pop()
        self.memo[name] = state
        return state

    def after(self, name, state, s):
        text, whole = bare(s["expr"]), not s["sc"].parts
        null, number = text.upper() == "NULL", bool(NUMBER.fullmatch(text))
        if null and whole:
            return EMPTY
        if number and whole:
            return CONSTANT
        if state == EMPTY and (null or not number and self.empty(text, name)):
            return EMPTY
        return (f"statement #{s['index']} assigns [{name}] on every member of [{self.dname}]; only a number or NULL "
                "for the whole measure, or an expression that is empty where the measures it reads are empty, is "
                "reproduced there")

    def empty(self, text, name):
        """The expression surely gives nothing on this member (conservative)."""
        try:
            return self.gives_nothing(parse(text), name)
        except Unsupported:
            return False

    def gives_nothing(self, node, name):
        def sub(n):
            return n is not None and self.gives_nothing(n, name)
        if node.t == "null":
            return True
        if node.t == "paren":
            return sub(node.a[0])
        if node.t == "un":
            return node.a[0] == "-" and sub(node.a[1])
        if node.t == "bin":
            op, left, right = node.a
            if op == "*":
                return sub(left) or sub(right)
            if op == "/":                     # only by a number (measured), x / empty is an error cell or infinity
                return right.t == "num" and float(right.a[0]) != 0 and sub(left)
            return op in ("+", "-") and sub(left) and sub(right)
        if node.t == "call" and node.a[0] == "IIF" and len(node.a[1]) == 3:
            return sub(node.a[1][1]) and sub(node.a[1][2])
        if node.t == "call" and node.a[0] == "COALESCEEMPTY":
            return all(sub(x) for x in node.a[1])
        if node.t == "call" and node.a[0] in ("SUM", "AGGREGATE") and node.a[1]:
            if not self.stays(node.a[1][0], name):
                return False
            return sub(node.a[1][1]) if len(node.a[1]) > 1 else True
        if current_measure(node):
            return True                       # the measure itself, before this assignment
        if node.t in ("path", "tuple"):
            items = node.a[0] if node.t == "tuple" else [node]
            measures = [self.measure(it) for it in items]
            if not all(m is not None or self.stays(it, name) for m, it in zip(measures, items)):
                return False
            return all(self.nothing_in(m, name) for m in measures if m is not None)
        return False

    def measure(self, node):
        if node.t != "path":
            return None
        r = Translator(self.spec).resolve(node.a[0])
        return r.m if r.kind == "measure" else None

    def nothing_in(self, m, name):
        """Measure m, read by an assignment of `name`, is empty in the cells of `name` the items leave alone."""
        other = m.get("name")
        if other == name:
            return True                       # the value before this assignment, empty when we get here
        if not other or any(self.fills(s, other) and not self.fills(s, name) for s in self.items):
            return False                      # an item fills m where it leaves `name` alone
        if m.get("group"):
            return self.related(m) and self.state(other) == EMPTY
        formula = (self.spec.get("_calc_mdx") or {}).get(other)
        if formula is None or other in self.chains or other in self.path:
            return False
        self.path.append(other)
        try:
            return self.empty(formula, name)
        finally:
            self.path.pop()

    def stays(self, node, name):
        """A coordinate or a set that names neither the utility dimension nor a dimension the member's assignments
        restrict: reading there does not reach a cell they fill."""
        tables = {p.a["table"].lower() for s in self.items if self.fills(s, name) for p in self.parts(s)}
        for path in paths(node):
            if path[0][1].lower() == "measures":
                return False
            dim = Translator(self.spec).dim(path[0][1])
            if any(a.get("utility") for a in dim["attributes"].values()) or \
                    tables & {str(t).lower() for t in dim.get("tables") or ()}:
                return False
        return True


def children(node):
    for x in node.a:
        for y in (x if isinstance(x, (list, tuple)) else [x]):
            for z in (y if isinstance(y, tuple) else [y]):
                if isinstance(z, mdx_map.Node):
                    yield z


def paths(node):
    """Every member / measure path of an expression."""
    if node.t == "path":
        yield node.a[0]
    for x in children(node):
        yield from paths(x)


def current_measure(node):
    return node.t == "prop" and node.a[1] == "CURRENTMEMBER" and node.a[0].t == "path" and \
        [p[1].lower() for p in node.a[0].a[0]] == ["measures"]


NAVIGATION_CALLS = ("PARALLELPERIOD", "COUSIN", "ANCESTOR", "OPENINGPERIOD", "CLOSINGPERIOD")
NAVIGATION_PROPS = ("PREVMEMBER", "NEXTMEMBER", "LAG", "LEAD", "PARENT", "FIRSTCHILD", "LASTCHILD", "FIRSTSIBLING",
                    "LASTSIBLING")


def reads_shifted(spec, dname, expr):
    """The expression of a calculation item takes the value of a member moved along a hierarchy that names no member of
    the utility dimension: MD reads the assigned cell itself there. The direct argument of IsEmpty() is not one of these
    (Translator.member_is_missing decides it)."""
    tr = Translator(spec)
    table = str(spec["utility"][dname]["table"]).lower()

    def names_utility(node):
        for path in paths(node):
            try:
                r = tr.resolve(path)
            except Unsupported:
                continue
            a = getattr(r, "attr", None)
            if a is not None and str(a.get("table")).lower() == table or path[0][1].lower() == dname.lower():
                return True
        return False

    def moved(node):
        return node.t == "call" and node.a[0] in NAVIGATION_CALLS or node.t == "prop" and node.a[1] in NAVIGATION_PROPS

    def find(node):
        if moved(node):
            return not names_utility(node)
        if node.t == "tuple":
            return not names_utility(node) and any(map(find, children(node)))
        if node.t in ("is", "prop"):
            return node.t == "prop" and node.a[1] == "VALUE" and find(node.a[0])
        if node.t == "call" and node.a[0] == "ISEMPTY" and len(node.a[1]) == 1:
            arg = node.a[1][0]
            while arg.t == "paren":
                arg = arg.a[0]
            return False if moved(arg) else find(arg)
        if node.t == "call" and node.a[0] in ("SUM", "AGGREGATE", "MIN", "MAX", "AVG"):
            return any(map(find, node.a[1][1:]))        # the first argument is a set
        return any(map(find, children(node)))

    try:
        return find(parse(expr))
    except Unsupported:
        return False                                    # the translation refuses it with its own reason


def reads_own_member(spec, dname, key, expr):
    """Text of the first value the expression of member `key` reads on that same member, else None (`key` None: the
    formula of a calculated measure, on the member of its cell). MD takes the
    value from before the assignment there (nothing, or what the script filled); inside a calculation item the measure
    is the one of the default member, so the two differ (measured, variants us-own-*)."""
    if mdx_map.names_this(expr):
        return "THIS"                         # an error cell in MD: never the same as in the item
    u = spec["utility"][dname]
    own = {str(key).lower(), str((u.get("members") or {}).get(str(key))).lower()}
    tr = Translator(spec)

    def on_utility(node):
        """True = another member of the utility dimension, False = the assigned member, None = not named."""
        for path in paths(node):
            try:
                r = tr.resolve(path)
            except Unsupported:
                continue
            a = getattr(r, "attr", None)
            if r.kind == "all" and dname.lower() in (n.lower() for n, d in spec["dimensions"].items() if d is r.dim):
                return True
            if r.kind == "member" and str(a.get("table")).lower() == str(u["table"]).lower():
                return str(r.value).lower() not in own
        return None

    def measure_reads(m, seen):
        """A measure without a utility member next to it."""
        if m.get("group"):
            return dname in (m.get("dimensions") or [dname])
        formula = (spec.get("_calc_mdx") or {}).get(m.get("name"))
        if formula is None or m["name"] in seen:
            return True
        try:
            return find(parse(formula), True, seen | {m["name"]}) is not None
        except Unsupported:
            return True

    def find(node, value, seen=frozenset()):
        """`value`: the node stands where its value is taken, not where it names a member or a set."""
        if node.t == "tuple":
            where = on_utility(node)
            if where is True:
                return None
            return "a tuple" if value or where is False else None
        if current_measure(node):
            return "[Measures].CurrentMember"
        if node.t == "path":
            r = tr.resolve(node.a[0])
            if r.kind == "measure":
                return f"[{r.m.get('name') or node.a[0][-1][1]}]" if measure_reads(r.m, seen) else None
            return "a member" if value and r.kind in ("member", "all") and on_utility(node) is not True else None
        if node.t == "prop":
            return find(node.a[0], False, seen)
        if node.t == "is":
            return None
        if node.t == "call" and node.a[1]:
            args = node.a[1]
            if node.a[0] in ("SUM", "AGGREGATE", "MIN", "MAX", "AVG"):
                if len(args) == 1:
                    return "the current measure over a set" if on_utility(args[0]) is not True else None
                over = on_utility(args[0])
                return find(args[0], False, seen) or (None if over is True else find(args[1], True, seen))
            named = node.a[0] not in ("IIF", "COALESCEEMPTY", "ISEMPTY", "ABS", "ROUND", "DIVIDE", "NOT")
            return next((x for x in (find(a, not named, seen) for a in args) if x), None)
        return next((x for x in (find(c, value, seen) for c in children(node)) if x), None)

    try:
        return find(parse(expr), True)
    except Unsupported:
        return None                           # the translation refuses it with its own reason


# ---------------------------------------------------------------- values that do not add up
#
# After an assignment of some members MD recalculates only the totals above those members, the other cells keep their
# value. A measure step aggregates everything again, so both agree only when the values before it add up along the
# attributes the later assignment names (measured, probe variants us-*-part and ue-*).

ADDS = 0       # adds up like a stored Sum measure
ZERO = 1       # the number 0: adds up, but a NULL after it leaves cells a measure step cannot tell from 0
MIXED = 2      # cell by cell (a ratio, a condition, a product of measures): not known to add up
FIXED = 3      # the same value in cells that belong to each other (a number, a pinned member, a Max measure)
UNEVEN = 4     # read through another measure whose All member MD keeps around the member: no grain below makes it a sum
SUMMED = {"sum", "count", ""}


class Evenness:
    """Do the values a stored measure has before an assignment add up? `chains`: {measure: its assignments, also those
    that do not convert}, `items`: {utility dimension: {member key: its value assignments}}."""

    def __init__(self, spec, chains, items=None):
        self.spec, self.chains, self.path = spec, chains, []
        self.strict = False       # a sum over members: a ratio or a condition at a level does not add up either
        self.target, self.readers = None, []      # the later assignment; the assignments whose expression is followed
        self.items = {d: {str(k): v for k, v in m.items()} for d, m in (items or {}).items()}

    def blocks(self, name, steps, s):
        """The earlier assignment (of `steps`) that keeps assignment s on measure `name` from being a measure step,
        else None."""
        rolls = [p for p in s["sc"].parts.values() if rolls_up(p)]
        if not any(p.kind in ("members", "subtree") for p in rolls):
            return None
        null = bare(s["expr"]).upper() == "NULL"
        return next((e for e, v in self.before(name, steps, s) if v >= MIXED or v == ZERO and null), None)

    def adds_along(self, name, s):
        """The final cells of the measure add up along the attributes the made-up assignment s names. Unlike for an
        assignment (the demo script relies on it), a ratio or a condition at a level counts as not adding up."""
        self.strict = True
        try:
            return self.blocks(name, self.chains.get(name, []), s) is None
        finally:
            self.strict = False

    def before(self, name, steps, s):
        """[(assignment, verdict)] of the earlier assignments whose values s aggregates again and that may not add up."""
        found, self.target = [], s
        for e in steps:
            if apart(e, s):
                continue
            self.readers = [e]
            v = self.verdict(e["expr"], name, max((x[1] for x in found), default=ADDS))
            if not any(rolls_up(p) for p in e["sc"].parts.values()):
                if covers(e, s):
                    found = []
                if v != ADDS:
                    found.append((e, v))
            elif beside(e, s):
                found.append((e, FIXED))      # whatever the expression: its cells do not reach down to those of s
            elif v == UNEVEN or not even_beside_all(e, s, v):
                found.append((e, FIXED))
            elif (v in (ZERO, FIXED) or self.strict and v == MIXED) and not even_along(e, s):
                found.append((e, v))          # else MIXED at a grain is taken as adding up, see the limits in the docs
        return found

    def verdict(self, expr, name, prev=ADDS):
        try:
            return self.node(parse(expr), name, prev)
        except Unsupported:
            return MIXED

    def node(self, node, name, prev):
        def sub(n):
            return MIXED if n is None else self.node(n, name, prev)
        if node.t == "null":
            return ADDS
        if node.t == "num":
            return FIXED if float(node.a[0]) else ZERO
        if node.t == "paren":
            return sub(node.a[0])
        if node.t == "un":
            return sub(node.a[1]) if node.a[0] in ("-", "+") else MIXED
        if current_measure(node):
            return prev
        if node.t == "bin":
            return self.arithmetic(node, name, sub)
        if node.t in ("path", "tuple"):
            return self.read(node.a[0] if node.t == "tuple" else [node], name, prev)
        if node.t == "call" and node.a[0] in ("SUM", "AGGREGATE") and node.a[1]:
            over = node.a[1][0]
            if over.t == "call" and over.a[0] in ("YTD", "QTD", "MTD", "PERIODSTODATE"):
                return max([MIXED] + [sub(x) for x in node.a[1][1:]])
            return FIXED                      # the set does not follow the cell
        if node.t == "call" and node.a[0] == "IIF" and len(node.a[1]) == 3:
            return max(MIXED, sub(node.a[1][1]), sub(node.a[1][2]))
        if node.t == "case":
            return max([MIXED] + [sub(r) for _, r in node.a[1]] + ([sub(node.a[2])] if node.a[2] is not None else []))
        if node.t == "call" and node.a[0] == "COALESCEEMPTY":
            return max([MIXED] + [sub(x) for x in node.a[1]])
        return MIXED

    def arithmetic(self, node, name, sub):
        op, left, right = node.a
        a, b = sub(left), sub(right)
        if op in ("+", "-"):
            v = max(a, b)
            return v if v != ADDS or self.sums(name) else MIXED
        if UNEVEN in (a, b):
            return UNEVEN
        if op in ("*", "/"):
            if right.t == "num" and float(right.a[0]) or op == "*" and left.t == "num" and float(left.a[0]):
                return a if right.t == "num" else b
            return FIXED if a == b == FIXED else MIXED
        return MIXED

    def aggregate(self, name):
        m = next((m for m in self.spec["measures"].values() if m.get("name") == name), {})
        return (m.get("aggregate") or "").lower()

    def sums(self, name):
        return self.aggregate(name) in SUMMED

    def read(self, items, name, prev):
        """A measure or a tuple."""
        tr, measure, member, worst = Translator(self.spec), None, None, ADDS
        for it in items:
            if it.t != "path":
                if not current_measure(it):
                    worst = max(worst, MIXED)     # navigation from the cell: another cell of the same kind
                continue
            r = tr.resolve(it.a[0])
            if r.kind == "measure":
                measure = r.m
            elif r.kind == "member" and utility_dimension(self.spec, r):
                member = utility_dimension(self.spec, r)
            elif r.kind == "member" and not r.attr.get("is_aggregatable", True):
                pass                              # one member of an attribute without totals
            else:
                worst = FIXED                     # a pinned member: the same value for all members around it
        other = measure.get("name") if measure else name
        if measure is not None and not measure.get("group"):
            return max(worst, MIXED, self.formula(other))
        if other == name and len(items) == 1 and member is None:
            return max(worst, prev)               # the measure itself, before the assignment
        if other != name and self.aggregate(other) != self.aggregate(name) and \
                not (self.sums(other) and self.sums(name)):
            return FIXED
        return max(worst, self.final(other, member))

    def formula(self, name):
        """A calculated measure: never known to add up, at least as bad as its formula."""
        text = (self.spec.get("_calc_mdx") or {}).get(name)
        if text is None or name in self.path or name in self.chains:
            return FIXED
        self.path.append(name)
        try:
            return self.verdict(text, name)
        finally:
            self.path.pop()

    def final(self, name, member):
        """Worst verdict of a stored measure after the whole script, on a member of a utility dimension or not."""
        key = (name, member)
        if key in self.path:
            return MIXED
        steps = list(self.chains.get(name, ()))
        if member:
            steps += [x for x in self.items.get(member[0], {}).get(member[1], ()) if on_measure(x, name)]
        self.path.append(key)
        try:
            state = ADDS
            for e in steps:
                self.readers.append(e)
                v = self.verdict(e["expr"], name, state)
                self.readers.pop()
                if self.target and beside(e, self.target) and not any(reaches_below(x, e, self.target) for x in self.readers):
                    v = FIXED
                if self.target and not even_beside_all(e, self.target, v):     # read through another measure
                    v = UNEVEN
                parts = [p for p in e["sc"].parts.values() if not p.a.get("utility")]
                if not parts:
                    state = v
                elif v in (ZERO, FIXED, UNEVEN) or self.strict or not any(rolls_up(p) for p in parts):
                    state = max(state, v)
            return state
        finally:
            self.path.pop()


def on_measure(s, name):
    return s["sc"].measures is None or any(m.get("name") == name for m in s["sc"].measures)


def rolls_up(p):
    """The attribute has an All member, so its cells are aggregated above it."""
    return bool(p.a.get("is_aggregatable", True)) and not p.a.get("utility")


def fixed_parts(s):
    """Restrictions on attributes without totals: such a slice is complete in itself."""
    return {i: p for i, p in s["sc"].parts.items() if not rolls_up(p) and not p.a.get("utility")}


def texts(p):
    return {str(v).lower() for v in p.values or ()}


def apart(e, s):
    """The two assignments write different members of an attribute without totals."""
    mine, other = fixed_parts(s), fixed_parts(e)
    return any(i in mine and p.kind == mine[i].kind == "members" and p.by == mine[i].by and
               not texts(p) & texts(mine[i]) for i, p in other.items())


def covers(e, s):
    """Assignment e wrote every cell around those of s."""
    mine = fixed_parts(s)
    return all(i in mine and p.kind == mine[i].kind == "members" and p.by == mine[i].by and
               texts(mine[i]) <= texts(p) for i, p in fixed_parts(e).items())


def is_key(p):
    """The key attribute of the dimension, or its parent-child hierarchy (the same members)."""
    return p.a.get("usage") in ("Key", "Parent")


def even_beside_all(e, s, value):
    """Assignment e wrote the cells at an All member of a dimension; s writes one member of that dimension after it. MD
    then adds up again only the members above that one. Another member of an attribute beside or above keeps what e wrote:
    [Title].[All] = 7, then one title: every other department stays 7, whatever its titles say (measured, seq-*). In a
    dimension with a parent-child hierarchy e must have left the attributes above the member of s alone; in any other one
    every other attribute of the dimension ([Category].[All] = 7, then one product: the colors stay 7, seq-product-*,
    ra-*-then-*).
    `value`: the verdict of e; next to a parent-child hierarchy one that adds up by itself is even for one attribute. More than one attribute of the
    dimension, or a subtree set to NULL (it is taken out of the filter, and the total still shows what e wrote there), was
    measured to differ (pair-*, desc-*): never even, but for a value that adds up on the All member of the hierarchy and
    an attribute with only the key below it. Next to a parent-child hierarchy a member of another dimension is not even either:
    [Employees].[All] = NULL, then (one employee, 2012) = 5 leaves 2013 empty in MD, the sum over employees and years would
    show what was there before the first assignment."""
    for q in [q for q in e["sc"].parts.values() if rolls_up(q) and q.kind == "all"]:
        same = [p for p in s["sc"].parts.values() if rolls_up(p) and p.a["table"] == q.a["table"]]
        tree = any(a.get("path_column") and a["table"] == q.a["table"] for a in q.dim["attributes"].values())
        if len(same) > 1 and any(p.kind != "all" for p in same):
            return False
        others = {a["column"] for a in q.dim["attributes"].values() if a.get("usage") not in ("Key", "Parent")}
        if any(p.kind == "subtree" for p in same) and not (
                tree and value == ADDS and is_key(q) and not others & set(same[0].a.get("below") or ()) and not any(
                    same[0].a["column"] in (a.get("below") or ()) for a in q.dim["attributes"].values())):
            return False        # measured equal: desc-key-gender-quantity
        elsewhere = {p.kind for p in s["sc"].parts.values() if rolls_up(p) and p.a["table"] != q.a["table"]}
        named = any(p.kind != "all" for p in same)
        if tree and (value != ADDS or named) and elsewhere & {"members", "subtree"}:
            return False
        if tree and value != ADDS and named and "level" in elsewhere:       # a ratio summed over the years
            return False
        cells = [p for p in s["sc"].parts.values() if rolls_up(p) and p.kind != "all"]
        if tree and len(cells) > 1 and any(p.kind != "level" for p in cells) and any(
                x.kind == "all" and x.a["table"] != q.a["table"] for x in e["sc"].parts.values()):
            return False        # the All member of two dimensions: the years e left out would be added up
    for p in [p for p in s["sc"].parts.values() if rolls_up(p) and p.kind in ("members", "subtree")]:
        mine = [q for q in e["sc"].parts.values() if rolls_up(q) and q.a["table"] == p.a["table"]]
        alls = [q for q in mine if q.kind == "all"]
        if not alls or any(q.kind != "all" and at_or_below(q, p) for q in mine):
            continue
        attributes = [a for a in p.dim["attributes"].values() if a["table"] == p.a["table"]]
        parent_child = any(a.get("path_column") for a in attributes)
        spared = {c for q in alls for c in [q.a["column"], *(q.a.get("below") or ())]}
        if value == ADDS and (parent_child or p.a["column"] not in spared):
            # NULL is no better than 7 for a member at or below the attribute whose All member it was written on: the other
            # attributes stay empty (null-product-*, year-product-*); for a member beside it nothing more differs than
            # without the All member
            continue
        if parent_child and is_key(p):      # the All member of a title assigns the employees too
            if not any(is_key(q) for q in alls):
                return False
        elif not parent_child:
            if any(a["column"] not in spared and a["column"] != p.a["column"] for a in attributes):
                return False
        elif any(p.a["column"] in (a.get("below") or ()) and a["column"] not in spared for a in attributes):
            return False
    return True


def even_along(e, s):
    """Assignment e wrote cells at or below every attribute s names, so its own totals there are sums already."""
    def below(p, q):
        if p.a["table"] != q.a["table"]:
            return False
        return q.kind == "all" or q.a["column"] == p.a["column"] or q.a["column"] in (p.a.get("below") or ())
    return all(any(below(p, q) for q in e["sc"].parts.values() if rolls_up(q))
               for p in s["sc"].parts.values() if rolls_up(p))


def stays_on_members(spec, dname, name, expr):
    """The expression names only members of utility dimension `dname` and measure `name` itself: all it reads lies in the
    cells an assignment of that measure without a utility member writes."""
    tr = Translator(spec)
    try:
        refs = [tr.resolve(path) for path in paths(parse(expr))]
    except Unsupported:
        return False
    return all(r.m.get("name") == name if r.kind == "measure" else
               r.kind == "member" and (utility_dimension(spec, r) or ("",))[0] == dname for r in refs)


def slices(s):
    """Parts that say where the cells of an assignment lie: not an [All] member, not a subtree (it reaches the bottom)."""
    return [p for p in s["sc"].parts.values() if rolls_up(p) and p.kind in ("members", "level")]


def at_or_below(q, p):
    """Attribute q is attribute p or lies below it."""
    return q.a["table"] == p.a["table"] and (q.a["column"] == p.a["column"] or
                                             q.a["column"] in (p.a.get("below") or ()))


def beside(e, s):
    """Assignment e names an attribute above one that s names (a region before a store, a year before a month), or
    another branch of the same dimension, and nothing at or below it. MD keeps the assigned cells of e that s does not
    touch, a measure step aggregates them from the cells below, which e did not change (measured, ue-regions-linear)."""
    for p in [p for p in s["sc"].parts.values() if rolls_up(p) and p.kind != "all"]:
        mine = [q for q in slices(e) if q.a["table"] == p.a["table"]]
        if mine and not any(at_or_below(q, p) for q in mine):
            return True
    return False


def reaches_below(reader, e, s):
    """Assignment `reader` reads the measure of e only in cells at or below those s names, where e assigned nothing."""
    tables = {q.a["table"] for q in slices(e)}
    ps = [p for p in s["sc"].parts.values() if rolls_up(p) and p.kind != "all" and p.a["table"] in tables]
    return all(any(at_or_below(q, p) for q in slices(reader)) for p in ps)


def utility_dimension(spec, r):
    """(utility dimension, member key) of a resolved member, else None. The default member counts as none is named."""
    for dname, u in (spec.get("utility") or {}).items():
        if str(r.attr.get("table")).lower() == str(u.get("table")).lower():
            if r.by == "key" and r.attr.get("usage") != "CalcItem":
                return dname, str(r.value)
            return dname, next((str(k) for k, c in (u.get("members") or {}).items()
                                if str(c).lower() == str(r.value).lower()), "?")
    return None
