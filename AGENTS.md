# Recoup Development

Use PLAN.md for the product specification and PROGRESS.md for the implementation checkpoint. Keep each change verifiable with local synthetic data.

- Define API fields in `backend/models/contracts.py` and align their consumers in `frontend/lib/contracts.ts`. Route registration lives in `backend/api.py`.
- Keep the merchant portal and its SQLite database independent of the mission engine. Route browser actions through `backend/gym_browser.py`.
- Commit workflow state before submitting an authorized merchant action. On restart, reconcile the saved intent through an independent read. Link ledger entries to evidence and express financial amounts in integer cents.
- Use temporary databases and loopback services for tests. Run `./check.sh --tests` for backend changes. Rebuild with `npm --prefix frontend run build` after UI changes, then run `./check.sh --offline --e2e` for the integrated workflow.
