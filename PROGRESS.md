# Implementation Checkpoint

The first milestone covers one local gym cancellation on macOS with Python 3.12, FastAPI, SQLite, Playwright Chromium and Next.js.

| Area | Implemented |
| --- | --- |
| Discovery | Import a synthetic checking ledger, identify three equal monthly gym charges, attach transaction evidence. |
| Authorization | Read the membership, present the effective date and fee, bind the decision to the current mission revision and terms. |
| Execution | Persist the submission intent, operate the gym portal through Chromium, and independently reopen the membership. |
| Verification | Require matching terms, cancelled status and a confirmation reference. Record estimated annual savings once. Pause when readback disagrees. |
| Diagnostics | SQLite evidence, replayable events and local trace spans with measured latency. |
| Dashboard | Local board, mission decisions, vault, chat and evidence views. |

## Verification

The production frontend build and TypeScript check passed on Apple Silicon macOS. Ten pytest tests passed, including browser checks for a hidden fee, changed terms and membership persistence. Two additional end-to-end Chromium runs passed against isolated databases.

| Scenario | Approval Surface | Observed Outcome |
| --- | --- | --- |
| Successful cancellation | Desktop dashboard | Membership cancelled, $600 projected annual savings, $0 recovered cash. |
| Deceptive merchant confirmation | Mobile chat, 390 px viewport | Membership active, mission paused, $0 projected annual savings, $0 recovered cash. |

Both runs opened the verification evidence and requested the savings summary in chat. The dashboard browser blocked non-loopback requests and observed none. Ubuntu and host-wide network isolation have yet to be tested.

## Remaining Work

The next merchant workflows are the internet plan switch and the laptop price adjustment. Smart Card Selection needs its wallet, reward rules, ranking engine and UI. Sponsor adapters, credential configuration, receipt ingestion, scheduled follow-ups, verified refund settlement, full reset controls and the broader evaluation suite remain open. The current worker is a single-user gym workflow. Setup and automated checks cover that slice.

See the [quick start](README.md) for local commands and [the plan](PLAN.md) for acceptance criteria.
