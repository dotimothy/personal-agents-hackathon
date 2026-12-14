# Implementation Checkpoint

The first milestone covers one local gym cancellation on macOS with Python 3.12, FastAPI, SQLite, Playwright Chromium and Next.js.

| Area | Implemented |
| --- | --- |
| Concert ticket | The $125 John Summit ticket stays booked through a savings scan. A cancellation request or a follow-up confirming the user cannot attend starts a refund check. The browser checks for a full, fee-free refund and verifies the cancellation receipt. Refunds stay pending until settlement. |
| Discovery | Show 90 days of synthetic checking activity across 11 merchants, including internet, streaming, cloud storage, electricity and a laptop purchase. Three monthly gym charges supply the cancellation mission’s transaction evidence. |
| Authorization | Read the membership, present the effective date and fee, bind the decision to the current mission revision and terms. |
| Execution | Persist the submission intent, operate the gym portal through Chromium, and independently reopen the membership. |
| Verification | Require matching terms, cancelled status and a confirmation reference. Record estimated annual savings once. Pause when readback disagrees. |
| Diagnostics | SQLite evidence, replayable events and local trace spans with measured latency. |
| Dashboard | Local board, mission decisions, vault, chat and evidence views. |
| Merchant receipts | Each of the 31 synthetic transactions has a linked merchant page with its posted amount, date and earlier charges. Notte starts trial cancellations from the matching transaction receipt. |
| Conversation | Default transaction lists show the ten largest charges. A completed workflow asks what to do next after outstanding work has cleared. |
| Old energy bills | The electric account shows three posted payments. After independent end-order confirmation, the board and chat report the estimated monthly cost avoided at the old address from the latest electricity and internet bills. |

## Verification

The production frontend build and TypeScript check passed on Apple Silicon macOS. Ten pytest tests passed, including browser checks for a hidden fee, changed terms and membership persistence. Two additional end-to-end Chromium runs passed against isolated databases.

| Scenario | Approval Surface | Observed Outcome |
| --- | --- | --- |
| Successful cancellation | Desktop dashboard | Membership cancelled, $600 projected annual savings, $0 recovered cash. |
| Deceptive merchant confirmation | Mobile chat, 390 px viewport | Membership active, mission paused, $0 projected annual savings, $0 recovered cash. |

Both runs opened the verification evidence and requested the savings summary in chat. The dashboard browser blocked non-loopback requests and observed none. Ubuntu and host-wide network isolation have yet to be tested.

## Smart Card Selection

My Cards supports a persistent wallet of fictional cash-back products, aliases and a default card. The dashboard and chat share one calculator and quote history. A recommendation emits a replayable event and records a completed recommendation mission. Earned rewards, additional earned rewards, and potential rewards are separate fields.

The $1,499 electronics fixture ranks Card A at $74.95, Card B at $44.97, Card C at $29.98 and default Card D at $22.49. Switching from D to A would add an estimated $52.46. No purchase occurs. Rules for this milestone come from the local fictional catalog. The integrated suite passed 32 tests. The production build and Chromium end-to-end checks passed for both gym scenarios, card recommendations in chat, and comparison in My Cards.

## Remaining Work

The internet plan switch and independent settlement of the laptop price adjustment remain open. Sponsor adapters, credential configuration, receipt ingestion, scheduled follow-ups, verified refund settlement, full reset controls and the broader evaluation suite remain open. Merchant execution currently covers the gym. Card recommendations are delivered synchronously using the local wallet.

See the [quick start](README.md) for local commands and [the plan](PLAN.md) for acceptance criteria.

## Photon Messaging

The opt-in Photon Beta webhook shares the dashboard conversation and revision-bound gym approvals. Local tests use signed synthetic events and capture the outbound reply. They cover replayed events, interrupted sends, scoped approvals, and a verified gym cancellation through Chromium. The focused Photon and conversation suite passed 37 tests; the full suite passed 69 tests and the existing browser scenarios. A real device round trip still needs a configured project, linked direct conversation and reachable HTTPS webhook. See [Photon Setup And Testing](PHOTON.md).

## Default Email Provider

The SQLite inbox is the primary email provider for both web chat and Photon demo launches. A seeded receipt, explicitly approved price-adjustment request and synthetic merchant reply persist in the demo database. Requests and replies are deduplicated. The refund stays pending until settlement can be independently verified.

## Auto Mode

Scans and the separate gym cancellation permission default to off. Scheduled scans compare the demo internet bill and offer using price, fees, taxes, speed, data allowance and contract terms. The report shows potential savings. With a reviewed, time-limited permission, the gym workflow checks attendance evidence and current merchant terms before submitting a cancellation. The independent membership readback remains the source for verified annual savings.

### Scheduled findings and notifications

