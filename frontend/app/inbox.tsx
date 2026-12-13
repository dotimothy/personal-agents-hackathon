import { useCallback, useEffect, useRef, useState } from "react";
import {
  Inbox as InboxIcon,
  Mail,
  ReceiptText,
  RefreshCw,
  Send,
} from "lucide-react";
import { label, money, request, type Mailbox } from "../lib/contracts";
import "./inbox.css";

export function Inbox() {
  const [mailbox, setMailbox] = useState<Mailbox | null>(null);
  const [sending, setSending] = useState(false);
  const [readError, setReadError] = useState("");
  const [sendError, setSendError] = useState("");
  const latestRead = useRef(0);
  const submitLock = useRef(false);
  const refresh = useCallback(async () => {
    const id = ++latestRead.current;
    try {
      const next = await request<Mailbox>("mail");
      if (id === latestRead.current) {
        setMailbox(next);
        setReadError("");
      }
    } catch {
      if (id === latestRead.current)
        setReadError("Could not refresh the local inbox.");
    }
  }, []);
  useEffect(() => {
    void refresh();
    return () => {
      latestRead.current++;
    };
  }, [refresh]);
  const refund = mailbox?.refund;
  useEffect(() => {
    if (refund?.status !== "awaiting_merchant") return;
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      await refresh();
      if (active) timer = setTimeout(poll, 1500);
    }
    timer = setTimeout(poll, 1500);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [refund?.status, refresh]);
  async function approve() {
    if (!refund || refund.status !== "awaiting_approval" || submitLock.current)
      return;
    submitLock.current = true;
    setSending(true);
    setSendError("");
    ++latestRead.current;
    try {
      await request("mail/refund-request", { revision: refund.revision });
    } catch (e) {
      setSendError(
        e instanceof Error ? e.message : "Could not confirm the request.",
      );
    } finally {
      await refresh();
      submitLock.current = false;
      setSending(false);
    }
  }

  return (
    <section aria-label="Local Mail Simulator" className="inbox-page">
      <div className="inbox-heading">
        <div>
          <InboxIcon size={20} />
          <strong>Local Mail Simulator</strong>
        </div>
        <button
          className="quiet"
          disabled={sending}
          onClick={() => void refresh()}
        >
          <RefreshCw size={14} />
          Refresh Inbox
        </button>
      </div>
      {readError && (
        <p className="notice" role="alert">
          {readError}
        </p>
      )}
      {sendError && (
        <p className="notice" role="alert">
          {sendError}
        </p>
      )}
      {refund && mailbox ? (
        <div className="inbox-layout">
          <section className="panel mail-thread">
            <div className="section-heading">
              <h2>Mailbox Messages</h2>
              <Mail size={20} />
            </div>
            {mailbox.messages.length ? (
              <ol aria-label="Mailbox Messages">
                {mailbox.messages.map((message) => (
                  <li key={message.id}>
                    <article>
                      <div className="mail-meta">
                        <span>{label(message.direction)}</span>
                        <time dateTime={message.created_at}>
                          {new Date(message.created_at).toLocaleString()}
                        </time>
                      </div>
                      <h3>{message.subject}</h3>
                      <dl className="address">
                        <div>
                          <dt>From</dt>
                          <dd>{message.sender}</dd>
                        </div>
                        <div>
                          <dt>To</dt>
                          <dd>{message.recipient}</dd>
                        </div>
                      </dl>
                      <p>{message.body}</p>
                    </article>
                  </li>
                ))}
              </ol>
            ) : (
              <p>Your local inbox is empty.</p>
            )}
          </section>
          <section className="panel mail-request">
            <div className="section-heading">
              <h2>Price Adjustment</h2>
              <ReceiptText size={20} />
            </div>
            <span className="status" data-testid="refund-status" role="status">
              {label(refund.status)}
            </span>
            <div className="mail-amounts">
              <div>
                <small>Potential Recovery</small>
                <strong>{money(refund.potential_recovery_cents)}</strong>
              </div>
              <div>
                <small>Verified Recovery</small>
                <strong>{money(refund.verified_recovery_cents)}</strong>
              </div>
            </div>
            <dl className="terms">
              <div>
                <dt>Merchant</dt>
                <dd>{refund.merchant}</dd>
              </div>
              <div>
                <dt>Recipient</dt>
                <dd>{refund.destination}</dd>
              </div>
              <div>
                <dt>Receipt Reference</dt>
                <dd>{refund.receipt_reference}</dd>
              </div>
              <div>
                <dt>Purchase Price</dt>
                <dd>{money(refund.purchase_price_cents)}</dd>
              </div>
              <div>
                <dt>Eligible Price</dt>
                <dd>{money(refund.eligible_price_cents)}</dd>
              </div>
              <div>
                <dt>Maximum Fee</dt>
                <dd>{money(refund.max_fee_cents)}</dd>
              </div>
            </dl>
            {refund.status === "awaiting_approval" && (
              <>
                <p>
                  Authorize Recoup to email this merchant through the local
                  simulator and request the{" "}
                  {money(refund.potential_recovery_cents)} adjustment for this
                  receipt.
                </p>
                <button
                  className="primary"
                  disabled={sending || !!readError}
                  onClick={() => void approve()}
                >
                  <Send size={15} />
                  {sending ? "Sending Request…" : "Approve And Send Request"}
                </button>
              </>
            )}
            {refund.status === "awaiting_merchant" && (
              <p role="status">
                Request sent through local mail. Waiting for the merchant’s
                reply.
              </p>
            )}
            {refund.status === "merchant_promised" && (
              <p role="status">
                The simulated merchant promised the adjustment. Settlement is
                pending.
              </p>
            )}
          </section>
        </div>
      ) : (
        !readError && <p role="status">Loading simulated mail…</p>
      )}
    </section>
  );
}
