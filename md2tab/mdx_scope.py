"""SCOPE value assignments of an MDX script -> DAX (measure steps and utility-dimension calculation items).

MD semantics reproduced here were measured on the synthetic demo cube (samples/scope-demo, tools/synthetic):
- SCOPE(<subcube>); THIS = <expr>: the subcube is given by the attributes it names. An attribute named with level
  members or a member set is part of the subcube's granularity: cells above it (that attribute not current) aggregate
  the assigned cells with the measure's aggregate function; cells below it (a more detailed related attribute is
  current) keep their previous value. Attributes the subcube does not name are not restricted and not aggregated:
  the expression is evaluated per cell. Non-aggregatable attributes (no All member) only restrict.
- Inside <expr> other measures and other cells see the final state of the script; the cell itself (the assigned measure
  or [Measures].CurrentMember) is the value before this assignment. Overlapping assignments: the later one wins.
- THIS inside <expr> is an error cell in MD, not the value before the assignment: refused (docs/this-right-side.md).
- FREEZE(<subcube>) keeps those cells at their value from before the statement when later assignments change the
  cells below them, inside a SCOPE or on its own (measured on both engines with tools/freeze_probe.py: a FREEZE before
  an assignment keeps the frozen totals; FREEZE(THIS) pins the subcube of its SCOPE). A later assignment that writes a
  frozen cell directly still changes it: after a whole-measure replacement every cell shows the new value.

DAX: a physical measure with assignments keeps its name; its stored aggregation moves to the hidden measure
'<name> Base' and every assignment becomes a hidden step measure '<name> Step <n>' that returns the previous step
outside its subcube, so script order is kept by the chain. A dimension whose members carry no data except the default
member and are filled by SCOPE (a time/utility dimension) becomes a calculation group with one item per member.
What cannot be reproduced exactly is refused with the reason (class C); the steps of a measure are only applied
when every assignment on that measure converts.
"""
import functools
import re

import mdx
import mdx_map
import utility_cells
from mdx_map import LEVEL_B, LEVEL_C, Node, Unsupported, Translator, _ci, dc, lit, mref, parse, result

AGGX = {"sum": "SUMX", "count": "SUMX", "max": "MAXX", "min": "MINX"}


# ---------------------------------------------------------------- utility dimensions (static detection)


def utility_dimensions(ir, cube):
    """{cube dimension name: {"attribute", "default"}} for dimensions whose key attribute is not aggregatable, has a
    default member, and whose other members are filled by SCOPE assignments of the script (shell / utility
    dimension: the fact rows carry only the default member)."""
    if not cube:
        return {}
    script = " ".join(s["text"] for s in mdx.parse_script(cube.get("mdx_script") or "") if s["kind"] == "scope")
    out = {}
    for cd in cube["dimensions"]:
        dim = ir["dimensions"].get(cd["dimension_id"])
        if dim is None:
            continue
        key = next((a for a in dim["attributes"] if a["usage"] == "Key"), None)
        if key is None or key.get("is_aggregatable", True) or not key.get("default_member"):
            continue
        dm = re.search(r"&\[([^\]]+)\]\s*$", key["default_member"])
        if not dm:
            continue
        rx = re.compile(r"\[" + re.escape(cd["name"]) + r"\]\.\[" + re.escape(key["name"]) + r"\]\.&\[([^\]]+)\]",
                        re.I)
        scoped = {k for k in rx.findall(script)} - {dm.group(1)}
        if scoped:
            out[cd["name"]] = {"attribute": key["name"], "default": dm.group(1), "scoped": sorted(scoped)}
    return out


def confirmed_utility(candidates, members):
    """Candidates whose members check_sql.py read from the data, where only the default member has fact rows."""
    out = {}
    for name, u in candidates.items():
        m = members.get(name) or {}
        if m.get("names") and m.get("with_data") is not None and                 {str(x) for x in m["with_data"]} <= {str(u["default"])}:
            out[name] = dict(u, members={str(k): v for k, v in m["names"].items()})
    return out


# ---------------------------------------------------------------- subcubes


class Part:
    """Restriction of one attribute: members (set of values), level (all members), all (All member), subtree."""

    def __init__(self, dim, a, kind, values=None, by="key"):
        self.dim, self.a, self.kind, self.values, self.by = dim, a, kind, values, by
        self.path = []                    # names of the dimension and attribute as the script writes them

    @property
    def id(self):
        return (self.a["table"], self.a["column"])


class Subcube:
    def __init__(self, measures=None, parts=None):
        self.measures = measures          # None = every measure
        self.parts = parts or {}
        self.open = {}                    # attributes named with .Members, the All member included: {id: (dimension, attribute)}

    def intersect(self, other):
        """The subcube of a SCOPE `other` inside this one. MD does not intersect them (measured, nn-* of tools/freeze_probe.py): what
        the inner SCOPE names takes the place of the outer restriction of the same attribute, of the attributes below it and
        of the measures. Only the attributes above that the outer member had set as well stay: [Store].&[2] sets its
        region, so {[Store].&[1], [Store].&[3]} inside it is store 1 when that is the other store of the region. Which
        members belong together is in the data, so a case that depends on it is refused."""
        ms = self.measures if other.measures is None else other.measures
        parts = dict(self.parts)
        named = [(p.dim, p.a) for p in other.parts.values()]

        def replaced(a):
            """The inner SCOPE names attribute a, or one above it (not the key of a dimension with a parent-child hierarchy:
            both restrictions stay, measured, nest-*)."""
            return any(a["table"] == x["table"] and (a["column"] == x["column"] or a["column"] in (x.get("below") or ()) and
                                                     not is_parent_child_key(dim, a)) for dim, x in named)

        def finer(a):
            """The inner SCOPE is on members below attribute a: each of them has a member of a, whatever level was outside."""
            return any(p.kind != "all" and p.a["table"] == a["table"] and p.a["column"] in (a.get("below") or ())
                       for p in other.parts.values())

        def replace(q, p):
            """q gives way to p: refused when an attribute above q keeps the member q gave it, or the level (which matters unless p is on q's
            own attribute and has members of its own)."""
            if q.kind == "all" or q.kind == "level" and p.kind != "all" and p.id == q.id or is_parent_child_key(q.dim, q.a):
                return
            stay = [n for n, x in q.dim["attributes"].items() if x["table"] == q.a["table"] and
                    q.a["column"] in (x.get("below") or ()) and not replaced(x) and not (q.kind == "level" and finer(x))]
            if stay:
                raise Unsupported("nested SCOPE names an attribute again that the outer SCOPE restricts: MD takes the inner members, but only "
                                  f"those with the same {', '.join(f'[{n}]' for n in stay[:3])} as the outer ones; "
                                  "write one SCOPE with the members that are meant")

        for dim, a in other.open.values():
            if any(q.a["table"] == a["table"] and (q.a["column"] == a["column"] or q.a["column"] in (a.get("below") or ()))
                   for q in parts.values()):
                raise Unsupported("nested SCOPE names an attribute with .Members that the outer SCOPE restricts: in MD the All member and "
                                  "all its members take the place of the restriction")
        for k, p in other.parts.items():
            for k2, q2 in self.parts.items():
                if k2 != k and q2.a["table"] == p.a["table"] and q2.a["column"] in (p.a.get("below") or []) and \
                        not is_parent_child_key(q2.dim, q2.a):
                    replace(q2, p)
                    parts.pop(k2, None)
            q = self.parts.get(k)
            if q is None or q.kind == p.kind == "members" and q.by == p.by and p.values <= q.values:
                continue                  # nothing to replace, or only narrower
            if "subtree" in (q.kind, p.kind) and q.kind != "level":
                raise Unsupported("nested SCOPE restricts the same attribute in two incompatible ways")
            replace(q, p)
        parts.update(other.parts)
        return Subcube(ms, parts)


def parent_child(dim, table):
    """The parent attributes (parent-child hierarchies) of a dimension table."""
    return [a for a in dim["attributes"].values() if a.get("path_column") and a["table"] == table]


def is_parent_child_key(dim, a):
    """The key attribute of a dimension with a parent-child hierarchy, or the hierarchy itself (the same members). In
    such a dimension MD does not set the other attributes from the key: on the row of an employee [Title] is still at its
    All member, on the row of a store [Region] is not (measured, all-freeze-parent-child-2026-12-27.txt)."""
    return any(a["key_column"] == x["key_column"] for x in parent_child(dim, a["table"]))


def below(dim, a):
    """Attributes whose current member also sets a member of attribute `a`."""
    return [x for x in dim["attributes"].values() if x["table"] == a["table"] and
            x["column"] in (a.get("below") or ()) and not is_parent_child_key(dim, x)]


def without_idle_alls(sc):
    """The subcube without the All members above a level or a member of the same dimension. They say nothing: MD assigns
    the stores of `[Region].[All], [Store].Members` and sums them up to the regions (measured, ra-region-stores,
    -one-store), and a FREEZE pins the same cells with them and without (fa-*)."""
    named = {q.id for q in sc.parts.values() if q.kind in ("level", "members")}
    return Subcube(sc.measures, {k: p for k, p in sc.parts.items() if p.kind != "all" or
                                 not any((x["table"], x["column"]) in named for x in below(p.dim, p.a))})


def subcube(tr, spec, inner):
    """Parse the argument list of SCOPE(...) / FREEZE(...)."""
    sc = Subcube()

    def add_measures(ms):
        sc.measures = ms if sc.measures is None else sc.measures + [m for m in ms if m not in sc.measures]

    def own_level(r, a):
        """A title or a department through a user hierarchy down to the key of a parent-child dimension is not the member of the
        attribute hierarchy: MD leaves rows of employees and of their managers alone that a step would write (measured, review of
        2026-12-28: 65 to 80 of 1 515 rows). The key level and the All member are the same as without the hierarchy."""
        through = tr.user_hierarchy(r)
        if through and a.get("usage") != "Key":
            tr.no_tree_key(through, "a level above the key")

    def add_beside(items):
        """The arguments of the SCOPE. Two hierarchies with the same attribute cross: only the members in both
        stay (measured, nn-twice-hierarchy), while the members of a set add up."""
        nonlocal sc
        outside, sides = sc, []
        for it in items:
            sc = Subcube()
            add(it)
            if any(k in sc.parts for k in sc.open):
                raise Unsupported("set of one attribute mixes .Members, which includes the All member, with a member or a level")
            sides.append(sc)
        sc = Subcube()
        for side in sides:
            for k, p in side.parts.items():
                q = sc.parts.get(k)
                if q is None or q.kind == "level" and p.kind == "members":
                    sc.parts[k] = p
                elif q.kind == p.kind and q.values == p.values and q.by == p.by or q.kind == "members" and p.kind == "level":
                    continue
                elif "all" in (q.kind, p.kind):
                    raise Unsupported("set of one attribute mixes its All member with members, a level or a subtree")
                else:
                    raise Unsupported("the same attribute twice in one SCOPE, through two hierarchies: MD takes the members in both")
            if side.measures is not None:
                add_measures(side.measures)
            sc.open.update(side.open)
        sc.open = {k: v for k, v in sc.open.items() if k not in sc.parts}     # beside .Members a member is the member
        sc, crossed = outside, sc
        return crossed

    def add(node):
        if node.t == "set":
            for it in node.a[0]:
                add(it)
            return
        if node.t == "tuple":
            one = add_beside(node.a[0])
            for k, p in one.parts.items():      # the tuples of a set add up like its members
                q = sc.parts.get(k)
                if q is not None and q.kind == p.kind == "members" and q.by == p.by:
                    q.values = q.values | p.values
                elif q is None or q.kind == p.kind and q.values == p.values or q.kind == "members" and p.kind == "level":
                    sc.parts[k] = p
                else:
                    raise Unsupported("set of one attribute mixes members with its All member, a level or a subtree")
            if one.measures is not None:
                add_measures(one.measures)
            sc.open.update(one.open)
            return
        if node.t == "paren":
            return add(node.a[0])
        if node.t == "call" and node.a[0] == "MEASUREGROUPMEASURES":
            args = node.a[1]
            if len(args) != 1 or args[0].t != "str":
                raise Unsupported("MeasureGroupMeasures() without a literal name")
            ms = [m for m in spec["measures"].values() if (m.get("group") or "").lower() == args[0].a[0].lower()]
            if not ms:
                raise Unsupported(f"measure group {args[0].a[0]} not in the model")
            return add_measures(ms)
        if node.t == "call" and node.a[0] == "EXCEPT" and len(node.a[1]) == 2:
            base, minus = node.a[1]
            if base.t == "prop" and base.a[1] in ("MEMBERS", "ALLMEMBERS") and base.a[0].t == "path" and \
                    [p[1].lower() for p in base.a[0].a[0]] == ["measures"]:
                sub = Subcube()
                inner_tr = Translator(spec)
                for it in (minus.a[0] if minus.t == "set" else [minus]):
                    s2 = subcube_from_node(inner_tr, spec, it)
                    sub.measures = (sub.measures or []) + (s2.measures or [])
                drop = {id(m) for m in sub.measures or []}
                physical = [m for m in spec["measures"].values() if m.get("group")]
                return add_measures([m for m in physical if id(m) not in drop])
            raise Unsupported("Except() in a SCOPE other than over measures")
        if node.t == "call" and node.a[0] == "DESCENDANTS" and len(node.a[1]) == 1 and node.a[1][0].t == "path":
            r = tr.resolve(node.a[1][0].a[0])
            if r.kind != "member" or r.pc:
                raise Unsupported("Descendants() of something other than a member of a regular hierarchy")
            own_level(r, r.attr)
            p = Part(r.dim, r.attr, "subtree", {r.value}, "key" if r.by == "key" else "name")
            q = sc.parts.get(p.id) or p
            if q.kind == "all":
                raise Unsupported("set of one attribute mixes its All member with a level or a subtree")
            if (q.kind, q.by, q.values) != (p.kind, p.by, p.values):
                raise Unsupported("set of one attribute mixes a subtree with other members")
            sc.parts[p.id] = p
            return
        if node.t == "prop" and node.a[1] in ("MEMBERS", "ALLMEMBERS", "CHILDREN") and node.a[0].t == "path":
            r = tr.resolve(node.a[0].a[0])
            if r.kind == "level":
                a = _ci(r.dim["attributes"], r.level["attribute"])
                own_level(r, a)
                p = Part(r.dim, a, "level")
                if (sc.parts.get(p.id) or p).kind in ("all", "subtree"):
                    raise Unsupported("set of one attribute mixes its All member with a level or a subtree")
                sc.parts[p.id] = p
                return
            if r.kind == "hier" and r.hier.get("attribute_hierarchy"):
                if any(x.get("utility") for x in r.dim["attributes"].values()):
                    raise Unsupported(f"{node.a[1].title()} of a utility dimension in a SCOPE")
                for lv in r.hier["levels"]:     # the All member too: no restriction, but it replaces an outer one
                    a = _ci(r.dim["attributes"], lv["attribute"])
                    sc.open[(a["table"], a["column"])] = (r.dim, a)
                return
            raise Unsupported(f"{node.a[1].title()} of a {r.kind} in a SCOPE")
        if node.t == "path":
            parts = node.a[0]
            if len(parts) in (3, 4) and tr.resolve(parts).kind == "all":    # [All], [(All)].[All] or its own name
                h = tr.resolve(parts[:2])
                if h.kind != "hier":
                    raise Unsupported("All member of an unknown hierarchy")
                for lv in h.hier["levels"]:
                    a = _ci(h.dim["attributes"], lv["attribute"])
                    p = Part(h.dim, a, "all")
                    q = sc.parts.get(p.id)
                    if q is not None and q.kind != "all":
                        raise Unsupported("set of one attribute mixes its All member with members, a level or a "
                                          "subtree")
                    sc.parts[p.id] = p
                return
            r = tr.resolve(parts)
            if r.kind == "measure":
                return add_measures([r.m])
            if r.kind == "member":
                if r.pc:
                    raise Unsupported("parent-child member in a SCOPE value assignment")
                own_level(r, r.attr)
                by = "key" if r.by == "key" else "name"
                p = Part(r.dim, r.attr, "members", {r.value}, by)
                p.path = [x[1].lower() for x in parts[:-1] if x[0] == "ident"]
                q = sc.parts.get(p.id)
                if q is not None and q.kind == "members" and q.by != by:
                    raise Unsupported("set of one attribute mixes member names and keys")
                if q is not None and q.kind != "members":
                    raise Unsupported("set of one attribute mixes members with its All member, a level or a subtree")
                if q is not None and q.kind == "members":
                    q.values = q.values | p.values
                else:
                    sc.parts[p.id] = p
                return
            if r.kind == "level":
                a = _ci(r.dim["attributes"], r.level["attribute"])
                own_level(r, a)
                p = Part(r.dim, a, "level")
                if (sc.parts.get(p.id) or p).kind in ("all", "subtree"):
                    raise Unsupported("set of one attribute mixes its All member with a level or a subtree")
                sc.parts[p.id] = p
                return
            raise Unsupported(f"{r.kind} in a SCOPE")
        if node.t == "range":
            raise Unsupported("member range (A : B) in a SCOPE")
        raise Unsupported(f"SCOPE part {node.t}")

    sc = add_beside([parse(part.strip()) for part in mdx.split_top_level(inner)])
    return sc


