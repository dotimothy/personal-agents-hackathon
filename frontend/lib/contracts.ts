export interface Mission {
  updated_at: string;
  account_id: string | null;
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
export interface ScanOverview {
  enabled: boolean;
  last_scan_at: string | null;
  smol: string;
  notte: string;
  photon: string;
  traceroot: string;
  subscriptions: { merchant: string; account_id: string; monthly_cents: number }[];
  latest_notice: string | null;
}
export type Sponsor = "Photon" | "OpenAI" | "smol Machines" | "Notte" | "TraceRoot";
export interface SavingsStep {
  sponsor: Sponsor;
  status: "used" | "local" | "running" | "skipped" | "retry";
  detail: string;
  updated_at: string;
}
export interface SavingsRun {
  id: number;
  channel: "web" | "photon";
  started_at: string;
  finished_at: string | null;
  savings_cents: number | null;
  steps: SavingsStep[];
  timeline?: Omit<SavingsStep, "detail">[];
}
export type DemoInvitation = "pending" | "sending" | "accepted" | "paused" | "unavailable";
export interface BrowserSession { id: number; provider: string; active: boolean; frames: {id:number; stamp:string}[] }
export interface BrowserFrame { id: number; provider: string; stage: string; created_at: string }
export interface FreeTrial {
  source_id: string; merchant: string; ends_on: string; monthly_cents: number;
  state: "active" | "verifying" | "paused" | "cancelled"; receipt: string | null;
}
export interface Transaction {
  source_id: string; posted_on: string; merchant: string; amount_cents: number; currency: string;
  example_vendor: { name: string; url: string } | null;
}
export interface TransactionWork {
  source_id: string;
  label: string;
  state: "working" | "waiting";
}
export interface TransactionActivity {
  overview: string | null;
  items: TransactionWork[];
}
export interface BoardRequest {
  id: number; platform: string; content: string; received_at: string;
  state: "received" | "routing" | "processed"; workflow: "savings" | "move" | "gym" | null;
  workflow_id?: number | null;
}
export interface ProviderOperation {
  sponsor: Sponsor; provider: string; title: string; detail: string; stamp: string;
  duration_ms: number | null; previous_ms: number | null; traced: boolean;
  ledger: { merchant: string; posted_on: string; currency: string; amount_cents: number; result: string }[] | null;
}
export interface RequestDetail {
  includes_gym: boolean; gym_annual_cents: number | null;
  delivery: string | null;
  photon_inbound_verified: boolean;
  id: number; reply: string | null; operations: ProviderOperation[];
  savings: SavingsRun | null; move: import("./move-state").MovePlan | null;
}
export interface Dashboard {
  concert_state?: "booked" | "requested" | "verifying" | "cancelled" | "paused";
  board_requests?: BoardRequest[];
  transaction_activity: TransactionActivity;
  move_plan: import("./move-state").MovePlan | null;
  free_trials?: FreeTrial[];
  browser_session?: BrowserSession | null;
  cancellation_frames: BrowserFrame[];
  demo_session?: string | null;
  demo_auto_approve?: boolean;
  demo_invitation: DemoInvitation | null;
  savings_run: SavingsRun | null;
  last_chat_provider?: "openai" | "local" | null;
  auto_scan: ScanOverview;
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
  method: "POST" | "PATCH" | "DELETE" | "PUT" = "POST",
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
  if (response.status === 204 || response.status === 202) return undefined as T;
  return response.json();
}
export const money = (cents: number) =>
  new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(
    cents / 100,
  );
// Use only for Recoup-authored copy. Keep apostrophes inside words and preserve brand capitals.
export const titleCase = (text: string) =>
  text.replace(/[\p{L}\p{N}]+(?:['’][\p{L}\p{N}]+)*/gu, word =>
    /\p{Lu}/u.test(word) ? word : word.charAt(0).toUpperCase() + word.slice(1),
  );
export const label = (value: string) => titleCase(value.replace(/[._-]/g, " "));

export interface CardProduct {
  id: string;
  name: string;
  base_rate_bps: number;
  category_rates_bps: Record<string, number>;
  as_of: string;
}
export interface WalletCard {
  id: string;
  product_id: string;
  alias: string;
  is_default: boolean;
  base_rate_bps: number;
  category_rates_bps: Record<string, number>;
  as_of: string;
}
export interface CardQuote {
  id: string;
  amount_cents: number;
  currency: string;
  category?: string | null;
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
    rate_breakdown?: {
      base_rate_bps: number;
      category_rate_bps: number;
      category_spend_cents: number;
    };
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

export interface AutoModeState {
  enabled: boolean;
  allow_gym_cancel: boolean;
  revision: number;
  expires_at: string | null;
  last_scan_at: string | null;
  next_scan_at: string | null;
  status: string;
  scope: {
    user_id: string;
    mission_id: string;
    mission_revision: number;
    account: string;
    merchant: string;
    action: string;
    max_fee_cents: number;
    monthly_price_cents: number;
    effective_date: string;
    min_unused_days: number;
    expires_at: string;
  } | null;
  usage: {
    eligible: boolean;
    account_id: string;
    merchant: string;
    unused_days: number | null;
    threshold_days: number;
    as_of: string;
    evidence: string;
  } | null;
  deals: {
    merchant: string;
    title: string;
    current_monthly_cents: number;
    offer_monthly_cents: number;
    estimated_annual_savings_cents: number;
    evidence: string;
  }[];
}
