# Contributing

- Bug or unsupported MDX pattern: open an issue with the command you ran, a **small anonymised MDX excerpt**, the
  DAX you expected and the line of `conversion-report.md`. Never attach a client cube, client data or a full
  `md.ir.json` of a client project.
- Pull requests: one change per PR, with a test in `tests/` that fails before the change. Run
  `python -m pytest tests -q`. A change in the MDX → DAX mapping also needs a case in `tests/mdx_dax_cases.json`
  (`python tests/test_mdx_map.py --doc` regenerates `docs/mdx-dax-mapping-cases.md`).
- The rule of the project: a wrong number is worse than a refusal. When a translation cannot be shown to be
  equal, the converter refuses it with a reason (class C) instead of guessing.
