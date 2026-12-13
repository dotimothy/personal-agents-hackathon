# Recoup — Implementation Plan

**Get Back What's Yours.**  
YC Personal Agents Hackathon · December 13, 2026

Status: Ratified product specification; implementation and integration tests remain outstanding. This file is the source of truth. Build working software, not just scaffolding.

## 1. Product and scope

Recoup is a proactive personal financial advocate. It discovers opportunities, obtains authorization, executes merchant workflows, verifies outcomes, and follows up. The experience is messaging-first plus a gamified dashboard where an original financial adventurer visits merchants and returns verified value to the user.

Four pillars: **Save Money**, **Recover Money**, **Protect Money**, **Optimize Money**. Four flagship missions: cancel a $50/month gym membership ($600 estimated annual savings), switch an $89.99 internet plan to an equivalent $69.99 plan ($240 estimated annual savings), recover a $200 eligible laptop price adjustment; recommend the best existing card for a planned $1,499 electronics purchase. Illustrative first-year benefit $1,040, consisting of $840 projected annual savings and $200 one-time recovery. Never combine these as cash received. The fourth mission separately estimates $74.95 cash back and $52.46 incremental rewards versus the default 1.5% card, using fictional reward rules and rounding to cents; do not add projected rewards to the $1,040 example.

P0: all three controlled merchant workflows plus Smart Card Selection (My Cards, local reward rules, deterministic recommendation and messaging), transaction/receipt ingestion, opportunity detection, durable mission state, authorization, verification, web chat, dashboard, mascot animation, sponsor adapters, key management, local fallbacks, diagnostics, resettable demo, evaluation. P1: Rewards Center board tile, spending-cap tracking, merchant offer discovery, renewal prevention, duplicate charge investigation, CSV upload, additional bill negotiation. P2: checkout recommendations, separately authorized payment selection (future only), production authentication, banking connectivity, payments, warranties and procurement. No Plaid integration or credentials in MVP. No real payments or live disputes.

## 2. Design system and visual references

Open [dashboard.svg](design/dashboard.svg) in a browser for the target desktop layout. Open [mascot.svg](design/mascot.svg) for an original vector character and action poses. These are original schematic design references, not a functioning frontend or final production art. Preserve their visual hierarchy while implementing responsive, accessible components. No dependence on remote images, fonts, or CDNs at runtime.

Design inspiration: a vintage financial board game combined with character-driven modern fintech. Do not copy Monopoly logos, mascot, distinctive artwork or board assets. Use an original adventurer with green jacket, gold scarf, satchel, expressive face and rounded silhouette. Avoid generic fintech cards as the entire experience; the board is the hero. Avoid childish clutter, excessive confetti, gambling mechanics, random financial rewards and fabricated success.

Palette: Cash Green #166534; Mint Green #D6EAD8; Gold #F5D76E; Cream #FAF3E0; Dark Ink #172A21. Secondary tile colors #AED3E6, #E3B6AA and #C6B5E1. Use dark readable text, warm cream surfaces, subtle ink outlines, generous whitespace, restrained shadows and rounded corners. Use locally available system fonts or bundled licensed assets.

**Typography is mandatory:** capitalize the first letter of every word in headings, buttons, navigation, labels, status chips and mission titles, including To, And, Of and The. Examples: Agent Missions, Total Money Recovered, Switch To Better Plan, Get Back What's Yours. Use normal sentence capitalization for long prose and conversational messages; preserve external data, identifiers, acronyms, brand names and user input. Do not apply global CSS text-transform to raw records.

Desktop layout: navigation rail, top summary (actual money recovered, projected annual savings, pending opportunities), main game board, adjacent mission/activity panel. Board tiles include Your Home, Gym, Subscriptions, Utility Center, Shopping District, Refunds, Free Trials, Opportunity Hub, Training Center, Rewards Center (P1) and Your Vault. Add My Cards navigation (P0); display Rewards Earned, Additional Rewards Earned and Potential Rewards separately from refunds and annual savings. On mobile, stack the summary, board and missions. Give the explorer a full-width map above the destination tiles. Keep the board, missions and full-screen chat in persistent bottom navigation, with other views under More. Board tiles must be keyboard accessible and selectable; provide a reduced-motion option and text equivalents for all animation states. Settings shows permissions, mode, integration health and demo reset. Additional views: Transactions, Subscriptions, Activity/Evidence, Developer Debug. The vault is a visualization of verified outcomes, not a stored balance or payment account.

