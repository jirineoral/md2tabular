# Documentation

| Document | What it answers |
|---|---|
| [feature-mapping.md](feature-mapping.md) | how each Multidimensional feature maps to Tabular, and how far it can be automated (reference; describes more than the converter implements) |
| [design-decisions.md](design-decisions.md) | which defaults the converter uses and why |
| [mdx-dax-mapping-cases.md](mdx-dax-mapping-cases.md) | MDX patterns with the expected DAX, class and semantic difference (generated from the tests) |
| [analysis/README.md](analysis/README.md) | MDX script analysis of the sample cubes |
| [validation-summary.md](validation-summary.md) | results of the comparison on the public cubes |
| [validation-mdx-patterns.md](validation-mdx-patterns.md) | MDX patterns compared cell by cell, Adventure Works Enterprise |
| [validation-scope-demo.md](validation-scope-demo.md) | SCOPE-heavy synthetic cube compared cell by cell |
| [freeze-outside-scope.md](freeze-outside-scope.md) | FREEZE outside SCOPE measured on both engines, before and after the fix |
| [utility-dimension-scope.md](utility-dimension-scope.md) | Members of a utility dimension: what a script fills on MD, what converts to calculation items and what is refused |
| [this-right-side.md](this-right-side.md) | `THIS` on the right side of an assignment: an error cell on MD, refused; what to write instead |
| [../skills/md-to-tabular/SKILL.md](../skills/md-to-tabular/SKILL.md) | how an AI coding agent runs a migration with this toolkit |
| [measurements/](measurements) | raw output of most measurements behind these pages, one file per topic and day |

Short hashes such as `5dae5d6` in these pages name versions of the converter in the development history, which is not
public; "main" in the measurements is its main branch. What changed for users is in [CHANGELOG.md](../CHANGELOG.md).
