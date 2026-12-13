"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  ChevronRight,
  CircleDollarSign,
  CreditCard,
  Dumbbell,
  Ellipsis,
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
  Trash2,
  Vault,
  X,
} from "lucide-react";
import { flushSync } from "react-dom";
import { motion } from "framer-motion";
import { SettingsPage } from "./auto-mode";
import { Inbox } from "./inbox";
import { MyCards } from "./my-cards";
import { DemoSplash } from "./demo-splash";
import "./saving-board.css";
import "./workspace.css";
import type { Transaction } from "../lib/contracts";
import { BoardOverview } from "./board-overview";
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
const chapterId = (name: string) => "chapter-" + name.toLowerCase().replaceAll(" ", "-");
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
    if (new URLSearchParams(window.location.search).get("view") === "transactions") document.getElementById(chapterId("Transactions"))?.scrollIntoView();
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
    const poll = setInterval(() => { if (!document.hidden && stream.readyState !== EventSource.OPEN) update(); }, 3000);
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
  const [walletTrip, setWalletTrip] = useState(false);
  const [returnToRewards, setReturnToRewards] = useState(false);
  useEffect(() => {
    let frame = 0;
    const track = () => {
      frame = 0;
      const line = (document.querySelector(".site-masthead")?.clientHeight ?? 68) + 24;
      const current = [...nav].reverse().find(({name}) => {
        const section = document.getElementById(chapterId(name));
        return section && section.getBoundingClientRect().top <= line;
      });
      setView(current?.name ?? "Saving Board");
    };
    const schedule = () => { if (!frame) frame = requestAnimationFrame(track); };
    window.addEventListener("scroll", schedule, {passive:true});
    window.addEventListener("resize", schedule);
    track();
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("scroll", schedule);
      window.removeEventListener("resize", schedule);
    };
  }, []);
  useEffect(() => {
    let lastWheel = 0;
    let settling = false;
    const onWheel = (event: WheelEvent) => {
      if (event.ctrlKey || !event.deltaY || Math.abs(event.deltaX) > Math.abs(event.deltaY)) return;
      if (event.target instanceof Element && event.target.closest("dialog, .map-inspector, input, select, textarea, [data-expanded=true]")) return;
      if (document.querySelector("#playable-board[data-arriving]")) return;
      const now = performance.now();
      if (now - lastWheel > 200) settling = false;
      lastWheel = now;
      if (settling) { event.preventDefault(); return; }
      const sections = Array.from(document.querySelectorAll<HTMLElement>("main > .board-cover, main > .chapter"));
      const top = document.querySelector(".site-masthead")?.clientHeight ?? 0;
      const dock = parseFloat(getComputedStyle(document.documentElement).scrollPaddingBottom) || 0;
      const index = sections.findIndex(section => section.getBoundingClientRect().bottom > top + 2);
      if (index < 0) return;
      const rect = sections[index].getBoundingClientRect();
      const down = event.deltaY > 0;
      const next = sections[index + (down ? 1 : -1)];
      if (!next || (down ? rect.bottom > innerHeight - dock + 3 : rect.top < top - 3)) return;
      event.preventDefault();
      settling = true;
      next.scrollIntoView({behavior: reduced ? "instant" : "smooth", block: down ? "start" : "end"});
    };
    window.addEventListener("wheel", onWheel, {passive:false});
    return () => window.removeEventListener("wheel", onWheel);
  }, [reduced]);
  const navigate = (nextView: string, fromRewards = false) => {
    const returning = view === "My Cards" && nextView === "Saving Board" && walletTrip;
    const change = () => {
      setWalletTrip(fromRewards);
      setReturnToRewards(returning);
      setDialog("");
      setView(nextView);
      document.getElementById(chapterId(nextView))?.scrollIntoView({behavior:"instant"});
    };
    if ((returning || fromRewards) && !reduced && document.startViewTransition) {
      document.startViewTransition(() => flushSync(change));
    } else change();
  };
  const pickSpace = (space: string) => {
    if (space === "Refunds") navigate("Inbox");
    else if (space === "Rewards Center" || space === "Shopping District") navigate("My Cards", space === "Rewards Center");
    else if (space === "Bills") navigate("Transactions");
    else if (space === "Subscriptions" || space === "Utility Center") navigate("Settings");
    else if (space === "Your Vault") navigate("Your Vault");
    else if (
      space === "Gym" ||
      space === "Opportunity Hub"
    )
      navigate("Agent Missions");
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
              ? "Select Save Me Money to look for opportunities in your demo transactions."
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
      <div className="mission-list">{missionCards}</div>
      <button
        className="scan"
        disabled={busy || offline}
        onClick={() => mission?.status === "paused" ? void mutate("agent/scan", {}) : navigate("Settings")}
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
    <div className="shell"
      data-motion={reduced ? "reduce" : "allow"}>
      <DemoSplash reduced={reduced} />
      <header className="site-masthead">
        <button className="brand" aria-label="Recoup Home" onClick={() => navigate("Saving Board")}>
          <img src="/recoup-saver.png" alt="" width={32} height={36} />Recoup.
        </button>
        <nav className="chapter-nav" aria-label="Main Navigation">
          {nav.map(({ name }) => <button key={name} aria-current={view === name ? "page" : undefined}
            onClick={() => navigate(name)}>
            {name}
            {view === name && <motion.span className="chapter-underline" aria-hidden="true" layoutId="chapter-underline"
              transition={reduced ? {duration:0} : {type:"spring", stiffness:440, damping:40}} />}
          </button>)}
        </nav>
        <button className="chat-launch" onClick={openChat}><MessageCircle size={16} />Message Recoup</button>
        <span className="mobile-environment">{demoMode}</span>
      </header>
      <main>
        <BoardOverview reduced={reduced} />
        {nav.map(({name}) => <section className={name === "Saving Board" ? "chapter board-home" : "chapter"} id={chapterId(name)} data-view={name} key={name}>
        <div className="content">
          <div className="title-line">
            {name !== "Saving Board" && <>
              <span className="chapter-index">[ {String(nav.findIndex(item => item.name === name) + 1).padStart(2,"0")} / 07 ] · {demoMode}</span>
              <h1>{name.split(" ").map((word,i) => <span className="chapter-mask" key={word}><span style={{animationDelay: i * 70 + "ms"}}>{word}</span>{i < name.split(" ").length - 1 ? " " : ""}</span>)}</h1>
            </>}

          </div>
          {offline && name === view && (
            <p className="notice" role="alert">
              The local service is unavailable.{" "}
              <button onClick={() => void refresh()}>Retry</button>
            </p>
          )}
          {error && name === view && !dialog && (
            <p className="notice" role="alert">
              {error}
            </p>
          )}
          {name === "Saving Board" && <Board mission={data?.missions.find(item => item.mission_type === "cancel_subscription")}
                returnToRewards={returnToRewards} data={data} disabled={busy || offline || !data} reduced={reduced} select={pickSpace}
                start={() => mutate("messages", { content: "Save me money" })} />}
          {(name === "Saving Board" || name === "Your Vault") && (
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
                testId={name === "Saving Board" ? "annual-savings" : undefined}
              />
              <Metric
                title="Pending Opportunities"
                value={data ? String(data.pending_opportunities) : "—"}
                icon={Telescope}
                variant="pending"
              />
            </div>
          )}

          {name === "Saving Board" && data?.auto_scan && (
            <section className="panel detail scan-overview">
              <div className="section-heading">
                <h2>Auto Mode · {data.auto_scan.enabled ? "On" : "Off"}</h2>
                <button className="quiet" onClick={() => navigate("Settings")}>Manage Settings</button>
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
          {name === "Agent Missions" && <div className="single">{actions}</div>}
          {name === "Your Vault" && (
            <section className="panel detail vault-ledger">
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
          {name === "Inbox" && <Inbox />}
          {name === "My Cards" && (
            <MyCards onReturn={walletTrip ? () => navigate("Saving Board") : undefined}
              lastMessageId={messages.at(-1)?.id}
              earned={data?.rewards_earned_cents}
              additional={data?.additional_rewards_earned_cents}
            />
          )}
          {name === "Transactions" && (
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
                          <td>{t.merchant}{t.example_vendor && <div><a className="vendor-link" href={t.example_vendor.url}
                            target="_blank" rel="noopener noreferrer">{t.example_vendor.name}<ArrowUpRight size={13} aria-hidden="true" /></a></div>}
                            {t.merchant === "Demo Fitness" && <button className="quiet" onClick={() => navigate("Agent Missions")}>Review Membership</button>}</td>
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
          {name === "Settings" && (
            <SettingsPage
              gym={data?.missions.find((m) => m.mission_type === "cancel_subscription")}
              subscriptions={data?.auto_scan.subscriptions ?? []}
              photonEnabled={data?.photon_enabled}
              reduced={reduced}
              onMotionChange={(checked) => {
                setReduced(checked);
                localStorage.setItem("recoup-motion", checked ? "reduce" : "allow");
              }}
            />
          )}
          <button className="next-chapter" onClick={() => navigate(nav[(nav.findIndex(item => item.name === name)+1)%nav.length].name)}>
            <span>Next</span><strong>{nav[(nav.findIndex(item => item.name === name)+1)%nav.length].name}</strong><ArrowRight aria-hidden="true" />
          </button>
          <footer>
            <ShieldCheck size={15} />
            Simulated Transactions And Merchants
          </footer>
        </div>
        </section>)}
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
                    navigate("Saving Board");
                    requestAnimationFrame(() => {
                      window.dispatchEvent(new Event("recoup:show-run"));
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
