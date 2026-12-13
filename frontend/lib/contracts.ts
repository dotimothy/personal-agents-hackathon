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
  verified_recovery_cents: number;
  estimated_annual_savings_cents: number;
  pending_opportunities: number;
  missions: Mission[];
}
export interface Message {
  id: string;
  role: string;
  content: string;
}
export interface Evidence {
  source: string;
  observed_state: unknown;
  confirmation_reference?: string;
}
export async function request<T>(path: string, payload?: unknown): Promise<T> {
  const response = await fetch("/api/" + path, {
    cache: "no-store",
    ...(payload !== undefined
      ? {
          method: "POST",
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
