"use client";
import Link from "next/link";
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
  Ellipsis,
  Flag,
  LayoutGrid,
  Receipt,
  MessageCircle,
  Mail,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  Send,
  Settings,
  ShieldCheck,
  Sprout,
  Telescope,
  Trash2,
  Vault,
  X,
} from "lucide-react";
import { ScanResults, SettingsPage } from "./auto-mode";
import { Transactions } from "./transactions";
import { Inbox } from "./inbox";
import { MyCards } from "./my-cards";
import { DemoSplash } from "./demo-splash";
import { showcaseLinks } from "./showcase-nav";
import "./saving-board.css";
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
  { name: "Saving Board", icon: LayoutGrid },
  { name: "Agent Missions", icon: Flag },
  { name: "Your Vault", icon: Vault },
  { name: "Inbox", icon: Mail },
  { name: "My Cards", icon: CreditCard },
  { name: "Transactions", icon: Receipt },
  { name: "Settings", icon: Settings },
];
const mobileTabs = [
  { label: "Board", ...nav[0] },
  { label: "Missions", ...nav[1] },
];
const moreLinks = nav.slice(mobileTabs.length);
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
  const [view, setView] = useState("Saving Board");
  const [mapExpanded, setMapExpanded] = useState(true);
  const [mapDetailsOpen, setMapDetailsOpen] = useState(false);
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
  const [confirmClearChat, setConfirmClearChat] = useState(false);
  const [railCollapsed, setRailCollapsed] = useState(false);
  const [reduced, setReduced] = useState(true);
  const modal = useRef<HTMLDialogElement>(null);
  const chatInput = useRef<HTMLInputElement>(null);
  const chatHistory = useRef<HTMLDivElement>(null);
  const stickToLatest = useRef(true);
  const clearChatButton = useRef<HTMLButtonElement>(null);
  const keepChatButton = useRef<HTMLButtonElement>(null);
  const refreshId = useRef(0);
  const mission = data?.missions[0];
  const demoMode = data?.photon_enabled ? "Photon Demo" : "Offline Demo";
  const latestMessage = messages.at(-1)?.id;
  const appliedDashboard = useRef(0);
  const appliedMessages = useRef(0);
  const demoSession = useRef<string | null>(null);
  const refresh = useCallback(async () => {
    const id = ++refreshId.current;
    await Promise.all([
      request<Dashboard>("dashboard").then(snapshot => {
        if (id <= appliedDashboard.current) return;
        appliedDashboard.current = id;
        if (snapshot.demo_session && demoSession.current && snapshot.demo_session !== demoSession.current) {
          window.location.replace("/?view=board");
          return;
        }
        demoSession.current = snapshot.demo_session ?? null;
        setData(snapshot);
        setOffline(false);
      }).catch(() => { if (id === refreshId.current) setOffline(true); }),
      request<Message[]>("messages").then(history => {
        if (id <= appliedMessages.current) return;
        appliedMessages.current = id;
        setMessages(history);
      }).catch(() => { /* Retry chat history on the next refresh. */ }),
    ]);
  }, []);
  useEffect(() => {
    const initialView = new URLSearchParams(window.location.search).get("view");
    if (initialView === "transactions") setView("Transactions");
    if (initialView === "settings") setView("Settings");
    if (initialView === "missions") setView("Agent Missions");
    setRailCollapsed(localStorage.getItem("recoup-rail-collapsed") === "true");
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
    let pending: ReturnType<typeof setTimeout> | undefined;
    const update = () => {
      if (pending !== undefined) return;
      pending = setTimeout(() => { pending = undefined; void refresh(); }, 80);
    };
    stream.onmessage = update;
    stream.onopen = () => void refresh();
    stream.onerror = update;
    // A proxy can buffer an open event stream. Refresh visible boards even then.
    const poll = setInterval(() => { if (!document.hidden) update(); }, 2000);
    const visible = () => { if (!document.hidden) update(); };
    document.addEventListener("visibilitychange", visible);
    return () => {
      clearInterval(poll);
      clearTimeout(pending);
      document.removeEventListener("visibilitychange", visible);
      stream.close();
      media.removeEventListener("change", preference);
    };
  }, [refresh]);
  useEffect(() => {
    if (dialog && !modal.current?.open) modal.current?.showModal();
    else if (!dialog) modal.current?.close();
  }, [dialog]);
  useEffect(() => {
    const history = chatHistory.current;
    if (dialog === "Message Recoup" && history && stickToLatest.current) {
      history.scrollTop = history.scrollHeight;
    }
  }, [dialog, latestMessage]);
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
  useEffect(() => {
    if (confirmClearChat) keepChatButton.current?.focus();
  }, [confirmClearChat]);
  async function mutate(path: string, body: object, method: "POST" | "DELETE" = "POST") {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await request(path, body, method);
      if (path === "messages") {
        setInput("");
        if (method === "DELETE") {
          setMessages([]);
          setConfirmClearChat(false);
          chatInput.current?.focus();
        }
      }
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
  useEffect(() => {
    if (view !== "Saving Board" && view !== "Transactions") return;
    // An open event stream can still be buffered by the public demo tunnel.
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      if (document.visibilityState === "visible") await refresh();
      if (active) timer = setTimeout(poll, 1000);
    }
    timer = setTimeout(poll, 1000);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [view, refresh]);
  function viewEvidence(id: string) {
    setEvidenceId(id);
    setDialog("Mission Evidence");
  }
  const openChat = () => {
    setError("");
    setConfirmClearChat(false);
    stickToLatest.current = true;
    setDialog("Message Recoup");
  };
  const navigate = (nextView: string) => {
    setDialog("");
    setMapDetailsOpen(false);
    setView(nextView);
    window.scrollTo(0, 0);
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
              ? "Select Save Money to look for opportunities in your demo transactions."
              : "Loading missions…"}
        </p>
      )}
    </>
  );
  const actions = (
    <section className="panel mission-panel">
      <div className="section-heading">
        <h2>{view === "Agent Missions" ? "Missions" : "Agent Missions"}</h2>
        <Flag size={19} aria-hidden="true" />
      </div>
      {missionCards}
      {mission?.status === "paused" && <button
        className="scan"
        disabled={busy || offline}
        onClick={() => void mutate("agent/scan", {})}
      >
        <Search size={16} aria-hidden="true" /> Recheck Membership
      </button>}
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
    <div className={"shell" + (view === "Saving Board" ? " board-home" : "")}
      data-rail-collapsed={railCollapsed} data-map-expanded={view === "Saving Board" && mapExpanded}>
      <DemoSplash reduced={reduced} />
      <aside className="rail">
        <div className="brand">
          <img src="/recoup-saver.png" alt="" width={42} height={46} />
          <span className="rail-wordmark">Recoup.</span>
        </div>
        <button type="button" className="rail-toggle"
          aria-controls="desktop-navigation"
          aria-expanded={!railCollapsed}
          aria-label={railCollapsed ? "Expand Sidebar" : "Collapse Sidebar"}
          title={railCollapsed ? "Expand Sidebar" : "Collapse Sidebar"}
          onClick={() => {
            setRailCollapsed(!railCollapsed);
            localStorage.setItem("recoup-rail-collapsed", String(!railCollapsed));
          }}>
          {railCollapsed ? <PanelLeftOpen size={17} aria-hidden="true" /> : <PanelLeftClose size={17} aria-hidden="true" />}
        </button>
        <span className="mode mobile-mode"><i />{demoMode}</span>
        <nav id="desktop-navigation" aria-label="Main Navigation">
          {nav.map(({ name, icon: Icon }) => (
            <button
              className={view === name ? "active" : ""}
              aria-current={view === name ? "page" : undefined}
              aria-label={name}
              onClick={() => navigate(name)}
              key={name}
            >
              <Icon size={18} aria-hidden="true" />
              <span className="rail-label">{name}</span>
            </button>
          ))}
          {showcaseLinks.map(({ href, label, icon: Icon }) => (
            <Link className="navigation-link" key={href} href={href} aria-label={label}>
              <Icon size={18} aria-hidden="true" />
              <span className="rail-label">{label}</span>
            </Link>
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
            {demoMode}
          </span>
        </header>
        <div className="content">
          {!(view === "Saving Board" && mapExpanded) && <div className="title-line">
            {view !== "Saving Board" && <h1>{view}</h1>}
            <button className="chat-launch" onClick={openChat}>
              <MessageCircle size={17} />
              Message Recoup
            </button>
          </div>}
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
          {view === "Saving Board" && <Board mission={data?.missions.find(item => item.mission_type === "cancel_subscription")}
                openChat={openChat} expanded={mapExpanded} setExpanded={setMapExpanded} detailsOpen={mapDetailsOpen} setDetailsOpen={setMapDetailsOpen} data={data} offline={offline} disabled={busy || offline || !data} reduced={reduced} select={navigate}
                start={() => mutate("messages", { content: "Save me money" })} />}
          {(view === "Saving Board" || view === "Your Vault") && (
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
          {view === "Saving Board" && actions}
          {view === "Saving Board" && data?.auto_scan && (
            <section className="panel detail scan-overview">
              <div className="section-heading">
                <h2>Auto Mode · {data.auto_scan.enabled ? "On" : "Off"}</h2>
                <button className="quiet" onClick={() => navigate("Agent Missions")}>View Scan Results</button>
              </div>
              {data.auto_scan.latest_notice && <p role="status">{data.auto_scan.latest_notice}</p>}
              <dl className="terms">
                <div><dt>smol · Transaction Analysis</dt><dd>{data.auto_scan.smol}</dd></div>
                <div><dt>Notte · Offer Lookup</dt><dd>{titleCase(data.auto_scan.notte)}</dd></div>
                <div><dt>Chat · Last Reply</dt><dd>{data.last_chat_provider === "openai" ? "OpenAI" : data.last_chat_provider === "local" ? "Local Workflow" : "Awaiting First Reply"}</dd></div>
                <div><dt>Photon · Notifications</dt><dd>{titleCase(data.auto_scan.photon)}</dd></div>
                <div><dt>TraceRoot · Scan Trace</dt><dd>{/^[0-9a-f]{32}$/i.test(data.auto_scan.traceroot) ? "Scan Recorded" : titleCase(data.auto_scan.traceroot)}</dd></div>
              </dl>
            </section>
          )}
          {view === "Agent Missions" && <div className="missions-layout">
            {actions}
            <ScanResults overview={data?.auto_scan} openSettings={() => navigate("Settings")} />
          </div>}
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
            <Transactions trials={data?.free_trials ?? []} rows={transactions} activity={data?.transaction_activity}
              error={transactionError} reviewMembership={() => navigate("Agent Missions")} />
          )}
          {view === "Settings" && (
            <SettingsPage
              gym={data?.missions.find((m) => m.mission_type === "cancel_subscription")}
              photonEnabled={data?.photon_enabled}
              demoSession={data?.demo_session}
              reduced={reduced}
              onMotionChange={(checked) => {
                setReduced(checked);
                localStorage.setItem("recoup-motion", checked ? "reduce" : "allow");
              }}
            />
          )}
          <footer>
            <ShieldCheck size={15} />
            Simulated Transactions And Merchants
          </footer>
        </div>
      </main>
      <nav className="mobile-dock" aria-label="Main Navigation">
        {mobileTabs.map(({ name, label, icon: Icon }) => (
          <button key={name} aria-label={name} aria-current={view === name ? "page" : undefined}
            onClick={() => navigate(name)}>
            <Icon size={21} aria-hidden="true" />{label}
          </button>
        ))}
        <button aria-label="Message Recoup" onClick={openChat}>
          <MessageCircle size={21} aria-hidden="true" />Chat
        </button>
        <button aria-expanded={dialog === "More"} data-selected={moreLinks.some(item => item.name === view)}
          onClick={() => setDialog("More")}>
          <Ellipsis size={24} aria-hidden="true" />More
        </button>
      </nav>
      <dialog
        className={dialog === "Message Recoup" ? "chat-dialog" : dialog === "More" ? "more-dialog" : undefined}
        ref={modal}
        aria-labelledby="dialog-title"
        onClose={() => setDialog("")}
        onClick={(e) => {
          if (e.target === modal.current) setDialog("");
        }}
      >
        <div className="modal-inner">
          <div className="section-heading">
            <h2 id="dialog-title" className={dialog === "Message Recoup" ? "chat-heading" : undefined}>
              {dialog === "Message Recoup" && (
                <img className="chat-avatar" src="/recoup-saver.png" alt="" width={36} height={36} />
              )}
              {dialog}
            </h2>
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
              <div className="history" ref={chatHistory} role="log" onScroll={(event) => {
                const { scrollHeight, clientHeight, scrollTop } = event.currentTarget;
                stickToLatest.current = scrollHeight - clientHeight - scrollTop < 24;
              }}>
                {messages.length ? (
                  messages.map((m) => (
                    <div
                      className={
                        "message " + (m.role === "user" ? "you" : "agent")
                      }
                      key={m.id}
                    >
                      <b className="message-author">
                        {m.role === "assistant" && (
                          <img className="chat-avatar" src="/recoup-saver.png" alt="" width={20} height={20} />
                        )}
                        {m.role === "user" ? "You" : "Recoup"}
                      </b>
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
              <div className="chat-tools">
                {data?.savings_run && (
                  <button className="quiet" onClick={() => {
                    setDialog("");
                    setMapDetailsOpen(true);
                    setView("Saving Board");
                    requestAnimationFrame(() => {
                      document.getElementById("live-savings-run")?.focus();
                    });
                  }}>Follow Live Run</button>
                )}
                {data && !data.photon_enabled && !confirmClearChat && (
                  <button className="quiet clear-chat" ref={clearChatButton}
                    disabled={!messages.length || busy || offline} onClick={() => setConfirmClearChat(true)}>
                    <Trash2 size={15} aria-hidden="true" /> Clear Chat
                  </button>
                )}
              </div>
              {data && !data.photon_enabled && confirmClearChat && (
                <div className="chat-confirm" role="group" aria-label="Confirm Clearing Local Chat">
                  <p>Start a fresh conversation in local chat. Mission records stay available.</p>
                  <div className="action-row">
                    <button className="quiet" ref={keepChatButton} disabled={busy} onClick={() => {
                      setConfirmClearChat(false);
                      requestAnimationFrame(() => clearChatButton.current?.focus());
                    }}>Keep Chat</button>
                    <button className="primary" disabled={busy || offline}
                      onClick={() => void mutate("messages", {}, "DELETE")}>
                      Clear Local Chat
                    </button>
                  </div>
                </div>
              )}
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  if (!confirmClearChat && input.trim()) {
                    stickToLatest.current = true;
                    void mutate("messages", { content: input.trim() });
                  }
                }}
              >
                <input
                  ref={chatInput}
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
                  disabled={busy || confirmClearChat || !input.trim()}
                >
                  <Send size={18} />
                </button>
              </form>
            </>
          ) : dialog === "More" ? (
            <nav className="more-navigation" aria-label="More Navigation">
              {moreLinks.map(({ name, icon: Icon }) => (
                <button key={name} aria-current={view === name ? "page" : undefined} onClick={() => navigate(name)}>
                  <Icon size={21} aria-hidden="true" />
                  {name}
                  <ChevronRight size={17} aria-hidden="true" />
                </button>
              ))}
              {showcaseLinks.map(({ href, label, icon: Icon }) => (
                <Link className="navigation-link" key={href} href={href}>
                  <Icon size={21} aria-hidden="true" />
                  {label}
                  <ChevronRight size={17} aria-hidden="true" />
                </Link>
              ))}
            </nav>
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
                    {e.confirmation_reference && !/^quote_[0-9a-f]{32}$/i.test(e.confirmation_reference) && (
                      <small>{e.confirmation_reference}</small>
                    )}
                  </article>
                ))
              ) : (
                <p>No evidence has been recorded yet.</p>
              )}
            </div>
          ) : null}
        </div>
      </dialog>
    </div>
  );
}
