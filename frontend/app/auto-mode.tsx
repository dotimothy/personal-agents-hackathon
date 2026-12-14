import { useState, useRef, useCallback, useEffect, useId } from "react";
import {
  CalendarClock,
  Monitor,
  RotateCcw,
  ScanLine,
  ShieldCheck,
} from "lucide-react";
import {
  money,
  request,
  type AutoModeState,
  type Dashboard,
  type Mission,
  type ScanOverview,
} from "../lib/contracts";
import { DemoSplash } from "./demo-splash";
import "./auto-mode.css";

type Draft = {
  enabled: boolean;
  allow: boolean;
  revision: number;
  missionRevision?: number;
};
const displayTime = (value: string) => new Date(value).toLocaleString();

function SettingSwitch({
  label,
  description,
  checked,
  disabled,
  onChange,
}: {
  label: string;
  description: string;
  checked: boolean;
  disabled?: boolean;
  onChange: (checked: boolean) => void;
}) {
  const id = useId();
  return (
    <div className="setting-row">
      <div className="setting-copy">
        <label htmlFor={id}>{label}</label>
        <p id={id + "-description"}>{description}</p>
      </div>
      <div className="setting-toggle">
        <span aria-hidden="true">{checked ? "On" : "Off"}</span>
        <input
          id={id}
          type="checkbox"
          role="switch"
          aria-describedby={id + "-description"}
          checked={checked}
          disabled={disabled}
          onChange={(event) => onChange(event.target.checked)}
        />
      </div>
    </div>
  );
}

export function DemoRestart({ session, messaging, reduced, compact = false }: {
  session: string;
  messaging?: boolean;
  reduced: boolean;
  compact?: boolean;
}) {
  const [local, setLocal] = useState<boolean | null>(null);
  const [confirm, setConfirm] = useState(false);
  const [restarting, setRestarting] = useState(false);
  const [error, setError] = useState("");
  const titleId = useId();
  const trigger = useRef<HTMLButtonElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const keep = useRef<HTMLButtonElement>(null);
  const start = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    setLocal(["localhost", "127.0.0.1"].includes(window.location.hostname));
  }, []);
  useEffect(() => {
    if (!confirm) return;
    if (dialog.current && !dialog.current.open) dialog.current.showModal();
    keep.current?.focus();
  }, [confirm]);
  useEffect(() => {
    if (error) start.current?.focus();
  }, [error]);

  async function restart() {
    setRestarting(true);
    setError("");
    try {
      await request("demo/restart", {});
      const deadline = Date.now() + 45000;
      while (Date.now() < deadline) {
        await new Promise(resolve => setTimeout(resolve, 600));
        const dashboard = await request<Dashboard>("dashboard").catch(() => null);
        if (dashboard?.demo_session && dashboard.demo_session !== session) {
          window.location.replace("/?view=board");
          return;
        }
      }
      setError("Could not confirm that a fresh demo started. Check the current session before retrying.");
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "Could not restart the demo.");
    }
    setRestarting(false);
  }

  function keepSession() {
    dialog.current?.close();
    setConfirm(false);
    setError("");
    requestAnimationFrame(() => trigger.current?.focus());
  }

  if (local === null || (compact && !local)) return null;
  const confirmation = (
    <div role="group" aria-label="Confirm Demo Restart">
      <p>The current session will be archived.{messaging && " Recoup will send the intro to the linked conversation."}</p>
      <div className="settings-actions">
        <button type="button" className="quiet" ref={keep} disabled={restarting} onClick={keepSession}>Keep Session</button>
        <button type="button" className="primary" ref={start} disabled={restarting} onClick={() => void restart()}>
          {restarting ? "Restarting Demo…" : "Start Fresh Demo"}
        </button>
      </div>
      {error && <p role="alert">{error}</p>}
    </div>
  );
  const splash = restarting && <DemoSplash reduced={reduced} restarting />;

  if (compact) return (
    <>
      <button type="button" className="quiet map-demo-restart" ref={trigger} aria-label="Restart Demo"
        aria-haspopup="dialog" title="Restart Demo" onClick={() => setConfirm(true)}>
        <RotateCcw size={16} aria-hidden="true" />
        <span className="map-restart-label">Restart Demo</span>
        <span className="map-restart-short">Restart</span>
      </button>
      {confirm && <dialog className="demo-restart-dialog" ref={dialog} aria-labelledby={titleId} onCancel={(event) => {
        event.preventDefault();
        if (!restarting) keepSession();
      }}>
        <div className="modal-inner">
          <h2 id={titleId}>Restart Demo?</h2>
          {confirmation}
        </div>
      </dialog>}
      {splash}
    </>
  );
  return (
    <section className="panel settings-card demo-session-controls" aria-labelledby={titleId}>
      <div className="settings-heading">
        <RotateCcw size={19} aria-hidden="true" />
        <h2 id={titleId}>Demo Session</h2>
      </div>
      <p>{local ? "Reset chat context, demo merchants, and savings." : "Restart Demo is available in Settings on the computer hosting the demo."}</p>
      {!local && <a className="quiet" href="http://127.0.0.1:3000/?view=settings">Open Local Settings</a>}
      {local && !confirm && <button type="button" className="quiet" ref={trigger} onClick={() => setConfirm(true)}>Restart Demo</button>}
      {confirm && confirmation}
      {splash}
    </section>
  );
}