def subcube_from_node(tr, spec, node):
    return subcube(tr, spec, mdx_map_text(node))


def mdx_map_text(node):
    """Re-render a parsed path/tuple for subcube() (only paths are needed for EXCEPT over measures)."""
    if node.t == "path":
        return ".".join(f"[{v}]" if k == "ident" else f"&[{v}]" for k, v in node.a[0])
    raise Unsupported("EXCEPT over measures with a non-measure item")


def scope_args(text, word):
    m = re.match(word + r"\s*\((.*)\)\s*$", text.strip(), re.I | re.S)
    if not m:
        raise Unsupported(f"unrecognized {word}")
    return m.group(1)


# ---------------------------------------------------------------- DAX conditions


class Cond:
    """DAX pieces for one subcube in one model."""

    def __init__(self, tr, spec, sc):
        self.tr, self.spec, self.sc = tr, spec, sc

    def lc(self, a, one="column"):
        """Level condition of attribute a written out (not a VAR of the translated expression)."""
        return self.tr.inline(self.tr.level_cond(a, one))

    def on_cell(self):
        """Parts tested on the cell itself: All members and members of a non-aggregatable attribute."""
        return [p for p in self.sc.parts.values() if p.kind == "all" or p.kind == "members" and not self.aggregatable(p)]

    @staticmethod
    def values(p):
        a = p.a
        if p.by == "key":
            return ", ".join(lit(v, a.get("key_numeric")) for v in sorted(p.values, key=str))
        return ", ".join(mdx_map.name_lit(a, v) for v in sorted(p.values, key=str))

    def col(self, p):
        a = p.a
        return dc(a["table"], a["key_column"] if p.by == "key" else a["column"])

    def default_value(self, p):
        d = p.a.get("default_key")
        return lit(d, p.a.get("key_numeric")) if d is not None else None

    def aggregatable(self, p):
        return p.a.get("is_aggregatable", True)

    def grain(self):
        """Parts that define the granularity: level/member restrictions on aggregatable attributes that are not
        above another restricted attribute of the same dimension."""
        ps = [p for p in self.sc.parts.values() if p.kind in ("level", "members") and self.aggregatable(p)]
        out = []
        for p in ps:
            if any(q is not p and q.a["column"] in (p.a.get("below") or []) and q.a["table"] == p.a["table"]
                   for q in ps):
                continue  # p is above another restricted attribute: it only filters
            out.append(p)
        return out

    def beside(self, p):
        """Columns of the attributes of p's table that are neither p's attribute nor above or below it: color beside
        category, day name beside month. Their filters do not make a cell lie below the granularity - MD assigns every
        cell of the level beside them and adds those up. The date column of the date table is never among them: time
        intelligence filters it, and a period that ends inside a month does lie below."""
        low = set(p.a.get("below") or []) | {p.a["column"], p.a["key_column"], p.a.get("copy"),
                                             mdx_map.any_sort(p.a)}
        date = self.spec.get("date") or {}
        if date.get("table") == p.a["table"]:
            low.add(date.get("column"))
        out = []
        for a in p.dim["attributes"].values():
            if a["table"] != p.a["table"] or a.get("usage") in ("Key", "Parent"):
                continue
            cols = [c for c in (a["column"], a["key_column"], mdx_map.any_sort(a)) if c]
            if not low & set(cols) and p.a["column"] not in (a.get("below") or []):   # else a is above p
                out += cols
        return [dc(p.a["table"], c) for c in dict.fromkeys(out)] + self.filtering_tables(p, low)

    def filtering_tables(self, p, low):
        """ALLEXCEPT arguments for the tables that filter p's table through many-to-one relationships, also over further
        tables: REMOVEFILTERS of the table would drop their filters on one side of the comparison only. A table that
        holds attributes of p's own dimension is judged column by column, like p's table."""
        reached, todo = [], [p.a["table"]]
        while todo:
            t = todo.pop()
            for many, one in self.spec.get("table_rels") or ():
                if many == t and one != p.a["table"] and one not in reached:
                    reached.append(one)
                    todo.append(one)
        out = []
        for t in reached:
            own = [a for a in p.dim["attributes"].values() if a["table"] == t]
            if not own:
                out.append(mdx_map.dq(t))
                continue
            for a in own:
                cols = [c for c in (a["column"], a["key_column"], mdx_map.any_sort(a)) if c]
                if a.get("usage") != "Key" and not low & set(cols) and p.a["column"] not in (a.get("below") or []):
                    out += [dc(t, c) for c in cols]
        return list(dict.fromkeys(out))

    def below_grain(self):
        """The cell lies below the granularity -> it keeps its previous value. MD knows the level of every cell; in
        DAX the cell is below a grain attribute when the filter context covers only part of the rows of the grain
        members it touches (one day of a month, a period-to-date that ends inside a month, a date range), or when one
        member of a lower attribute is selected: the only store of a region covers all of it (ue-regions-only)."""
        conds = []
        for p in self.grain():
            if not p.a.get("below"):
                continue  # the key attribute: nothing below it
            key = next((a for a in p.dim["attributes"].values() if a["table"] == p.a["table"] and
                        a.get("usage") == "Key"), None)
            if key is None or key is p.a:
                continue
            k, g = dc(key["table"], key["key_column"]), dc(p.a["table"], p.a["key_column"])
            if not is_parent_child_key(p.dim, key):    # else the row of an employee is not below its title
                # all rows of the members under the filters beside them: those stay
                t, kept = mdx_map.dq(p.a["table"]), self.beside(p)
                clear = f"ALLEXCEPT({t}, {', '.join(kept)})" if kept else f"REMOVEFILTERS({t})"
                conds.append(f"COUNTROWS(VALUES({k})) < COUNTROWS(CALCULATETABLE(VALUES({k}), "
                             f"{clear}, TREATAS(VALUES({g}), {g})))")
            for a in below(p.dim, p.a):
                # FILTERS: one member selected, not several of which one lies in the region (a slicer)
                kc = dc(a["table"], a["key_column"])
                one = " || ".join(f"ISFILTERED({c}) && COUNTROWS(FILTERS({c})) = 1"
                                  for c in dict.fromkeys([dc(a["table"], a["column"]), kc]))
                conds.append(f"({one}) && HASONEVALUE({kc})")
        return list(dict.fromkeys(conds))

    def off_parent_child(self, p):
        """Conditions that no member of a parent-child hierarchy is current: its rows are the level columns of the
        naturalized hierarchy, a tuple member filters the path."""
        out = []
        for a in parent_child(p.dim, p.a["table"]):
            cols = a.get("member_columns") or []
            levels = cols[cols.index(a["path_column"]) + 2:]          # ..., path, depth, level 1, level 2, ...
            out.append(f"NOT ISFILTERED({dc(a['table'], a['path_column'])})")
            out += [f"NOT {self.lc({'table': a['table'], 'column': c, 'key_column': c})}" for c in levels]
        return out

    def cell_conditions(self):
        """Conditions on the cell itself (not on the iterated grain): non-aggregatable members, All members."""
        out = []
        for p in self.on_cell():
            if p.kind == "all":
                # a member of an attribute below has a member of this one too: the row of a store lies in its region.
                # One entry per part (cell_in pairs them); an attribute with a part of its own tests itself
                rigid = next((n for n, a in p.dim["attributes"].items() if a.get("path_column") and
                              a["table"] == p.a["table"] and not a.get("is_aggregatable", True)), None)
                if rigid:
                    raise Unsupported(f"All member of an attribute in a dimension whose parent-child hierarchy [{rigid}] "
                                      "has no All member: MD assigns the rows of the hierarchy too, but leaves a cell "
                                      "empty where the row does not meet the default member of the hierarchy (measured "
                                      "on [Account]: 51 of 99 account numbers); the measure step would show the value there")
                own = {q.a["column"] for q in self.sc.parts.values() if q.kind == "all" and q.a["table"] == p.a["table"]}
                out.append(" && ".join(
                    [f"NOT {self.lc(p.a)}"] +
                    [f"NOT {self.lc(a, 'key_column')}" for a in below(p.dim, p.a) if a["column"] not in own] +
                    (self.off_parent_child(p) if is_parent_child_key(p.dim, p.a) else [])))
            else:
                # the default member only when the attribute is not filtered; several selected members (no All
                # member in MD) are not one cell of the subcube
                d = self.default_value(p) if p.by == "key" else None
                col = self.col(p)
                sel = f"IF(ISFILTERED({col}), SELECTEDVALUE({col}), {d})" if d is not None else \
                    f"SELECTEDVALUE({col})"
                out.append(f"{sel} IN {{{self.values(p)}}}")
        if any(p.kind in ("level", "subtree") and not self.aggregatable(p) for p in self.sc.parts.values()):
            raise Unsupported("level of a non-aggregatable attribute in a SCOPE")
        return out

    def row_conditions(self):
        """Conditions on one grain row, evaluated after context transition (the row's members are current)."""
        out = []
        for p in self.sc.parts.values():
            if p.kind == "members" and self.aggregatable(p):
                out.append(f"SELECTEDVALUE({self.col(p)}) IN {{{self.values(p)}}}")
            elif p.kind == "subtree":
                raise Unsupported("Descendants() set in a value assignment other than THIS = NULL")
        return out

    def grain_table(self):
        """Members at the granularity: key and caption column of each grain attribute (the caption column is the
        one the level conditions test, so it must be filtered after context transition)."""
        tabs = {}
        for p in self.grain():
            tabs.setdefault(p.a["table"], []).extend(dict.fromkeys([p.a["key_column"], p.a["column"]]))
        if not tabs:
            return None
        parts = [f"SUMMARIZE({mdx_map.dq(t)}, " + ", ".join(dc(t, c) for c in cols) + ")" for t, cols in tabs.items()]
        return parts[0] if len(parts) == 1 else "CROSSJOIN(" + ", ".join(parts) + ")"

    def cell_in(self):
        """The cell lies in the subcube (for FREEZE): cell conditions + current members of restricted attributes."""
        out = [c for p, c in zip(self.on_cell(), self.cell_conditions())
               if not p.a.get("utility")]  # a measure always sees the default member of a utility dimension
        grain = {p.id for p in self.grain()}
        for p in self.sc.parts.values():
            if p.a.get("utility"):
                continue
            if p.kind == "members" and self.aggregatable(p):
                sel = f"SELECTEDVALUE({self.col(p)}) IN {{{self.values(p)}}}"
                out.append(f"{self.lc(p.a)} && {sel}" if p.id in grain else sel)
            elif p.kind == "level" and self.aggregatable(p):
                out.append(self.lc(p.a))
            elif p.kind == "subtree":
                raise Unsupported("Descendants() in FREEZE")
        return out


def indent(text, n=4):
    return text.replace("\n", "\n" + " " * n)


def step_dax(cond, value, prev, aggx="SUMX"):
    """IF(cell outside / below the subcube, prev, value at grain aggregated)."""
    grain = cond.grain_table()
    outside = cond.below_grain()
    cell = cond.cell_conditions()
    rows = cond.row_conditions()
    if grain is None:
        if not cell + rows:
            return value
        return f"IF({' && '.join(cell + rows)},\n    {indent(value)},\n    {prev})"
    at_grain = (f"IF({' && '.join(rows)},\n        {indent(value, 8)},\n        {prev})" if rows else value)
    body = f"{aggx}({grain},\n    CALCULATE(\n        {indent(at_grain, 8)}))"
    skip = outside + [f"NOT ({c})" for c in cell]
    if not skip:
        return body
    return f"IF({' || '.join(skip)},\n    {prev},\n    {indent(body)})"


# ---------------------------------------------------------------- planning


def flatten_block(spec, blk):
    """[(statement, subcube or None, error, last recognized subcube)] for one top-level SCOPE block, nested scopes
    combined (Subcube.intersect)."""
    out = []

    def rec(b, parent, err, known):
        cur = sc = None
        try:
            sc = subcube(Translator(spec), spec, scope_args(b["scope"]["text"], "SCOPE"))
            if not err:
                cur = known = parent.intersect(sc) if parent is not None else sc
        except Unsupported as e:
            err = err or f"{e.reason} (in {' '.join(b['scope']['text'].split())[:120]})"
        if cur is None and known is not None:       # refused: the measures an inner SCOPE names are still the ones it writes
            unread = sc is None and re.search(r"\bmeasure", b["scope"]["text"], re.I)
            known = Subcube(None if unread else sc.measures if sc and sc.measures is not None else known.measures, known.parts)
        for ch in b["children"]:
            if ch.get("kind") == "scope_block":
                rec(ch, cur, err, known)
            else:
                # a check of the cells must not count the All members that say nothing
                out.append((ch, without_idle_alls(cur) if cur is not None else None, err, known))

    rec(blk, None, None, None)
    return out


# ---------------------------------------------------------------- FREEZE with no effect

NO_EFFECT_NOTE = ("FREEZE has no effect: a later assignment replaces the whole measure with a constant and MD shows it "
                  "in every cell, frozen or not (measured shapes only, docs/freeze-outside-scope.md). Not carried over.")
CONSTANT = r"(?:NULL|-?\d+(?:\.\d+)?)"


def in_attribute_hierarchy(node, part):
    """The member or All member is written as [Dimension].[Attribute].x, not through a user hierarchy or a shorter
    path."""
    name = next((n for n, a in part.dim["attributes"].items() if a is part.a), None)
    path = [value.lower() for kind, value in node.a[0] if kind == "ident"]
    if part.kind == "all":
        path = path[:-1]
    return name is not None and len(path) == 2 and path[1] == name.lower()


def plain_items(spec, texts):
    """(measure or None, [Part]) when every text is a plain path naming one stored measure or one member of an
    attribute hierarchy, else None."""
    measure, parts = None, []
    for text in texts:
        try:
            node = parse(text.strip())
            if node.t != "path":
                return None
            sc = subcube(Translator(spec), spec, text.strip())
        except Unsupported:
            return None
        if sc.measures is not None:
            if measure is not None or sc.parts or len(sc.measures) != 1:
                return None
            measure = sc.measures[0]
            if not measure.get("group") or not measure.get("name"):
                return None
        elif len(sc.parts) == 1 and in_attribute_hierarchy(node, next(iter(sc.parts.values()))):
            parts += sc.parts.values()
        else:
            return None
    return measure, parts