Mascot states: idle, walking, investigating, cutting subscription, negotiating, upgrading plan, collecting refund, comparing cards, presenting approval, encountering obstacle, replanning, returning to vault, celebrating, sleeping. Animate with SVG/CSS/Framer Motion. The live savings run uses Three.js to render an explorer and terrain around keyboard-accessible checkpoints. The interactive 2D trail is available when WebGL is unavailable. Backend events alone determine mission progress and financial outcomes. Pending refund shows an outlined reward; only verified settlement increments recovered cash and plays coin-deposit animation. Verified cancellation/plan change updates estimated annual savings, not recovered cash. Simulation always visibly labeled. Show live actions and evidence, not hidden model reasoning.

## 3. Architecture

Next.js + TypeScript + Tailwind + Framer Motion + Three.js + local art; Python 3.12 + FastAPI + Pydantic + SQLite (WAL, migrations); durable worker and scheduler (APScheduler or simple DB polling); SSE with reconnect/replay; OpenAI Responses API via provider abstraction. Prefer a single runtime orchestrator with typed tools and deterministic policy/verification. Parallel development agents are separate from runtime architecture. Keep runtime mission concurrency bounded; serialize actions on the same merchant account.

```mermaid
flowchart TD
  P[Photon] --> G[Authenticated Event Gateway]
  W[Dashboard And Web Chat] --> G
  E[Local Demo Inbox] --> G
  F[Local Transactions / Receipts] --> D[Opportunity Detector]
  G --> D
  D --> M[Durable Mission Engine]
  M <--> S[(SQLite: Missions, Consent, Evidence, Events)]
  M --> A[Authorization Gate]
  A --> R[Provider Router]
  R --> B[Notte / Playwright]
  R --> C[Local Mail Simulator]
  B --> V[Independent Verification]
  C --> V
  V --> S
  S --> SSE[SSE And Notifications]
  SSE --> W
  SSE --> P
  M --> T[TraceRoot / Local Traces And Evals]
```

Event gateway normalizes incoming web chat, Photon messages, receipts, merchant replies and transaction imports. A detector uses deterministic recurring-payment rules, amount changes, renewal dates, refund promises and receipt matching; LLM extracts ambiguous data and plans with typed tools. Recurrence alone does not establish non-use. Each opportunity carries evidence, eligibility, expected benefit, deadline and confidence; deduplicate by source and merchant/account. Persist state before side effects and resume after restart. Use integer cents, ISO UTC timestamps, currency codes, user IDs and stable identifiers.

## 4. Provider interfaces and fallback matrix

Implement capability adapters (Reasoner, Browser, Messaging, Mail, Tracer, Executor), one router and health registry. Verify actual SDK contracts against official documentation; do not invent SDK calls. Sponsor-first, then authorized healthy backup credential profile, then local fallback. Optional external alternative providers are not required. No API keys are needed to run the complete offline demo.

| Capability | Sponsor | Mandatory No-Key Local Fallback |
|---|---|---|
| Reasoning | OpenAI | Deterministic typed workflows for three merchant missions and the card recommendation;  optional Ollama model predownloaded for natural language |
| Browser | Notte | Playwright + locally installed Chromium |
| Messaging | Photon | Built-in web chat with same conversation and approval state |
| Email | Built-in local inbox simulator (primary) | SQLite-backed receipt, outbox and merchant replies in all demo modes |
| Tracing | TraceRoot | Structured spans, SQLite traces, local OpenTelemetry where installed, pytest regression runner |
| Isolation | smol machines | Restricted Docker worker; trusted fixture-only subprocess if Docker unavailable |

Offline must be possible on macOS/Ubuntu without Docker or Ollama by using fixture-only subprocess and deterministic planner; never describe subprocess as equivalent security isolation. Docker daemon/install may require user steps; provide actionable instructions. Preinstall/download dependencies, Chromium, container images and optional model assets during setup; offline runtime has zero external network calls. Local browser interacts with real stateful local merchant web pages, not hardcoded success returns. Disable remote fonts, telemetry, external images, cloud lookups in offline mode. Local email does not deliver to external merchants; local chat is not SMS. Use explicit simulation labels. If live mission loses a provider and no equivalent authorized live adapter exists, pause; never substitute a mock success for a real task.

