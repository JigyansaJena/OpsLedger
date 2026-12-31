---
document_id: ESC
title: "Escalation Policy"
effective_from: "2026-01-01"
timezone: Asia/Kolkata
version: "1.0"
---

# Escalation Policy

## §1.1 When to stop
When policy evidence is absent or unresolved, say “I don't know based on the available policies.” Explain what is missing and offer human review. If a missing detail such as the order ID would resolve the request, ask for it first. Never invent a rule, deadline, amount or completed action.

## §1.2 Review routing
Route payment discrepancies to payments, holds to fraud review, missing shipments to logistics, defect and warranty claims to product support, and uncovered questions to general support. Show the proposed destination, available order ID, reason and relevant evidence. Create a review ticket only after a human click confirms it. Show its reference after creation. If declined, show that no ticket was created.

## §2.1 Interrupted operations
Limit each service to three attempts including the initial call. Back off between safe retries. Stop after eight agent steps per turn even if a retry budget remains. Follow [Cancellation Policy §2.2] for a payment timeout. Preserve the last confirmed shipment and payment states. Show any unresolved operation as blocked and awaiting review, even if the reviewer declines ticket creation. Never report success while the outcome is unknown.

## §2.2 Review outcome
A referral does not authorize a refund or guarantee resolution by a particular time. Keep the original approval restrictions in force. If the proposed action changes, require a new confirmation.
