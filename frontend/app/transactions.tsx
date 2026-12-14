import { useRef, useState } from "react";
import { ArrowDown, ArrowUpRight } from "lucide-react";
import type {
  Transaction,
  FreeTrial,
  TransactionActivity,
  TransactionWork,
} from "../lib/contracts";

export function Transactions({
  rows,
  trials,
  activity,
  error,
  reviewMembership,
}: {
  rows: Transaction[] | null;
  trials: FreeTrial[];
  activity?: TransactionActivity;
  error: string;
  reviewMembership: () => void;
}) {
  const [showAll, setShowAll] = useState(false);
  const visibleRows = showAll ? rows : rows && [...rows].sort((a, b) =>
    b.amount_cents - a.amount_cents || b.posted_on.localeCompare(a.posted_on) || b.source_id.localeCompare(a.source_id)
  ).slice(0, 10);
  const table = useRef<HTMLTableSectionElement>(null);
  const workById = new Map<string, TransactionWork[]>();
  for (const work of activity?.items ?? []) {
    const items = workById.get(work.source_id) ?? [];
    items.push(work);
    workById.set(work.source_id, items);
  }
  const tracked =
    rows?.filter(({ source_id }) => workById.has(source_id)).length ?? 0;
  const overview = activity?.overview;

  function jumpToActivity() {
    setShowAll(true);
    requestAnimationFrame(focusActivity);
  }

  function focusActivity() {
    const working = table.current?.querySelector<HTMLTableRowElement>(
      '[data-transaction-work="working"]',
    );
    const firstTracked = table.current?.querySelector<HTMLTableRowElement>(
      "[data-transaction-work]",
    );
    (working ?? firstTracked)?.focus();
  }

  return (
    <section className="panel ledger" aria-labelledby="transaction-heading">
      <h2 id="transaction-heading">Demo Transactions</h2>
      <p className="vendor-note">
        {showAll ? "All posted transactions." : "Largest charges first (up to 10)."} Select a charge to open its receipt.
      </p>
      {rows && rows.length > 10 && <button className="quiet" onClick={() => setShowAll(!showAll)}>
        {showAll ? "Show Top 10" : "Show All Transactions"}
      </button>}
      <div className="ledger-activity">
        <p role="status">
          {overview && <strong>{overview}</strong>}
          {tracked > 0 && (
            <span>
              {tracked} {tracked === 1 ? "transaction" : "transactions"} with
              activity
            </span>
          )}
        </p>
        {!!tracked && !error && (
          <button className="quiet" onClick={jumpToActivity}>
            <ArrowDown size={15} aria-hidden="true" /> Jump To Activity
          </button>
        )}
      </div>
      {error ? (
        <p role="alert">{error}</p>
      ) : rows === null ? (
        <p>Loading transactions…</p>
      ) : rows.length ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Posted On</th>
                <th scope="col">Merchant</th>
                <th scope="col">Amount</th>
              </tr>
            </thead>
            <tbody ref={table}>
              {visibleRows?.map((transaction) => {
                const trial = trials.find(t => t.source_id === transaction.source_id);
                const work = workById.get(transaction.source_id) ?? [];
                const state = work.some((item) => item.state === "working")
                  ? "working"
                  : "waiting";
                return (
                  <tr
                    key={transaction.source_id}
                    data-transaction-work={work.length ? state : undefined}
                    tabIndex={work.length ? -1 : undefined}
                  >
                    <td>{transaction.posted_on}</td>
                    <td>
                      <a href={`/transactions/${encodeURIComponent(transaction.source_id)}`}
                        aria-label={`View ${transaction.merchant} Receipt For ${transaction.posted_on}`}>
                        {transaction.merchant}
                      </a>
                      {trial && <div className="trial-terms"><b>Free Trial · {trial.state === "cancelled" ? "Cancellation Confirmed"
                        : trial.state === "verifying" ? "Verifying Cancellation" : trial.state === "paused" ? "Needs Review" : "Active"}</b>
                        <small>Renewal {trial.ends_on} · ${(trial.monthly_cents / 100).toFixed(2)}/month</small>
                      </div>}
                      {work.length > 0 && (
                        <div className="ledger-work-labels">
                          {work.map((item) => (
                            <span
                              key={item.label}
                              className="ledger-work-label"
                              data-state={item.state}
                            >
                              <span
                                className="ledger-work-dot"
                                aria-hidden="true"
                              />
                              {item.label}
                            </span>
                          ))}
                        </div>
                      )}
                      {transaction.example_vendor && (
                        <div>
                          <a
                            className="vendor-link"
                            href={transaction.example_vendor.url}
                            target="_blank"
                            rel="noopener noreferrer"
                          >
                            {transaction.example_vendor.name}
                            <ArrowUpRight size={13} aria-hidden="true" />
                          </a>
                        </div>
                      )}
                      {transaction.merchant === "Demo Fitness" && (
                        <button className="quiet" onClick={reviewMembership}>
                          Review Membership
                        </button>
                      )}
                    </td>
                    <td>
                      {new Intl.NumberFormat("en-US", {
                        style: "currency",
                        currency: transaction.currency,
                      }).format(transaction.amount_cents / 100)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <p>No demo transactions have been recorded.</p>
      )}
    </section>
  );
}