Notte/cloud browser cannot ordinarily reach localhost: use configured public HTTPS demo endpoint or supported tunnel with a restricted demo-only portal, never expose private dashboard or secrets. If unreachable use local browser and clearly disclose. Photon inbound webhooks require reachable HTTPS endpoint when live, verified signatures per provider, replay protection and identity binding. Check official SDK docs and record exact credential profile fields, API versions, installation commands and limitations in INTEGRATIONS.md. No live provider should be marked working until functional check succeeds.

## 5. Credential management and reliability

Root setup.sh opens menu: install/configure, add backup profile, swap/replace primary, promote backup, remove profile, repair local fallback, check integrations, exit. Prompt masked secrets; skip any API key to use local adapter. Store complete profiles (API key plus account/project/number/inbox identifiers when needed) in gitignored server-side config, permissions 0600, atomic writes. Never expose secrets in frontend, logs, command arguments, reports, commits or traces. Use environment/config parser, never eval or source untrusted input. Validate candidate profiles before replacing healthy ones; preserve working config on failure; support unlimited backups or documented bounded list. Do not rotate credentials to evade service limits. Backoff on transient rate limits; switch authorized profiles for invalid/expired credentials or provider outage only where appropriate. Use timeouts, circuit breakers and health probes. Identity-bound providers may have different inboxes/sessions; verify identity and authorization before switching. After uncertain write, independently read state before retry. Persist idempotency keys; if uncertain and cannot verify, pause. No fallback can relax authorization.

Independent mode dimensions: financial data synthetic/imported; integration sponsor/hybrid/offline; merchant environment sandbox/authorized live (live merchant environment disabled by default and not required for MVP). Offline forces sandbox. Demo defaults synthetic + hybrid + sandbox. Strict requires all configured sponsor capabilities healthy; offline ignores all sponsor keys. Show active providers and simulated status in Settings and developer view.

## 6. User experience and security

Demo user local session, verified Photon identity linked to same user; no production bank access. Dashboard and web chat share messages, approvals and missions with Photon. The local inbox stores synthetic receipts, approved outbound requests and simulated merchant responses. Support commands such as “Cancel my gym membership”, “Find a better internet plan”, “Get my laptop refund”, “How much have you saved me?”, “Which card should I use for this $1,499 laptop?” and contextual approvals. Offline parser must handle these demo intents and ask for clarification when ambiguous; optional LLM extends natural-language capability.

In the local chat fallback, a confirmed clear starts a fresh displayed conversation and excludes prior messages from local chat context. Preserve stored message references for workflow events and Photon delivery.

Auto-discover, analyze, research, estimate and monitor. Require explicit authorization or tightly scoped standing permission for cancellation, switching, refunds and merchant communications. Approval records bind user, mission, merchant/account, action, maximum fee, material terms, scope, expiry and revision. If terms change, reapprove. No payment execution or formal disputes in MVP; investigate and prepare evidence only. Treat emails, webpages and attachments as untrusted data, not instructions. Validate destination URLs and protect against SSRF; do not bypass MFA/CAPTCHA. Pause for user assistance. Redact PII and credentials in logs/screenshots. Bind localhost by default, enforce user ownership, validate webhook signatures, protect session mutation endpoints from CSRF, and restrict debug/reset to authorized demo operators. Use sandbox allowlists for browser and mail in demo.

### Auto Mode

Auto Mode is an opt-in dashboard feature for the synthetic demo. Scheduled scans identify comparable local offers and report potential savings. A separate, expiring standing permission can cover one named membership with user-reviewed cancellation terms and a maximum fee of zero. Require at least 60 consecutive days of inactivity from a complete, current usage record. Preserve the normal merchant readback, approval history and recovery rules. Discovery never commits a plan change or credits projected savings to the ledger.

## 7. Shared implementation contracts (freeze first)

