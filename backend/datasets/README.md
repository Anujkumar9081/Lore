# Released participant dataset

`PS01_Missing_Context.xlsx` is the **official synthetic INNOVEDAM 2026 PS-01 participant workbook** supplied for this project. It is competition input, not data authored by this implementation. The challenge handbook describes the participant records as fictional and released to teams; no real employee records or confidential jury answer keys are included.

SHA-256: `43709d0442837785516b370bfe1bdb85c5325e53909cb5757bc765c1a6f4a132`.

The unmodified workbook contains 30 people, 20 projects, 100 documents, 500 messages, 50 tasks, 20 meetings, 14 practice queries, and three access rules. `mapping.json` records the inspected source schema. Practice questions are used only by tests and evaluation, never the ingestion/extraction/resolution application logic.

The additional `DEMO-*` records are independently authored fictional fixtures in `app/demo.py`, kept distinct from official IDs.
