# Working on Milcah

Milcah tests whether a framework or argument holds together, and what it would have to assume. It is useful by itself. [Abigail](https://github.com/gellsmore-svg/Abigail) and
[Jethro](https://github.com/gellsmore-svg/Jethro) are among its present or intended consumers.

Read [BUILD-NEXT.md](BUILD-NEXT.md) for the current direction. It is the only one. [`docs/history/`](docs/history) holds earlier
directions, which explain decisions and give no instructions.

## Principles

- Scrutiny is advisory. Absence of a found contradiction is not support, and unresolved disagreement stays visible.
- Start from the latest `main` and open a pull request. Graham decides merges to `main`. Do not force-push or reset others' work.
- Change the product model only through SCL's model service. Never claim an approval that nobody gave.
- Say what was really run, and keep failed attempts. Add no unattended work or recurring model cost without being asked.

## Checks

```bash
pip install -e ".[dev]" "galeed @ git+https://github.com/gellsmore-svg/galeed" "keturah @ git+https://github.com/gellsmore-svg/keturah" fastapi httpx ruff
ruff check src tests
pytest -q
```
