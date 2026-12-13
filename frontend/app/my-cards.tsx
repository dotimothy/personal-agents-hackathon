import { useEffect, useState } from "react";
import { ArrowLeft, Gift, CreditCard, Pencil, Plus, Trash2 } from "lucide-react";
import {
  label,
  money,
  request,
  type CardProduct,
  type CardQuote,
  type WalletCard,
} from "../lib/contracts";
import "./wallet.css";

const percent = (bps: number) => `${bps / 100}%`;

function QuoteResult({ quote }: { quote: CardQuote }) {
  const best = quote.ranked_cards.find((c) => c.card_id === quote.best_card_id);
  const baseline = quote.ranked_cards.find(
    (c) => c.card_id === quote.default_card_id,
  );
  return (
    <div className="quote-result" data-testid="reward-ranking">
      <div className="quote-highlight">
        <div>
          <small>Recommended Card</small>
          <h3>{best?.alias}</h3>
        </div>
        <div>
          <small>Potential Extra Rewards</small>
          <strong data-testid="incremental-reward">
            {money(quote.incremental_reward_cents)}
          </strong>
        </div>
      </div>
      <p className="wallet-note">
        Estimate for {money(quote.amount_cents)} · {quote.category ? label(quote.category) : "Unknown Category"}, compared
        with {baseline?.alias ?? "your default card"}. Fictional rates as of{" "}
        {quote.as_of}.
      </p>
      {quote.conditional && (
        <p className="notice">
          This comparison depends on unconfirmed terms. Expand each card to
          review the assumptions.
        </p>
      )}
      {quote.excluded_cards?.map((c) => (
        <p key={c.card_id} className="wallet-note">
          {c.reason}
        </p>
      ))}
      <ol className="ranked-cards">
        {quote.ranked_cards.map((c) => (
          <li key={c.card_id}>
            <details>
              <summary>
                <span>
                  {c.alias}
                  {c.card_id === quote.default_card_id && (
                    <small> · Default Card</small>
                  )}
                </span>
                <b>{money(c.net_reward_cents)}</b>
              </summary>
              {c.rate_breakdown && (
                <p className="wallet-note">
                  {c.rate_breakdown.category_spend_cents > 0 && (
                    <>{percent(c.rate_breakdown.category_rate_bps)} on {money(c.rate_breakdown.category_spend_cents)} in {quote.category}. </>
                  )}
                  {quote.amount_cents > c.rate_breakdown.category_spend_cents && (
                    <>{percent(c.rate_breakdown.base_rate_bps)} base cash back on {money(quote.amount_cents - c.rate_breakdown.category_spend_cents)}.</>
                  )}
                </p>
              )}
              <dl className="terms">
                <div>
                  <dt>Gross Reward</dt>
                  <dd>{money(c.gross_reward_cents)}</dd>
                </div>
                <div>
                  <dt>Fees</dt>
                  <dd>{money(c.fees_cents)}</dd>
                </div>
                <div>
                  <dt>Incremental Interest</dt>
                  <dd>{money(c.interest_cents)}</dd>
                </div>
              </dl>
              {c.assumptions.map((a) => (
                <p className="wallet-note" key={a}>
                  {a}
                </p>
              ))}
            </details>
          </li>
        ))}
      </ol>
    </div>
  );
}

type Wallet = {
  cards: WalletCard[];
  products: CardProduct[];
  history: CardQuote[];
};
async function readWallet(): Promise<Wallet> {
  const [cards, products, history] = await Promise.all([
    request<WalletCard[]>("cards"),
    request<CardProduct[]>("cards/products"),
    request<CardQuote[]>("rewards/history"),
  ]);
  return { cards, products, history };
}

