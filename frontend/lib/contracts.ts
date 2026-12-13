export interface Mission {
  id: string;
  title: string;
  merchant: string;
  mission_type: string;
  status: string;
  progress: number;
  currency: string;
  estimated_annual_savings_cents: number;
  current_action: string;
  animation: string;
  revision: number;
  terms: {
    fee_cents: number;
    effective_date: string;
    monthly_price_cents: number;
  } | null;
  error: string | null;
}
export interface Dashboard {
  photon_enabled?: boolean;
  rewards_earned_cents?: number;
  additional_rewards_earned_cents?: number;
  verified_recovery_cents: number;
  estimated_annual_savings_cents: number;
  pending_opportunities: number;
  missions: Mission[];
}
export interface Message {
  id: number;
  role: string;
  content: string;
}
export interface Evidence {
  source: string;
  observed_state: unknown;
  confirmation_reference?: string;
}
export async function request<T>(
  path: string,
  payload?: unknown,
  method: "POST" | "PATCH" | "DELETE" = "POST",
): Promise<T> {
  const response = await fetch("/api/" + path, {
    cache: "no-store",
    ...(payload !== undefined
      ? {
          method,
          headers: {
            "Content-Type": "application/json",
            "X-Recoup-Client": "dashboard",
          },
          body: JSON.stringify(payload),
        }
      : {}),
  });
  if (!response.ok) {
    const problem = await response.json().catch(() => null);
    throw new Error(
      typeof problem?.detail === "string"
        ? problem.detail
        : "Could not reach Recoup. Check your connection and try again.",
    );
  }
  return response.json();
}
export const money = (cents: number) =>
  new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(
    cents / 100,
  );
export const label = (value: string) =>
  value.replace(/[._-]/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

export interface CardProduct {
  id: string;
  name: string;
  base_rate_bps: number;
  as_of: string;
}
export interface WalletCard {
  id: string;
  product_id: string;
  alias: string;
  is_default: boolean;
  base_rate_bps: number;
  as_of: string;
}
export interface CardQuote {
  id: string;
  amount_cents: number;
  currency: string;
  category?: string;
  created_at?: string;
  conditional: boolean;
  excluded_cards?: { card_id: string; reason: string }[];
  as_of: string;
  best_card_id: string;
  default_card_id: string;
  incremental_reward_cents: number;
  simulation: boolean;
  ranked_cards: {
    card_id: string;
    alias: string;
    gross_reward_cents: number;
    fees_cents: number;
    interest_cents: number;
    net_reward_cents: number;
    assumptions: string[];
  }[];
}

export interface MailMessage {
  id: number;
  direction: string;
  sender: string;
  recipient: string;
  subject: string;
  body: string;
  created_at: string;
}

export interface Mailbox {
  provider: "local_mail";
  simulation: true;
  messages: MailMessage[];
  refund: {
    id: string;
    status: "awaiting_approval" | "awaiting_merchant" | "merchant_promised";
    revision: number;
    merchant: string;
    receipt_reference: string;
    destination: string;
    currency: "USD";
    purchase_price_cents: number;
    eligible_price_cents: number;
    max_fee_cents: number;
    potential_recovery_cents: number;
    verified_recovery_cents: number;
  };
}