def freeze_shape(spec, args):
    """(shape, measure name) of a measured FREEZE argument, else None. Shapes: "whole" (the measure alone), "all" (and
    the All member of a key attribute), "member" (and one member of it by key), "every" (the All member, no measure)."""
    args = args.strip()
    texts = mdx.split_top_level(args)
    if len(texts) != 1:
        return None                       # a comma list without parentheses was not measured
    if args.startswith("(") and args.endswith(")"):
        texts = mdx.split_top_level(args[1:-1])
    got = plain_items(spec, texts)
    if got is None:
        return None
    measure, parts = got
    if not parts:
        return ("whole", measure["name"]) if measure else None
    p = parts[0]
    if len(parts) > 1 or not key_attribute(p):
        return None
    if p.kind == "all":
        return ("all", measure["name"]) if measure else ("every", None)
    if measure and p.kind == "members" and p.by == "key" and len(p.values) == 1:
        return "member", measure["name"]
    return None


def key_attribute(p):
    """The aggregatable key attribute of its dimension, nothing below it."""
    return p.a.get("usage") == "Key" and not p.a.get("below") and p.a.get("is_aggregatable", True)


def summed(m):
    """A stored Sum measure: the only kind a FREEZE with no effect was measured on."""
    return bool(m.get("group") and m.get("name")) and (m.get("aggregate") or "sum").lower() == "sum"


# a calculated member property that changes no value
LOOK = {"FORMAT_STRING", "VISIBLE", "DISPLAY_FOLDER", "ASSOCIATED_MEASURE_GROUP"}
READER = (r"\s*\(?\s*(?:\[Measures\]|Measures)\s*\.\s*(\[[^\]]*\]|[A-Za-z_]\w*)"
          r"(?:\s*\*\s*\d+(?:\.\d+)?)?\s*\)?\s*")


def idle_freezes(spec, statements):
    """{statement index of a FREEZE: model names of the measures whose whole replacement it does not hold back}.
    An allowlist over the whole script (docs/freeze-outside-scope.md): the FREEZE is dropped only when EVERY statement
    is recognized as one of the measured forms; anything else, understood or not, keeps the rules of plan(). Nothing
    with a confirmed utility dimension: the variants pv-* with a FREEZE were not measured again since the calculation
    items show the constant."""
    if spec.get("utility") or not statements:
        return {}
    kinds = [s["kind"] for s in statements]
    if kinds.count("scope") != kinds.count("end_scope"):
        return {}
    stored = {m["name"]: m for m in spec["measures"].values() if summed(m)}

    def measure_of(texts):
        """(measure name, [Part]) of plain texts naming one stored Sum measure and members, else (None, [])."""
        got = plain_items(spec, texts)
        if got is None or got[0] is None or got[0]["name"] not in stored:
            return None, []
        return got[0]["name"], got[1]

    def reader_of(expression):
        """Model name of the stored Sum measure an expression reads in a measured form, else None."""
        m = re.fullmatch(READER, expression or "", re.I)
        if not m:
            return None
        return measure_of([f"[Measures].{m.group(1)}" if m.group(1).startswith("[") else
                           f"[Measures].[{m.group(1)}]"])[0]

    freezes, replaced, partial, readers, calcs = [], {}, [], [], []
    for item in mdx_map.scope_blocks(statements):
        kind, index = item["kind"], item["index"]
        if kind == "calculate":
            if index != statements[0]["index"]:
                return {}
        elif kind == "freeze":
            m = re.fullmatch(r"FREEZE\s*\((.*)\)", item["text"].strip(), re.I | re.S)
            shape = freeze_shape(spec, m.group(1)) if m else None
            if shape is None or shape[1] is not None and shape[1] not in stored:
                return {}
            freezes.append((index, *shape))
        elif kind == "create_member":
            path = item.get("member_path") or []
            read = reader_of(item.get("expression"))
            if len(path) != 2 or not item.get("is_measure") or read is None or \
                    set(item.get("properties") or ()) - LOOK or \
                    item["name"].lower() in {k.lower() for k, m in spec["measures"].items() if m.get("group")}:
                return {}
            calcs.append((index, read))
        elif kind == "scope_block":
            m = re.fullmatch(r"SCOPE\s*\((.*)\)", item["scope"]["text"].strip(), re.I | re.S)
            children = item["children"]
            if not m or not children or any(c["kind"] == "scope_block" for c in children):
                return {}
            head = mdx.split_top_level(m.group(1))
            name, parts = measure_of(head)
            if name is None:
                return {}
            texts = [c["text"].strip() for c in children]
            frozen = [bool(re.fullmatch(r"FREEZE\s*\(\s*THIS\s*\)", t, re.I)) for t in texts]
            value = None if frozen[-1] else re.fullmatch(r"THIS\s*=(.*)", texts[-1], re.I | re.S)
            constant = value and re.fullmatch(rf"\s*(?:{CONSTANT}|\(\s*{CONSTANT}\s*\))\s*", value.group(1), re.I)
            member = len(parts) == 1 and parts[0].kind == "members" and parts[0].by == "key" and \
                len(parts[0].values) == 1 and key_attribute(parts[0])
            if len(head) == 1 and constant and (len(texts) == 1 or len(texts) == 2 and frozen[0]):
                if name in replaced:
                    return {}
                replaced[name] = children[-1]["index"]
                if len(texts) == 2:
                    freezes.append((children[0]["index"], "inside", name))
            elif len(head) == 1 and value and len(texts) == 1 and reader_of(value.group(1)):
                readers.append((children[0]["index"], name, reader_of(value.group(1))))
            elif member and texts and frozen == [True]:
                freezes.append((children[0]["index"], "scope", name))
            elif member and constant and len(texts) == 1:
                partial.append((children[0]["index"], name))
            else:
                return {}
        else:
            return {}                             # a set, KPI, cell calculation, ALTER CUBE, anything unknown
    if len(freezes) != 1:
        return {}                                 # two FREEZEs were not measured together
    i, shape, name = freezes[0]
    targets = [target for _, target, _ in readers]
    if len(set(targets)) != len(targets) or set(targets) & (set(replaced) | {n for _, n in partial}):
        return {}
    if shape == "every":
        if readers or partial or not replaced or any(n < i for n in replaced.values()) or \
                any(n < max(replaced.values()) or read not in replaced for n, read in calcs):
            return {}
        return {i: set(replaced)}
    if name not in replaced or replaced[name] < i:
        return {}
    if any(n != name or shape != "whole" or index > i for index, n in partial):
        return {}
    if any(read != name for _, read in calcs):
        return {}
    if any(read != name or target == name or shape != "inside" and index < i for index, target, read in readers):
        return {}
    return {i: {name}}


# every measure, calculated ones included (measured, gp-am-*; [Measures].Members leaves them out, gp-mm-whole)
EVERY_MEASURE = re.compile(r"(?:\[measures\]|\bmeasures)\s*(?:\.\s*(?:\[measureslevel\]|measureslevel\b|levels\s*\(\s*0\s*\))"
                           r"\s*)?\.\s*allmembers\b", re.I)
# a string may give any set (measured, gp-str-*); counts only when the argument names no measure itself
FROM_STRING = re.compile(r"\bstrto(?:set|member|tuple)\s*\(", re.I)
MEASURES_NAMED = re.compile(r"\[measures\]|(?<![\w\[])measures\s*\.|measuregroupmeasures", re.I)
# functions whose arguments after the first only filter, order or remove (measured for Filter and TopCount), IIF, whose
# first one only chooses, and NonEmptyCrossJoin, whose sets after the count only filter (both measured, gp-iif, gp-necj);
# Descendants(<member>, <measure>) = 5 reads the measure as a distance and writes every measure (measured,
# script-writes-2026-12-31.txt), Ancestor(s)(), ParallelPeriod() and LastPeriods() take a number the same way
NARROWING = re.compile(r"\b(filter|order|(?:top|bottom)(?:count|sum|percent)|nonempty|exists|except|head|tail|subset|iif|"
                       r"nonemptycrossjoin|descendants|ancestors?|parallelperiod|lastperiods|drill(?:down|up)(?:level|member)(?:top|bottom)?)\s*\(", re.I)
# the set of Extract() keeps only the hierarchies named after it; the argument of .Lag() or .Item() is a number
EXTRACT = re.compile(r"\bextract\s*\(", re.I)
METHOD = re.compile(r"\.\s*(?:lag|lead|item|levels|properties)\s*\(", re.I)       # not Assembly.Function(<set>)
HAVING = re.compile(r"(?<![.\w&])having\b", re.I)       # {set} HAVING <condition>
# one measure and nothing else, for Except() over lists
ONE_MEASURE = re.compile(r"\s*(?:(?:currentcube\s*\.\s*)?(?P<path>\[measures\]|measures)\s*\.\s*)?(?P<name>\[(?:[^\]]|\]\])*\])\s*", re.I)
MEASURE_SET = re.compile(r"[\s{(]*(?:\[measures\]|measures)\s*\.\s*(?:\[measureslevel\]\s*\.\s*)?(?:all)?members[\s})]*", re.I)


def call_arguments(bare, start):
    """[(start, end)] of the arguments of a call whose text begins at `start`, after its bracket. `bare`: masked()."""
    depth, spans = 0, [start]
    for i in range(start, len(bare)):
        if bare[i] in "({":
            depth += 1
        elif bare[i] in ")}":
            depth -= 1
            if depth < 0:
                break
        elif bare[i] == "," and not depth:
            spans.append(i + 1)
    else:
        i = len(bare)
    return [(b, e - 1) for b, e in zip(spans, spans[1:])] + [(spans[-1], i)]


def measure_list(text, begin, end):
    """[(start, end, identity)] of a list of measures {[Measures].[A], [Measures].[B]} in text[begin:end], None for anything else."""
    while True:
        begin += len(text[begin:end]) - len(text[begin:end].lstrip())
        end -= len(text[begin:end]) - len(text[begin:end].rstrip())
        if text[begin:begin + 1] + text[end - 1:end] not in ("{}", "()"):
            break
        begin, end = begin + 1, end - 1
    out = []
    for item in mdx.split_top_level(text[begin:end]):
        m = ONE_MEASURE.fullmatch(item)
        if not m:
            return None
        out.append((begin, begin + len(item), (bool(m["path"]), m["name"].lower())))
        begin += len(item) + 1
    return out


def all_measures_but(text):
    """(text without the call, lower-case names left out) of `Except([Measures].AllMembers, {[Measures].[X]})`, (text, None) without
    one such call. The call leaves a measure without a name behind: the text still says that it is about measures."""
    bare, found = mdx_map.masked(text), []
    for m in re.finditer(r"\bexcept\s*\(", bare, re.I):
        args = call_arguments(bare, m.end())
        minus = measure_list(text, *args[1]) if len(args) > 1 and MEASURE_SET.fullmatch(text[slice(*args[0])]) else None
        if minus and all(path for _, _, (path, _) in minus):
            found.append((m.start(), args[-1][1] + 1, {mdx.unbracket(name) for _, _, (_, name) in minus}))
    if len(found) != 1:
        return text, None
    (b, e, names), = found
    return text[:b] + "[Measures].[]" + text[e:], names


def subject(text):
    """MDX without the conditions and ordering of its set functions: a measure named only there is not in the set. The
    MDX inside a string (StrToSet) is cut the same way."""
    text = mdx.strip_comments(text)
    bare = mdx_map.masked(text)
    out = list(text)
    for m in NARROWING.finditer(bare):
        args = call_arguments(bare, m.end())
        kept, name = args[:1], m.group(1).lower()
        if name == "iif":
            kept = args[1:]
        elif name == "parallelperiod":
            kept = args[:1] + args[2:]
        elif name == "lastperiods":
            kept = args[1:]
        elif name == "nonemptycrossjoin":       # without a count every set is in the result
            count = bare[slice(*args[-1])].strip("() \t\r\n")
            kept = args[:int(count)] if count.isdecimal() else args
        elif name == "except" and len(args) > 1:        # Except({[A], [B]}, {[B]}) holds [A] only
            left, minus = measure_list(text, *args[0]), measure_list(text, *args[1])
            gone = {n for _, _, n in minus or ()}
            if left and any(n not in gone for _, _, n in left):
                for b, e, n in left:
                    if n in gone:
                        out[b:e] = " " * (e - b)
        for b, e in args:
            if (b, e) not in kept:
                out[b:e] = " " * (e - b)
    for m in EXTRACT.finditer(bare):
        args = call_arguments(bare, m.end())
        if len(args) > 1 and not any(re.search(r"\bmeasures\b", text[b:e], re.I) for b, e in args[1:]):
            out[args[0][0]:args[0][1]] = " " * (args[0][1] - args[0][0])
    for m in METHOD.finditer(bare):
        b, e = m.end(), call_arguments(bare, m.end())[-1][1]
        if not text[b:e].strip().isdecimal():
            out[b:e] = " " * (e - b)
    for m in HAVING.finditer(bare):
        b, e = m.start(), call_arguments(bare, m.end())[0][1]
        out[b:e] = " " * (e - b)

    def inside(m):
        if not m["string"] or not ("(" in m["string"] or HAVING.search(m["string"])):
            return m.group()
        quote = m["string"][0]
        return quote + subject(m["string"][1:-1].replace(quote * 2, quote)).replace(quote, quote * 2) + quote
    return STRING_OR_NAME.sub(inside, "".join(out))


def value_subjects(stmts):
    """mdx.value_target_text() cut to what is in its sets: a measure only taken out or compared (Except, Filter, HAVING) is not
    written."""
    return "\n".join(subject(p) for p in mdx.value_target_parts(stmts))


def adds_calculated_measures(text):
    """AddCalculatedMembers() over a set of measures."""
    bare = mdx_map.masked(text)
    for m in re.finditer(r"\baddcalculatedmembers\s*\(", bare, re.I):
        depth, end = 1, m.end()
        while end < len(bare) and depth:
            depth += {"(": 1, ")": -1}.get(bare[end], 0)
            end += 1
        if MEASURES_NAMED.search(text[m.end():end]):
            return True
    return False


def unquoted_set(text):
    """CREATE SET ... AS '<expression>' with the expression out of its quotes: subject() has to see inside."""
    text = mdx.strip_comments(text)
    # the first AS outside brackets and strings: a set name may hold one ([Same as 'x'])
    m = re.search(r"\bAS\b\s*(?=')", mdx_map.masked(text), re.I)
    quoted = m and re.compile(r"'((?:[^']|'')*)'").match(text, m.end())
    if not quoted:
        return text
    return text[:m.end()] + quoted.group(1).replace("''", "'") + text[quoted.end():]


# a string or a bracketed name, whichever starts first: a bracket inside a string opens no name, an apostrophe inside a
# name ([O'Neil]) no string; a doubled closing character stays inside
STRING_OR_NAME = re.compile(r"""(?P<string>"(?:[^"]|"")*"|'(?:[^']|'')*')|"""
                            r"""(?P<key>&?)(?P<measure>(?:\[measures\]\.)?)\[(?P<name>(?:[^\]]|\]\])*)\]""")


@functools.lru_cache(maxsize=8192)
def mentions(text):
    """(names that may mean a named set, names that may mean a calculated member of another dimension) in lower-case
    MDX. A member is not a key (&[1]), a measure ([Measures].[name]) or a function (name()). The inside of a string is
    read on its own: StrToSet("[MS]") or a quoted definition names what it holds. One pass over the text: a pattern per
    name took minutes on large scripts."""
    sets, members, bare, end = set(), set(), [], 0
    for m in STRING_OR_NAME.finditer(text):
        bare.append(text[end:m.start()])
        end = m.end()
        if m["string"]:
            quote = m["string"][0]
            inner = mentions(m["string"][1:-1].replace(quote * 2, quote))
            sets |= inner[0]
            members |= inner[1]
            continue
        name = m["name"].replace("]]", "]")
        sets.add(name)
        if not m["key"] and not m["measure"]:
            members.add(name)
    bare = " ".join(bare + [text[end:]])
    sets.update(re.findall(r"(?<![\w&])\w+", bare))
    members.update(re.findall(r"(?<![\w&])\w+(?![\w(])(?!\s*\()", bare))
    return frozenset(sets), frozenset(members)


