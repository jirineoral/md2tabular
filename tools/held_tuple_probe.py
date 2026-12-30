"""MD vs Tabular on Adventure Works: members of one dimension in a tuple around stored and calculated measures, and
Sum/Aggregate over members, on rows of attributes below them (successor of held_probe.py, which translates one stored
measure without the script). argv: AS-MD AS-TAB repo IR-JSON [--old REPO] [--show] [--only a,b]
MD database aw-md, Tabular database aw-tabular. With --old the DAX of another checkout is measured too: `worse` counts
cells the old DAX had right and the new one has not."""
import json, os, subprocess, sys
S, P, MARGIN = '[Measures].[Internet Sales Amount]', '[Measures].[Internet Gross Profit]', '[Measures].[Internet Gross Profit Margin]'
FY, FYh, CY = '[Date].[Fiscal Year].&[2012]', '[Date].[Fiscal].[Fiscal Year].&[2012]', '[Date].[Calendar Year].&[2012]'
CYh, MOY = '[Date].[Calendar].[Calendar Year].&[2012]', '[Date].[Month of Year].&[3]'
FQY, FQ = '[Date].[Fiscal Quarter of Year].&[FY Q1]', '[Date].[Fiscal Quarter].[Q1 FY 2012]'
CSh, WK = '[Date].[Calendar].[Calendar Semester].[H1 CY 2012]', '[Date].[Fiscal Week of Year].&[10]'
FY11 = '[Date].[Fiscal Year].&[2011]'
V = {
    'gp-fy': f'({P}, {FY})', 'gp-fyh': f'({P}, {FYh})', 'gp-cy': f'({P}, {CY})', 'gp-moy': f'({P}, {MOY})',
    'mg-fy': f'({MARGIN}, {FY})', 'avg-fy': f'([Measures].[Internet Average Sales Amount], {FY})',
    'ra-fy': f'([Measures].[Internet Ratio to All Products], {FY})',
    'nest-fy': f'([Measures].[hp nest], {FY})', 'nav-fy': f'([Measures].[hp nav], {FY})',
    'fy-moy': f'({S}, {FY}, {MOY})', 'moy-fy': f'({S}, {MOY}, {FY})', 'fyh-moy': f'({S}, {FYh}, {MOY})',
    'cy-moy': f'({S}, {CY}, {MOY})', 'cyh-moy': f'({S}, {CYh}, {MOY})', 'fy-fqy': f'({S}, {FY}, {FQY})',
    'cy-fqy': f'({S}, {CY}, {FQY})', 'fyh-fqy': f'({S}, {FYh}, {FQY})', 'fy-cy': f'({S}, {FY}, {CY})',
    'fyh-cyh': f'({S}, {FYh}, {CYh})', 'fy-wk': f'({S}, {FY}, {WK})', 'fq-moy': f'({S}, {FQ}, {MOY})',
    'csh-moy': f'({S}, {CSh}, {MOY})', 'fy-moy-cy': f'({S}, {FY}, {MOY}, {CY})', 'gp-fy-moy': f'({P}, {FY}, {MOY})',
    'sum-fy': f'Sum({{{FY11}, {FY}}}, {S})', 'sum-fy1': f'Sum({{{FY}}}, {S})', 'agg-fy': f'Aggregate({{{FY11}, {FY}}}, {S})',
    'sum-moy': f'Sum({{{MOY}, [Date].[Month of Year].&[4]}}, {S})', 'sum-fyh': f'Sum({{{FYh}}}, {S})',
    'sum-all': f'Sum([Date].[Fiscal Year].[Fiscal Year].Members, {S})',
    'sum-allh': f'Sum([Date].[Fiscal].[Fiscal Year].Members, {S})',
    'sum-ex': f'Sum(Except([Date].[Fiscal Year].[Fiscal Year].Members, {{{FY}}}), {S})',
    'fyh-fq07': f'({S}, {FYh}, [Date].[Fiscal Quarter].[Q1 FY 2007])', 'fy-date': f'({S}, {FY}, [Date].[Date].&[20120315])',
    'fy-sem': f'({S}, {FY}, [Date].[Calendar Semester of Year].&[CY H1])', 'mon-fqy': f'({S}, [Date].[Month Name].[March 2012], {FQY})',
    'prev-gp': f'([Measures].[hp gpfy], [Date].[Calendar].PrevMember)', 'pp-2': '([Measures].[hp two], ParallelPeriod([Date].[Calendar].[Calendar Year], 1, [Date].[Calendar].CurrentMember))',
    'ytd-gp': f'Sum(YTD([Date].[Calendar].CurrentMember), {S}) + ({P}, {FY})',
    'share': f'{P} / ({P}, {FY}, {MOY})', 'cust-fy': f'([Measures].[Customer Count], {FY}, {MOY})',
    'res-fy': f'([Measures].[Reseller Gross Profit], {FY}, {MOY})',
    'c1-blk': f'({S}, [Product].[Category].&[1], [Product].[Color].&[Black])', 'c1h-blk': f'({S}, [Product].[Product Categories].[Category].&[1], [Product].[Color].&[Black])',
    'gp-c1': f'({P}, [Product].[Category].&[1])', 'gp-line': f'({P}, [Product].[Product Line].&[R])',
    'sum-dup': f'Sum({{{FY}, {FY}}}, {S})', 'sum-dup3': f'Sum({{{FY}, {FY11}, {FY}, {FY}}}, {S})', 'agg-dup': f'Aggregate({{{FY}, {FY}}}, {S})',
    'sum-dup-ex': f'Sum(Except({{{FY}, {FY}, {FY11}}}, {{{FY11}}}), {S})', 'sum-cat': f'Sum({{[Product].[Category].&[1], [Product].[Category].&[4]}}, {S})',
    'c1-fy': f'({P}, [Product].[Category].&[1], {FY})', 'cty-state': f'({S}, [Customer].[Country].&[Australia], [Customer].[Gender].&[F])',
    'sum-cty': f'Sum({{[Customer].[Customer Geography].[Country].&[Australia], [Customer].[Customer Geography].[Country].&[Canada]}}, {S})',
    # formulas with a value over no rows: MDX shows an empty cell where no member is left
    'one-fy': f'([Measures].[hp one], {FY})', 'one-moy': f'([Measures].[hp one], {FY}, {MOY})', 'iif-fy': f'([Measures].[hp iif], {FY})',
    'case-fy': f'([Measures].[hp case], {FY})', 'five-fy': f'([Measures].[hp five], {FY})', 'one-all': '([Measures].[hp one], [Date].[Fiscal Quarter].[All])',
    'one-cat': f'([Measures].[hp one], [Product].[Category].&[1], {FY})',
    # the All member and .Parent of an attribute with others above it
    'al-mon': f'({S}, [Date].[Month Name].[All])', 'al-fq': f'({S}, [Date].[Fiscal Quarter].[All])', 'al-cq': f'({S}, [Date].[Calendar Quarter].[All])',
    'al-date': f'({S}, [Date].[Date].[All])', 'al-wk': f'({S}, [Date].[Fiscal Week].[All])', 'al-moy': f'({S}, [Date].[Month of Year].[All])',
    'al-fy': f'({S}, [Date].[Fiscal Year].[All])', 'al-fiscal': f'({S}, [Date].[Fiscal].[All])', 'al-sub': f'({S}, [Product].[Subcategory].[All])',
    'al-prod': f'({S}, [Product].[Product].[All])', 'al-model': f'({S}, [Product].[Model Name].[All])', 'al-city': f'({S}, [Customer].[City].[All])',
    'al-state': f'({S}, [Customer].[State-Province].[All])', 'al-two': f'({S}, [Date].[Month Name].[All], [Product].[Subcategory].[All])',
    'al-gp': f'({P}, [Date].[Fiscal Quarter].[All])', 'al-py': '([Measures].[hp all], ParallelPeriod([Date].[Calendar].[Calendar Year], 1, [Date].[Calendar].CurrentMember))',
    'pr-mon': f'({S}, [Date].[Month Name].CurrentMember.Parent)', 'pr-fq': f'({S}, [Date].[Fiscal Quarter].CurrentMember.Parent)',
    'pr-cy': f'({S}, [Date].[Calendar Year].CurrentMember.Parent)', 'pr-sub': f'({S}, [Product].[Subcategory].CurrentMember.Parent)',
    'pr-state': f'({S}, [Customer].[State-Province].CurrentMember.Parent)',
}
HELP = {'hp one': f'1 - [Measures].[Internet Total Product Cost] / {S}', 'hp iif': f'IIF({S} > 100000, 1, 2)', 'hp case': f'CASE WHEN {S} > 100000 THEN 1 ELSE 7 END',
        'hp five': f'{S} * 0 + 5', 'hp all': f'({S}, [Date].[Month Name].[All])', 'hp gpfy': f'({P}, {FY})', 'hp two': f'({S}, {FY}, {MOY})', 'hp nest': f'IIF(IsEmpty({S}), NULL, ({P} + 1) * 2)', 'hp nav': f'{S} / ([Date].[Fiscal].CurrentMember.Parent, {S})'}
