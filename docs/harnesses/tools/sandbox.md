# Tools: sandbox (calculation and plots)

**Status:** planned, not built · works with every strategy and modifier

A Python sandbox in which the model can calculate and draw. It has numpy, scipy, sympy and matplotlib, and gives the model:

- **Code runs:** the model sends code, the sandbox runs it and returns what it printed, its errors and any images it saved. Each plot is shown back to the model as an image, so it can check what it drew.
- **The question's figures:** each one is loaded as a background with a coordinate grid, so the model can draw into it, as the exam asks for 11 of the 36 drawing parts.
- **Figures for the answer:** the model attaches the plots and drawings it wants graded. The grader sees them after the solution's figures, next to the answer's text, which still gives the values that matter.

The sandbox belongs to the answer's Session, so every agent of a strategy with several shares it: the corrector or the judge sees the files and plots of the agents before it.

**Where it should help:** the 36 parts that ask for a drawing (9 of them plots computed from numbers), and the calculations of the structural and geotechnical exams, where even the best model scores below 60%.

**What it needs first:**

- a container (Docker on a Mac, Apptainer on Euler) with no network, no access to the API key or to the question database, and limits on time and memory;
- a check of which models take tool calls on their server, or a text protocol for all of them (a fenced Python block and a stop sequence);
- answer files and grades that carry the answer's images;
- a check of the grader on drawn answers against reference grades, before its scores on drawings are trusted.