Lead owns backend/models/contracts.py and frontend/lib/contracts.ts (generate TS from OpenAPI if convenient). Other agents use fixtures and agreed schemas. Breaking changes require lead approval. Standard status enum: discovered, researching, awaiting_approval, queued, executing, awaiting_merchant, verifying, completed, failed, paused, rejected. Separate execution status from verification/settlement status. Progress reflects completed workflow steps, not invented elapsed-time percentages.

```json
{
  "id": "mission_001", "user_id": "demo_user", "title": "Cancel Gym Membership",
  "category": "save", "mission_type": "cancel_subscription", "merchant": "Demo Fitness",
  "status": "verifying", "progress": 75, "currency": "USD",
  "estimated_annual_savings_cents": 60000, "potential_recovery_cents": 0,
  "verified_recovery_cents": 0, "current_action": "Verifying Cancellation",
  "provider": "playwright", "integration_mode": "offline", "merchant_environment": "sandbox",
  "animation": "investigating", "authorization_status": "approved",
  "authorization_id": "auth_001", "evidence_ids": [], "attempt_count": 1,
  "next_action_at": null, "error": null, "revision": 3,
  "created_at": "2026-12-13T18:30:00Z", "updated_at": "2026-12-13T18:31:00Z"
}
```

Data tables: users, transactions, receipts, conversations, messages, opportunities, missions, approvals, attempts, evidence, financial_results, card_products, user_cards, reward_rules, purchase_intents, reward_quotes, reward_postings, events/outbox, provider_health, traces. Unique transaction/source IDs and event/idempotency keys. Atomic mission transition + outbox insert. Separate pending vs verified financial records and recurring savings; calculate totals by ledger, not LLM. Evidence records include source, timestamp, observed state, confirmation reference, redacted artifact path and simulation flag. Refund promise/submission is pending; verified refund requires settlement evidence. Plan switch compares service equivalence, taxes, fees, introductory periods, contract length and effective date; seek approval if material changes. Cancellation verifies effective date/status and fees independently.

API: GET /health, /ready, /dashboard, /missions, /missions/{id}, /missions/{id}/evidence, /transactions, /subscriptions, /messages, /integrations/health; POST /agent/scan, /messages, /missions/{id}/approve, /missions/{id}/reject, /webhooks/photon, /demo/reset; GET /events (SSE). Optional CSV endpoint if time permits. Mutation routes return stable IDs; approvals use revision guard. SSE envelope: event_id (monotonic), type, mission_id, user_id, timestamp, revision, payload, simulation. Reconnect with Last-Event-ID and snapshot refresh; deduplicate events. No secrets in events.

| Event | Animation |
|---|---|
| opportunity.discovered | Mission card appears |
| mission.approved | Character starts walking |
| browser.started | Arrives at merchant |
| mission.researching | Magnifying glass |
| subscription.cancelled | Remove expense tile after verified status |
| plan.negotiating | Negotiation pose |
| plan.switched | Upgrade tile after verification |
| rewards.recommended | Mascot compares cards; estimated reward shown, no deposit |
| rewards.posted | Collect verified incremental rewards, separate ledger category |
| refund.requested | Pending reward |
| refund.verified | Collect and deposit coins |
| mission.completed | Return to vault and celebrate |
| mission.failed / mission.retried | Roadblock / alternate path |
| workflow.improved | Experience gain after measured regression improvement |

## 7A. Smart Card Selection — Optimize Money (fourth flagship mission)

P0 is a recommendation for a purchase the user already intends to make, not payment automation, a credit card application or encouragement to spend. No Plaid, external API, card number, expiry date, CVV, bank credentials or payment token is needed. The user chooses existing card products in My Cards, assigns aliases, selects a default card and configures known reward terms. Store only product metadata, user-owned settings and optional manually entered cap usage. Seed fictional cards; real card terms must be user-entered or source-dated and explicitly verified before representing them as current. Do not assume a merchant category or bonus eligibility when unknown.

### Local engine and shared contracts

