---
document_id: CAN
title: "Cancellation Policy"
effective_from: "2026-01-01"
timezone: Asia/Kolkata
version: "1.0"
---

# Cancellation Policy

## §1.1 Eligibility
A paid order awaiting dispatch can be cancelled if it has no refund, unresolved operation or blocking hold. Verify the carrier handoff state again on approval. If handoff has occurred, stop and use [Shipping and SLA §1.1]. Do not apply a delivery-day window to an undispatched order.

## §1.2 Amount and approval
Refund the full paid item amount plus separately paid outbound shipping, with no restocking fee. Verify the sum against the original payment. The approval dialog must disclose shipment cancellation, refund, reconciliation and any permitted recovery action. One explicit click authorizes only the displayed sequence. A cancelled proposal changes nothing.

## §2.1 Execution order
Reserve a unique operation and stable payment reference. Persist the shipment cancellation before requesting the refund. If cancellation fails, do not request payment. If payment succeeds, record the refund once and mark the operation complete. Replays return that outcome under [Fraud Escalation §1.2].

## §2.2 Timeout and reconciliation
A timeout leaves the payment outcome unknown. Query the provider by the same reference before another attempt. If accepted, record that payment once. Only retry a confirmed non-payment with the same reference. On definite failure after retries, restore the original shipment only if safe and covered by approval. Otherwise keep the actual shipment state visible and request review. While payment remains unknown, block new payouts and shipment restoration, show the unresolved status and follow [Escalation Policy §2.1].