ROWS = [['Fiscal Year'], ['Fiscal Semester'], ['Fiscal Quarter'], ['Calendar Quarter'], ['Calendar Semester'], ['Month Name'],
        ['Fiscal Week'], ['Calendar Week'], ['Fiscal Quarter of Year'], ['Month of Year'], ['Calendar Year'],
        ['Fiscal Quarter', 'Month of Year'], ['Fiscal Quarter', 'Calendar Year'], ['Month Name', 'Fiscal Week of Year'],
        ['Product.Category'], ['Product.Subcategory'], ['Product.Color'], ['Product.Model Name'], ['Product.Category', 'Product.Color'],
        ['Product.Subcategory', 'Product.Size'], ['Product.Category', 'Fiscal Quarter'], ['Product.Product Line', 'Month Name'],
        ['Customer.Country'], ['Customer.State-Province'], ['Customer.City'], ['Customer.State-Province', 'Fiscal Quarter'], ['Date']]
# a filter beside the rows: (attribute, MDX member, caption)
SLICERS = [(['Month of Year'], 'Fiscal Quarter', 'Q1 FY 2007'), (['Fiscal Quarter'], 'Calendar Year', 'CY 2011'),
           (['Product.Category'], 'Fiscal Quarter', 'Q1 FY 2007'), (['Product.Category'], 'Month Name', 'March 2011'),
           (['Fiscal Week'], 'Fiscal Quarter of Year', 'FY Q1'), (['Fiscal Quarter'], 'Product.Subcategory', 'Road Bikes'),
           (['Product.Color'], 'Product.Subcategory', 'Road Bikes'),
           # several members: as the set of the WHERE clause, and as a subselect (the filter of a pivot table)
           *[(r, a, caps, how) for r, a, caps in ((['Month Name'], 'Calendar Quarter', ('Q1 CY 2012', 'Q3 CY 2012')),
                                                  (['Month of Year'], 'Calendar Quarter', ('Q1 CY 2012', 'Q3 CY 2012')),
                                                  (['Fiscal Quarter'], 'Calendar Year', ('CY 2011', 'CY 2012')),
                                                  (['Product.Category'], 'Fiscal Quarter', ('Q1 FY 2012', 'Q2 FY 2012')),
                                                  (['Month of Year'], 'Fiscal Quarter', ('Q1 FY 2012', 'Q3 FY 2012')),
                                                  (['Fiscal Quarter of Year'], 'Month Name', ('March 2012', 'July 2011')),
                                                  (['Calendar Year'], 'Month Name', ('March 2012', 'July 2011')))
             for how in ('where', 'subselect')]]


