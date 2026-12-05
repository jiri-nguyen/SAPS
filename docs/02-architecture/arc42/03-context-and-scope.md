---
title: "§3 Context and Scope"
status: draft            # draft | in-review | approved | deprecated
owner: "Solution Architect (our company)"
reviewers: ["Tech Lead (TBD)"]
last_updated: 2027-03-01
related: [DEC-004, DEC-011, DEC-080, CON-03, SCP-OUT-01, SCP-IN-15, SCP-IN-17, ADR-0001, ADR-0014]
---

# §3 Context and Scope

## 3.1 Business Context
![C4 L1 – System Context](../diagrams/c4/c4-l1-system-context.drawio.svg)

In the PoC, Smart-AP-Suite has **no live external interfaces**: extraction results and ERP data are dummy data inside
the system ([DEC-004](../../01-requirements/decision-log.md#dec-004), [ADR-0001](../adr/0001-isolate-extraction-and-erp-behind-ports.md)).
The grey external systems show the context after the PoC ([SCP-OUT-01](../../01-requirements/scope.md#4-out-of-scope)).
In Phase 2 the ERP is reached through MuleSoft ([SCP-IN-15, SCP-IN-17](../../01-requirements/scope.md#32-integrations)); until MuleSoft
exists, the Mock MuleSoft stands in for it in Docker Compose and CI ([ADR-0014](../adr/0014-read-erp-data-through-mulesoft-mcp-tools.md)).

| Partner | Type | Receives from our system | Sends to our system | Owner |
|---|---|---|---|---|
| Accounting Member | Person | Exception, review and status notifications; matching results | Invoice files; corrections; confirmations and rejections | Customer |
| Accounting Manager | Person | Approval requests | Approvals and rejections; matching settings | Customer |
| Invoice Extraction Service | External system (after the PoC) | Invoice files | Extracted invoice data | TBD (product TBD) |
| MuleSoft | External system (Phase 2) | MCP Tool calls for POs, goods receipts, purchasing info records and accounting values; invoices to post | ERP data; ERP document numbers | Customer IT (TBD) |
| SAP ERP | External system (Phase 2, through MuleSoft) | Posted invoices (through MuleSoft) | Purchasing and accounting data (through MuleSoft) | Customer IT (TBD) |

## 3.2 Technical Context
| Interface | Partner | Direction | Protocol / format | Auth | Frequency / volume | Spec |
|---|---|---|---|---|---|---|
| SAPS Web App (UI) | Accounting Member, Accounting Manager | In | HTTPS, browser | Simple user accounts ([NFR-SEC-001](../../01-requirements/nfr.md#nfr-sec-001)) | PoC: ≤ 1,000 invoices/day ([Workload Profile](../../01-requirements/nfr.md#2-workload-profile)) | [saps-api.openapi.yaml](../api/saps-api.openapi.yaml) |
| Extraction API | Invoice Extraction Service | Out | HTTPS, format TBD | TBD | after the PoC | TBD |
| ERP data (MCP Tools) | MuleSoft | Out | MCP over Streamable HTTP, JSON results checked against the output schema ([DEC-080](../../01-requirements/decision-log.md#dec-080)) | Bearer token for now; real method TBD (MTG-20270301-16 Q2) | At most 3 tool calls per invoice, 1 per non-PO review ([NFR-SCAL-001](../../01-requirements/nfr.md#nfr-scal-001)) | [mock-mulesoft.mcp-tools.yaml](../api/mock-mulesoft.mcp-tools.yaml) (invented) |
| ERP posting API | MuleSoft | Out | HTTPS/JSON, `Idempotency-Key` = invoice ID ([ADR-0014](../adr/0014-read-erp-data-through-mulesoft-mcp-tools.md)) | Bearer token for now; real method TBD | 1 call per posted invoice | [mock-mulesoft.openapi.yaml](../api/mock-mulesoft.openapi.yaml) (invented) |

## 3.3 Out of Context
- Payment of invoices — see [SCP-OUT-03](../../01-requirements/scope.md#4-out-of-scope)
- Tax / VAT validation — see [SCP-OUT-04](../../01-requirements/scope.md#4-out-of-scope)