def followed(text, sets, members=None):
    """Lower-cased text followed by the MDX of the named sets and calculated members of other dimensions it reaches,
    directly or through them. `sets`, `members`: {lower-case name: [MDX]}."""
    chunks, seen, i = [text.lower()], set(), 0
    while i < len(chunks):
        for kind, (table, found) in enumerate(zip((sets, members or {}), mentions(chunks[i]))):
            for name in found:
                if name in table and (kind, name) not in seen:
                    seen.add((kind, name))
                    chunks += table[name]
        i += 1
    return "\n".join(chunks)


MDX_PATH = re.compile(r"(\[(?:[^\]]|\]\])*\]|(?<![\w.&])\w+)((?:\s*\.\s*&?\s*(?:\[(?:[^\]]|\]\])*\]|\w+))+)")


def without_members(text, cubes):
    """Text without the paths that are members of a dimension: they name no measure and no named set, whatever their parts are
    called ([Store].[Store].&[1] beside a measure or a set Store). What stays: [Measures]..., [Cube].[Set], and [Set] of
    [Set].Item(0). `cubes`: lower-case names of the cube, which a dimension may share ([Sales].[Region].&[1])."""
    def part(m):
        root, rest = mdx.unbracket(m.group(1)).lower(), re.findall(r"\.\s*(&?\s*(?:\[(?:[^\]]|\]\])*\]|\w+))", m.group(2))
        of_set = [r.lower() in ("item", "current") for r in rest] + [True]
        if root == "measures" or root == "currentcube" or root in cubes and (
                mdx.unbracket(rest[0]).lower() == "measures" or not of_set[0] and of_set[1]):
            return m.group()
        return m.group(1) + "." if of_set[0] else " "
    return MDX_PATH.sub(part, text)


def leaves_the_measure(text, known):
    """The target starts at a measure and goes on to a member the text does not name: [X].NextMember, [X].Level.AllMembers,
    [Measures].[X].Hierarchy.DefaultMember, ([X], <member>).Item(1). A bare [X] may as well be a dimension: then it names no
    measure either."""
    for m in MDX_PATH.finditer(text):
        root, rest = m.group(1), re.findall(r"\.\s*(&?\s*(?:\[(?:[^\]]|\]\])*\]|\w+))", m.group(2))
        name = mdx.unbracket(root).lower()
        if name == "measures":
            if {"defaultmember", "currentmember", "unknownmember", "firstchild", "lastchild"} & {r.lower() for r in rest[1:]}:
                return True
        elif name in known and rest[0][0] not in "[&":
            return True
    bare = mdx_map.masked(text)
    for m in re.finditer(r"\)\s*\.\s*item\s*\(", bare, re.I):
        depth, comma = 0, False
        for i in range(m.start(), -1, -1):
            depth += {")": 1, "}": 1, "(": -1, "{": -1}.get(bare[i], 0)
            comma |= bare[i] == "," and depth == 1
            if not depth:
                break
        if comma and not re.search(r"\w\s*$", bare[:i]):      # a tuple, not the arguments of a function
            return True
    return False


def enclosing_scopes(statements, top, index):
    """Texts of the SCOPE statements open at statement `index` of the block that starts at `top`, outermost first."""
    stack = []
    for s in statements:
        if top <= s["index"] < index:
            if s["kind"] == "scope":
                stack.append(s["text"])
            elif s["kind"] == "end_scope" and stack:
                stack.pop()
    return stack


def stale_readers(spec, statements, by_block, steps, calc_reads, frozen_by, default_pinned=(), idle=()):
    """{model name of a stored measure with steps, or of a calculated measure: reason}: a FREEZE pins it, and something
    it reads (directly or through other measures) is assigned after that FREEZE. MD keeps the old value, the DAX chain
    or formula would show the new one. `default_pinned`: indexes of the FREEZEs that name the default member of every
    utility dimension. `idle`: indexes of the FREEZEs that hold nothing back (idle_freezes)."""
    reads = {n: set(calc_reads.get(n, ())) for n in calc_reads}
    for n, c in steps.items():
        reads[n] = reads.get(n, set()).union(*[st["reads"] for st in c["steps"]])
    known = {k.lower(): m.get("name") for k, m in spec["measures"].items() if m.get("name")}

    def named(text):
        return {known[n] for n in mdx_map.measure_names_in(text, known)}

    utility = spec.get("utility") or {}
    sets = {name: unquoted_set(text) for name, text in (spec.get("_set_mdx") or {}).items()}
    # each definition is cut to what is in it before it is followed: a set named only in a condition is not in the set
    kept = {name: [subject(text).lower()] for name, text in sets.items()}
    sets = {name: [text.lower()] for name, text in sets.items()}
    # a formula also reads what the calculated members of other dimensions it names read (gp-od-*), through sets too
    members = {}
    for found in (spec.get("_created_members") or {}).values():
        for name, expr in found:
            members.setdefault(name.lower(), []).append(expr.lower())

    for n, formula in (spec.get("_calc_mdx") or {}).items():
        reads[n] = reads.get(n, set()) | named(followed(formula, sets, members))

    @functools.lru_cache(maxsize=None)
    def reached(text):
        """A FREEZE argument or a SCOPE head with the sets it holds."""
        return followed(subject(text), kept)

    @functools.lru_cache(maxsize=None)
    def pinned(text):
        """Measures a FREEZE argument or a SCOPE head reaches, also through named sets; calculated ones too."""
        text = reached(text)
        if EVERY_MEASURE.search(text) or adds_calculated_measures(text):
            return set(known.values())
        found = named(text)
        return set(known.values()) if not found and FROM_STRING.search(text) else found

    def every_calculated(index, texts):
        """A FREEZE that says nothing about measures pins every one, the calculated too (measured, gp-every-between);
        the stored ones are refused by plan() itself."""
        if index in idle or any(MEASURES_NAMED.search(reached(t)) for t in texts):
            return set()
        return set(calc_reads)

    def other_member(sc):
        """Utility dimension whose non-default member the assignment fills (a time calculation), else None."""
        if sc is None:
            return None
        try:
            part = utility_part(sc, utility)
        except Unsupported:
            return None
        return part[0] if part and not on_default(spec, sc, utility) else None

    # (statement index, measure name, other_member()); measure None = any; frozen_by also has a FREEZE that names no measure
    pins, assigned = [(i, n) for i, names in frozen_by.items() for n in names], []
    for top, items in by_block.items():
        for st, sc, _, known_sc in items:
            text = st["text"].strip()
            names = {m.get("name") for m in sc.measures} if sc is not None and sc.measures is not None else None
            if re.match(r"FREEZE\b", text, re.I):
                if re.fullmatch(r"FREEZE\s*\(\s*THIS\s*\)", text, re.I):
                    own = names
                    # the innermost SCOPE head that names measures; a set or AllMembers there may hold more than the
                    # resolved subcube, which knows no calculated measure
                    head = None if sc is None else next(
                        (h for h in reversed(enclosing_scopes(statements, top, st["index"])) if pinned(h)), None)
                    if head and (not own or reached(head) != subject(head).lower() or EVERY_MEASURE.search(head)
                                 or adds_calculated_measures(head)):
                        own = set(pinned(head)) | (own or set())
                else:
                    own = pinned(re.sub(r"^FREEZE\b", "", text, flags=re.I)) or names
                if not own and sc is None:   # unreadable SCOPE: the outer subcube, else what the SCOPE heads name
                    own = {m.get("name") for m in known_sc.measures or ()} if known_sc is not None else set()
                    own = own or {n for h in enclosing_scopes(statements, top, st["index"]) for n in pinned(h)}
                own = own or every_calculated(st["index"], enclosing_scopes(statements, top, st["index"]) + [text])
                pins += [(st["index"], n) for n in own or ()]
            elif mdx_map.assigns_cells(st) or not mdx.assigns_property(mdx_map.assignment_body(text)):
                assigned += [(st["index"], n, other_member(sc)) for n in names or [None]]
    for s in statements:
        if s["kind"] == "freeze" and s.get("scope_depth", 0) == 0:
            arg = re.sub(r"^FREEZE\b", "", s["text"].strip(), flags=re.I)
            pins += [(s["index"], n) for n in pinned(arg) or every_calculated(s["index"], [arg])]
        elif s.get("scope_depth", 0) == 0 and mdx_map.assigns_cells(s):   # not VISIBLE(), CAPTION(), an action
            # the IF condition only reads; a target without a measure name (a tuple, a set name) may be any measure
            target = mdx_map.assignment_target(s["text"]) if s["kind"] == "create_cell_calculation" \
                else mdx_map.assignment_left(s["text"])
            try:      # a readable target on another member of a utility dimension counts like the same SCOPE
                sc = subcube(Translator(spec), spec, target)
            except Unsupported:
                sc = None
            assigned += [(s["index"], n, other_member(sc)) for n in named(target) or [None]]
    out, seen_by, dims_by = {}, {}, {}
    for i, x in pins:
        calculated = x in calc_reads      # also with steps of its own: the formula under them would show new values
        if x not in steps and not calculated:
            continue
        # a FREEZE that converts names the default member: assignments on the other members do not touch its frozen
        # cells or what they read there (scope-demo, SC14 before SC17), unless a formula names the dimension
        if x not in seen_by:
            seen_by[x] = closure(reads, x) | {x}
        seen = seen_by[x]
        if utility and x not in dims_by:
            text = " ".join([(spec.get("_calc_mdx") or {}).get(n) or "" for n in seen] +
                            [st["text"] for items in by_block.values() for st, sc, _, _ in items
                             if sc is None or sc.measures is None or {m.get("name") for m in sc.measures} & seen
                             if other_member(sc) is None])
            text = followed(text, sets, members)
            dims_by[x] = mdx_map.mentioned_utility(spec, re.sub(r"FREEZE\s*\((?:[^()]|\([^()]*\))*\)", " ", text,
                                                                flags=re.I))
        named_dims = dims_by.get(x, set())
        # a FREEZE of a calculated measure never converts: without the default member it pins the other members too
        every_member = calculated and i not in default_pinned
        later = sorted({n for n in seen - {x} for j, a, dim in assigned if j > i and a in (n, None)
                        and (dim is None or every_member or dim in named_dims)})
        if later:
            out[x] = (f"a FREEZE pins it before {', '.join(f'[{n}]' for n in later)}, which it reads, is assigned: MD "
                      "keeps the old value")
    return out