export function SettingsPage({
  gym,
  reduced,
  onMotionChange,
  photonEnabled,
  demoSession,
}: {
  gym?: Mission;
  reduced: boolean;
  onMotionChange: (reduced: boolean) => void;
  photonEnabled?: boolean;
  demoSession?: string | null;
}) {
  const [state, setState] = useState<AutoModeState | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const latest = useRef(0);
  const locked = useRef(false);
  const refresh = useCallback(async () => {
    const seq = ++latest.current;
    try {
      const current = await request<AutoModeState>("auto-mode");
      if (seq === latest.current) {
        setState(current);
        setError("");
      }
    } catch {
      if (seq === latest.current)
        setError("Could not refresh automatic permissions.");
    }
  }, []);
  useEffect(() => {
    void refresh();
    return () => {
      latest.current++;
    };
  }, [refresh]);
  useEffect(() => {
    if (!state?.enabled || busy) return;
    let active = true,
      timer: ReturnType<typeof setTimeout>;
    async function poll() {
      await refresh();
      if (active) timer = setTimeout(poll, 2000);
    }
    timer = setTimeout(poll, 2000);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [state?.enabled, busy, refresh]);
  const canGrant =
    gym?.status === "awaiting_approval" &&
    !!gym.account_id &&
    gym.terms?.fee_cents === 0;
  const scope = state?.allow_gym_cancel ? state.scope : null;
  const form = draft ?? {
    enabled: state?.enabled ?? false,
    allow: state?.allow_gym_cancel ?? false,
    revision: state?.revision ?? 0,
    missionRevision: undefined,
  };
  const stale =
    !!draft &&
    (draft.revision !== state?.revision ||
      (draft.allow &&
        !state?.allow_gym_cancel &&
        (!canGrant || draft.missionRevision !== gym?.revision)));
  const changed =
    !!state &&
    (form.enabled !== state.enabled || form.allow !== state.allow_gym_cancel);
  function change(values: Partial<Draft>) {
    setNotice("");
    setDraft({ ...form, ...values });
  }
  async function save(disable = false) {
    if (!state || locked.current || (!disable && (stale || !changed))) return;
    locked.current = true;
    setBusy(true);
    setNotice("");
    ++latest.current;
    try {
      const allow = !disable && form.enabled && form.allow;
      const result = await request<AutoModeState>(
        "auto-mode",
        {
          revision: disable ? state.revision : form.revision,
          enabled: !disable && form.enabled,
          allow_gym_cancel: allow,
          ...(allow && !state.allow_gym_cancel
            ? { mission_revision: form.missionRevision }
            : {}),
        },
        "PUT",
      );
      setState(result);
      setDraft(null);
      setError("");
      setNotice(
        result.enabled ? "Permissions saved." : "Auto Mode is disabled.",
      );
    } catch (e) {
      setDraft(null);
      await refresh();
      setNotice(
        e instanceof Error
          ? e.message
          : "Unable to update permissions. Review the latest settings.",
      );
    } finally {
      locked.current = false;
      setBusy(false);
    }
  }
  const price = scope?.monthly_price_cents ?? gym?.terms?.monthly_price_cents;
  const fee = scope?.max_fee_cents ?? gym?.terms?.fee_cents;
  return (
    <>
      {demoSession && <DemoRestart session={demoSession} messaging={photonEnabled} reduced={reduced} />}
      <div className="settings-grid">
        <section
          className="panel settings-card auto-permissions"
          aria-labelledby="settings-automation"
        >
          <div className="settings-heading">
            <ScanLine size={19} aria-hidden="true" />
            <h2 id="settings-automation">Automation</h2>
            {state && (
              <span
                className="settings-status"
                data-on={state.enabled}
                data-testid="auto-status"
              >
                {state.enabled ? "Auto Mode On" : "Auto Mode Off"}
              </span>
            )}
          </div>
          {error && (
            <p className="notice" role="alert">
              {error} <button onClick={() => void refresh()}>Retry</button>
            </p>
          )}
          {!state && !error && (
            <p role="status">Loading automation settings…</p>
          )}
          {state && (
            <>
              <SettingSwitch
                label="Automatic Scans"
                description="Check for recurring charges and better offers every five minutes."
                checked={form.enabled}
                disabled={busy || (!state.enabled && (stale || !!error))}
                onChange={(checked) => {
                  if (!checked && state.enabled) {
                    void save(true);
                    return;
                  }
                  change({
                    enabled: checked,
                    allow: checked && form.allow,
                  });
                }}
              />
              <div className="settings-permission">
                <h3>Action Permissions</h3>
                <SettingSwitch
                  label="Fee-Free Gym Cancellation"
                  description={`Allow cancellation after ${scope?.min_unused_days ?? 60} documented days without a visit, with a ${money(0)} fee.`}
                  checked={form.allow}
                  disabled={
                    busy || stale || !form.enabled || (!canGrant && !form.allow)
                  }
                  onChange={(checked) =>
                    change({
                      allow: checked,
                      missionRevision: checked ? gym?.revision : undefined,
                    })
                  }
                />
                {form.enabled && (canGrant || scope) && <dl className="settings-facts">
                  <div>
                    <dt>Merchant</dt>
                    <dd>
                      {scope?.merchant ?? gym?.merchant ?? "Demo Fitness"}
                    </dd>
                  </div>
                  <div>
                    <dt>Account</dt>
                    <dd>
                      {scope?.account ?? gym?.account_id ?? "Awaiting Account"}
                    </dd>
                  </div>
                  <div>
                    <dt>Monthly Charge</dt>
                    <dd>
                      {price === undefined ? "Awaiting Terms" : money(price)}
                    </dd>
                  </div>
                  <div>
                    <dt>Cancellation Fee</dt>
                    <dd>{fee === undefined ? "Awaiting Terms" : money(fee)}</dd>
                  </div>
                  <div>
                    <dt>Effective Date</dt>
                    <dd>
                      {scope?.effective_date ??
                        gym?.terms?.effective_date ??
                        "Awaiting Terms"}
                    </dd>
                  </div>
                  <div>
                    <dt>Permission Expires</dt>
                    <dd>
                      {scope
                        ? displayTime(scope.expires_at)
                        : "24 Hours After Grant"}
                    </dd>
                  </div>
                </dl>}
                {!form.enabled ? (
                  <p className="settings-hint">
                    Turn on Automatic Scans to grant this permission.
                  </p>
                ) : !canGrant && !scope ? (
                  <p className="settings-hint">
                    This permission becomes available when the gym mission has
                    fee-free terms ready for approval.
                  </p>
                ) : null}
              </div>
              {state.enabled && (
                <p className="settings-hint">
                  Turning off scans also revokes permission for pending cancellations.
                </p>
              )}
              {stale && (
                <p className="notice" role="alert">
                  Permissions or membership terms changed.{" "}
                  <button
                    onClick={() => {
                      setDraft(null);
                      setNotice("");
                    }}
                  >
                    Review Current Terms
                  </button>
                </p>
              )}
              <div className="settings-actions">
                <p role="status">
                  {notice || (changed ? "Unsaved changes" : "")}
                </p>
                <button
                  className="primary"
                  disabled={busy || !changed || stale || !!error}
                  onClick={() => void save()}
                >
                  {busy ? "Saving…" : "Save Permissions"}
                </button>
              </div>
            </>
          )}
        </section>
        <div className="settings-sidebar">
          <section
            className="panel settings-card"
            aria-labelledby="settings-appearance"
          >
            <div className="settings-heading">
              <Monitor size={19} aria-hidden="true" />
              <h2 id="settings-appearance">Appearance</h2>
            </div>
            <SettingSwitch
              label="Reduce Motion"
              description="Limit board and mascot animations on this device."
              checked={reduced}
              onChange={onMotionChange}
            />
          </section>
          <section
            className="panel settings-card"
            aria-labelledby="settings-environment"
          >
            <div className="settings-heading">
              <ShieldCheck size={19} aria-hidden="true" />
              <h2 id="settings-environment">Demo Environment</h2>
            </div>
            <dl className="settings-facts environment-facts">
              <div>
                <dt>Messaging</dt>
                <dd>
                  {photonEnabled === undefined
                    ? "Loading…"
                    : photonEnabled
                      ? "Photon And Web Chat"
                      : "Local Web Chat"}
                </dd>
              </div>
              <div>
                <dt>Email</dt>
                <dd>Local Mail Simulator</dd>
              </div>
              <div>
                <dt>Merchants And Transactions</dt>
                <dd>Demo Sandbox</dd>
              </div>
            </dl>
          </section>
        </div>
      </div>
    </>
  );
}

export function ScanResults({ overview, openSettings }: {
  overview: ScanOverview | undefined;
  openSettings: () => void;
}) {
  const [state, setState] = useState<AutoModeState | null>(null);
  const [error, setError] = useState(false);
  const lastScan = overview?.last_scan_at;
  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    async function refresh() {
      try {
        const current = await request<AutoModeState>("auto-mode");
        if (active) {
          setState(current);
          setError(false);
        }
      } catch {
        if (active) setError(true);
      }
      if (active) timer = setTimeout(() => void refresh(), document.hidden ? 10000 : 2500);
    }
    void refresh();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [lastScan, overview?.enabled]);
  const subscriptions = overview?.subscriptions ?? [];
  const used = state?.usage?.as_of ? state.usage : null;
  const empty = !state?.last_scan_at && !subscriptions.length && !used && !state?.deals.length;
  return (
    <section className="panel auto-results" aria-labelledby="mission-scan-results">
      <div className="section-heading">
        <h2 id="mission-scan-results">Scan Results</h2>
        <button type="button" className="quiet" onClick={openSettings}>Scan Settings</button>
      </div>
      {error && <p role="status">Scan results are temporarily unavailable. Retrying…</p>}
      {!state && !error && <p role="status">Loading scan results…</p>}
      {state && <>
        <div className="scan-schedule">
          <CalendarClock size={18} aria-hidden="true" />
          <dl>
            <div>
              <dt>Last Scan</dt>
              <dd>
                {state.last_scan_at
                  ? displayTime(state.last_scan_at)
                  : "Awaiting First Scan"}
              </dd>
            </div>
            <div>
              <dt>Next Scan</dt>
              <dd>
                {state.enabled
                  ? state.next_scan_at
                    ? displayTime(state.next_scan_at)
                    : "Pending"
                  : "Disabled"}
              </dd>
            </div>
          </dl>
        </div>
        {empty ? <p className="scan-empty">Start a scan to see recurring payments, membership usage, and plan offers.</p> : <div className="scan-results-grid">
          <div>
            <h3>Recurring Payments</h3>
            {subscriptions.length ? (
              <dl className="terms">
                {subscriptions.map((s) => (
                  <div key={s.account_id + ":" + s.merchant}>
                    <dt>{s.merchant}</dt>
                    <dd>{money(s.monthly_cents)}/month</dd>
                  </div>
                ))}
              </dl>
            ) : (
              <p>
                {state.last_scan_at
                  ? "No matching monthly payments."
                  : "Awaiting first transaction scan."}
              </p>
            )}
          </div>
          <div>
            <h3>Membership Usage</h3>
            <div data-testid="usage-evidence">
              {used ? (
                <>
                  <p>{used.evidence}</p>
                  <p>
                    {used.unused_days ?? "Unknown"} days since the last visit.
                    The inactivity threshold is {used.threshold_days} days.
                  </p>
                  <small>Evidence As Of {used.as_of}</small>
                </>
              ) : (
                <p>The first scan checks the demo attendance record.</p>
              )}
            </div>
          </div>
          <div>
            <h3>Plan Offers</h3>
            <div data-testid="plan-deals">
              {state.deals.length ? (
                state.deals.map((deal) => (
                  <article key={deal.merchant + deal.title}>
                    <b>{deal.merchant}</b>
                    <dl className="terms">
                      <div>
                        <dt>Current Monthly Price</dt>
                        <dd>{money(deal.current_monthly_cents)}</dd>
                      </div>
                      <div>
                        <dt>Offered Monthly Price</dt>
                        <dd>{money(deal.offer_monthly_cents)}</dd>
                      </div>
                      <div className="scan-offer-savings">
                        <dt>Potential Annual Savings</dt>
                        <dd>{money(deal.estimated_annual_savings_cents)}</dd>
                      </div>
                    </dl>
                    <p>{deal.evidence}</p>
                  </article>
                ))
              ) : (
                <p>
                  {state.last_scan_at
                    ? "The last scan found no matching offers."
                    : "Plan offers will appear after the first scan."}
                </p>
              )}
            </div>
          </div>
        </div>}
      </>}
    </section>
  );
}
