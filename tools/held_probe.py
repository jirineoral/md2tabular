"""MD vs Tabular on Adventure Works: a member in a tuple, rows of attributes below it. argv: AS-MD AS-TAB repo"""
import sys,os,json
MD,TAB,ROOT=sys.argv[1:4]
sys.path[:0]=[os.path.join(ROOT,'tools'),os.path.join(ROOT,'md2tab')]
import tom, mdx_map
spec=json.load(open(os.path.join(ROOT,'tests/fixtures/aw-ee-spec.json'),encoding='utf-8'))
M='[Measures].[Internet Sales Amount]'
T={'FY':'[Date].[Fiscal Year].&[2012]','FYh':'[Date].[Fiscal].[Fiscal Year].&[2012]','CY':'[Date].[Calendar Year].&[2012]',
   'CYh':'[Date].[Calendar].[Calendar Year].&[2012]','FYw':'[Date].[Fiscal Weeks].[Fiscal Year].&[2012]','FQh':'[Date].[Fiscal].[Fiscal Quarter].[Q1 FY 2012]','CSh':'[Date].[Calendar].[Calendar Semester].[H1 CY 2012]','FQ':None,'CQ':None,'FS':None,'FQoY':None,'MoY':None}
A=spec['dimensions']['Date']['attributes']
tn=A['Fiscal Year']['table']
def first(attr,like):
    a=A[attr]; _,r=tom.query(TAB,'aw-tab',f"EVALUATE FILTER(ALL('{tn}'[{a['column']}],'{tn}'[{a['key_column']}]),CONTAINSSTRING('{tn}'[{a['column']}],\"{like}\"))"); return r
def members(attr):
    _,r=tom.query(MD,'aw-md',f"WITH MEMBER [Measures].[u] AS [Date].[{attr}].CurrentMember.UniqueName SELECT {{[Measures].[u]}} ON 0,[Date].[{attr}].[{attr}].Members ON 1 FROM [Adventure Works]"); return r
for k,attr,like in (('FQ','Fiscal Quarter','Q1 FY 2012'),('CQ','Calendar Quarter','Q1 CY 2012'),('FS','Fiscal Semester','H1 FY 2012'),('FQoY','Fiscal Quarter of Year','FY Q1'),('MoY','Month of Year','March')):
    ms=[x for x in members(attr) if like in str(x[0])]
    T[k]=(f'[Date].[{attr}].['+ms[0][0]+']' if ms else None)
print({k:v for k,v in T.items()})
T={k:v for k,v in T.items() if v}
defs='\n'.join(f"MEMBER [Measures].[{k}] AS ({M}, {v})" for k,v in T.items())
dax=[]
for k,v in T.items():
    d,_=mdx_map.translate(spec,f"({M}, {v})"); dax.append((k,d))
if '--show' in sys.argv:
    for k,d in dax: print('--',k); print(d)
home=next(m['table'] for n,m in spec['measures'].items() if n=='Internet Sales Amount')
D='\n'.join(f"MEASURE '{home}'[h_{k}] = {d}" for k,d in dax)
rows=[['Fiscal Year'],['Fiscal Semester'],['Fiscal Quarter'],['Calendar Quarter'],['Calendar Semester'],['Month Name'],['Fiscal Week'],['Fiscal Quarter of Year'],['Month of Year'],['Calendar Year'],['Calendar Week'],
      ['Fiscal Quarter','Month of Year'],['Fiscal Quarter','Calendar Year'],['Month Name','Fiscal Week of Year'],['Date']]
def near(a,b):
    return (not a and not b) or (a is not None and b is not None and abs(a-b)<=max(.01,abs(a)*1e-6))
bad=0
for r in rows:
    try:
        _,a=tom.query(MD,'aw-md',f"WITH {defs} SELECT {{{', '.join(f'[Measures].[{k}]' for k in T)}}} ON 0, {' * '.join(f'[Date].[{x}].[{x}].Members' for x in r)} ON 1 FROM [Adventure Works]")
    except Exception as e: print(r,'MD',str(e)[:300]); continue
    cols=', '.join(f"'{tn}'[{A[x]['column']}]" for x in r)
    try: _,b=tom.query(TAB,'aw-tab',f"DEFINE\n{D}\nEVALUATE SUMMARIZECOLUMNS({cols}, "+', '.join(f'"{k}", [h_{k}]' for k in T)+")")
    except Exception as e: print(r,'TAB',str(e)[:600]); continue
    n=len(r); a={tuple(map(str,x[:n])):x[n:] for x in a}; b={tuple(map(str,x[:n])):x[n:] for x in b}
    print('==',' x '.join(r),'md',len(a),'tab',len(b))
    for i,k in enumerate(T):
        z=(None,)*len(T)
        diff=[(m,a.get(m,z)[i],b.get(m,z)[i]) for m in a if not near(a.get(m,z)[i],b.get(m,z)[i])]
        bad+=len(diff); print(f'   {k}: {len(diff)} differ', diff[:3] if diff else '')
print('total differ',bad)