def plan(spec, blocks, loose=(), loose_freezes=(), statements=()):
    """Plan the SCOPE blocks with value assignments (top-level blocks of mdx_map.scope_blocks, script order). `loose`:
    value assignments outside SCOPE; none converts, but each changes cells like a refused SCOPE statement.
    `loose_freezes`: FREEZE statements outside SCOPE; they pin cells against the later assignments exactly like a FREEZE
    inside a SCOPE, so they are planned in script order with the blocks.
    Returns {"results": {top block index: result}, "steps": {measure model name: {"base", "steps", "measure"}},
    "groups": [utility calculation groups], "loose": {statement index: what it refuses},
    "freezes": {statement index: result of a FREEZE outside SCOPE},
    "stale_calc": {model name of a calculated measure a FREEZE holds back or an assignment writes that does not convert: reason},
    "doubts": {statement index: model names of the measures whose cells it writes and whose DAX does not show it},
    "uneven": function (stored measure, dimension, attribute, subcube that reads it): its cells do not add up along the attribute}. The last one
    is also left in spec["_uneven"] for the expressions translated after it."""
    utility = spec.get("utility") or {}
    by_block = {b["index"]: flatten_block(spec, b) for b in blocks if b.get("kind") == "scope_block"}
    out = {"results": {}, "steps": {}, "groups": [], "loose": {}, "freezes": {}, "groups_refused": {},
           "stale_calc": {}, "uneven": None, "doubts": {}}
    tainted = {}                 # measure name -> reason of the first refused statement that may assign it
    measure_steps = {}           # md measure name -> [step]
    freezes = {}                 # md measure name -> [(cell condition, step index before freeze)]
    group_items = {}             # utility dim -> {member key: [steps]}
    block_info = {}              # top -> {"kind", "reason", "targets"}
    order = []
    group_failed = {}            # utility dim -> reason (a refused statement on one of its members)
    limits = []                  # refused statements that stay on cells of a non-default member (no taint)
    limited = set()              # indexes of the statements on such cells
    refused = {}                 # index of a refused statement in a SCOPE -> its block, when it may write what the measures show
    elsewhere = set()            # assignments that stay on another member of a utility dimension

    def refuse(info, reason, sc, unread=False, numbers=True, target=""):
        """Record a refused statement and taint everything it may assign: one non-default utility member fails the
        calculation group only (its cells roll up nowhere); anything else also taints the measures of its subcube
        (every measure when unknown; the measures `target`, the left side of the assignment, names as a plain tuple)
        and fails the utility dimensions it restricts, those `target` names, or, with `unread` (a SCOPE not understood),
        those its block mentions: a false hit only leaves the dimension unconverted. `numbers=False`: a cell property,
        which changes no value of the measures. -> False when no measure is tainted."""
        info["reasons"].append(reason)
        udim = None
        if sc is not None:
            try:
                udim = utility_part(sc, utility)
            except Unsupported:
                udim = caption_part(sc, utility)
        dims = {utility_of(p, utility) for p in sc.parts.values()} - {None} if sc is not None else set()
        named = mdx_map.mentioned_utility(spec, info["text"] if unread else target)
        alone = udim and not named
        for dname in dims | named:
            group_failed.setdefault(dname, reason)
            if numbers:
                add_cells(info["dims"], dname, {mdx_map.key_text(udim[1])} if alone else None)
        if not numbers or alone and not on_default(spec, sc, utility):
            return False
        known = {k.lower(): m for k, m in spec["measures"].items()}
        # only a plain path or tuple says what is assigned: a measure in If ... Then or Except() is not the target
        plain = not re.sub(r"\[[^\]]*\]", "", target).strip(" \t\r\n().,&")
        ms = plain and [known[n] for n in mdx_map.measure_names_in(target, known)] or \
            (sc.measures if sc is not None and sc.measures is not None else spec["measures"].values())
        names = {m["name"] for m in ms if m.get("name")}
        tainted.update(dict.fromkeys(names - set(tainted), reason))
        # Measures.Members holds no calculated measure. A target that names no measure reaches them too: added below, from cell_writes()
        every = not (plain and mdx_map.measure_names_in(target, known)) and (sc is None or sc.measures is None)
        info["writes"] |= {m["name"] for m in ms if m.get("name") and (m.get("group") or not every)}
        if dims | named:
            info["measures"] |= names
        return True

    def keep_look(info, text):
        """A cell property that cannot convert changes no number: the value assignments next to it still convert, only
        the look of the cells is lost. A block with nothing else stays refused (see below)."""
        note = f"Cell property not converted, the numbers are not affected: {' '.join(text.split())[:120]}"
        if note not in info["notes"]:
            info["notes"].append(note)
        info["lost"] = True

    frozen_by = {}               # statement index of a FREEZE -> model names of the measures it pins
    deferred = []                # refused FREEZE outside SCOPE: (info, reason, index, its subcube text)
    default_pinned = set()       # statement index of a FREEZE that names the default member of every utility dimension

    idle = idle_freezes(spec, statements)

    def freeze(info, st, sc):
        """FREEZE inside a SCOPE (sc = its subcube) or on its own (sc = None): the pinned cells keep the step before
        it. A form that cannot be reproduced is refused with the measures it may pin."""
        text = st["text"].strip()
        if st["index"] in idle:          # pins nothing: not attached to any step
            info.setdefault("idle", {})[st["index"]] = idle[st["index"]]
            return
        try:
            args = scope_args(text, "FREEZE")
            tr = Translator(spec)
            if re.fullmatch(r"\s*\(?\s*THIS\s*\)?\s*", args, re.I):
                if sc is None:
                    raise Unsupported("FREEZE(THIS) outside a SCOPE")
                fz = sc
            else:
                fz = without_idle_alls(subcube(tr, spec, args))
                for q in sc.parts.values() if sc is not None else ():
                    p = fz.parts.get(q.id)
                    if q.kind in ("level", "all") and any(
                            x["column"] == f.a["column"] and f.kind in ("level", "members") for f in fz.parts.values()
                            if f.a["table"] == q.a["table"] for x in below(q.dim, q.a)):
                        continue          # every store has a region
                    if p is None or q.kind not in ("level", "all") and not (
                            q.kind == p.kind == "members" and q.by == p.by and p.values <= q.values):
                        raise Unsupported("FREEZE inside a SCOPE that restricts other cells: MD pins only those in both "
                                          "(name the members of the SCOPE in the FREEZE too)")
            ms = fz.measures if fz.measures is not None else sc.measures if sc is not None else None
            if ms is None:
                raise Unsupported("FREEZE on every measure")
            for dname, u in utility.items():
                p = next((q for q in fz.parts.values() if q.a.get("utility") == dname), None)
                if p is None or p.kind != "members" or {str(v) for v in p.values} != {str(u["default"])}:
                    raise Unsupported(f"FREEZE on cells of every member of [{dname}]: MD also pins the "
                                      "values of the frozen cells in its other members (time calculations) "
                                      "by script pass order; restrict the FREEZE to the default member "
                                      f"&[{u['default']}] or rewrite by hand")
            default_pinned.add(st["index"])
            for m in ms:
                if not m.get("group"):
                    raise Unsupported("FREEZE on a calculated measure")
            for m in ms:
                freezes.setdefault(m_key(m), []).append((fz, len(measure_steps.get(m_key(m), [])), st["index"]))
            frozen_by[st["index"]] = {m["name"] for m in ms if m.get("name")}
            info["patterns"].add("FREEZE -> frozen cells keep the earlier step")
        except Unsupported as e:
            if sc is not None:
                refuse(info, e.reason, sc)
            else:   # decided after all statements: a FREEZE only matters to the assignments after it
                deferred.append((info, e.reason, st["index"], re.sub(r"^\s*FREEZE\b", "", text, flags=re.I)))

    events = sorted([(top, "block") for top in by_block] + [(s["index"], "freeze") for s in loose_freezes])
    for top, what in events:
        if what == "freeze":
            st = next(s for s in loose_freezes if s["index"] == top)
            info = block_info.setdefault(top, {"reasons": [], "targets": set(), "patterns": set(), "notes": [],
                                               "dims": {}, "measures": set(), "writes": set(),
                                               "text": st["text"].lower()})
            freeze(info, st, None)
            continue
        items = by_block[top]
        info = block_info.setdefault(top, {"reasons": [], "targets": set(), "patterns": set(), "notes": [],
                                           "dims": {}, "measures": set(), "writes": set(),
                                           "text": scope_text(next(b for b in blocks if b.get("index") == top)).lower()})
        order.append(top)
        for st, sc, err, known in items:
            text = st["text"].strip()
            any_property = not mdx_map.assigns_cells(st) and mdx.assigns_property(mdx_map.assignment_body(text))
            if err or sc is None:
                if refuse(info, err or "SCOPE subcube not recognized", known, unread=True, numbers=not any_property):
                    refused[st["index"]] = info
                elif not any_property:
                    elsewhere.add(st["index"])
                continue
            if re.match(r"(FORMAT_STRING|LANGUAGE|BACK_COLOR|FORE_COLOR|FONT_\w+)\s*\(\s*THIS\s*\)", text, re.I):
                try:
                    udim = utility_part(sc, utility)
                except Unsupported as e:
                    udim = caption_part(sc, utility)
                    if not udim:
                        refuse(info, e.reason, sc, numbers=False)
                        continue
                if udim and re.match(r"FORMAT_STRING", text, re.I):
                    fm = re.match(r"FORMAT_STRING\s*\(\s*THIS\s*\)\s*=\s*(\"[^\"]*\"|'[^']*')\s*$", text, re.I)
                    if not fm:
                        refuse(info, "FORMAT_STRING with an expression", sc, numbers=False)
                        continue
                    group_items.setdefault(udim[0], {}).setdefault(udim[1], []).append(
                        {"format": fm.group(1)[1:-1], "index": st["index"], "top": top})
                    if sc.measures is not None:
                        note = "The format of a calculation item applies to every measure; in MD only to the measures " \
                               "of this SCOPE."
                        if note not in info["notes"]:
                            info["notes"].append(note)
                    info["targets"].add(f"calculation item format ({udim[0]})")
                    continue
                if udim:
                    refuse(info, "cell property assignment on a utility member", sc, numbers=False)
                    continue
                keep_look(info, text)
                continue
            if st["kind"] == "freeze" or re.match(r"FREEZE\b", text, re.I):
                freeze(info, st, sc)
                continue
            m = re.match(r"THIS\s*=\s*(.+)$", text, re.I | re.S)
            if not m:
                # a condition decides where a value lands, not where a cell property only changes the look
                target = mdx_map.assignment_left(text) if any_property else mdx_map.assignment_target(text)
                if any_property and not mdx_map.mentioned_utility(spec, target) and \
                        not any(utility_of(p, utility) for p in sc.parts.values()):
                    keep_look(info, text)
                    continue
                if refuse(info, "assignment other than THIS = inside SCOPE", sc, numbers=not any_property, target=target):
                    refused[st["index"]] = info
                elif not any_property:
                    elsewhere.add(st["index"])
                continue
            expr = m.group(1)
            try:
                udim = utility_part(sc, utility)
            except Unsupported as e:
                if refuse(info, e.reason, sc):
                    refused[st["index"]] = info
                else:
                    elsewhere.add(st["index"])
                continue
            if udim and on_default(spec, sc, utility):
                refused[st["index"]] = info
                refuse(info, f"value assignment on the default member of [{udim[0]}]: every measure shows those cells, "
                             "a calculation item only when it is selected", sc)
                continue
            if udim:
                group_items.setdefault(udim[0], {}).setdefault(udim[1], []).append(
                    {"sc": sc, "expr": expr, "index": st["index"], "top": top})
                info["targets"].add(f"calculation item ({udim[0]})")
                elsewhere.add(st["index"])
                continue
            if sc.measures is None:
                reason = "value assignment on every measure (outside a utility dimension)"
                # alone in its block: a block with converted steps next to a refused statement would report as C
                # and no set: .Members, [All] or Descendants() next to a member leave no trace in the subcube, in no open SCOPE
                heads = enclosing_scopes(statements, top, st["index"]) or [next(b for b in blocks if b.get("index") == top)["scope"]["text"]]
                off = off_default_member(spec, sc)
                if off and (any("{" in h for h in heads) or named_again(spec, sc, off, heads)):
                    off = None
                if off:         # the formula of a calculated measure is right everywhere else: review, not refused
                    limited.add(st["index"])
                if off and len(items) == 1:
                    info["reasons"].append(reason)
                    limits.append(off)
                else:
                    refuse(info, reason, sc)
                    if not off:
                        refused[st["index"]] = info
                continue
            for mm in sc.measures:
                if not mm.get("group") and not mm.get("name"):
                    refuse(info, "assignment on a calculated measure that is not in the model", sc)
                    continue
                measure_steps.setdefault(m_key(mm), []).append(
                    {"m": mm, "sc": sc, "expr": expr, "index": st["index"], "top": top,
                     "freezes": list(freezes.get(m_key(mm), []))})
                info["targets"].add(mm["name"])
    for info, reason, idx, target in deferred:
        later = any(s["index"] > idx for steps in measure_steps.values() for s in steps) or \
            any(st["index"] > idx for st in loose) or any(top > idx for top in by_block)
        if later:   # the subcube may be unreadable: its text says which measures it may pin
            refuse(info, reason, None, unread=True, target=target)
        else:
            info["reasons"].append(reason + " (no assignment follows it, nothing else is affected)")
    writes = [w for w in mdx_map.cell_writes(statements, spec["measures"], spec.get("_cube")) if w.statement["kind"] != "freeze"]
    calculated = {k: m["name"] for k, m in spec["measures"].items() if m.get("name") and not m.get("group")}
    reaches_measure = {w.statement["index"]: w for w in writes}
    for i, info in refused.items():
        if i in reaches_measure and reaches_measure[i].unnamed:
            info["writes"] |= {n for k, n in calculated.items() if reaches_measure[i].writes(k)}
    for st in loose:
        target = mdx_map.assignment_target(st["text"])
        info = {"reasons": [], "dims": {}, "measures": set(), "writes": set(), "text": st["text"].lower()}
        try:
            sc = subcube(Translator(spec), spec, target)
        except Unsupported:
            sc = None
        # a readable target says everything through its subcube, like a SCOPE around THIS =
        if not refuse(info, "value assignment outside SCOPE", sc, unread=sc is None, target="" if sc is not None else target):
            elsewhere.add(st["index"])
        elif st["index"] in reaches_measure:
            info["writes"] |= {n for k, n in calculated.items() if reaches_measure[st["index"]].writes(k)}
        out["loose"][st["index"]] = refused_fields(info)
    # measure chains
    bad_measures = {}
    calc_reads = spec.get("_calc_reads") or {}
    # a format overwrites no value, so only the value assignments of the items count
    first_utility = {d: min(v) for d, v in ((d, [s["index"] for items in mem.values() for s in items if "format" not in s])
                                            for d, mem in group_items.items()) if v}
    by_name = {steps[0]["m"]["name"]: steps for steps in measure_steps.values()}
    spec["_assigned"] = out["assigned"] = set(by_name) | {
        mm.get("name") for mem in group_items.values() for items in mem.values() for s in items if "format" not in s
        for mm in (spec["measures"].values() if s["sc"].measures is None else s["sc"].measures)}
    values = {d: {k: [s for s in v if "format" not in s] for k, v in mem.items()} for d, mem in group_items.items()}
    even = utility_cells.Evenness(spec, by_name, values)

    def uneven(n, dim, a, at=None):
        """The final cells of stored measure n do not add up along attribute a: a sum over its members has to visit each
        of them, one filter over the set gives another number. The same question as for an assignment of some members.
        `at`: subcube of the assignment that reads it; assignments on another version do not reach its cells
        (not an attribute of the same table: the members of the set overwrite it)."""
        if not a.get("is_aggregatable", True):    # one member at a time in MD; a step sees several as no member of its own
            return bool(a.get("utility")) or n in by_name    # a calculation group has no key column to filter
        part = Part(dim, a, "members", set())
        parts = {i: p for i, p in (at.parts if at else {}).items()
                 if not p.a.get("is_aggregatable", True) and p.a["table"] != a["table"]}
        return not even.adds_along(n, {"sc": Subcube(None, parts | {part.id: part}), "expr": "0", "index": None})

    spec["_uneven"] = out["uneven"] = uneven
    for key, steps in measure_steps.items():
        m = steps[0]["m"]
        base = f"{m['name']} Base"
        prev = base
        built = []
        try:
            for s in steps:                  # first: the reason that explains the cells MD shows
                if mdx_map.names_this(s["expr"]):
                    raise Unsupported(mdx_map.THIS_IN_EXPRESSION)
            for i, s in enumerate(steps):
                for dname, first in first_utility.items():
                    if s["index"] > first:  # a step never names a utility member: that one is refused or an item
                        raise Unsupported(f"assignment after the [{dname}] assignments: in MD it also overwrites the "
                                          "time calculations of the measure (pass order); move it before them")
                before = even.blocks(m["name"], steps[:i], s) if m.get("group") else None
                s["alls"] = {p.a["table"] for e in steps[:i] for p in e["sc"].parts.values() if p.kind == "all"}
                if before:
                    raise Unsupported(f"assignment of some members after statement #{before['index']} gave the "
                                      "measure values that do not add up: MD recalculates only the totals above those "
                                      "members and leaves the others as they are")
                name = m["name"] if i == len(steps) - 1 else f"{m['name']} Step {i + 1}"
                dax, pats, notes, reads, self_reads = step_measure(spec, s, prev, m)
                check_reads(self_reads, s, steps[i + 1:])
                via = sorted(r for r in reads if m["name"] in closure(calc_reads, r))
                if via:
                    raise Unsupported(f"reads {', '.join(f'[{v}]' for v in via)}, a calculated measure that "
                                      f"depends on [{m['name']}] itself (fine in MD, circular in DAX)")
                built.append({"name": name, "dax": dax, "index": s["index"], "top": s["top"], "patterns": pats,
                              "notes": notes, "reads": reads})
                prev = name
        except Unsupported as e:
            bad_measures[m["name"]] = (s["top"], e.reason)
            continue
        out["steps"][m["name"]] = {"base": base, "steps": built, "measure": m,
                                   "limits": sorted({x["text"] for x in limits})}
    # cycles between chains, also through calculated measures (DAX measures cannot reference each other circularly)
    deps = {n: set().union(*[closure(calc_reads, r) | {r} for st in c["steps"] for r in st["reads"]] or [set()])
            for n, c in out["steps"].items()}
    for n in list(out["steps"]):
        if reaches(deps, n, n):
            c = out["steps"].pop(n)
            bad_measures[n] = (c["steps"][0]["top"], "assignments reference each other in a cycle (circular in DAX)")
    for n, c in out["steps"].items():
        hit = reads_limit(spec, c, limits, calc_reads)
        if hit and n not in bad_measures:
            bad_measures[n] = (c["steps"][0]["top"], f"reads the cells of {hit}, which a refused assignment changes")
    held = stale_readers(spec, statements, by_block, out["steps"], calc_reads, frozen_by, default_pinned, idle)
    model = {k.lower(): m.get("name") or k for k, m in spec["measures"].items()}
    written = {model.get(n.lower(), n): why for n, why in mdx_map.unconverted_writes(
        statements, spec["measures"], elsewhere | limited, spec.get("_cube")).items()}
    held = {n: why for n, why in written.items() if n in calc_reads} | held
    for n, reason in held.items():
        if n in calc_reads:                        # a calculated measure: mdx_map refuses the member itself,
            out["stale_calc"][n] = reason          # its own assignments (steps) go with it
        if n in out["steps"] and n not in bad_measures:
            bad_measures[n] = (out["steps"][n]["steps"][0]["top"], reason)
    for n in tainted:
        if n in out["steps"] and n not in bad_measures:
            bad_measures[n] = (out["steps"][n]["steps"][0]["top"],
                               f"a SCOPE that may assign it is not convertible (see its reason): {tainted[n]}")
    spread = True
    while spread:
        spread = False
        for n, c in out["steps"].items():
            reads = set().union(*[closure(calc_reads, r) | {r} for st in c["steps"] for r in st["reads"]] or [set()])
            hit = sorted((reads & (set(bad_measures) | set(out["stale_calc"]))) - {n})
            if hit and n not in bad_measures:
                bad_measures[n] = (c["steps"][0]["top"], f"reads [{hit[0]}], which is not converted")
                spread = True
    for n, (top, reason) in bad_measures.items():
        out["steps"].pop(n, None)
        block_info[top].setdefault("refused", {})[n] = reason
        block_info[top]["reasons"].append(f"[{n}]: {reason}")
        # every other block that assigns this measure is not applied either
        for k, steps in measure_steps.items():
            if steps[0]["m"]["name"] == n:
                for s in steps:
                    if s["top"] != top:
                        block_info[s["top"]]["reasons"].append(
                            f"[{n}] is not converted (another assignment on it is not convertible)")
    for st in (s for c in out["steps"].values() for s in c["steps"]):
        bi = block_info[st["top"]]
        bi["patterns"].update(st["patterns"])
        bi["notes"] += [x for x in st["notes"] if x not in bi["notes"]]
    known = {k.lower(): m["name"] for k, m in spec["measures"].items() if m.get("name")}
    # utility dimensions -> calculation groups (not at all when one statement on its members is refused)
    for dname, members in group_items.items():
        try:
            lost = {**dict.fromkeys(tainted, ""), **bad_measures, **out["stale_calc"]}
            for k, steps in values[dname].items():
                for s in steps:
                    direct = {known[x] for x in mdx_map.measure_names_in(s["expr"], known)}
                    read = set().union(direct, *[closure(calc_reads, n) for n in direct]) & set(lost)
                    if read:
                        raise Unsupported(f"the assignment of [{dname}].&[{k}] reads "
                                          + ", ".join(f"[{n}]" for n in sorted(read)) + ", which is not converted")
            if len([d for d, mem in values.items() if any(mem.values())]) > 1 and any(values[dname].values()):
                raise Unsupported("the script assigns members of more than one utility dimension ("
                                  + ", ".join(f"[{d}]" for d in sorted(values)) + "): in MD the later assignment wins where "
                                  "they meet and each reaches every member of the other one, nested calculation items do not "
                                  "(not measured)")
            if dname in group_failed:
                raise Unsupported(f"[{dname}] is not converted: a statement on one of its members is not "
                                  f"convertible ({group_failed[dname]})")
            g = utility_group(spec, dname, utility[dname], members,
                              {n: steps for n, steps in by_name.items() if n in out["steps"]}, even)
            g["statements"] = sorted({s["index"] for k, steps in members.items() for s in steps
                                      if str(k) != str(utility[dname]["default"])})
            out["groups"].append(g)
            for it in g["items"]:
                for top in it["tops"]:
                    bi = block_info[top]
                    bi["patterns"].update(it["patterns"])
                    bi["notes"] += [x for x in it["notes"] if x not in bi["notes"]]
        except Unsupported as e:
            out["groups_refused"][dname] = e.reason
            for items in members.values():
                for s in items:
                    block_info[s["top"]]["reasons"].append(e.reason)
                    # no group: every member it would have filled stays empty in the model
                    add_cells(block_info[s["top"]]["dims"], dname,
                              {mdx_map.key_text(k) for k, steps in members.items()
                               if any("format" not in x for x in steps)} - {mdx_map.key_text(utility[dname]["default"])})
    used_freezes = {f[2] for c in out["steps"].values() for s in measure_steps.get(m_key(c["measure"]), [])
                    for f in s["freezes"]}
    for top in order:
        info = block_info[top]
        own = {i for i in frozen_by if i in {st["index"] for st, *_ in by_block[top]}}
        if own and not info["targets"] and not own & used_freezes and not info["reasons"]:
            info["reasons"].append("FREEZE with no converted later assignment on the frozen measures")
        for i in own & used_freezes:
            info["targets"] |= {n for n in frozen_by[i] if n in out["steps"]}
        dropped = set().union(*info.get("idle", {}).values()) if info.get("idle") else set()
        left = sorted(dropped - set(out["steps"]))
        if left:
            info["reasons"].append(idle_not_converted(left))
        if info.get("lost") and not info["targets"] and not info["patterns"]:
            info["reasons"].append("cell property assignment with nothing else to convert in the SCOPE")
        stmt_text = next(b for b in blocks if b.get("index") == top)
        original = scope_text(stmt_text)
        obj = f"SCOPE #{top}"
        if dropped and not info["reasons"]:
            info["notes"] += [NO_EFFECT_NOTE] if NO_EFFECT_NOTE not in info["notes"] else []
        if info["reasons"]:
            out["results"][top] = result("SCOPE", obj, LEVEL_C, "manual", "measure", original=original,
                                         reason="; ".join(dict.fromkeys(info["reasons"])),
                                         notes=SCOPE_C_NOTES) | refused_fields(info)
            if info.get("refused"):               # the exact reason per measure, for the conversion report
                out["results"][top]["measures_refused"] = info["refused"]
        elif dropped and not info["targets"]:       # the block is only the FREEZE
            out["results"][top] = result("SCOPE", obj, LEVEL_B, "dropped", "none", original=original,
                                         notes=info["notes"]) | {"no_effect": sorted(dropped),
                                                                 "freezes": sorted(info["idle"])}
        else:
            parts = [f"-- measure [{s['name']}] (statement #{s['index']})\n{s['dax']}"
                     for c in out["steps"].values() for s in c["steps"] if s["top"] == top]
            parts += [f"-- calculation item {g['table']}[{it['name']}]\n{it['dax']}"
                      for g in out["groups"] for it in g["items"] if top in it["tops"]]
            out["results"][top] = result("SCOPE", obj, LEVEL_B, "pattern",
                                         "measure steps / calculation items (" + ", ".join(sorted(info["targets"]))
                                         + ")", original=original, patterns=sorted(info["patterns"]),
                                         notes=info["notes"], dax="\n\n".join(parts) or None)
            if dropped:
                out["results"][top] |= {"no_effect": sorted(dropped), "freezes": sorted(info["idle"])}
    for st in loose_freezes:
        idx, info = st["index"], block_info[st["index"]]
        obj, original = f"statement #{idx}", st["text"]
        pinned = frozen_by.get(idx, set())
        applied = sorted(n for n, c in out["steps"].items() if n in pinned and
                         any(f[2] == idx for s in measure_steps.get(m_key(c["measure"]), []) for f in s["freezes"]))
        left = sorted(idle.get(idx, set()) - set(out["steps"]))
        if left:
            info["reasons"].append(idle_not_converted(left))
        if idx in idle and not left:
            r = result("FREEZE", obj, LEVEL_B, "dropped", "none", original=original, notes=[NO_EFFECT_NOTE])
            r |= {"no_effect": sorted(idle[idx]), "freezes": [idx]}
        elif info["reasons"]:
            r = result("FREEZE", obj, LEVEL_C, "manual", "measure", original=original,
                       reason="; ".join(dict.fromkeys(info["reasons"])), notes=SCOPE_C_NOTES) | refused_fields(info)
        elif applied:
            r = result("FREEZE", obj, LEVEL_B, "pattern", "measure steps (" + ", ".join(applied) + ")",
                       original=original, patterns=sorted(info["patterns"]),
                       notes=["The frozen cells keep the step before the FREEZE in the later steps of the measure."])
        else:
            # pins nothing that a converted step changes later; a refused later statement on the measure keeps it C
            later = sorted(n for n in pinned if n in bad_measures or n in tainted)
            r = result("FREEZE", obj, LEVEL_C, "manual", "ETL or redesign", original=original,
                       reason=(f"FREEZE pins values between script passes; the frozen measure "
                               f"{', '.join(f'[{n}]' for n in later)} is not converted" if later else
                               "FREEZE with no later converted assignment on the frozen measures: nothing to "
                               "convert, it pins cells only against later script passes"))
        r["statements"], r["pinned"] = [idx], applied
        out["freezes"][idx] = r
    for w in writes:            # the measures whose cells an assignment writes that is no step of theirs
        i = w.statement["index"]
        if i not in elsewhere:
            out["doubts"][i] = sorted(m["name"] for k, m in spec["measures"].items() if m.get("name") and w.writes(k)
                                      and not any(s["index"] == i for s in out["steps"].get(m["name"], {"steps": ()})["steps"]))
    return out