def dax_of(repo, ir):
    """{variant: (dax or None, notes)} of the converter in `repo`, with the whole script of the cube around it."""
    sys.path.insert(0, os.path.join(repo, 'md2tab'))
    import mdx_map
    spec = json.load(open(os.path.join(repo, 'tests/fixtures/aw-ee-spec.json'), encoding='utf-8'))
    cubes = json.load(open(ir, encoding='utf-8'))['cubes']
    script = (list(cubes.values()) if isinstance(cubes, dict) else cubes)[0]['mdx_script']
    new = {**HELP, **{f'v {k}': x for k, x in V.items()}}
    for n in new:
        spec['measures'][n] = {'name': n, 'aggregate': None}
    script += ''.join(f'\nCREATE MEMBER CURRENTCUBE.[Measures].[{n}] AS {x};' for n, x in new.items())
    return {r['object'][len('[Measures].['):-1]: (r['dax'], r['notes'], r['reason']) for r in mdx_map.map_script(spec, script)
            if r['kind'] == 'calculated member' and r['object'][len('[Measures].['):-1] in new}


if '--dax' in sys.argv:
    print(json.dumps(dax_of(sys.argv[2], sys.argv[3])))
    sys.exit()
MD, TAB, ROOT, IR = sys.argv[1:5]
OLD = sys.argv[sys.argv.index('--old') + 1] if '--old' in sys.argv else None
ONLY = sys.argv[sys.argv.index('--only') + 1].split(',') if '--only' in sys.argv else list(V)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import tom