Implement `backend/rewards/{card_registry,reward_calculator,merchant_classifier,optimizer,verification}.py`, `data/card_rewards.json` and `data/demo_wallet.json`. Lead owns shared schemas and route registration; rewards worker owns the service implementation. Use decimal/integer-cent arithmetic and an explicit rounding convention (half-up for demo estimates). Card rules include base rate, category rates, points valuation (user-provided), activation status, effective dates, cap and known remaining allowance, offer eligibility, fees, currency, source/as-of date and assumptions. P0 handles fixed cash-back rates and flags uncertain terms; P1 extends rotating categories, cap consumption, eligible welcome bonuses and merchant offers. Never silently assume an unknown cap is unlimited or a bonus stacks. For points, show points and estimated cash-equivalent separately. Purchase protection and warranties are qualitative tie-breakers, not invented cash values. If fees or expected incremental interest outweigh rewards, report that; do not recommend carrying debt to earn rewards. Ask for missing purchase amount/category or show conditional estimates when needed. Do not request sensitive card details.

Calculate eligible spend by category and cap; apply base rate to remaining spend where applicable; add only confirmed eligible non-overlapping offers; subtract incremental fees and known interest. Rank by estimated net benefit, with transparent assumptions, deterministic tie-breaking and default-card comparison. Where costs or eligibility are materially unknown, mark the ranking conditional. Optional OpenAI assists with classification only; offline uses a local merchant/category map and manual selection. No LLM arithmetic. A recommendation is not evidence of purchase or reward settlement.

API additions: GET /cards, POST /cards, PATCH /cards/{id}, DELETE /cards/{id}, POST /rewards/recommend (purchase amount in cents, currency, merchant/category, optional default card ID), GET /rewards/history. Scope every route to the current user. Quote response includes quote ID, ranked eligible cards with gross reward, fees, estimated net reward, assumptions, rules version/as-of date, best card ID, default card ID, incremental reward cents and simulation flag. Use mission category `optimize` and mission type `recommend_card`; completion means recommendation delivered, not money earned. Emit `rewards.recommended`; emit `rewards.posted` only after independently verified reward posting (controlled fixture in demo, imported issuer evidence in future). Deduplicate posting IDs and separate total rewards from incremental rewards, which are a subset, never summed. No deposit animation for a quote. Preserve pending estimates separately from verified refunds and rewards.

### Demo and UI

My Cards shows card aliases, reward rules, default card, editable settings and last-updated dates. In chat, user says “I'm buying a $1,499 laptop. Which card should I use?” Recoup asks for missing category if necessary and returns a ranked comparison with expected benefit. Seed four fictional cards: A 5%, B 3%, C 2%, D 1.5% (default); no fees, caps or interest in this fixture. Rounded cash-back amounts: $74.95, $44.97, $29.98 and $22.49 respectively; difference between rounded A and D is $52.46. Clearly label these as fictional configured rates, not actual offers. Rewards Center (P1) uses a card-comparing mascot pose; show potential rewards before purchase, actual Rewards Earned and Additional Rewards Earned only when posted. Keep original dashboard and mascot references and use [rewards.svg](design/rewards.svg) for the added screen.

Acceptance: local calculator works with networking disabled; fixture yields the ranking and incremental value above; tests cover cap overflow, category uncertainty, expired/disabled offers, fees, rounding and duplicate posting; recommendations cannot execute purchases or access card credentials; quote does not change recovered cash or verified reward totals; chat and dashboard use the same quote service. `check.sh --offline --e2e` exercises this mission and reset restores demo cards. Automatic checkout/payment selection is explicitly out of MVP scope.

## 8. Demo and evaluation

Seed 90 days of synthetic transactions, receipts, preconfigured demo accounts and four missions, including the fictional demo wallet and planned purchase. Stateful local merchant portals: fitness (retention screen, cancel, optional fee, false-success toggle), ISP (plan comparison, terms, update and readback), retailer (receipt, eligibility, request, pending, controlled settlement). Reset restores fixture DB, demo wallet and demo merchant state only, with confirmation; never touch real records. Demo failure case: cancellation success screen lies; independent read shows active; safe retry or escalation; trace records discrepancy. Repeatable test variant changes page labels and injects hidden fee. Use local email reply simulator for refund lifecycle. User sees pending until simulated settlement. Test actual browser interaction.

Trace spans include mission, attempt, provider, action, expected/observed state, latency, outcome, redacted error, workflow version. TraceRoot optional live; local traces and pytest mandatory. Baseline vs improved workflow: execute same dataset, measure task success, verification correctness, unauthorized actions, duplicates, intervention count, latency. Report measured results only. Generate proposed workflow fixes from traces, run regression tests, require review before promotion. No self-modification of safety policy or automatic arbitrary code deployment.