def idle_not_converted(names):
    return ("FREEZE would have no effect on a whole replacement, but " + ", ".join(f"[{n}]" for n in names) +
            " is not converted")


def refused_fields(info):
    """What a refused statement leaves for the dependency rule of mdx_map.script_dependencies."""
    return {"refused_dims": {d: k if k is None else sorted(k) for d, k in info["dims"].items()},
            "refused_measures": sorted(info["measures"]), "refused_writes": sorted(info["writes"])}


SCOPE_C_NOTES = ["MD evaluates assignments in script order; the converter only rewrites them when every assignment "
                 "on the measure has a proven DAX equivalent. Otherwise materialize the values in ETL or rewrite "
                 "the measure by hand and validate it per level (validate_scope.py)."]


class AllAsMember(Translator):
    """Reads `[Dim].[Attribute].[All]` as a member named All: as a default member it replaces the default of the
    project, so it must not look like "no default set"."""

    def resolve(self, parts):
        r = super().resolve(parts)
        if r.kind != "all" or not r.hier.get("attribute_hierarchy"):
            return r
        return mdx_map.Ref("member", dim=r.dim, attr=_ci(r.dim["attributes"], r.hier["levels"][0]["attribute"]),
                           by="ident", value="All", pc=False)


def script_default(spec, attr):
    """(known, default): `known` is False when an ALTER CUBE default member cannot be read (a dynamic expression, a
    quoted string, an unknown member), since it may be the default of any attribute. `default` is (by, lower-cased
    value) of the last default the script sets on the attribute, None when it sets none."""
    tr = AllAsMember(spec)
    default = None
    for text in spec.get("_script_defaults") or []:
        try:
            node = parse(text)
            r = tr.resolve(node.a[0]) if node.t == "path" else None
        except Unsupported:
            r = None
        if r is None or r.kind != "member":
            return False, None
        if r.attr["table"] == attr["table"] and r.attr["column"] in (attr.get("below") or []):
            return False, None    # a default below the attribute: it may lie in the member the SCOPE names
        if (r.attr["table"], r.attr["column"]) == (attr["table"], attr["column"]):
            default = ("key" if r.by == "key" else "name"), str(r.value).lower()
    return True, default


def add_cells(cells, dname, keys):
    """Note refused cells of a dimension: `keys` are members, None any cell of it."""
    cells[dname] = None if keys is None or cells.get(dname, ()) is None else set(cells.get(dname, ())) | keys


def default_keys(spec, dname, u):
    """(key_text() of the default members of a utility dimension, certain): the member with the fact rows and those the
    script sets. Defaults of other dimensions do not count. `certain` is False when a default of this dimension cannot
    be read: a dynamic expression whose ALTER CUBE names the dimension, a member of another attribute, an unknown
    caption."""
    tr = AllAsMember(spec)
    keys, certain = {mdx_map.key_text(u["default"])}, True
    members = (u.get("members") or {}).items()
    for text in spec.get("_script_defaults") or []:
        try:
            node = parse(text)
            r = tr.resolve(node.a[0]) if node.t == "path" else None
        except Unsupported:
            r = None
        if r is None or r.kind != "member":
            if r is None and any(text in a and dname in mdx_map.mentioned_utility(spec, a)
                                 for a in spec.get("_script_alters") or []):
                certain = False
            continue
        if str(r.attr.get("table")).lower() != str(u.get("table")).lower():
            continue
        found = []
        if r.attr.get("utility") or r.attr.get("usage") == "CalcItem":
            found = [r.value] if r.by == "key" else [k for k, c in members if str(c).lower() == str(r.value).lower()]
        keys |= {mdx_map.key_text(k) for k in found}
        certain = certain and bool(found)
    return keys, certain


def on_default(spec, sc, utility):
    """The one utility member of subcube sc may be a default member. Its cells are what every measure shows, so an
    assignment there changes the measures, not only the item."""
    p = next(q for q in sc.parts.values() if utility_of(q, utility))
    dname = utility_of(p, utility)
    keys, certain = default_keys(spec, dname, utility[dname])
    by_caption = caption_part(sc, utility)
    values = [by_caption[1]] if by_caption else p.values
    return not certain or bool({mdx_map.key_text(v) for v in values} & keys)


def named_again(spec, sc, limit, heads):
    """The open SCOPEs name the dimension of `limit` (off_default_member()) beside the member itself, so that its other members
    may come back: an inner SCOPE([Version].[Version].Members), also of an attribute above it, or the same hierarchy twice in
    one SCOPE. Another hierarchy in the SCOPE of the member only narrows it."""
    path = next((p.path for p in sc.parts.values() if p.kind == "members" and p.path and member_limit(p)["text"] == limit["text"]), None)
    if not path:
        return True
    for h in heads:
        own = [m for m in MDX_PATH.finditer(h) if mdx.unbracket(m.group(1)).lower() == path[0]]
        if not own:
            continue
        try:
            alone = off_default_member(spec, without_idle_alls(subcube(Translator(spec), spec, scope_args(h, "SCOPE"))))
        except Unsupported:
            alone = None
        same = [m for m in own if re.match(r"\s*\.\s*(\[(?:[^\]]|\]\])*\]|\w+)", m.group(2)) and mdx.unbracket(
            re.match(r"\s*\.\s*(\[(?:[^\]]|\]\])*\]|\w+)", m.group(2)).group(1)).lower() == path[1]] if len(path) > 1 else own
        if len(same) > 1 or not alone or alone["text"] != limit["text"]:
            return True
    return False


def member_limit(p):
    """A refused statement that stays on the cells of part p: `text` for the report, `tokens` to find what reads them."""
    tokens = {p.a["table"].lower(), p.a["column"].lower()} | set(p.path)
    if p.by != "key":
        tokens |= {str(v).lower() for v in p.values}
    return {"text": f"'{p.a['table']}'[{p.a['column']}] = " + ", ".join(sorted(str(v) for v in p.values)),
            "tokens": sorted(tokens)}


def canon(p, value):
    """Member value as compared with a default: names without case, numeric keys without leading zeros."""
    v = str(value).lower()
    return str(int(v)) if p.by == "key" and p.a.get("key_numeric") and v.isdigit() else v


def off_default_member(spec, sc):
    """member_limit() when the subcube lies only on cells of a calculated member the script creates on a dimension, or
    of a non-default member of a non-aggregatable attribute with nothing above it, else None. Neither rolls up into
    other members, so an assignment there cannot write to other cells: a refused one is reported on its own block and
    does not stop the assignments of the measures elsewhere (reads_limit covers reading those cells). Anything not
    proven stays None: an unreadable default, a default in another form than the SCOPE names, other members of the
    same dimension in the subcube (a set is a union, not an intersection). A default member set in a role is not
    considered: for that role the member is the default."""
    parts = list(sc.parts.values())
    for p in parts:
        if p.kind != "members" or not p.values:
            continue
        if any(q is not p and q.dim is p.dim and q.kind == "members" for q in parts):
            return None
        values = {canon(p, v) for v in p.values}
        if p.a.get("usage") == "CalcItem":
            known, default = script_default(spec, p.a)
            if not known or (default is not None and default[1] in values):
                return None
            if all((p.a["table"].lower(), v) in (spec.get("_script_members") or ()) for v in values):
                return member_limit(p)
            continue
        if p.a.get("is_aggregatable", True) or set(p.a.get("overwrite") or []) - set(p.a.get("below") or []):
            continue
        known, default = script_default(spec, p.a)
        if not known:
            return None
        if default is None and p.by == "key" and p.a.get("default_key") is not None:
            default = ("key", str(p.a["default_key"]).lower())
        if default is not None and default[0] == p.by and canon(p, default[1]) not in values:
            return member_limit(p)
    return None


def reads_limit(spec, chain, limits, calc_reads):
    """Text of the first limit whose cells the chain may read. A refused assignment changes those cells and the
    expression sees the final state of the script, so a read of them is wrong on the measure's own cells. Decided on
    the text of the steps and of the calculated measures they read: a false hit only keeps the measure unconverted."""
    mdx_text = spec.get("_calc_mdx") or {}
    names = {chain["measure"]["name"]}
    for st in chain["steps"]:
        names |= st["reads"]
    for n in list(names):
        names |= closure(calc_reads, n)
    text = " ".join([st["dax"] for st in chain["steps"]] + [mdx_text.get(n, "") for n in names]).lower()
    text += " ".join(v.lower() for k, v in (spec.get("_set_mdx") or {}).items() if k in text)
    return next((x["text"] for x in limits if any(t in text for t in x["tokens"])), None)


def scope_text(blk):
    return blk["scope"]["text"] + ";\n" + ";\n".join(
        (c["scope"]["text"] if c.get("kind") == "scope_block" else c["text"]) for c in mdx_map.flatten(blk)) + \
        ";\nEND SCOPE"


def m_key(m):
    return m["name"]