def ask(repo):
    out = subprocess.run([sys.executable, __file__, '--dax', repo, IR], capture_output=True, text=True, encoding='utf-8',
                         creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if out.returncode:
        sys.exit(out.stderr[-2000:])
    return json.loads(out.stdout)


def near(a, b):
    return a == b or (not a and not b) or (a is not None and b is not None and abs(a - b) <= max(.01 if abs(a) > 5 else 1e-6, abs(a) * 1e-6))


sides = {'new': ask(ROOT)} | ({'old': ask(OLD)} if OLD else {})
spec = json.load(open(os.path.join(ROOT, 'tests/fixtures/aw-ee-spec.json'), encoding='utf-8'))
home = spec['measures']['Internet Sales Amount']['table']


def attr(x):
    """'Dim.Attribute' (Date when no dimension is named) -> (MDX hierarchy, DAX column)"""
    d, n = x.split('.') if '.' in x else ('Date', x)
    a = spec['dimensions'][d]['attributes'][n]
    return f'[{d}].[{n}]', f"'{a['table']}'[{a['column']}]"


keys = [k for k in ONLY if all(s[f'v {k}'][0] for s in sides.values())]
for k in ONLY:
    dax, notes, reason = sides['new'][f'v {k}']
    print('--', k, V[k], '' if dax else f'NOT CONVERTED: {reason}', '| held filter' if 'KEEPFILTERS' in (dax or '') else '',
          '| note: ' + ' / '.join(n.split('.')[0][:70] for n in notes if 'clears the' in n) if any('clears the' in n for n in notes) else '')
    if '--show' in sys.argv:
        print(dax)
mdx_defs = '\n'.join(f"MEMBER [Measures].[{n}] AS {x}" for n, x in {**HELP, **{f'v {k}': V[k] for k in keys}}.items())
tot = {k: {'new': 0, 'old': 0, 'worse': 0, 'first': []} for k in keys}
for r, sl, cap, how in [(r, None, (), '') for r in ROWS] + [(*x[:2], (x[2],) if isinstance(x[2], str) else x[2], *(x[3:] or ('where',)))
                                                                for x in SLICERS]:
    chosen = '{' + ', '.join(f'{attr(sl)[0]}.[{c}]' for c in cap) + '}' if sl else ''
    _, a = tom.query(MD, 'aw-md', f"WITH {mdx_defs} SELECT {{{', '.join(f'[Measures].[v {k}]' for k in keys)}}} ON 0, "
                     f"{' * '.join(attr(x)[0] + '.' + attr(x)[0].split('.')[1] + '.Members' for x in r)} ON 1 FROM " +
                     (f"(SELECT {chosen} ON 0 FROM [Adventure Works])" if how == 'subselect' else '[Adventure Works]') +
                     (f" WHERE ({chosen})" if how == 'where' else ''))
    cols = ', '.join(attr(x)[1] for x in r) + (f', TREATAS({{' + ', '.join(f'"{c}"' for c in cap) + f'}}, {attr(sl)[1]})' if sl else '')
    n = len(r)
    md, res = {tuple(map(str, x[:n])): x[n:] for x in a}, {}
    for side, d in sides.items():
        defs = '\n'.join(f"MEASURE '{home}'[{m}] = {d[m][0]}" for m in [*HELP, *(f'v {k}' for k in keys)] if d[m][0])
        _, b = tom.query(TAB, 'aw-tabular', f"DEFINE\n{defs}\nEVALUATE SUMMARIZECOLUMNS({cols}, " +
                         ', '.join(f'"{k}", [v {k}]' for k in keys) + ")")
        res[side] = {tuple(map(str, x[:n])): x[n:] for x in b}
    z = (None,) * len(keys)
    line = []
    for i, k in enumerate(keys):
        ok = {s: {m for m in md if near(md[m][i], res[s].get(m, z)[i])} for s in sides}
        bad = [m for m in md if m not in ok['new']]
        tot[k]['new'] += len(bad)
        worse = [m for m in bad if m in ok.get('old', ())]
        tot[k]['worse'] += len(worse)
        tot[k]['old'] += len(md) - len(ok.get('old', md))
        if bad:
            line.append(f"   {k}: {len(bad)} differ" + (f" (old {len(md) - len(ok['old'])}, worse {len(worse)})" if OLD else '') +
                        f" {[(m, md[m][i], res['new'].get(m, z)[i]) for m in (worse or bad)[:2]]}")
    print('==', ' x '.join(r), f'{how} {", ".join(cap)}' if sl else '', 'rows', len(md))
    print('\n'.join(line) or '   no difference')
print('\ntotal differ')
for k in keys:
    print(f"   {k}: new {tot[k]['new']}" + (f", old {tot[k]['old']}, worse {tot[k]['worse']}" if OLD else ''))
