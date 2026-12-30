# MDX script analysis of the corpus (`python md2tab/cli.py analyze <project> --out <dir> --fiscal-year-end 6/30`)

| cube | A | B | C | detail |
|---|---|---|---|---|
| AW Enterprise | 17 | 30 | 7 | [aw-ee-mdx-mapping.md](aw-ee-mdx-mapping.md) |
| AW Standard | 17 | 12 | 5 | [aw-se-mdx-mapping.md](aw-se-mdx-mapping.md) |
| Tutorial Lesson 10 (6-9 similar) | 9 | 4 | 0 | [lesson10-mdx-mapping.md](lesson10-mdx-mapping.md) |
| Tutorial Lessons 2-5 | - | - | - | no MDX script objects or KPIs |

C in AW Enterprise: SCOPE quota allocation with FREEZE, SCOPE LANGUAGE, cell assignment of text "NA",
DrillDownMember set, Large Resellers (discretized member name), KPIs Revenue and Internet Revenue (goal depends on
the cell's current measure; converted since 2026-12-29, the files here are older: ../measurements/kpi-goal-2026-12-29.txt).