def has_arithmetic(node):
    if node.t == "bin" and node.a[0] in ("+", "-", "*", "/", "^"):
        return True
    if node.t == "un" and node.a[0] == "-":
        return True
    for x in node.a:
        if isinstance(x, Node) and has_arithmetic(x):
            return True
        if isinstance(x, list) and any(isinstance(y, Node) and has_arithmetic(y) for y in x):
            return True
    return False


def closure(graph, start):
    """Everything start reaches in graph (a dict of sets), not including start unless it is on a cycle."""
    seen, todo = set(), list(graph.get(start, ()))
    while todo:
        x = todo.pop()
        if x not in seen:
            seen.add(x)
            todo += list(graph.get(x, ()))
    return seen


def reaches(deps, start, target, seen=None):
    seen = seen or set()
    for d in deps.get(start, ()):
        if d == target:
            return True
        if d not in seen and d in deps:
            seen.add(d)
            if reaches(deps, d, target, seen):
                return True
    return False


def utility_of(p, utility):
    """Utility dimension of part p, also for another attribute of the dimension and when a member of the dimension is
    named by its caption (it resolves as a calculation item; a member the script creates there has another caption and
    is not one), else None."""
    attrs = (p.dim or {}).get("attributes") or {} if p.a.get("usage") != "CalcItem" else {}
    for dname, u in utility.items():
        if p.a.get("utility") == dname or any(a.get("utility") == dname for a in attrs.values()):
            return dname
        if p.a.get("usage") == "CalcItem" and str(p.a.get("table")).lower() == str(u.get("table")).lower():
            captions = {str(c).lower() for c in (u.get("members") or {}).values()}
            if not captions or {str(v).lower() for v in p.values or ()} & captions:
                return dname
    return None


def utility_part(sc, utility):
    """(dimension, member key) when the subcube names one member of one utility dimension, None when it restricts
    none; any other restriction of a utility dimension cannot become a calculation item."""
    named = [(utility_of(p, utility), p) for p in sc.parts.values()]
    named = [(d, p) for d, p in named if d]
    if len({d for d, _ in named}) > 1:
        raise Unsupported("SCOPE on more than one utility dimension")
    for dname, p in named:
        if len(named) > 1 or not p.a.get("utility") or p.kind != "members" or p.by != "key" or len(p.values) != 1:
            raise Unsupported(f"SCOPE on [{dname}] other than one member by key")
        return dname, next(iter(p.values))
    return None


def caption_part(sc, utility):
    """(dimension, member key) when the subcube restricts a utility dimension only by the caption of one of its members,
    the same cells as utility_part() by key, else None: a caption several members share says no one member."""
    named = [(d, p) for d, p in ((utility_of(p, utility), p) for p in sc.parts.values()) if d]
    if len(named) != 1 or named[0][1].kind != "members" or len(named[0][1].values or ()) != 1:
        return None
    dname, p = named[0]
    if p.a.get("usage") != "CalcItem" and (not p.a.get("utility") or p.by == "key"):
        return None
    caption = str(next(iter(p.values))).lower()
    keys = [k for k, c in (utility[dname].get("members") or {}).items() if str(c).lower() == caption]
    return (dname, keys[0]) if len(keys) == 1 else None


# ---------------------------------------------------------------- one measure step


def filled_without_data(node):
    """The expression may give a value where every measure it reads is empty: a number added, CoalesceEmpty() with one,
    a branch that is one."""
    f = filled_without_data
    if node.t in ("num", "bool", "str", "is"):
        return True
    if node.t == "paren":
        return f(node.a[0])
    if node.t == "un":
        return f(node.a[1])
    if node.t == "bin":
        op, a, b = node.a
        if op == "*":
            return f(a) and f(b)
        return f(a) if op == "/" else f(a) or f(b)        # MDX: a value over an empty divisor is an infinity
    if node.t == "case":
        return any(f(r) for _, r in node.a[1]) or node.a[2] is not None and f(node.a[2])
    if node.t == "call":
        name, args = node.a
        if name == "IIF" and len(args) == 3:
            return f(args[1]) or f(args[2])
        if name == "ISEMPTY":
            return True
        return name in ("COALESCEEMPTY", "ABS", "INT", "ROUND", "EXP", "SQRT", "DIVIDE") and any(map(f, args))
    return False


def reaches_blank_row(cond):
    """The granularity is a whole level or members of an attribute above the key: rows without a value of another
    attribute of the dimension lie in it."""
    return any(p.kind == "level" or p.a.get("below") for p in cond.grain())


CONSTANT_ON_LEVEL = ("A constant assigned to a level or to members above the key: MD also writes it to the unknown member of the attribute, "
                     "hidden or not, and counts it in the totals; the Tabular table has only the values of its rows (a "
                     "blank one where a row has none, which MD does not show while the unknown member is hidden). Totals "
                     "above the level and the blank row can differ by that constant (measured on [Product]: color total 77 "
                     "in MD, 70 in Tabular).")


def step_measure(spec, s, prev, m):
    """DAX of one assignment step on a physical measure."""
    sc, text = s["sc"], s["expr"]
    tr = Translator(spec if m.get("group") else dict(spec, _calc_member="assigned"), "custom_member")
    tr.at = sc
    cond = Cond(tr, spec, sc)
    reads, self_reads = set(), []
    if re.fullmatch(r"\s*NULL\s*", text, re.I):
        subtree = [p for p in sc.parts.values() if p.kind == "subtree"]
        if subtree:
            if s["freezes"]:
                raise Unsupported("THIS = NULL on Descendants() after a FREEZE of the same measure")
            return null_subtree(tr, cond, subtree, prev, m), ["THIS = NULL on Descendants() -> KEEPFILTERS(NOT ...)"], \
                [], reads, []
        value = "BLANK()"
        g = cond.grain()
        # not over a value on the All member of the dimension: with a filter left the previous step still shows that one
        # (measured, seq-all-one-then-null)
        if len(g) == 1 and g[0].kind == "members" and not g[0].a.get("below") and not s["freezes"] and \
                g[0].a["table"] not in s.get("alls", ()) and \
                (m.get("aggregate") or "").lower() in ("sum", "count") and m.get("group") and \
                len([p for p in sc.parts.values() if p.kind in ("members", "level", "subtree")
                     and cond.aggregatable(p)]) == 1:
            # null-out of members of a key-level attribute of an additive measure = drop those members
            body = f"CALCULATE({mref(prev)}, KEEPFILTERS(NOT {cond.col(g[0])} IN {{{cond.values(g[0])}}}))"
            cells = cond.cell_conditions()
            dax = f"IF({' && '.join(cells)},\n    {body},\n    {mref(prev)})" if cells else body
            tr.use("THIS = NULL on members -> KEEPFILTERS(NOT ...)", LEVEL_B,
                   "Null-out of members at the most detailed level of their dimension for a Sum/Count measure: the "
                   "members are removed from the filter, so their parents and totals exclude them, as in MD.")
            return dax, tr.patterns, tr.notes, reads, []
    else:
        self_reads = same_measure_reads(tr, parse(text), m)
        value = tr.translate(text)
        reads = {r for r in measure_refs(spec, value) if r != m["name"]}
        value = replace_measure(value, m["name"], mref(prev)).replace(mdx_map.CURRENT_MEASURE, mref(prev))
        value = value.replace(mdx_map.OWN_FORMULA, mref(prev_name(m, 0)))
    if value != "BLANK()" and reaches_blank_row(cond) and \
            (filled_without_data(parse(text)) or not reads and mref(prev) not in value):
        tr.notes.append(CONSTANT_ON_LEVEL)
    if not m.get("group"):
        # calculated measure: MD evaluates it per cell; the assignment applies only to cells at the subcube's
        # granularity (measured: no aggregation above it, cells below keep the formula)
        if s["freezes"]:
            raise Unsupported("FREEZE on a calculated measure")
        test = cond.cell_in() + [f"NOT ({c})" for c in cond.below_grain()]
        dax = f"IF({' && '.join(test)},\n    {indent(value)},\n    {mref(prev)})" if test else value
        tr.use("SCOPE assignment on a calculated measure -> override at the subcube's granularity", LEVEL_B,
               "Calculated measures are not aggregated in MD: the assignment replaces the formula only in cells at "
               "the subcube's granularity (level current, filter not below it); other cells keep the formula.")
        return dax, tr.patterns, tr.notes, reads, self_reads
    aggx = AGGX.get((m.get("aggregate") or "sum").lower())
    if aggx is None and cond.grain():
        raise Unsupported(f"measure aggregate {m.get('aggregate')} cannot be re-aggregated above the SCOPE grain")
    dax = step_dax(cond, value, mref(prev), aggx or "SUMX")
    for fz, before, _ in s["freezes"]:
        # measured shape only (tools/freeze_probe.py): the FREEZE pins the [All] member of an attribute this assignment
        # restricts to members or a level, so its frozen cells lie above the assigned ones and only aggregate them. A
        # later assignment that writes frozen cells directly still changes them in MD (whole-measure variant): refused.
        mine = s["sc"].parts
        # only the key attribute of its table (nothing below it): an [All] of a higher attribute (Region, Year) does
        # not contain the cells below its members in MD (measured for an assignment, never for a FREEZE)
        if not any(p.kind == "all" and not p.a.get("below") and p.id in mine and mine[p.id].kind in ("members", "level")
                   for p in fz.parts.values() if not p.a.get("utility")):
            raise Unsupported("FREEZE whose cells a later assignment may write or aggregate other than from below "
                              "an [All] member; MD lets a direct assignment change frozen cells (not reproduced)")
        fcond = Cond(tr, spec, fz)
        fc = fcond.cell_in() + [f"NOT ({c})" for c in fcond.below_grain()]  # MD freezes the subcube's cells only
        frozen = prev_name(m, before)
        dax = f"IF({' && '.join(fc)},\n    {mref(frozen)},\n    {indent(dax)})"
    tr.use("SCOPE assignment -> measure step", LEVEL_B,
           "Assignment = a step of the measure: outside the subcube the previous step, at the subcube's granularity "
           "the expression, above it the cells at that granularity aggregated with the measure's aggregate function, "
           "below it the previous step (MD keeps lower cells). DAX has no member levels: a cell counts as below the "
           "granularity when its filter covers only part of the rows of a granularity member (some days of a "
           "month). A filter on an attribute beside the granularity (weekday, color) does not: the expression is evaluated "
           "under it, as in MD. Limits: a filter on a column of the table that is no attribute still keeps the previous "
           "step, and so does a value that another measure reads through a time shift under a filter beside the "
           "granularity (the shift drops that filter and leaves a part of a period). A selection that covers only a part "
           "of a period keeps the previous step on the total; a row beside it shows the assigned value when all of its "
           "dates are selected (MD itself gives different numbers for WHERE and for a subselect there); several "
           "selected members of "
           "a non-aggregatable attribute (no All member in MD) are not a cell of the subcube; several selected "
           "members of a hierarchy count as its All member (like an MDX subselect, not like a WHERE set).")
    return dax, tr.patterns, tr.notes, reads, self_reads


def prev_name(m, n_steps_before):
    return f"{m['name']} Base" if n_steps_before == 0 else f"{m['name']} Step {n_steps_before}"


def null_subtree(tr, cond, parts, prev, m):
    if (m.get("aggregate") or "").lower() not in ("sum", "count"):
        raise Unsupported("THIS = NULL on Descendants() for a non-additive measure")
    flts = [f"KEEPFILTERS(NOT {cond.col(p)} IN {{{cond.values(p)}}})" for p in parts]
    rest = Cond(tr, cond.spec, Subcube(cond.sc.measures, {k: p for k, p in cond.sc.parts.items()
                                                           if p.kind != "subtree"}))
    if rest.grain() or rest.row_conditions():
        raise Unsupported("Descendants() combined with other member restrictions")
    tests = rest.cell_conditions()
    body = f"CALCULATE({mref(prev)}, {', '.join(flts)})"
    return f"IF({' && '.join(tests)}, {body}, {mref(prev)})" if tests else body


def measure_refs(spec, dax):
    names = {m["name"] for m in spec["measures"].values() if m.get("name")}
    return {n for n in names if re.search(r"(?<!')" + re.escape(mref(n)), dax)}


def replace_measure(dax, name, new):
    """Replace measure references [name] (not column references 'Table'[name])."""
    return re.sub(r"(?<!')" + re.escape(mref(name)), lambda _: new, dax)


NAV_PROPS = {"PARENT", "PREVMEMBER", "NEXTMEMBER", "LAG", "LEAD", "FIRSTCHILD", "LASTCHILD", "FIRSTSIBLING",
             "LASTSIBLING"}
NAV_CALLS = {"PARALLELPERIOD", "ANCESTOR", "COUSIN", "OPENINGPERIOD", "CLOSINGPERIOD", "YTD", "QTD", "MTD",
             "PERIODSTODATE", "DESCENDANTS"}
ANY = "*"
ALL = "(All)"    # the All member: its cell holds the cells of every member, so it may lie in any subcube


def same_measure_reads(tr, node, m):
    """Cells at which the expression reads the target measure itself: a list of reads, each a list of
    (attr id, value, by) coordinates (value ANY = some member of that attribute), or the string "nav" for a read
    through member navigation (Parent, ParallelPeriod, PrevMember, ...) whose coordinates are not known."""
    out = []

    def is_nav(n):
        if n.t == "prop" and n.a[1] in NAV_PROPS:
            return True
        if n.t == "call" and n.a[0] in NAV_CALLS:
            return True
        return any(is_nav(x) for x in n.a if isinstance(x, Node)) or any(
            is_nav(y) for x in n.a if isinstance(x, list) for y in x if isinstance(y, Node))

    def coords(items):
        mem, meas, nav = [], [], False
        for it in items:
            if it.t == "path":
                r = tr.resolve(it.a[0])
                if r.kind == "measure":
                    meas.append(r.m)
                elif r.kind == "member":
                    mem.append(((r.attr["table"], r.attr["column"]), str(r.value), "key" if r.by == "key" else "name"))
                elif r.kind == "all":
                    mem += [((a["table"], a["column"]), ALL, "all") for lv, a in tr.level_columns(r)]
            elif it.t == "prop" and it.a[1] == "CURRENTMEMBER" and it.a[0].t == "path" and \
                    [p[1].lower() for p in it.a[0].a[0]] == ["measures"]:
                continue  # [Measures].CurrentMember = the cell's own measure
            elif is_nav(it):
                nav = True
        return mem, meas, nav

    def own_measure(meas):
        return not meas or any(x is m for x in meas)

    def rec(n):
        if n is None or tr.gives_own_formula(n):    # the measure's formula, whatever cells the arguments name
            return
        if n.t == "tuple" or n.t == "path" or n.t == "prop" and n.a[1] in NAV_PROPS | {"CURRENTMEMBER"}:
            items = n.a[0] if n.t == "tuple" else [n]
            mem, meas, nav = coords(items)
            if own_measure(meas) and (mem or nav):
                out.append("nav" if nav else mem)
            return
        if n.t == "call" and n.a[0] in ("SUM", "AGGREGATE") and n.a[1]:
            args = n.a[1]
            if len(args) == 1 or (args[1].t == "path" and own_measure(coords([args[1]])[1])):
                try:
                    a, _, _ = tr.member_set(args[0])
                    out.append([((a["table"], a["column"]), ANY, "key")])
                except Unsupported:
                    out.append("nav")
            return
        if n.t == "call" and n.a[0] in NAV_CALLS:
            out.append("nav")
            return
        for x in n.a:
            if isinstance(x, Node):
                rec(x)
            elif isinstance(x, (list, tuple)):
                for y in x:
                    if isinstance(y, Node):
                        rec(y)
                    elif isinstance(y, tuple):
                        for z in y:
                            if isinstance(z, Node):
                                rec(z)

    rec(node)
    return out