Under **Settings → Auto Mode**, enable automatic scans and save. The worker runs immediately and every five minutes while Recoup is running. It checks the latest three charges for a consistent monthly amount on the same account, compares the billed internet price to the offer, and posts new or changed findings in chat. The Game Board shows the latest alert and the actual offer, messaging and trace paths. Gym cancellation still has a separate permission.

- The default offline run uses the local catalog, dashboard chat and SQLite scan events.
- To use Notte, set `NOTTE_API_KEY` and `RECOUP_OFFER_URL` to a public HTTPS copy of the read-only demo merchant page `/offers/internet`. Expose only that offer page. Start with `./run.sh --providers`. If the offer lookup fails, the board identifies the local fallback.
- To instrument scheduled scans with TraceRoot, run `uv sync --extra tracing`, set `TRACEROOT_API_KEY`, and start with `--providers`. The board shows the recorded trace ID. The SDK exports asynchronously.
- To send findings to the linked Photon conversation, follow [Photon setup](PHOTON.md) and start with `./run.sh --photon --providers` or `./run.sh --photon`. Queued notifications use the gateway's persistent delivery and retry logic. The board shows the latest delivery state.

### Dashboard Typography

Dashboard headings, navigation, controls, mission titles and provider status labels capitalize every word, including And, Of, The and To. Keep chat, explanatory prose, merchant records, user aliases and trace identifiers in their original casing. The offline browser suite checks rendered design labels across all seven dashboard views.

## Advanced Integration Demo

My Cards shows category and base cash-back rates. The laptop example still yields $74.95 on Card A. Groceries favor Card B, dining and travel favor Card C, gas favors Card A and uncategorized spending uses base rates. Saved comparisons retain the rules used when quoted.

Ask “What are my transactions?” for the five most recent charges, then “Save me money” to start a one-time scan. The app checks billed amounts and attendance, presents applicable opportunities, and retains revision-bound cancellation approval. A one-time scan does not enable the recurring setting.

Run `./run.sh --photon --providers` for the integrated demo. Web chat and verified Photon messages use the OpenAI Responses API with `OPENAI_API_KEY` or the private local sponsor profile. `RECOUP_OPENAI_MODEL` selects the model. The board reports the provider used by the last reply. Explicit approvals stay local. The Photon worker durably queues incoming messages before contacting the model.

The chat scan returns preliminary findings immediately. A background worker passes recent synthetic charges into an ephemeral smol Linux machine for recurring-payment analysis. Notte reads the published merchant offer at `RECOUP_OFFER_URL`. Set that to the public demo origin followed by `/offers/internet`, which serves only the offer. The board records both providers' actual outcomes. Install the smolvm CLI and set `NOTTE_API_KEY` or save it in the private sponsor profile. Set `TRACEROOT_API_KEY` and install the tracing extra for scan traces. The offline launch uses local processing throughout.

### Live Savings Run

Open the Game Board and choose **Save Money**, ask “Save me money” in chat, or send it through a linked Photon conversation. **Follow Live Run** opens the board from chat. The sponsor panel updates across open dashboards and retains the latest run after a refresh. Select any sponsor to see its recorded action and timestamp. The result is potential annual plan savings.

Photon identifies linked inbound messages, OpenAI routes savings requests, smol Machines checks recurring payments, Notte reads the current public offer, and TraceRoot supplies the scan trace ID when available. Each step reports its actual execution or local fallback. Scheduled Auto Mode scans retain their separate overview. Roboto is bundled locally, and the explorer saving a coin appears in the navigation and browser icon.

### Interactive Savings Trail And Local Chat

The Three.js explorer advances when the dashboard receives recorded progress. Checkpoints open provider evidence by keyboard, mouse, or touch, and **Follow Explorer** returns to the current stop. The trail has a 2D fallback and respects Reduce Motion. The merchant board marks the gym while a cancellation is under review and the vault after verification. Offline scans can finish in a single update.

**Message Recoup → Clear Chat** starts a fresh local conversation after confirmation and persists across reloads. The reset keeps mission and savings records available. Stored message references support the workflow audit trail and Photon delivery.

### Agent Messaging And Demo Launch

Live web and Photon turns use the OpenAI Responses API to compose replies from the account ledger, recent conversation, run evidence, gym terms, refund status and settings. The agent can request a one-time scan, surface membership terms, or compare a purchase using the wallet calculator. The authorization receipt and literal revision-bound approval remain in the workflow. Offline conversations retain the local adapter.

Run `./demo.sh` to send all demo transactions via the verified linked Photon conversation. The invitation itself leaves savings scans idle. A participant’s reply starts the live Game Board workflow. See PHOTON.md for the preview and private recipient configuration.

### One Board, Merchant Pages And Moving Day

The Game Board starts with **Save Money**. The same board shows the Photon invitation, scanning, offer checks, retries, approval and merchant results. One terrain canvas tracks the explorer. Open **Live Run And Sponsor Evidence** for provider details. The **Merchant Browser** displays actual page captures as the worker navigates and retains them for review. Provider launches use an ephemeral Notte browser with the controlled portal; independent Chromium readback verifies outcomes.

