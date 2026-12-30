"""Prototype: run the same query under a role on a local Multidimensional and a local Tabular engine and compare
the numbers.

The query is run twice on each engine (as the administrator that connects, and with the role through the connection
string: `Roles=<role>` or `EffectiveUserName=<user>`), so the output shows what the role removes on each side and
whether both engines remove the same.

Usage:
  python tools/compare_role.py --md localhost:54233 --md-db aw-roles2-md --tab localhost:57588 --tab-db aw-roles2-tab
      --role "Cmp Allowed" [--role "Cmp Denied"] [--measure "Internet Sales Amount"] [--by Product.Category]
  python tools/compare_role.py ... --effective-user "DOMAIN\\user"        # EffectiveUserName instead of Roles
  python tools/compare_role.py ... --mdx "<MDX>" --dax "<DAX>"            # your own pair of queries
  python tools/compare_role.py ... --json result.json

The default query is one measure by one attribute, with the All member: MDX `[Dim].[Attr].Members` and DAX
`'Dim'[Attr]` plus a row for the grand total. A custom pair returns key columns first and the number last
(`NON EMPTY` / `SUMMARIZECOLUMNS` drop empty rows on both sides).

Exit code: 0 all roles equal, 1 at least one role differs, 2 a query failed (nothing was compared for that role),
3 nothing differs but at least one role is unverified (it changed nothing, or both engines show nothing).
Roles are run by the administrator that connects: `Roles=` and `EffectiveUserName=` need administrator rights on
the instance (the local test engines run under the current user, who is the administrator there).
"""
import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

REL_TOL = 1e-9
ABS_TOL = 1e-6


def identity_clause(role=None, effective_user=None):
    """Connection string part that makes the engine apply a role; None gives the administrator's view."""
    if role and effective_user:
        raise ValueError("use either a role or an effective user, not both")
    if role:
        if "," in role or ";" in role or "=" in role:
            raise ValueError(f"role name {role!r} cannot be passed in a connection string")
        return f"Roles={role}"
    if effective_user:
        if ";" in effective_user or "=" in effective_user:
            raise ValueError(f"user name {effective_user!r} cannot be passed in a connection string")
        return f"EffectiveUserName={effective_user}"
    return None


def catalog(database, identity):
    """The Catalog value for tom.query: more properties can follow the database name after a semicolon."""
    return database if not identity else f"{database};{identity}"


def default_queries(measure, by, cube="Adventure Works"):
    dim, attr = by.split(".", 1)
    q = lambda s: s.replace("]", "]]")  # noqa: E731
    mdx = (f"SELECT {{[Measures].[{q(measure)}]}} ON 0, NON EMPTY [{q(dim)}].[{q(attr)}].Members ON 1 "
           f"FROM [{q(cube)}]")
    tab = lambda s: s.replace("'", "''")  # noqa: E731
    col = f"'{tab(dim)}'[{q(attr)}]"
    m = f"[{q(measure)}]"
    dax = (f"EVALUATE UNION(ROW(\"k\", \"All\", \"v\", {m}), "
           f"SUMMARIZECOLUMNS({col}, \"v\", {m}))")
    return mdx, dax


def to_number(v):
    if v is None or isinstance(v, bool):
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) else x


def normalize(rows, mdx):
    """{key: number} from query rows: every column but the last is the key, the last one is the value.

    The All member of an MD attribute has no caption (None) or is called "All Products", "All Customers" and so on;
    it is stored as "All" so that it lines up with the DAX grand-total row."""
    out = {}
    for r in rows:
        key = tuple("All" if (mdx and (c is None or str(c).startswith("All "))) else str(c) for c in r[:-1])
        v = to_number(r[-1])
        if v is not None:
            out[key] = v
    return out


def close(a, b):
    return abs(a - b) <= max(ABS_TOL, REL_TOL * max(abs(a), abs(b)))


def diff(a, b):
    """Keys present on one side only and keys with different numbers."""
    only_a = sorted(set(a) - set(b))
    only_b = sorted(set(b) - set(a))
    different = sorted(k for k in set(a) & set(b) if not close(a[k], b[k]))
    return only_a, only_b, different


def compare_views(md, tab):
    """Verdict for the two {key: number} views of one identity."""
    only_md, only_tab, different = diff(md, tab)
    ok = not (only_md or only_tab or different)
    return {"equal": ok, "only_md": [list(k) for k in only_md], "only_tab": [list(k) for k in only_tab],
            "different": [{"key": list(k), "md": md[k], "tab": tab[k]} for k in different]}


