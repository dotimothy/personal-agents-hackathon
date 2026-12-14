# Recoup

Recoup is a local financial advocate demo. Its first mission cancels a synthetic $50/month gym membership after approval. A separate browser visit checks the merchant’s saved membership status before Recoup records $600 of estimated annual savings. The dashboard tracks recovered cash separately.

## Run Locally

Install [uv](https://docs.astral.sh/uv/) and Node.js 22 or newer with npm. On Linux, Playwright also requires the [Chromium system dependencies](https://playwright.dev/python/docs/browsers#install-system-dependencies).

```sh
./setup.sh --offline
./run.sh --offline
```

Setup needs internet access on first use to provision Python 3.12, locked Python and JavaScript dependencies, and a headless Chromium browser. The demo runs locally after setup and requires no API keys. Open http://127.0.0.1:3000 and review the gym mission’s terms before approving. Ctrl+C stops the services.

The launcher uses three loopback ports. Set `RECOUP_WEB_PORT`, `RECOUP_API_PORT`, and `RECOUP_MERCHANT_PORT` to override 3000, 8000, and 8001. SQLite data and service logs persist in `.recoup/`. To try a fresh simulation, set `RECOUP_DATA_DIR` to a new empty directory when launching.

For a clean messaging demo, run `./demo.sh` or `./run.sh --demo --photon --providers`. Both send the opening transaction list to the linked conversation. Reply **“save me money”** to start the run. **Restart Demo** on the host dashboard opens a fresh session and sends a new invitation. In an offline demo, the introduction appears in **Message Recoup**.

## Try Auto Mode

Open **Auto Mode**, enable **Automatic Scans**, and save. Recoup scans the synthetic data immediately and every five minutes while running. The internet offer compares two equivalent plans and shows $240 in potential yearly savings. Finding the offer does not switch plans.

For the cancellation demo, start with an active demo membership. Review its monthly price, cancellation date and $0 maximum fee, then separately grant the 24-hour gym permission. Recoup must find at least 60 days of documented non-use in the demo attendance record before submitting. It independently checks the merchant account before recording savings. Use **Disable Auto Mode** to stop future scans and revoke permission for future actions. Use a new `RECOUP_DATA_DIR` for a fresh active membership if you have already run the gym demo.

## Test The Local Inbox

Open **Inbox** on the dashboard. The simulated receipt shows a $1,499 laptop eligible for a $200 adjustment. Select **Approve And Send Request** to send the request to the local merchant simulator. The reply is saved across restarts. Recovered cash stays at $0 pending settlement. Both offline and Photon modes use this built-in SQLite mailbox without an email provider account. All addresses in this workflow are simulated.

## Verify The Demo

```sh
./check.sh --tests
./check.sh --offline --e2e
```

The end-to-end check starts all three services on temporary ports with fresh databases, approves the cancellation through the rendered dashboard, checks evidence and ledger totals, and shuts down the services.

## Implementation Scope

This milestone uses synthetic data, one local demo user, web chat and a controlled gym portal. The internet plan switch, refund settlement and live merchant accounts are outside this first implementation. My Cards and chat share an offline rewards calculator. Try “Which card should I use for a $1,499 laptop?” to rank four fictional cards, compare the result with your default, and save the quote. See [the implementation plan](PLAN.md) for the full specification.

For the deceptive confirmation scenario, launch against a fresh `RECOUP_DATA_DIR` with `RECOUP_GYM_FALSE_SUCCESS=1`. After approval, the portal displays confirmation, the membership readback shows active, and Recoup pauses with zero savings. Set `RECOUP_GYM_HIDDEN_FEE=1` to exercise the final fee check instead. Debug data is available locally at `GET /missions/gym_cancellation/traces` on the API port.