In the linked WhatsApp conversation, text **I’m moving to San José**. The worker checks all ledger entries in smol Machines, including variable utility bills. The move is effective today. The agent proposes the old home’s internet and electricity cancellations, with the reviewed fee and exact approval phrase. After confirmation from the independent merchant, it offers optional new enrollment in a separate message. Both changes use synthetic merchant accounts. Vendor links in Transactions open verified examples’ official sites.

### Mobile Dashboard

On phones, the Game Board uses a full-width terrain map with larger destination tiles below it. Sponsor evidence uses a single-column list and the board offers a direct link to the current run. The fixed bottom navigation opens Board, Missions, Chat and More. The chat history scrolls between a fixed header and composer. Chromium checks covered the dashboard at 320, 390, 430, 768 and 1366 pixels, including navigation through every view.

On desktop, the sidebar can collapse to an icon rail. The browser remembers the sidebar width across reloads.

### Saving Board And Demo Approval

The dashboard opens with a short animation of the explorer collecting coins. The splash fades into the Saving Board after three seconds or as soon as Enter Saving Board is selected. Reduce Motion shows the static illustration and opens the board immediately when the splash closes. Twelve destinations and five sponsor stops share one map. Select a sponsor to inspect its evidence and use Full Screen during a presentation.

The regular Saving Board opens with Total Money Recovered, Estimated Annual Savings, and Pending Opportunities above the map.

Every demo entry point defaults to automatic approval. A request in linked WhatsApp or dashboard chat authorizes the supported synthetic workflow. Opening the dashboard or asking for transactions leaves it idle. Old home service cancellations must be verified before new enrollment can start. A destination is required for enrollment. Set `RECOUP_DEMO_AUTO_APPROVE=0` when launching `./demo.sh` to demonstrate manual approvals.

The explorer visits a category landmark, lifts its miniature, and carries it through the merchant check. A verified cancellation moves the miniature into the sash. A paused check keeps it in hand. The run inspector shows both states when motion is reduced.

### Live Messages And Provider Logs

The Saving Board shows each authenticated incoming message at receipt, then tracks routing and the agent reply. Message History opens the run associated with a request. Follow Latest resumes live updates. WhatsApp delivery status shows when Photon accepts the outgoing reply.

Select a sponsor or destination on the map to send the explorer there. At arrival, the sponsor drawer shows the selected provider’s evidence, or a destination opens a preview with a link to its full view. Reduce Motion opens the details immediately. TraceRoot diagnostics show measured step times, retries and the slowest measured operation, with a previous comparable duration when available. Detailed provider evidence is captured for new runs. Replayed messages from earlier databases retain the original channel and available workflow history.

### Web Pitch Deck

The **Saving Board**, **Pitch Deck**, and **Demo Video** tabs sit above the bottom controls in full-screen map view and below the map in the regular board layout. The eight-slide deck has a clickable Sponsor Map, shareable slide links, keyboard and swipe controls, and a full-screen mode in supporting browsers. Its benchmark slide reports measured sponsor activity from eight synthetic WhatsApp savings scans. Slide transitions follow the dashboard’s Reduce Motion preference and the device setting. The artwork and PowerPoint are bundled for offline use.

The separate **Demo Video** tab plays the one-minute showcase using the bundled MP4. The video offers chapter shortcuts for the WhatsApp exchange, sponsor workflow, and savings results.

The bottom controls on the full-screen Saving Board include **Restart Demo** when a fresh demo is open on the host computer. Confirm with **Start Fresh Demo** to archive the current session and open a fresh one.

Fresh demo launches and dashboard restarts initialize the opening transaction list once per session. Photon uses the linked conversation and offline mode uses dashboard chat. The board animates the waiting explorer, respects Reduce Motion, and refreshes live activity if a proxy buffers the event stream. Each new session uses the current production dashboard build.

Linked WhatsApp demos reconcile recent inbound messages with Photon’s authenticated history when webhooks arrive late. Direct requests such as **Cancel my internet** and **Cancel my electricity** scan the ledger, submit only the named service end orders, and report the independently verified merchant receipt. The demo records the old bill as estimated monthly cost avoided. A same-address plan switch is a separate, unsupported action.

Nightline Tickets posts an eligible John Summit refund in the same merchant transaction as cancellation. The worker reads the posted credit and matches its receipt and amount before adding it to recovered cash. Previously pending demo tickets reconcile on startup.

Aggregate savings replies calculate the posted ticket credit plus one year of verified gym savings in integer cents. The reply identifies the cash and projected components and reports confirmed old-service bills separately at their monthly rate.

The public project page presents an eight-stop interactive tour on terrain rendered from the Saving Board scene. Selecting a landmark moves the explorer and opens its evidence panel. The one-minute film follows the same trail, retaining the original audio and recorded merchant evidence. English captions are included in the downloadable MP4 and web player.
