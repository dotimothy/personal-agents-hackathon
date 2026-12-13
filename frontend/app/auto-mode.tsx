import { useState, useRef, useCallback, useEffect } from "react";
import { CalendarClock, ClipboardCheck, Eye, ScanLine } from "lucide-react";
import {
  money,
  titleCase,
  request,
  type AutoModeState,
  type Mission,
  type ScanOverview,
} from "../lib/contracts";
import "./auto-mode.css";

type Draft = {
  enabled: boolean;
  allow: boolean;
  revision: number;
  missionRevision?: number;
};
const displayTime = (value: string) => new Date(value).toLocaleString();

export function AutoMode({ gym, subscriptions }: { gym?: Mission; subscriptions: ScanOverview["subscriptions"] }) {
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
  if (!state)
    return (
      <section className="panel">
        <p role="status">{error || "Loading Auto Mode…"}</p>
        {error && (
          <button className="quiet" onClick={() => void refresh()}>
            Retry
          </button>
        )}
      </section>
    );
  const used = state.usage?.as_of ? state.usage : null;
  const price = scope?.monthly_price_cents ?? gym?.terms?.monthly_price_cents;
  const fee = scope?.max_fee_cents ?? gym?.terms?.fee_cents;
  return (
    <div className="auto-page">
      <div className="auto-heading">
        <ScanLine aria-hidden="true" />
        <div>
          <h2>Auto Mode</h2>
          <p>
            Scan demo transactions every five minutes for recurring charges and better deals. New findings appear in chat and on the board. A linked Photon conversation also receives alerts.
          </p>
        </div>
        <strong data-testid="auto-status">
          {state.enabled ? "On" : "Off"}
        </strong>
      </div>
      {error && (
        <p className="notice" role="alert">
          {error} <button onClick={() => void refresh()}>Retry</button>
        </p>
      )}
      {notice && (
        <p className="notice" role="status">
          {notice}
        </p>
      )}
      <div className="auto-columns">
        <section className="panel auto-permissions">
          <div className="section-heading">
            <h2>Permissions</h2>
            <ClipboardCheck size={19} />
          </div>
          <label className="auto-check">
            <input
              type="checkbox"
              disabled={busy || stale}
              checked={form.enabled}
              onChange={(e) =>
                change({
                  enabled: e.target.checked,
                  allow: e.target.checked && form.allow,
                })
              }
            />
            Enable Automatic Scans
          </label>
          <label className="auto-check">
            <input
              type="checkbox"
              disabled={
                busy || stale || !form.enabled || (!canGrant && !form.allow)
              }
              checked={form.allow}
              onChange={(e) =>
                change({
                  allow: e.target.checked,
                  missionRevision: e.target.checked ? gym?.revision : undefined,
                })
              }
            />
            Allow Fee-Free Gym Cancellation
          </label>
          <p>
            This permission lets Recoup cancel the listed demo membership after
            at least {scope?.min_unused_days ?? 60} documented days without a
            visit. The maximum authorized fee is {money(0)}.
          </p>
          <dl className="terms">
            <div>
              <dt>Merchant</dt>
              <dd>{scope?.merchant ?? gym?.merchant ?? "Demo Fitness"}</dd>
            </div>
            <div>
              <dt>Account</dt>
              <dd>{scope?.account ?? gym?.account_id ?? "Awaiting Account"}</dd>
            </div>
            <div>
              <dt>Monthly Charge</dt>
              <dd>{price === undefined ? "Awaiting Terms" : money(price)}</dd>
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
                {scope ? displayTime(scope.expires_at) : "24 Hours After Grant"}
              </dd>
            </div>
          </dl>
          {!canGrant && !scope && (
            <p>
              Cancellation permission becomes available when the gym mission has
              fee-free terms ready for approval.
            </p>
          )}
          {state.enabled && (
            <p>
              Disabling stops future scans and revokes permission for
              cancellation requests that have yet to be submitted.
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
          <div className="action-row">
            <button
              className="primary"
              disabled={busy || !changed || stale || !!error}
              onClick={() => void save()}
            >
              Save Permissions
            </button>
            {state.enabled && (
              <button
                className="quiet"
                disabled={busy}
                onClick={() => void save(true)}
              >
                Disable Auto Mode
              </button>
            )}
          </div>
        </section>
        <section className="panel auto-results">
          <div className="section-heading">
            <h2>Scan Results</h2>
            <Eye size={19} />
          </div>
          <div className="scan-schedule">
            <CalendarClock size={18} />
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
          <h3>Recurring Payments</h3>
          {subscriptions.length ? (
            <dl className="terms">{subscriptions.map(s => (
              <div key={s.account_id + ":" + s.merchant}>
                <dt>{s.merchant}</dt><dd>{money(s.monthly_cents)}/month</dd>
              </div>
            ))}</dl>
          ) : <p>{state.last_scan_at ? "No matching monthly payments." : "Awaiting first transaction scan."}</p>}
          <h3>Membership Usage</h3>
          <div data-testid="usage-evidence">
            {used ? (
              <>
                <p>{used.evidence}</p>
                <p>
                  {used.unused_days ?? "Unknown"} days since the last visit. The
                  inactivity threshold is {used.threshold_days} days.
                </p>
                <small>Evidence As Of {used.as_of}</small>
              </>
            ) : (
              <p>The first scan checks the demo attendance record.</p>
            )}
          </div>
          <h3>Plan Offers</h3>
          <div data-testid="plan-deals">
            {state.deals.length ? (
              state.deals.map((deal) => (
                <article key={deal.merchant + deal.title}>
                  <b>{titleCase(deal.title)}</b>
                  <small>{deal.merchant}</small>
                  <dl className="terms">
                    <div>
                      <dt>Current Monthly Price</dt>
                      <dd>{money(deal.current_monthly_cents)}</dd>
                    </div>
                    <div>
                      <dt>Offered Monthly Price</dt>
                      <dd>{money(deal.offer_monthly_cents)}</dd>
                    </div>
                    <div>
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
        </section>
      </div>
    </div>
  );
}
