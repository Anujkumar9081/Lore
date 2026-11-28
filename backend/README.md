# Lore backend

See the [project README](../README.md) for architecture, assumptions, accounts, API routes, MCP setup, and deployment.

From this directory, after installing the dependencies:

```bash
python -m scripts.bootstrap
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Run `pytest -q` for local tests. Place the official participant workbook in `datasets/PS01_Missing_Context.xlsx` to enable all public-data checks. Use `python -m scripts.evaluate` to save measured results to `reports/evaluation.json` and the evaluation table.
