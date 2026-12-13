"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  Backpack,
  ChevronRight,
  CircleDollarSign,
  Compass,
  CreditCard,
  Dumbbell,
  Flag,
  LayoutGrid,
  Receipt,
  MessageCircle,
  Mail,
  Search,
  Send,
  Settings,
  ShieldCheck,
  Sprout,
  Telescope,
  Vault,
  X,
} from "lucide-react";
import { AutoMode } from "./auto-mode";
import { Inbox } from "./inbox";
import { MyCards } from "./my-cards";
import { MerchantView } from "./merchant-view";
import type { Transaction } from "../lib/contracts";
import { Board } from "./board";
import {
  request,
  money,
  label,
  titleCase,
  type Dashboard,
  type Evidence,
  type Message,
  type Mission,
} from "../lib/contracts";

const nav = [
  { name: "Game Board", icon: LayoutGrid },
  { name: "Agent Missions", icon: Flag },
  { name: "Your Vault", icon: Vault },
  { name: "Inbox", icon: Mail },
  { name: "My Cards", icon: CreditCard },
  { name: "Transactions", icon: Receipt },
  { name: "Settings", icon: Settings },
];
function Metric({
  title,
  value,
  icon: Icon,
  variant,
  testId,
}: {
  title: string;
  value: string;
  icon: typeof Vault;
  variant: string;
  testId?: string;
}) {
  return (
    <div className={"metric " + variant}>
      <span className="metric-label">{title}</span>
      <strong data-testid={testId}>{value}</strong>
      <Icon aria-hidden="true" />
    </div>
  );
}
function MissionCard({
  mission: m,
  busy,
  act,
  evidence,
}: {
  mission: Mission;
  busy: boolean;
  act: (path: string, body: object) => void;
  evidence: () => void;
}) {
  return (
    <article className="mission-card">
      <div className="merchant">
        <span className="iconbox">
          {m.mission_type === "recommend_card" ? (
            <CreditCard size={21} />
          ) : (
            <Dumbbell size={21} />
          )}
        </span>
        <span>{m.merchant}</span>
      </div>
      <h3>{titleCase(m.title)}</h3>
      <span
        className={"status " + (m.status === "completed" ? "verified" : "")}
      >
        {label(m.status)}
      </span>
      {m.mission_type !== "recommend_card" && (
        <div className="benefit">
          <small>Potential Annual Savings</small>
          <b>{money(m.estimated_annual_savings_cents)}</b>
        </div>
      )}
      {m.status === "awaiting_approval" && m.terms && (
        <>
          <dl className="terms">
            <div>
              <dt>Monthly Charge</dt>
              <dd>{money(m.terms.monthly_price_cents)}</dd>
            </div>
            <div>
              <dt>Cancellation Fee</dt>
              <dd>{money(m.terms.fee_cents)}</dd>
            </div>
            <div>
              <dt>Effective Date</dt>
              <dd>{m.terms.effective_date}</dd>
            </div>
          </dl>
          <div className="action-row">
            <button
              className="primary"
              disabled={busy}
              onClick={() =>
                act("missions/" + m.id + "/approve", { revision: m.revision })
              }
            >
              Approve Cancellation
            </button>
            <button
              className="quiet"
              disabled={busy}
              onClick={() =>
                act("missions/" + m.id + "/reject", { revision: m.revision })
              }
            >
              Reject
            </button>
          </div>
        </>
      )}
      {m.error && <p role="status">{m.error}</p>}
      <button className="text-button" onClick={evidence}>
        View Evidence <ArrowUpRight size={15} />
      </button>
    </article>
  );
}
export default function Page() {
  const [transactions, setTransactions] = useState<Transaction[] | null>(null);
  const [transactionError, setTransactionError] = useState("");
  const [view, setView] = useState("Game Board");
  const [data, setData] = useState<Dashboard | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [error, setError] = useState("");
  const [offline, setOffline] = useState(false);
  const [busy, setBusy] = useState(false);
  const [dialog, setDialog] = useState("");
  const [evidenceId, setEvidenceId] = useState("");
  const [evidence, setEvidence] = useState<Evidence[] | null>(null);
  const [evidenceError, setEvidenceError] = useState("");
  const [input, setInput] = useState("");
  const [reduced, setReduced] = useState(true);
  const modal = useRef<HTMLDialogElement>(null);
  const refreshId = useRef(0);
  const mission = data?.missions[0];
  const refresh = useCallback(async () => {
    const id = ++refreshId.current;
    try {
      const [snapshot, history] = await Promise.all([
        request<Dashboard>("dashboard"),
        request<Message[]>("messages"),
      ]);
      if (id === refreshId.current) {
        setData(snapshot);
        setMessages(history);
        setOffline(false);
      }
    } catch {
      if (id === refreshId.current) setOffline(true);
    }
  }, []);
  useEffect(() => {
    if (new URLSearchParams(window.location.search).get("view") === "transactions") setView("Transactions");
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    const preference = () =>
      setReduced(
        localStorage.getItem("recoup-motion") === null
          ? media.matches
          : localStorage.getItem("recoup-motion") === "reduce",
      );
    preference();
    media.addEventListener("change", preference);
    void refresh();
    const stream = new EventSource("/api/events");
    stream.onmessage = () => void refresh();
    stream.onopen = () => void refresh();
    stream.onerror = () => void refresh();
    return () => {
      stream.close();
      media.removeEventListener("change", preference);
    };
  }, [refresh]);
  useEffect(() => {
    if (dialog && !modal.current?.open) modal.current?.showModal();
    else if (!dialog) modal.current?.close();
  }, [dialog]);
  const selectedMission = data?.missions.find((m) => m.id === evidenceId);
  useEffect(() => {
    if (dialog !== "Mission Evidence" || !evidenceId) return;
    let stale = false;
    setEvidence(null);
    setEvidenceError("");
    request<Evidence[]>("missions/" + evidenceId + "/evidence")
      .then((rows) => {
        if (!stale) setEvidence(rows);
      })
      .catch((e: Error) => {
        if (!stale) setEvidenceError(e.message);
      });
    return () => {
      stale = true;
    };
  }, [dialog, evidenceId, selectedMission?.revision]);
  async function mutate(path: string, body: object) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await request(path, body);
      if (path === "messages") setInput("");
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Could not complete the request.",
      );
    } finally {
      await refresh();
      setBusy(false);
    }
  }
  useEffect(() => {
    if (view !== "Transactions") return;
    let stale = false;
    setTransactionError("");
    request<NonNullable<typeof transactions>>("transactions")
      .then((rows) => {
        if (!stale) setTransactions(rows);
      })
      .catch((e: Error) => {
        if (!stale) setTransactionError(e.message);
      });
    return () => {
      stale = true;
    };
  }, [view]);
  function viewEvidence(id: string) {
    setEvidenceId(id);
    setDialog("Mission Evidence");
  }
  const openChat = () => {
    setError("");
    setDialog("Message Recoup");
  };
  const pickSpace = (space: string) => {
    if (space === "Refunds") setView("Inbox");
    else if (space === "Rewards Center" || space === "Shopping District") setView("My Cards");
    else if (space === "Bills") setView("Transactions");
    else if (space === "Subscriptions" || space === "Utility Center") setView("Settings");
    else if (space === "Your Vault") setView("Your Vault");
    else if (
      space === "Gym" ||
      space === "Opportunity Hub"
    )
      setView("Agent Missions");
    else setDialog(space);
  };
  const missionCards = (
    <>
      {data?.missions.map((m) => (
        <MissionCard
          key={m.id}
          mission={m}
          busy={busy || offline}
          act={mutate}
          evidence={() => viewEvidence(m.id)}
        />
      ))}
      {!mission && (
        <p>
          {offline
            ? "Mission data is unavailable."
            : data
              ? "Scan your demo transactions to find a mission."
              : "Loading missions…"}
        </p>
      )}
    </>
  );
  const actions = (
    <section className="panel mission-panel">
      <div className="section-heading">
        <h2>Agent Missions</h2>
        <Flag size={19} />
      </div>
      {missionCards}
      <button
        className="scan"
        disabled={busy || offline}
        onClick={() => mission?.status === "paused" ? void mutate("agent/scan", {}) : setView("Settings")}
      >
        <Search size={16} />
        {mission?.status === "paused" ? "Recheck Membership" : "Review Automatic Scans"}
      </button>
      <div className="activity">
        <h3>Agent Activity</h3>
        <p aria-live="polite">
          <span className="activity-dot" />
          {mission
            ? label(mission.current_action)
            : data
              ? "Awaiting Scan"
              : "Connecting…"}
        </p>
      </div>
    </section>
  );
  return (
    <div className="shell">
      <aside className="rail">
        <div className="brand">
          <img src="/recoup-saver.png" alt="" width={42} height={46} />
          <span>Recoup.</span>
        </div>
        <nav aria-label="Main Navigation">
          {nav.map(({ name, icon: Icon }) => (
            <button
              className={view === name ? "active" : ""}
              aria-current={view === name ? "page" : undefined}
              onClick={() => setView(name)}
              key={name}
            >
              <Icon size={18} />
              {name}
            </button>
          ))}
        </nav>
        <div className="rail-foot">
          <span className="profile">
            <Backpack size={20} />
          </span>
          <div>
            <b>Demo Explorer</b>
            <small>Local Profile</small>
          </div>
        </div>
      </aside>
      <main>
        <header>
          <div className="crumb">
            <Compass size={16} />
            <span>Recoup</span>
            <ChevronRight size={13} />
            <b>{view}</b>
          </div>
          <span className="mode">
            <i />
            {data?.photon_enabled ? "Photon Demo" : "Offline Demo"}
          </span>
        </header>
        <div className="content">
          <div className="title-line">
            <h1>{view === "Game Board" ? "Your Financial Adventure" : view}</h1>
            <button className="chat-launch" onClick={openChat}>
              <MessageCircle size={17} />
              Message Recoup
            </button>
          </div>
          {offline && (
            <p className="notice" role="alert">
              The local service is unavailable.{" "}
              <button onClick={() => void refresh()}>Retry</button>
            </p>
          )}
          {error && !dialog && (
            <p className="notice" role="alert">
              {error}
            </p>
          )}
          {(view === "Game Board" || view === "Your Vault") && (
            <div className="summary">
              <Metric
                title="Total Money Recovered"
                value={data ? money(data.verified_recovery_cents) : "—"}
                icon={CircleDollarSign}
                variant="cash"
              />
              <Metric
                title="Estimated Annual Savings"
                value={data ? money(data.estimated_annual_savings_cents) : "—"}
                icon={Sprout}
                variant="savings"
                testId="annual-savings"
              />
              <Metric
                title="Pending Opportunities"
                value={data ? String(data.pending_opportunities) : "—"}
                icon={Telescope}
                variant="pending"
              />
            </div>
          )}
          {view === "Game Board" && (
            <div className="columns">
              <Board mission={data?.missions.find(item => item.mission_type === "cancel_subscription")}
                data={data} disabled={busy || offline || !data} reduced={reduced} select={pickSpace}
                start={() => mutate("messages", { content: "Save me money" })} />
              <div className="board-sidebar">
                <MerchantView frames={data?.cancellation_frames ?? []} active={mission?.status === "executing" ||
                  data?.move_plan?.status === "executing" || data?.move_plan?.status === "enrolling"} />
                {actions}
              </div>
            </div>
          )}
          {view === "Game Board" && data?.auto_scan && (
            <section className="panel detail scan-overview">
              <div className="section-heading">
                <h2>Auto Mode · {data.auto_scan.enabled ? "On" : "Off"}</h2>
                <button className="quiet" onClick={() => setView("Settings")}>Manage Settings</button>
              </div>
              {data.auto_scan.latest_notice && <p role="status">{data.auto_scan.latest_notice}</p>}
              <dl className="terms">
                <div><dt>smol · Transaction Analysis</dt><dd>{data.auto_scan.smol}</dd></div>
                <div><dt>Notte · Offer Lookup</dt><dd>{titleCase(data.auto_scan.notte)}</dd></div>
                <div><dt>Chat · Last Reply</dt><dd>{data.last_chat_provider === "openai" ? "OpenAI" : data.last_chat_provider === "local" ? "Local Workflow" : "Awaiting First Reply"}</dd></div>
                <div><dt>Photon · Notifications</dt><dd>{titleCase(data.auto_scan.photon)}</dd></div>
                <div><dt>TraceRoot · Scan Trace</dt><dd>{/^[0-9a-f]{32}$/i.test(data.auto_scan.traceroot) ? data.auto_scan.traceroot : titleCase(data.auto_scan.traceroot)}</dd></div>
              </dl>
            </section>
          )}
          {view === "Agent Missions" && <div className="single">{actions}</div>}
          {view === "Your Vault" && (
            <section className="panel detail">
              <h2>Verified Outcomes</h2>
              {data?.missions
                .filter(
                  (m) =>
                    m.status === "completed" &&
                    m.mission_type !== "recommend_card",
                )
                .map((m) => (
                  <button
                    key={m.id}
                    className="result"
                    onClick={() => viewEvidence(m.id)}
                  >
                    <ShieldCheck />
                    {titleCase(m.title)}
                    <ArrowRight />
                  </button>
                ))}
              {data &&
                !data.missions.some(
                  (m) =>
                    m.status === "completed" &&
                    m.mission_type !== "recommend_card",
                ) && <p>Verified mission outcomes will appear here.</p>}
            </section>
          )}
          {view === "Inbox" && <Inbox />}
          {view === "My Cards" && (
            <MyCards
              lastMessageId={messages.at(-1)?.id}
              earned={data?.rewards_earned_cents}
              additional={data?.additional_rewards_earned_cents}
            />
          )}
          {view === "Transactions" && (
            <section className="panel ledger">
              <h2>Demo Transactions</h2>
              <p className="vendor-note">Each synthetic merchant links to an example vendor in the same category.</p>
              {transactionError ? (
                <p role="alert">{transactionError}</p>
              ) : transactions === null ? (
                <p>Loading transactions…</p>
              ) : transactions.length ? (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Posted On</th>
                        <th>Merchant</th>
                        <th>Amount</th>
                      </tr>
                    </thead>
                    <tbody>
                      {transactions.map((t) => (
                        <tr key={t.source_id}>
                          <td>{t.posted_on}</td>
                          <td>{t.source_id === "demo_john_summit" ? <a href="/transactions/demo_john_summit">{t.merchant}</a> : t.merchant}{t.example_vendor && <div><a className="vendor-link" href={t.example_vendor.url}
                            target="_blank" rel="noopener noreferrer">{t.example_vendor.name}<ArrowUpRight size={13} aria-hidden="true" /></a></div>}
                            {t.merchant === "Demo Fitness" && <button className="quiet" onClick={() => setView("Agent Missions")}>Review Membership</button>}</td>
                          <td>
                            {new Intl.NumberFormat("en-US", {
                              style: "currency",
                              currency: t.currency,
                            }).format(t.amount_cents / 100)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p>No demo transactions have been recorded.</p>
              )}
            </section>
          )}
          {view === "Settings" && (
            <AutoMode gym={data?.missions.find(m => m.mission_type === "cancel_subscription")} subscriptions={data?.auto_scan.subscriptions ?? []} />
          )}
          {view === "Settings" && (
            <section className="panel detail">
              <h2>Demo Settings</h2>
              <dl className="terms">
                <div>
                  <dt>Messaging</dt>
                  <dd>{data?.photon_enabled ? "Photon And Web Chat" : "Local Web Chat"}</dd>
                </div>
                <div>
                  <dt>Primary Email Provider</dt>
                  <dd>Local Mail Simulator</dd>
                </div>
                <div>
                  <dt>Financial Data</dt>
                  <dd>Synthetic</dd>
                </div>
                <div>
                  <dt>Merchant Environment</dt>
                  <dd>Local Sandbox</dd>
                </div>
                <div>
                  <dt>Merchant Actions</dt>
                  <dd>Approval Required</dd>
                </div>
              </dl>
              <label className="switch">
                <input
                  type="checkbox"
                  checked={reduced}
                  onChange={(e) => {
                    setReduced(e.target.checked);
                    localStorage.setItem(
                      "recoup-motion",
                      e.target.checked ? "reduce" : "allow",
                    );
                  }}
                />
                Reduce Motion
              </label>
            </section>
          )}
          <footer>
            <ShieldCheck size={15} />
            Simulated Transactions And Merchants
          </footer>
        </div>
      </main>
      <dialog
        ref={modal}
        onClose={() => setDialog("")}
        onClick={(e) => {
          if (e.target === modal.current) setDialog("");
        }}
      >
        <div className="modal-inner">
          <div className="section-heading">
            <h2>{dialog}</h2>
            <button
              className="close"
              aria-label="Close"
              onClick={() => setDialog("")}
            >
              <X size={20} />
            </button>
          </div>
          {dialog === "Message Recoup" ? (
            <>
              <div className="history" role="log">
                {messages.length ? (
                  messages.map((m) => (
                    <div
                      className={
                        "message " + (m.role === "user" ? "you" : "agent")
                      }
                      key={m.id}
                    >
                      <b>{m.role === "user" ? "You" : "Recoup"}</b>
                      <p>{m.content}</p>
                    </div>
                  ))
                ) : (
                  <p>Ask Recoup to find a gym membership to cancel.</p>
                )}
                {data?.missions
                  .filter((m) => m.status === "awaiting_approval")
                  .map((m) => (
                    <MissionCard
                      key={m.id}
                      mission={m}
                      busy={busy || offline}
                      act={mutate}
                      evidence={() => viewEvidence(m.id)}
                    />
                  ))}
              </div>
              {error && (
                <p className="notice" role="alert">
                  {error}
                </p>
              )}
              {data?.savings_run && (
                <button className="quiet" onClick={() => {
                  setDialog("");
                  setView("Game Board");
                  requestAnimationFrame(() => {
                      const panel = document.querySelector<HTMLDetailsElement>("#sponsor-details");
                      if (panel) panel.open = true;
                      document.getElementById("live-savings-run")?.focus();
                    });
                }}>Follow Live Run</button>
              )}
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  if (input.trim())
                    void mutate("messages", { content: input.trim() });
                }}
              >
                <input
                  autoComplete="off"
                  aria-label="Message"
                  placeholder="Message Recoup…"
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  maxLength={2000}
                />
                <button
                  className="primary"
                  aria-label="Send Message"
                  disabled={busy || !input.trim()}
                >
                  <Send size={18} />
                </button>
              </form>
            </>
          ) : dialog === "Mission Evidence" ? (
            <div className="evidence">
              {evidenceError ? (
                <p role="alert">{evidenceError}</p>
              ) : evidence === null ? (
                <p>Loading evidence…</p>
              ) : evidence.length ? (
                evidence.map((e, i) => (
                  <article key={i}>
                    <b>{e.source}</b>
                    <p>
                      {typeof e.observed_state === "string"
                        ? e.observed_state
                        : JSON.stringify(e.observed_state)}
                    </p>
                    {e.confirmation_reference && (
                      <small>{e.confirmation_reference}</small>
                    )}
                  </article>
                ))
              ) : (
                <p>No evidence has been recorded yet.</p>
              )}
            </div>
          ) : (
            <p>
              {dialog === "Your Home"
                ? "Your adventurer starts here."
                : "There are no active missions at this location."}
            </p>
          )}
        </div>
      </dialog>
    </div>
  );
}
