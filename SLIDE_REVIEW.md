# Hackathon Requirements Review

An independent review agent checked all 37 slides, including the image-only pages.

**Reviewed build** `381b9d7` on `feat/initial-mockup`. The organizer’s kickoff deck names membership cancellation as an example chore and calls for test accounts and simulated payments (slide 4). Recoup demonstrates this chore locally. Its largest judging gaps are trace-driven improvement and use of the required execution stack.

## Judging Criteria

| Criterion From Slide 31 | Findings |
| --- | --- |
| Real Chore · 30% | **Demonstrated in the sandbox.** Recoup discovers recurring charges, obtains consent and finishes the cancellation unaided after approval. Chromium acts on a persistent merchant portal, then reopens the account to confirm cancellation. [Workflow](backend/engine.py) · [Browser scenarios](scripts/smoke.py) |
| Improvement And Evaluation · 25% | **Partial.** The suite detects a hidden fee and a misleading confirmation. A trace records the expected and observed state for each workflow step. There is no demonstration of the agent reading a failed trace, changing its next run and measuring the gain. Slides 25–27 allow custom evals or the optional personal-agent-bench. [Trace capture](backend/engine.py) · [Regression cases](tests/test_missions.py) |
| Trust And Spending Limits · 20% | **Demonstrated for the gym.** Consent is revision-bound, expires, and specifies the effective date and fee. The browser rechecks the terms and the merchant enforces a $0 cancellation fee at submission. Recommending a card uses fictional metadata and moves no money. [Merchant guard](mock_merchants/app.py) · [Hidden-fee tests](tests/test_gym_browser.py) |
| Stack And House Rules · 15% | **Missing from the running workflow.** Slide 31 names a smol machine, a Notte browser and TraceRoot tracing. The demo runs local processes, Playwright and SQLite traces. Credential probes and setup notes do not establish that a mission used these services. [Launcher](scripts/serve.py) · [Browser adapter](backend/gym_browser.py) |
| Taste And Fun · 10% | **Demonstrable, subject to judging.** The board, original mascot, chat approval, and evidence views work on desktop and mobile. The desktop and mobile scenarios have been exercised in Chromium. [Game board](frontend/app/board.tsx) · [Browser scenarios](scripts/smoke.py) |

Slide 13 illustrates user approval followed by autonomous execution. If using the optional benchmark, slide 27 calls for reporting public and held-out results separately.

## Submission Readiness

Slide 32 sets a **17:00 Pacific** freeze and BuilderBase submission deadline. The submission asks for a GitHub repository, a demo video or live URL, a one-line description, tools used and a benchmark score, bug report or new task if applicable. The deck’s credits for Photon, Primitive and OpenAI are separate from the three tools explicitly named in the stack scoring criterion.

At review time, remote `main` held the plan and design references. The implementation was available on a local branch. The tested URL was loopback-only, and the review did not establish a judge-accessible demo or a BuilderBase submission.

A one-line description for the submission is **“Recoup finds recurring charges, cancels a synthetic gym membership with your approval, and independently verifies the savings.”**

## Highest-Priority Follow-Ups

1. Use the existing false-confirmation trace as a baseline. Run the same isolated cases before and after a trace-informed fix, then show measured verified completions, false successes, duplicate submissions and fees incurred. Keep the authorization and spending checks active in both runs.
2. Demonstrate one cancellation with the worker inside smol, the browser operated by Notte and its trace captured by TraceRoot. Keep the current local path available for rehearsal.
3. Prepare a judge-accessible implementation revision and a video or reachable demo URL. Rehearse the cancellation and its verification for the live stage format on slide 4.
