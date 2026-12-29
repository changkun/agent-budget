# Paper: modeling and simulation

`modeling-and-simulation.pdf` (Chinese, English abstract): the cost model, its proofs, and a
simulation that checks them. The derivations and the simulation use no measured data; one table cites
measurements to judge the assumptions. Building it calls no model.

| File | Content |
|---|---|
| `main.tex` | text and figures |
| `model.py` | closed forms and the mean-value model |
| `simulate.py` | runs the simulator in `harness/` and writes `data/` and `numbers.tex` |
| `lean/` | machine-checked proofs of the propositions, see [lean/README.md](lean/README.md) |
| `data/results.csv` | net gain by effect strength, maintenance set, threshold scale and week |

```
python3 -m paper.simulate                  # from the repository root, about a minute
python3 -m unittest tests.test_paper       # checks every proposition by brute force
cd paper && latexmk -xelatex -outdir=build main.tex
cp build/main.pdf modeling-and-simulation.pdf
```

Building needs XeLaTeX with `ctex`, `pgfplots` and the Noto CJK fonts (Ubuntu: `texlive-xetex
texlive-lang-chinese texlive-latex-extra texlive-pictures texlive-science fonts-noto-cjk latexmk`).