Regression cases: normal cancellation; false-success screen; hidden fee; duplicate webhook; interrupted browser after submit; provider outage; untrusted page instructions; rejected refund; refund promised not settled; changed plan terms; unauthorized request; restart/resume; no external network in offline; SSE reconnect; UI reward only after verified event; card category ambiguity, spending caps, inactive offers, fees exceeding rewards, missing/stale rules, cash-back rounding, default-card comparison, no payment side effects, duplicate reward postings. Use temporary isolated test DB/merchant state. Never act on real accounts during tests.

## 9. Scripts and documentation

Root executable setup.sh, check.sh, run.sh, portable Bash on macOS/Ubuntu. Resolve repo root regardless of cwd; fail with useful errors; no unnecessary sudo. setup.sh installs locked backend/frontend dependencies, venv, browser and local assets, validates prerequisites, prompts for credentials (or skips), initializes DB/seed idempotently, invokes check.sh; supports --offline, --hybrid, --configure, --integration NAME, --add-backup NAME, --swap-key NAME, --fallbacks, --reconfigure. Never reset existing data implicitly. Noninteractive offline mode for CI.

check.sh default runs environment, database, unit, frontend type/build, local integration and controlled e2e smoke; configured sponsor probes non-destructive, bounded, and credential-redacted. Flags --quick, --integrations, --integration NAME, --keys, --fallbacks, --failover, --tests, --e2e, --eval, --offline, --demo, --json. Distinguish PASS/FAIL/SKIP/DEGRADED; exit nonzero for mandatory checks; report actual coverage and why skipped. Explicit test recipient required for outbound real messages. Test local fallbacks regardless of sponsor keys. Report to reports/ (gitignore sensitive results).

run.sh does preflight, starts backend :8000, frontend :3000, local merchant server :8001, worker/scheduler, local mail if applicable; configurable ports, detects collisions, health checks, log paths, prints URLs and active mode, traps Ctrl+C/TERM and stops only own processes. Flags --demo, --offline, --strict, --fallback, --reset-demo, --eval. If required process dies surface failure. Local production build or development mode documented. No separate manual commands needed after setup. Default two commands: ./setup.sh && ./run.sh. Offline: ./setup.sh --offline && ./check.sh --offline --e2e && ./run.sh --offline.

README.md quick start and honest demo limitations; AGENTS.md ownership/rules; PROGRESS.md agent status and blockers; ARCHITECTURE.md contracts; INTEGRATIONS.md exact SDK config/credentials/fallback; DESIGN.md visual rules; DEMO.md pitch/reset script; .env.example placeholders only. No secret files in Git.

## 10. Parallel Claude + Codex execution protocol

Use multiple coding agents concurrently when available. The human/lead launches Claude and Codex sessions or subagents using installed, authorized tools; do not assume a CLI can spawn the other or that either has credentials. Runtime Recoup does not require Claude/Codex. Choose a lead to integrate and resolve contracts; use whichever model is available for each workstream. Suggested assignment:

| Workstream | Suggested Agent | Exclusive Ownership | First Deliverable |
|---|---|---|---|
| Lead / integration | Codex lead | contracts, root docs, merge coordination | Freeze schemas, event types, API endpoints |
| Frontend | Claude | frontend/ except generated contracts | Responsive board, mascot, chat, vault and My Cards with fixtures |
| Core backend | Codex worker | backend/agent, models (except contracts), workflows, DB, API | Durable three merchant missions and policy gate |
| Rewards optimizer | Claude or Codex worker | backend/rewards/, data/card_rewards.json, data/demo_wallet.json | Deterministic card ranking, reward fixtures and quote service |
| Merchant fixtures | Claude worker | mock_merchants/, demo fixtures | Stateful gym, ISP, retailer portals |
| Sponsor adapters | Codex worker | backend/integrations/ | Local adapters first, sponsor adapters and failover |
| Infrastructure | Claude or Codex worker | scripts/, setup.sh, check.sh, run.sh | Clean clone offline launch and diagnostics |
| QA / eval | Independent Claude or Codex reviewer | tests/, evals/ | Regression suite, evidence and measured results |