export function MyCards({
  onReturn,
  lastMessageId,
  earned,
  additional,
}: {
  onReturn?: () => void;
  lastMessageId?: number;
  earned?: number;
  additional?: number;
}) {
  const [wallet, setWallet] = useState<Wallet | null>(null);
  const [selectedId, setSelectedId] = useState("");
  const [amount, setAmount] = useState("1499.00");
  const [category, setCategory] = useState("electronics");
  const [editor, setEditor] = useState("");
  const [alias, setAlias] = useState("");
  const [product, setProduct] = useState("");
  const [makeDefault, setMakeDefault] = useState(false);
  const [removeId, setRemoveId] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    let stale = false;
    readWallet()
      .then((data) => {
        if (!stale) setWallet(data);
      })
      .catch((e: Error) => {
        if (!stale) setError(e.message);
      });
    return () => {
      stale = true;
    };
  }, [lastMessageId, revision]);
  const cards = wallet?.cards ?? [];
  const products = wallet?.products ?? [];

  const quote =
    wallet?.history.find((q) => q.id === selectedId);
  function edit(card?: WalletCard) {
    setRemoveId("");
    setError("");
    setEditor(card?.id ?? "new");
    setProduct(card?.product_id ?? products[0]?.id ?? "");
    setAlias(card?.alias ?? products[0]?.name ?? "");
    setMakeDefault(card?.is_default ?? !cards.length);
  }
  async function save(action: () => Promise<unknown>) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await action();
      setEditor("");
      setRemoveId("");
      setRevision((r) => r + 1);
    } catch (e) {
      setError(e instanceof Error ? e.message : "The request failed.");
    } finally {
      setBusy(false);
    }
  }
  async function compare() {
    const match = /^(\d{1,9})(?:\.(\d{1,2}))?$/.exec(amount.trim());
    if (!match) {
      setError("Enter a positive dollar amount with up to two decimal places.");
      return;
    }
    const cents =
      Number(match[1]) * 100 + Number((match[2] ?? "").padEnd(2, "0"));
    if (!cents) {
      setError("Enter a purchase amount greater than zero.");
      return;
    }
    await save(async () => {
      const next = await request<CardQuote>("rewards/recommend", {
        amount_cents: cents,
        currency: "USD",
        ...(category ? { category } : {}),
      });
      setSelectedId(next.id);
      setWallet((prev) =>
        prev
          ? {
              ...prev,
              history: [next, ...prev.history.filter((q) => q.id !== next.id)],
            }
          : prev,
      );
    });
  }
  const editorForm = (
    <form
      className="card-editor"
      onSubmit={(e) => {
        e.preventDefault();
        if (!alias.trim()) return;
        void save(() =>
          editor === "new"
            ? request("cards", {
                product_id: product,
                alias: alias.trim(),
                is_default: makeDefault,
              })
            : request(
                "cards/" + editor,
                {
                  alias: alias.trim(),
                  ...(makeDefault ? { is_default: true } : {}),
                },
                "PATCH",
              ),
        );
      }}
    >
      {editor === "new" && (
        <label>
          Card Product
          <select
            value={product}
            onChange={(e) => {
              const id = e.target.value;
              setProduct(id);
              setAlias(products.find((p) => p.id === id)?.name ?? "");
            }}
          >
            {products.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
      )}
      <label>
        Card Alias
        <input
          autoFocus
          required
          maxLength={48}
          value={alias}
          onChange={(e) => setAlias(e.target.value)}
        />
      </label>
      <label className="check-default">
        <input
          type="checkbox"
          checked={makeDefault}
          disabled={
            cards.find((c) => c.id === editor)?.is_default || !cards.length
          }
          onChange={(e) => setMakeDefault(e.target.checked)}
        />
        Use As Default Card
      </label>
      <div className="action-row">
        <button className="primary" disabled={busy || !alias.trim()}>
          Save Card
        </button>
        <button type="button" className="quiet" onClick={() => setEditor("")}>
          Cancel
        </button>
      </div>
    </form>
  );
  return (
    <div className="wallet-page">
      {error && (
        <div className="notice" role="alert">
          {error}{" "}
          <button
            onClick={() => {
              setError("");
              setRevision((r) => r + 1);
            }}
          >
            Refresh
          </button>
        </div>
      )}
      {onReturn && <button className="wallet-return text-button" onClick={onReturn}><ArrowLeft size={16} />Back To Rewards Center</button>}
      <section className="wallet-hero">
        <div className="wallet-hero-mark">
          <Gift aria-hidden="true" style={{viewTransitionName:"rewards-emblem"}} />
        </div>
        <div>
          <h2>Smart Card Selection</h2>
          <p>
            Compare fictional cash-back rates for a purchase you already plan to
            make.
          </p>
        </div>
      </section>
      <div className="wallet-columns">
        <section className="panel wallet-hand">
          <div className="section-heading">
            <h2>Your Wallet</h2>
            {products.length > 0 && editor !== "new" && (
              <button className="quiet" onClick={() => edit()}>
                <Plus size={14} />
                Add Card
              </button>
            )}
          </div>
          {editor === "new" && editorForm}
          {!wallet && <p>Loading wallet…</p>}
          <ul className="wallet-list">
            {cards.map((c) => (
              <li key={c.id}>
                <div className="card-row">
                  <div className="card-art" aria-hidden="true">
                    <span />
                  </div>
                  <div className="card-info">
                    <h3>{c.alias}</h3>
                    <small>
                      {c.is_default ? "Default Card · " : ""}Rules As Of {c.as_of}
                    </small>
                  </div>
                  <button
                    aria-label={"Edit " + c.alias}
                    title={"Edit " + c.alias}
                    onClick={() => edit(c)}
                  >
                    <Pencil size={15} />
                  </button>
                  <button
                    aria-label={"Remove " + c.alias}
                    title={"Remove " + c.alias}
                    onClick={() => {
                      setRemoveId(c.id);
                      setEditor("");
                    }}
                  >
                    <Trash2 size={15} />
                  </button>
                </div>
                <dl className="cashback-rates" aria-label={`Cash Back Rates For ${c.alias}`}>
                  {Object.entries(c.category_rates_bps).map(([category, rate]) => (
                    <div key={category}><dt>{label(category)}</dt><dd>{percent(rate)}</dd></div>
                  ))}
                  <div>
                    <dt>{Object.keys(c.category_rates_bps).length ? "All Other Purchases" : "All Purchases"}</dt>
                    <dd>{percent(c.base_rate_bps)}</dd>
                  </div>
                </dl>
                {editor === c.id && editorForm}
                {removeId === c.id && (
                  <div className="card-editor">
                    <p>Remove {c.alias} from your demo wallet?</p>
                    <div className="action-row">
                      <button
                        className="primary"
                        disabled={busy}
                        onClick={() =>
                          void save(() =>
                            request("cards/" + c.id, {}, "DELETE"),
                          )
                        }
                      >
                        Confirm Removal
                      </button>
                      <button className="quiet" onClick={() => setRemoveId("")}>
                        Keep Card
                      </button>
                    </div>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </section>
        <section className="panel wallet-comparison">
          <div className="section-heading">
            <h2>Compare Your Cards</h2>
          </div>
          <form
            className="compare-form"
            onSubmit={(e) => {
              e.preventDefault();
              void compare();
            }}
          >
            <label>
              Purchase Amount (USD)
              <input
                inputMode="decimal"
                value={amount}
                maxLength={12}
                onChange={(e) => { setAmount(e.target.value); setSelectedId(""); }}
                required
              />
            </label>
            <label>
              Purchase Category
              <select
                value={category}
                onChange={(e) => { setCategory(e.target.value); setSelectedId(""); }}
              >
                <option value="">Unknown</option>
                {["electronics", "groceries", "dining", "travel", "gas", "other"].map(
                  (c) => (
                    <option key={c} value={c}>
                      {label(c)}
                    </option>
                  ),
                )}
              </select>
            </label>
            <button className="primary" disabled={busy || !cards.length}>
              Compare Cards
            </button>
          </form>
          {quote && <QuoteResult key={quote.id} quote={quote} />}
          {wallet && !cards.length && (
            <p className="wallet-note">Add a card to compare rewards.</p>
          )}
        </section>
      </div>
      <section className="panel">
        <div className="section-heading">
          <h2>Reward History</h2>
        </div>
        {typeof earned === "number" && typeof additional === "number" && (
          <dl className="posted">
            <div>
              <dt>Rewards Earned</dt>
              <dd>{money(earned)}</dd>
            </div>
            <div>
              <dt>Additional Rewards Earned</dt>
              <dd>{money(additional)}</dd>
            </div>
          </dl>
        )}
        {wallet?.history.length ? (
          <ul className="quote-history">
            {wallet.history.map((q) => (
              <li key={q.id}>
                <button
                  className={q.id === quote?.id ? "selected" : ""}
                  onClick={() => {
                    setAmount((q.amount_cents / 100).toFixed(2));
                    setCategory(q.category ?? "");
                    setSelectedId(q.id);
                  }}
                >
                  <span>
                    {
                      q.ranked_cards.find((c) => c.card_id === q.best_card_id)
                        ?.alias
                    }{" "}
                    · {money(q.amount_cents)} · {q.category ? label(q.category) : "Unknown Category"}
                  </span>
                  <small>
                    {money(q.incremental_reward_cents)} Potential Extra Rewards
                  </small>
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <p className="wallet-note">
            Your saved reward estimates appear here.
          </p>
        )}
      </section>
    </div>
  );
}
