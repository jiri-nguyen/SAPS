---
id: ADR-0014
title: "ADR-0014: Read ERP data through MuleSoft MCP Tools and post through the MuleSoft API, with a Mock MuleSoft for development"
status: accepted         # proposed | accepted | rejected | deprecated | superseded
date: 2027-03-01         # date of the latest status change
owner: "Solution Architect / Tech Lead (our company)"
deciders: ["Solution Architect / Tech Lead (our company)"]
consulted: []
last_updated: 2027-03-01
supersedes: ""
superseded_by: ""
related: [DEC-080, DEC-081, DEC-082, CON-03, RSK-01, NFR-MAINT-001, NFR-SCAL-001, ADR-0001, ADR-0004, ADR-0012, ADR-0013, SAPS-38, SAPS-48]
---

# ADR-0014: Read ERP data through MuleSoft MCP Tools and post through the MuleSoft API, with a Mock MuleSoft for development

## Context and Problem Statement
The ERP Data Port and the ERP Posting Port isolate the ERP
([ADR-0001](0001-isolate-extraction-and-erp-behind-ports.md), [ADR-0013](0013-post-invoices-through-an-erp-posting-port.md)).
Today the Dummy ERP Adapter and the Mock ERP Posting Adapter implement them.
[DEC-080](../../01-requirements/decision-log.md#dec-080) fixes the channel of each ERP operation:
- the four read operations (purchase orders, goods receipt lines, purchasing info records, accounting values) use
  MuleSoft MCP Tools; every tool declares an output schema;
- posting uses the MuleSoft API;
- each operation has one channel and no fallback;
- the system calls MCP Tools as a plain client, without an LLM.

MuleSoft and the ERP do not exist yet. [DEC-082](../../01-requirements/decision-log.md#dec-082) asks for a mock MuleSoft
MCP server and a mock posting API now, and the adapters behind configuration values.
[DEC-081](../../01-requirements/decision-log.md#dec-081) allows a local Ollama agent that calls the read tools, for
development and demos only.

The read operations run in the SAPS Worker (matching) and in the SAPS API (the accounting values of the non-PO review).
Posting runs in the `post_invoice` job (ADR-0013).

**Question:** How are the MuleSoft adapters structured, how do they call the MCP Tools and the API, and how are they
developed and tested before MuleSoft exists?

## Decision Drivers
- One fixed channel per operation: MCP Tools for reads, the MuleSoft API for posting — [DEC-080](../../01-requirements/decision-log.md#dec-080), [CON-03](../arc42/02-constraints.md)
- The adapters replace the dummy ones without changes to matching or the workflow — [NFR-MAINT-001](../../01-requirements/nfr.md#nfr-maint-001), [ADR-0001](0001-isolate-extraction-and-erp-behind-ports.md)
- Exactly-once posting with the invoice ID as idempotency key — [ADR-0013](0013-post-invoices-through-an-erp-posting-port.md)
- One read call per operation per invoice, for all its PO numbers — [NFR-SCAL-001](../../01-requirements/nfr.md#nfr-scal-001)
- The adapters are built and tested now, and the invented contract stays easy to replace — [DEC-082](../../01-requirements/decision-log.md#dec-082), [RSK-01](../arc42/11-risks-and-technical-debt.md#rsk-01)
- The demo samples (DS-xx) keep their results with the new adapters — [DEC-053](../../01-requirements/decision-log.md#dec-053)

## Considered Options
1. **One adapter per port and a Mock MuleSoft container.** The MuleSoft MCP ERP Adapter implements the ERP Data Port with
   an MCP client. The MuleSoft Posting Adapter implements the ERP Posting Port with an HTTP client. One Mock MuleSoft
   container serves the MCP Tools and the posting API in docker compose and CI.
2. **One MuleSoft adapter for both ports and a Mock MuleSoft container.** A single class holds the MCP client and the HTTP
   client and implements both ports.
3. **One adapter per port, tested only with in-process fakes.** No mock container: tests replace the MCP session and the
   HTTP transport inside the test process.

## Decision Outcome
**Chosen option:** "One adapter per port and a Mock MuleSoft container", because each port keeps one channel and one
client, as DEC-080 fixes. The adapters are chosen with the existing `ERP_ADAPTER` and `ERP_POSTING_ADAPTER` values. The
mock container runs the real protocols (MCP over HTTP, REST), so the compose smoke test and the local Ollama agent use the
same path as the real MuleSoft later.

Rules:
- **MuleSoft MCP ERP Adapter** (`ERP_ADAPTER=mulesoft-mcp`):
  - Uses the official MCP Python SDK as a client over Streamable HTTP. Nothing between the adapter and the tools: no LLM,
    no tool selection at run time.
  - Maps each port method to one tool. Tool names and argument names stay in the adapter.
  - One short MCP session per port call: initialize, then one tool call. A trade PO invoice makes three calls, other PO
    invoices one. The tool list with the output schemas is read once and cached in the adapter. Reusing one session per
    job is left until a measurement shows the need.
  - Checks every result: the tool must declare an output schema, `structuredContent` must validate against it, and the
    adapter parses it into the domain types. A tool error (`isError`), a schema mismatch, a timeout or a transport error
    raises `ErpUnavailableError`.
  - Caches the accounting values per company for a short time. The lists change rarely and a user waits for them.
- **MuleSoft Posting Adapter** (`ERP_POSTING_ADAPTER=mulesoft-api`):
  - Uses `httpx`. Sends one `POST` per invoice with the header `Idempotency-Key: <invoice ID>`.
  - `2xx` returns the ERP document number. A timeout, a transport error or a `5xx` raises, and the job is retried
    (ADR-0013).
  - A business rejection (`422`) raises `PostingRejectedError`. The "Posting failed" exception is not part of this decision
    (DEC-064).
- **Errors in the callers:**
  - In the SAPS Worker, `ErpUnavailableError` fails the job. Dramatiq retries it with back-off; after the last retry of
    `process_invoice` the invoice gets EX1 (SAPS-38).
  - In the SAPS API, it answers `503` problem+json.
- **Credentials:** a bearer token from the environment, never in the repository. The real authentication is open
  (MTG-20270301-16 Q2).
- **Mock MuleSoft** (container, `tools/mock-mulesoft/`):
  - One Python service. It serves the MCP read tools at `/mcp` and the posting API under `/api`.
  - It builds its data with the code of the Dummy ERP Adapter and the same fixtures, so every company and every sample
    gives the same answers.
  - The posting API derives the document number from the idempotency key, so the same key gives the same number.
  - It has no write tool.
  - The invented contracts are documented in `docs/02-architecture/api/` and are replaced when the MuleSoft team delivers
    the real ones.
- **Local ERP Agent** (`tools/erp-agent/`):
  - A Python script on the developer machine. It connects an LLM running in Ollama to the MCP Tools of the Mock MuleSoft.
  - It is not part of the product and not deployed.
  - Since the MCP server has only read tools, the agent cannot change ERP data.
- **Defaults:** the code defaults stay `dummy` and `mock` (DEC-082). The compose stack sets the MuleSoft adapters
  (overridable in `.env`), so the local demo and the compose smoke test in CI run through the Mock MuleSoft.

### Consequences
- **Good:** Switching to the real MuleSoft is a URL and a credential, as long as its tools and API match the contract.
  Otherwise the change stays inside two adapters.
- **Good:** The compose smoke test checks MCP and HTTP end to end with all demo samples.
- **Good:** The local Ollama agent and the SAPS Worker call the same tools.
- **Bad:** The tool names, schemas and the posting API are invented. The real ones will differ and the adapters will change
  ([RSK-01](../arc42/11-risks-and-technical-debt.md#rsk-01)).
- **Bad:** One more container in the stack. Each port call also pays the MCP session start (initialize).
- **Bad:** The SAPS API depends on MuleSoft for the accounting values. An outage blocks the confirmation of non-PO reviews
  (`503`).
- **Neutral:** New dependency: the `mcp` Python SDK. The external system "MuleSoft APIs" is renamed "MuleSoft" in the
  glossary and the C4 diagrams, because it now offers MCP Tools and APIs.

### Confirmation
- Integration tests run each adapter against the Mock MuleSoft (Testcontainers or an in-process server):
  - every port method;
  - an unknown PO number;
  - a tool error and a schema mismatch give `ErpUnavailableError`;
  - posting the same invoice twice gives the same document number.
- The compose smoke test in CI sets `ERP_ADAPTER=mulesoft-mcp` and `ERP_POSTING_ADAPTER=mulesoft-api`. The demo samples
  reach the same statuses as with the dummy adapters.
- Architecture test (import-linter): the application layer imports only the ports; the MCP SDK is imported only by the
  MCP adapter.
- Revisit when the MuleSoft team delivers the tool and API list (MTG-20270301-16 Q1).

## Pros and Cons of the Options

### One adapter per port and a Mock MuleSoft container
- Good, because each adapter has one client and one channel, as DEC-080 fixes.
- Good, because it fits the existing configuration values and the existing factories.
- Good, because the real protocols are exercised before MuleSoft exists.
- Bad, because a mock container must be built and kept in step with the fixtures.

### One MuleSoft adapter for both ports and a Mock MuleSoft container
- Good, because the MuleSoft settings (URLs, token) live in one place.
- Bad, because the SAPS API would load the posting client it never uses, and the worker factories would share one object
  across two ports.
- Bad, because a change in one channel touches the class of the other.

### One adapter per port, tested only with in-process fakes
- Good, because the stack has no extra container.
- Bad, because the compose smoke test and the demo cannot run the MuleSoft path, and the local Ollama agent has no server
  to call.
- Bad, because the fakes do not check the protocol (MCP session, output schemas, HTTP headers).

## More Information
- Customer agreement: [DEC-080](../../01-requirements/decision-log.md#dec-080), [DEC-081](../../01-requirements/decision-log.md#dec-081), [DEC-082](../../01-requirements/decision-log.md#dec-082).
- ADR-0001 is not superseded: it rejected mock services for the PoC because they invent the MuleSoft contract. This ADR
  accepts that risk for the adapters of Phase 2 and keeps the Dummy ERP Adapter as the default.
- Feature spec: [SAPS-48](../../03-features/SAPS-48-mulesoft-erp-integration.md); Linear [SAPS-48](https://linear.app/jiringuyen/issue/SAPS-48).