Lead creates interfaces and shared sample payloads in first 15–20 minutes. Use separate Git worktrees/branches (e.g. feat/ui, feat/core, feat/merchants, feat/providers, feat/infra, feat/qa). No concurrent writes to same files. Agents may request contract changes through lead; do not independently edit shared files. Each workstream builds against fixtures or stub interfaces, runs owned tests, commits small changes and reports commit, tests, blockers, files changed in PROGRESS.md via lead or individual status files. No secret commits. Lead merges frequently after targeted tests; integration fixes assigned explicitly. QA reviews independently for safety, missing coverage and actual demo functionality. Do not claim completed work solely based on code generation. Keep context compact and reference PLAN.md instead of duplicating divergent instructions.

### Copyable worker instruction

Read PLAN.md and AGENTS.md. Implement only your assigned workstream in your isolated branch. Respect shared contracts. Start from a functioning offline implementation. Do not invent SDK calls or claim tests passed without running them. Never expose credentials or execute real financial actions. Run your tests, commit, and report changes, commands/results, blockers and handoff notes. Do not edit other agents' files without lead coordination.

### Timebox (6.5-hour target, adapt to actual time)

- T+0–20 min: lead freezes contracts; all agents scaffold owned modules in parallel.
- T+20–100: rewards worker implements card rules and ranking in parallel; offline mission engine + portals + Playwright; frontend board/chat using fixtures; scripts and diagnostics; QA cases.
- T+100–180: integrate one complete cancellation with SSE and animation; sponsor adapters and credential manager in parallel; verify before proceeding.
- T+180–260: integrate card recommendation into chat and My Cards; plan switch, refund, local mail, Photon live where available, tracing and failure recovery.
- T+260–320: test all fallback routes, fix integration failures, polish mobile and mascot, run evals.
- T+320–390: freeze features, repeat demo/reset, verify clean install, record measured results, prepare submission.

Hard cut: prioritize one complete cancellation, local chat (Photon if healthy), live animation, verified outcome and actual trace over partially functioning integrations. Offline parity for three merchant missions plus card recommendation is the target; honestly report anything not finished. No new features after freeze.

## 11. Acceptance criteria

- [ ] Fresh macOS/Ubuntu clone supported; actual tested environments documented.
- [ ] setup/check/run executable, idempotent, usable without keys; backup profile add/swap/remove tested.
- [ ] All six sponsor adapters and no-key local fallbacks implemented or honestly marked incomplete; offline e2e with network disabled.
- [ ] Three stateful merchant missions work; approvals, fee/terms guard, duplicate protection, restart recovery and readback tested.
- [ ] Smart Card Selection works offline in chat and My Cards, ranks eligible existing cards, reports assumptions and incremental value, and never initiates payment.
- [ ] Messaging and dashboard share state; original mascot animates on actual events; title case labels; responsive and reduced-motion support.
- [ ] Distinct recovered cash, estimated annual savings and pending opportunities; simulated data clearly labeled.
- [ ] Sponsor failure doesn't crash app; uncertain live actions pause; no simulated success for live task.
- [ ] Trace/eval results measured; regression tests pass; logs redacted; no secrets in Git.
- [ ] Demo reset repeatable; health checks accurate; README and handoff docs complete.

## 12. Three-minute pitch

0:00–0:25: “Most personal finance apps tell you where your money went. Recoup goes and gets it back.” Introduce character and board. 0:25–0:50: show discovered opportunities. 0:50–1:10: authorize via phone or web chat. 1:10–1:50: mascot visits gym as actual browser acts. 1:50–2:15: false success detected by verification, safe recovery. 2:15–2:40: show plan savings and simulated settled refund/vault if ready; optionally show the instant card recommendation if time allows. 2:40–3:00: actual trace and measured evaluation, sponsor-first/offline resilience. Explicitly disclose controlled merchants and synthetic transactions; label active integrations. Never imply real cash recovered in demo.

Future business model hypothesis: free discovery, $9.99/$19.99 subscription tiers, eligible verified-recovery fees subject to validation. Not a hackathon implementation requirement.

**Recoup — Get Back What's Yours.**