def may_contain(sc, cell):
    """Can the read cell (attr id -> (by, values)) lie inside subcube sc? Conservative: unknown = yes."""
    for aid, q in sc.parts.items():
        got = cell.get(aid)
        if got is None:
            continue
        by, vals = got
        if by == "all":
            continue
        if q.kind == "all":
            return False
        if q.kind == "members" and q.by == by and ANY not in vals and not ({str(x) for x in q.values} & vals):
            return False
    return True


def check_reads(reads, s, later):
    """Reads of the same measure at other coordinates use the previous step. Exact only when (1) the read cells lie
    outside this assignment's own subcube (MD would evaluate them recursively in the same pass) and (2) no later
    assignment on that measure can change them. A read cell takes the tuple's members and, for every other attribute,
    the coordinate of the current cell (which lies in this assignment's subcube)."""
    own = {}
    for p in s["sc"].parts.values():
        if p.kind == "members":
            own[p.id] = (p.by, {str(v) for v in p.values})
        elif p.kind == "all":
            own[p.id] = ("all", {ALL})
    for tup in reads:
        if tup == "nav":
            raise Unsupported("reads the assigned measure through member navigation (Parent, ParallelPeriod, ...): "
                              "MD evaluates those cells in the same pass, recursively")
        cell = dict(own)
        for aid, v, by in tup:
            cell[aid] = (by, {v})
        if all(own.get(aid) == (by, {v}) for aid, v, by in tup):
            continue  # only the cell's own coordinates (previous pass by definition)
        if may_contain(s["sc"], cell):
            raise Unsupported("reads cells of the assigned measure inside its own subcube (recursive in MD)")
        for t in later:
            if may_contain(t["sc"], cell):
                raise Unsupported(f"reads cells of the same measure that a later assignment (statement "
                                  f"#{t['index']}) may change (script order dependency)")


# ---------------------------------------------------------------- utility dimension -> calculation group


def restricted(s):
    """Model names of the measures a value assignment of a utility member names, None = every measure."""
    ms = s["sc"].measures
    return None if ms is None else sorted({m.get("name") or "" for m in ms})


def item_limits(spec, dname, u, key, values, calc, chains, even):
    """Refuse the value assignments of one member that a calculation item cannot reproduce (measured on MD, probe
    variants us-*, docs/utility-dimension-scope.md)."""
    for s in values:
        if s["sc"].measures is not None and not all(m.get("group") and m.get("name") for m in s["sc"].measures):
            raise Unsupported(f"value assignment on a calculated measure on a member of [{dname}]")
        if mdx_map.names_this(s["expr"]):
            raise Unsupported(f"the assignment of [{dname}].&[{key}]: {mdx_map.THIS_IN_EXPRESSION}")
        own = utility_cells.reads_own_member(spec, dname, key, s["expr"])
        if own:
            raise Unsupported(f"the assignment of [{dname}].&[{key}] reads {own} on the member it assigns: MD takes the "
                              "value from before the assignment there, a calculation item the one of the default "
                              f"member; name the member it means, for example [{dname}].[{u['attribute']}]"
                              f".&[{u['default']}]")
    for i, s in enumerate(values):
        filled = {m["name"] for m in spec["measures"].values() if m.get("group") and m.get("name")
                  and (restricted(s) is None or m["name"] in restricted(s))}
        for n in sorted(filled):
            mine = [x for x in values[:i] if restricted(x) is None or n in restricted(x)]
            before = even.blocks(n, list(chains.get(n, ())) + mine, s)
            if before:
                raise Unsupported(f"assignment of some members on [{dname}].&[{key}] over values of [{n}] that do not add "
                                  f"up (statement #{before['index']}): MD recalculates only the totals above those members")
    some = [s for s in values if s["sc"].measures is not None]
    if calc and some and len(some) < len(values):
        raise Unsupported(f"[{dname}].&[{key}] has assignments on every measure and on named measures: the calculated "
                          "measures need both rules at once")


def expandable(spec, dname, key, ptd, calc, chains):
    """Calculated measures whose formula names its own utility member in everything it reads: the same on every member,
    the item keeps them as they are. Refuse when another one cannot run its formula on the transformed stored
    measures. `ptd`: the value assignments whose period-to-date the formulas would have to follow."""
    calc_mdx, fixed = spec.get("_calc_mdx") or {}, set()
    for n in calc:
        text = " ".join([calc_mdx.get(n) or ""] + [s["expr"] for s in chains.get(n, ())])
        if dname in mdx_map.mentioned_utility(spec, text):
            # an item is not applied inside itself (measured, us-calc-second), so not under the member it names
            if n not in chains and not any(utility_cells.reads_own_member(spec, dname, own, calc_mdx.get(n) or "")
                                           for own in (None, key)):
                fixed.add(n)
                continue
            raise Unsupported(f"calculated measure [{n}] names [{dname}] itself: its formula cannot run on the values "
                              f"of the member &[{key}]")
    timed = sorted(set(spec.get("_time_calc") or ()) & set(calc) - fixed)
    if timed and any(re.search(r"PeriodsToDate|\b[YQM]TD\s*\(", s["expr"], re.I) for s in ptd):
        raise Unsupported(f"period-to-date on named measures of [{dname}].&[{key}] and calculated measures that navigate "
                          "time themselves (" + ", ".join(f"[{n}]" for n in timed) + ")")
    return fixed


def utility_group(spec, dname, u, members, chains, even):
    """One calculation item per member: the default member = SELECTEDMEASURE(), the others start empty (no data) or
    with the constant an assignment of the whole measure gives them, and get their assignments as steps. `chains`:
    {measure: its converted assignments}, they also reach the members of the utility dimension."""
    names = u.get("members") or {}
    keys = sorted(set(names) | set(members) | {u["default"]}, key=lambda k: (not str(k).lstrip("-").isdigit(),
                                                                            int(k) if str(k).lstrip("-").isdigit()
                                                                            else 0, str(k)))
    if not names:
        raise Unsupported(f"member names of [{dname}] are not known (run check_sql.py, then convert again)")
    ms = [m for m in spec["measures"].values() if m.get("group")]
    agg_switch = {}
    for m in ms:
        agg_switch.setdefault(AGGX.get((m.get("aggregate") or "sum").lower(), "?"), []).append(m["name"])
    calc = [m["name"] for m in spec["measures"].values() if not m.get("group") and m.get("name")]
    created = (spec.get("_created_members") or {}).get(dname.lower())
    if created:
        for m in ms:
            # only NULLs, and the items and the formula are sums and multiples of the same measure on members of this
            # dimension: they read nothing but the emptied cells, so the formula is empty there too (created-null)
            fills = [s["expr"] for v in members.values() for s in v
                     if "format" not in s and utility_cells.on_measure(s, m["name"])]
            even.target = None
            plain = all(even.verdict(x, m["name"]) == utility_cells.ADDS and
                        utility_cells.stays_on_members(spec, dname, m["name"], x)
                        for x in fills + [x for _, x in created])
            s = next((s for s in chains.get(m["name"], ())
                      if not plain or utility_cells.bare(s["expr"]).upper() != "NULL"), None)
            if s and dname in (m.get("dimensions") or [dname]):
                raise Unsupported(f"statement #{s['index']} assigns [{m['name']}] also on the members the script creates "
                                  f"on [{dname}] (" + ", ".join(n for n, _ in created) + "): MD shows the assigned value there, the "
                                  "calculation item its formula")
    items, constants, fixed = [], set(), set()
    for k in keys:
        nm = names.get(str(k))
        if nm is None:
            raise Unsupported(f"member &[{k}] of [{dname}] not found in the dimension data")
        steps = members.get(str(k), [])
        # measures of groups unrelated to the dimension show the same value on every member (IgnoreUnrelated)
        unrelated = [m["name"] for m in ms if dname not in (m.get("dimensions") or [dname])]
        is_default = str(k) == str(u["default"])
        values = [s for s in steps if "format" not in s and restricted(s) != []]
        # the constant of a whole measure shows on every member (measured), as on the default one
        constant = []
        if not is_default:
            item_limits(spec, dname, u, k, values, calc, chains, even)
            cells = utility_cells.MemberCells(spec, dname, values, chains)
            for m in ms:
                if cells.related(m) and not cells.filled(m["name"]):
                    state = cells.state(m["name"])
                    if state == utility_cells.CONSTANT:
                        constant.append(m["name"])
                    elif state != utility_cells.EMPTY:
                        raise Unsupported(f"[{m['name']}] on [{dname}].&[{k}]: {state}")
        constants |= set(constant)
        same = unrelated + constant
        if is_default:
            value = "SELECTEDMEASURE()"
        elif same:
            value = f"IF(ISSELECTEDMEASURE({', '.join(mref(n) for n in same)}), SELECTEDMEASURE())"
        else:
            value = "BLANK()"
        # a member without an assignment on every measure: a calculated measure keeps its formula and runs it on the
        # transformed stored measures (the apply step), like above the grain of an assignment
        by_formula = not is_default and not any(restricted(s) is None for s in values)
        if constant and calc and not by_formula and not cells.filled(None):
            raise Unsupported(f"calculated measures on [{dname}].&[{k}]: the assignment leaves cells where "
                              + ", ".join(f"[{n}]" for n in constant) + " shows its constant")
        # see member_is_missing(): the guard without a measure asks for the item's own value
        written = [s for s in steps if "format" not in s]
        date_table = (spec.get("date") or {}).get("table")
        own = dict(spec, _own_item=len(written) == 1 and not any(
            p.a["table"] == date_table and p.a.get("utility") != dname for p in written[0]["sc"].parts.values()))
        fmt = None
        pats, notes, tops = set(), [], set()
        calc_value, expand, arithmetic, ptd = value, by_formula and bool(calc), False, False
        grain_test = grain_expr = None
        for s in steps:
            tops.add(s["top"])
            if "format" in s:
                fmt = s["format"]
                continue
            only = restricted(s)
            if only == []:
                continue                      # nested SCOPEs without a common measure assign nothing
            before = value
            if utility_cells.reads_shifted(spec, dname, s["expr"]):
                raise Unsupported(f"the assignment of [{dname}].&[{k}] reads the value of a member shifted in time without "
                                  f"a member of [{dname}]: MDX reads the assigned cell itself at that member, a "
                                  "calculation item the selected measure; name the member it means, for example "
                                  f"(ParallelPeriod(...), [{dname}].[{u['attribute']}].&[{u['default']}])")
            tr = Translator(dict(own, _ptd_iterate=True), "calc_item")
            cond = Cond(tr, spec, Subcube(None, {i: p for i, p in s["sc"].parts.items()
                                                 if p.a.get("utility") != dname}))
            text = re.sub(r"(\[" + re.escape(dname) + r"\]\.\[" + re.escape(u["attribute"]) + r"\])\.&\[([^\]]+)\]",
                          lambda mm: f"{mm.group(1)}.[{names[mm.group(2)]}]" if mm.group(2) in names
                          else mm.group(0), s["expr"], flags=re.I)
            expr = tr.translate(text)
            arithmetic = arithmetic or has_arithmetic(parse(text))
            ptd = ptd or bool(re.search(r"PeriodsToDate|\b[YQM]TD\s*\(", text, re.I))
            if cond.grain():
                # calculated measures (measured on MD): at the grain the cell is assigned like any other (expression
                # per cell), above it the formula runs on the transformed stored measures (expanded in the apply
                # step), below it the formula on their previous values (the same expansion)
                expand = True
            if reaches_blank_row(cond) and filled_without_data(parse(text)) \
                    and CONSTANT_ON_LEVEL not in notes:
                notes.append(CONSTANT_ON_LEVEL)
            if cond.grain() and only is None:
                grain_test = " && ".join(cond.cell_in() + [f"NOT ({c})" for c in cond.below_grain()])
                grain_expr = Translator(own, "calc_item").translate(text)
            elif only is None:
                # calculated measures: the expression per cell (measured on MD), period-to-date as one filter
                calc_value = step_dax(cond, Translator(own, "calc_item").translate(text), calc_value)
            if cond.grain():
                if any(only is None or n in only for n in agg_switch.get("?", ())):
                    raise Unsupported("utility item with a SCOPE grain over measures whose aggregate cannot be "
                                      "re-aggregated (" + ", ".join(sorted(agg_switch["?"])) + ")")
                branches = [f"ISSELECTEDMEASURE({', '.join(mref(n) for n in names_)}), "
                             f"{indent(step_dax(cond, expr, value, fn))}"
                             for fn, names_ in agg_switch.items() if fn != "SUMX"]
                default = step_dax(cond, expr, value, "SUMX" if "SUMX" in agg_switch or len(agg_switch) != 1
                                   else next(iter(agg_switch)))
                value = ("SWITCH(TRUE(),\n    " + ",\n    ".join(branches) + ",\n    " + indent(default) + ")"
                         if branches else default)
            else:
                value = step_dax(cond, expr, value)
            if only is not None:              # the other measures keep what the member showed before
                value = f"IF(ISSELECTEDMEASURE({', '.join(mref(n) for n in only)}),\n    {indent(value)},\n" \
                        f"    {indent(before)})"
            pats |= set(tr.patterns)
            notes += [x for x in tr.notes if x not in notes]
        if expand and calc and not is_default:
            fixed |= expandable(spec, dname, k, values if by_formula else [], calc, chains)
        if steps and calc and not expand and str(k) != str(u["default"]):
            timed = sorted(spec.get("_time_calc") or []) if ptd else []
            texts = sorted(spec.get("_text_measures") or []) if arithmetic else []
            per_cell = [n for n in calc if n not in timed and n not in texts]
            branches = []
            if timed:
                branches.append(f"ISSELECTEDMEASURE({', '.join(mref(n) for n in timed)}), BLANK()")
                notes.append("Calculated measures that navigate time themselves (" + ", ".join(f"[{n}]" for n in timed)
                             + ") return BLANK() in this item: MD evaluates them per member of the period; not "
                             "reproduced (task).")
            if texts:
                branches.append(f"ISSELECTEDMEASURE({', '.join(mref(n) for n in texts)}), BLANK()")
                notes.append("Text measures return BLANK() here: the arithmetic is an error cell in MD and would "
                             "fail the whole DAX query.")
            if per_cell:
                branches.append(f"ISSELECTEDMEASURE({', '.join(mref(n) for n in per_cell)}),\n        "
                                + calc_value.replace("\n", "\n        "))
            value = "SWITCH(TRUE(),\n    " + ",\n    ".join(branches) + ",\n    " + indent(value) + ")"
        pats.add("utility dimension member -> calculation item")
        items.append({"name": nm, "key": k, "dax": value, "format": fmt, "patterns": sorted(pats), "notes": notes,
                      "tops": tops, "assigned": any("format" not in s for s in steps), "expand": expand, "grain_test": grain_test, "grain_expr": grain_expr})
    notes = [f"[{dname}] has data only on its default member; its other members are filled by SCOPE assignments. "
             "It becomes a calculation group with the same table and column name (reports keep slicing by it); "
             "the dimension table and its relationship are removed. The SCOPEs assign stored measures "
             "only (calculated members are not part of Measures.Members); MD evaluates a calculated measure with its "
             "formula on the transformed stored measures. The apply step therefore gives every converted calculated "
             "measure its own branch in each item: its formula with every stored measure wrapped in "
             "CALCULATE(<measure>, <this item>)."]
    if constants:
        notes.append("The script replaces " + ", ".join(f"[{n}]" for n in sorted(constants)) + " with a number in every "
                     "cell: the members without an assignment of their own show that number too, as in MD.")
    if any("PeriodsToDate" in p for it in items for p in it["patterns"]):
        notes.append("Period-to-date items use DATESYTD/QTD/MTD. For a measure that a SCOPE assigns at a month or "
                     "year granularity, a period-to-date ending on the last day of a month (or in the last month of "
                     "the year) covers that whole period, so DAX returns the assigned value where MD aggregates the "
                     "lower cells; check those cells (validate_scope.py shows them).")
    return {"dimension": dname, "table": u["table"], "column": u["column"], "items": items, "notes": notes,
            "fixed": sorted(fixed)}
