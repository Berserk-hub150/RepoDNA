# RepoDNA

**Find what two codebases actually have in common.**

RepoDNA builds static fingerprints of Python functions and import roots, then compares two local repositories. It identifies structurally identical functions even when identifiers are renamed, and separates exact source matches from normalized AST matches.

## Quick start

Python 3.10+; no runtime dependencies.

```bash
python -m pip install .
repodna ./repo-a ./repo-b --out dna.json
```

For remote repositories, clone them yourself and pass the local directories. The tool does not import, build or execute the inspected code. It scans Python files only, skips symlinks and common dependency/cache directories, and reports files skipped due to size or syntax errors.

## Example

```python
def add(x, y):
    return x + y

def sum_values(a, b):
    return a + b
```

These have the same normalized AST fingerprint but different exact source hashes. This is a structural similarity signal, not proof of equivalent behavior, copied code, authorship, plagiarism or license compatibility. Function names, variable names and argument names are normalized; attributes, operators and literal values are preserved. Imports are compared by top-level import name, not installed package/version. The report lists groups rather than all pairwise matches to avoid combinatorial explosion. Input is bounded by file and function limits; incomplete scans are identified.

## Develop

```bash
python -m unittest discover -s tests -v
```

Roadmap: more languages through tree-sitter, approximate structural matching, call graph and architecture comparison, repository history and an interactive report viewer.

MIT license.
