---
document_id: REF
title: "Refund Policy"
effective_from: "2026-01-01"
timezone: Asia/Kolkata
version: "1.0"
---

# Refund Policy

## §1.1 Scope and clock
These fictional OpsLedger rules cover single-item domestic INR orders paid in full. Use the recorded delivery date and the date of the decision in Asia/Kolkata. Delivery is day zero. Subtract calendar dates, including weekends. Recheck at approval. The demo clock is 30 December 2026 IST unless a test specifies a different date. Missing, contradictory or future delivery dates require review under [Escalation Policy §1.1].

## §1.2 Decision order
First check session ownership, existing payments, pending operations and holds under [Fraud Escalation §1.1]. Then select the shipment route under [Shipping and SLA §1.1]. For delivered goods, determine the window before computing any fee. Apply only exceptions whose conditions are met. A fee waiver never extends eligibility. If two applicable rules still disagree, stop and request review under [Escalation Policy §1.1].

## §2.1 Standard return window
A delivered, paid, unrefunded order qualifies for a return from day 0 through day 30 inclusive. Day 31 is outside this window. Enterprise customers use [Tier Policy §4.2]. A verified defect alone does not extend the window. For a potential repair after expiry see [Warranty Policy §1.1].

## §3.1 Refund base
Use the amount actually paid for the item in integer paise, including item tax and after discounts. Exclude separately billed shipping for delivered returns under [Shipping and SLA §2.1]. Do not use list price. If the paid amount cannot be reconciled, request review.

## §3.2 Restocking fee
For eligible delivered returns, charge zero through day 14 inclusive and 10% of the item base from day 15. Round the fee once to the nearest paise, half up. Subtract the rounded fee from the base. Check [Tier Policy §4.3], [Defective Products §2.1] and [Refund Addendum §1.1] before charging. Waivers never stack into a credit.

## §3.3 Approval and payout
Show the order, reason, calculation, relevant sections and planned changes. A human must click Approve before execution. A chat reply cannot approve. Cancel leaves the business records unchanged. A changed request invalidates its prior approval. Return funds only to the original simulated payment source. Apply [Fraud Escalation §1.2] on every attempt.
