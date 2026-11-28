# Report and slides

LaTeX sources of the course deliverables (in Portuguese).

| Folder | Content | PDF |
|---|---|---|
| `relatorio/` | Technical report (abnTeX2), plus a short SBC article version (`artigo-sbc.tex`) | [`relatorio.pdf`](relatorio.pdf) |
| `relatorio/relatorio-disciplina.tex` | Final course deliverable (SBC template), one section per required item | [`relatorio-disciplina.pdf`](relatorio-disciplina.pdf) |
| `slides/` | Beamer deck in the app's visual identity | [`slides.pdf`](slides.pdf) |

Build with `latexmk` inside each folder; output goes to `build/`. The slides read the
bibliography from `../relatorio`. The human evaluation section is still pending.
