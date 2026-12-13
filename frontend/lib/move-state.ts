export interface MovePlan {
  estimated_old_monthly_avoided_cents?: number | null;
  plan_number?: number | null;
  channel?: "photon" | "web";
  timeline?: {status: keyof typeof moveStages; updated_at: string}[];
  city: string | null; date: string; updated_at: string; checked: number; executor: string | null;
  status: keyof typeof moveStages;
  services: { merchant: string; account: string; kind: "internet" | "electricity" | "portable" | "review";
    charges: number; last_amount_cents: number; last_posted_on: string }[];
}
export const moveStages = {
  scanning: ["Scanning Old Bills", "Bills", "Checking the full ledger for recurring services tied to the old home."],
  needs_city: ["Awaiting City", "Your Home", "Reply with the destination city in the same conversation."],
  review: ["Review Old Cancellations", "Subscriptions", "The proposed end orders are in chat for approval."],
  queued: ["Old Cancellations Queued", "Utility Center", "The worker has your approval to cancel old services."],
  executing: ["Cancelling Old Services", "Utility Center", "Opening merchant pages and checking each old-service end order."],
  old_cancelled: ["Old Cancellations Confirmed", "Utility Center", "The merchant confirmed the end orders. New enrollment is available separately in chat."],
  enrollment_queued: ["New Enrollment Queued", "Utility Center", "You approved the replacement services."],
  enrolling: ["Enrolling New Services", "Utility Center", "The browser is scheduling the new services and checking the merchant record."],
  completed: ["New Enrollment Confirmed", "Your Home", "Both the old-service end orders and new-service enrollments are verified."],
  paused: ["Merchant Review Needed", "Utility Center", "The independent merchant check could not verify the change. See the browser pages below."],
  declined: ["Move Declined", "Your Home", "The cancellation proposal was declined."],
  no_services: ["No Eligible Services", "Bills", "The ledger scan found no supported recurring home services."],
} as const;