def run(query_fn, server, database, text, mdx, identity):
    cols, rows = query_fn(server, catalog(database, identity), text)
    return normalize(rows, mdx)


def compare_role(args, query_fn, role):
    ident = identity_clause(role if not args.effective_user else None, args.effective_user)
    res = {"role": role or args.effective_user, "identity": ident}
    try:
        views = {
            "md_admin": run(query_fn, args.md, args.md_db, args.mdx, True, None),
            "tab_admin": run(query_fn, args.tab, args.tab_db, args.dax, False, None),
            "md_role": run(query_fn, args.md, args.md_db, args.mdx, True, ident),
            "tab_role": run(query_fn, args.tab, args.tab_db, args.dax, False, ident),
        }
    except Exception as ex:  # an engine that is down, a role the engine does not know
        res.update(status="error", error=str(ex).splitlines()[0][:300])
        return res
    res["views"] = {k: {" / ".join(key): v for key, v in view.items()} for k, view in views.items()}
    res["admin"] = compare_views(views["md_admin"], views["tab_admin"])
    res["role_view"] = compare_views(views["md_role"], views["tab_role"])
    res["role_restricts"] = {"md": views["md_role"] != views["md_admin"], "tab": views["tab_role"] != views["tab_admin"]}
    if not res["admin"]["equal"]:
        res["status"] = "unverified"      # the engines already differ without a role: nothing to learn from the role
    elif not (res["role_restricts"]["md"] or res["role_restricts"]["tab"]):
        res["status"] = "unverified"      # the role changed nothing on either side: it was not applied or restricts nothing
        res["note"] = "the role changes no number on either engine"
    elif not views["md_role"] and not views["tab_role"]:
        res["status"] = "unverified"      # both engines show nothing: equal, but it proves little (a closed role, a user not in a bridge table)
        res["note"] = "both engines return no rows under the role; the result says nothing about the filter"
    else:
        res["status"] = "equal" if res["role_view"]["equal"] else "differs"
    return res


def show(res):
    print(f"\n== {res['role']}  ({res['identity']})  -> {res['status'].upper()}")
    if res["status"] == "error":
        print("   query failed:", res["error"])
        return
    if res.get("note"):
        print("  ", res["note"])
    if not res["admin"]["equal"]:
        print("   administrator view already differs between the engines:", res["admin"])
    keys = sorted({k for v in res["views"].values() for k in v})
    print(f"   {'key':<28}{'MD admin':>18}{'Tab admin':>18}{'MD role':>18}{'Tab role':>18}")
    for k in keys:
        cells = [res["views"][n].get(k) for n in ("md_admin", "tab_admin", "md_role", "tab_role")]
        print(f"   {k:<28}" + "".join(f"{'-' if c is None else format(c, ',.2f'):>18}" for c in cells))
    rv = res["role_view"]
    if rv["only_md"] or rv["only_tab"] or rv["different"]:
        print("   under the role: only MD", rv["only_md"], "| only Tabular", rv["only_tab"], "| different", rv["different"])


def main(argv=None, query_fn=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for n in ("md", "md-db", "tab", "tab-db"):
        ap.add_argument("--" + n, required=True)
    ap.add_argument("--role", action="append", default=[], help="role name (repeatable)")
    ap.add_argument("--effective-user", help="EffectiveUserName instead of a role")
    ap.add_argument("--measure", default="Internet Sales Amount")
    ap.add_argument("--by", default="Product.Category", help="Dimension.Attribute for the default query")
    ap.add_argument("--cube", default="Adventure Works")
    ap.add_argument("--mdx")
    ap.add_argument("--dax")
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    if bool(a.mdx) != bool(a.dax):
        ap.error("--mdx and --dax go together")
    if not a.mdx:
        a.mdx, a.dax = default_queries(a.measure, a.by, a.cube)
    if not (a.role or a.effective_user):
        ap.error("give --role or --effective-user")
    if query_fn is None:
        import tom
        query_fn = tom.query
    results = [compare_role(a, query_fn, r) for r in (a.role or [None])]
    for r in results:
        show(r)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(results, f, indent=1, ensure_ascii=False)
    print("\n" + ", ".join(f"{r['role']}: {r['status']}" for r in results))
    if any(r["status"] == "error" for r in results):
        return 2
    if any(r["status"] == "differs" for r in results):
        return 1
    return 3 if any(r["status"] == "unverified" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
