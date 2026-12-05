import { type FormEvent, useEffect, useState } from "react";

import type {
  AccountingValues,
  ExceptionApi,
  InvoiceEvent,
  InvoiceUpdate,
  Versioned,
} from "../api/exceptions";
import type { Invoice } from "../api/invoices";
import type { UserAccount } from "../api/session";
import { canHandleExceptions } from "../auth/roles";
import { href } from "../routing";
import { errorMessage, isErpUnavailable, isStale } from "./errors";
import {
  APPROVAL_REASON_LABEL,
  STATUS_LABEL,
  decimal,
  exceptionText,
  refusedCodes,
  text,
  timestamp,
} from "./format";
import { InvoiceEditForm } from "./InvoiceEditForm";

type ApprovalRoute = NonNullable<Invoice["approvalRoute"]>;

/** The banner of an invoice that waits for approval: the level, and who decides it (SAPS-55 BR-10). */
function waitingText(canDecide: boolean, route: ApprovalRoute | null): string {
  const level = route?.currentLevel;
  if (!route || !level) return "This invoice waits for approval.";
  const where = route.levels.length > 1 ? ` at level ${level} of ${route.levels.length}` : "";
  if (canDecide) return `This invoice waits for your decision${where}.`;
  const approvers = route.levels.find((item) => item.level === level)?.approvers ?? [];
  const who =
    approvers.length > 0 ? approvers.map((a) => a.displayName).join(" or ") : "an Accounting Manager";
  return `This invoice waits for approval by ${who}${where}.`;
}

type Mode = "view" | "edit" | "reject";

export type Queue = "exceptions" | "approvals" | "invoices";
const QUEUE_LABEL: Record<Queue, string> = {
  exceptions: "Exception queue",
  approvals: "Approval queue",
  invoices: "All invoices",
};

/**
 * One invoice: file, data, exceptions, history and the actions of the user's role: a member's exception handling
 * (SAPS-20) or an Accounting Manager's approval (SAPS-22). `queue` is where the user came from.
 */
export function InvoiceDetailPage({
  api,
  invoiceId,
  user,
  queue = "exceptions",
  backQuery,
  pollMs = 2000,
}: {
  api: ExceptionApi;
  invoiceId: string;
  user: UserAccount;
  queue?: Queue;
  /** The filters of "All invoices" the invoice was opened from; the back link returns to the same results. */
  backQuery?: string;
  pollMs?: number;
}) {
  const [loaded, setLoaded] = useState<Versioned | null>(null);
  const [events, setEvents] = useState<InvoiceEvent[]>([]);
  const [version, setVersion] = useState(0);
  const [mode, setMode] = useState<Mode>("view");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const [accounting, setAccounting] = useState<AccountingValues | null>(null);
  const needsAccounting = loaded?.invoice.invoiceType === "NON_PO";

  useEffect(() => {
    if (!needsAccounting) return;
    let active = true;
    api.accountingValues().then(
      (values) => {
        if (active) setAccounting(values);
      },
      (caught) => {
        // the selects stay empty; the confirmation names what is missing. The ERP down is said at once (SAPS-48 BR-06).
        if (active && isErpUnavailable(caught)) setError(errorMessage(caught));
      },
    );
    return () => {
      active = false;
    };
  }, [api, needsAccounting]);

  useEffect(() => {
    let active = true;
    Promise.all([api.getVersioned(invoiceId), api.events(invoiceId)]).then(
      ([current, history]) => {
        if (!active) return;
        setLoaded(current);
        setEvents(history);
      },
      (caught: unknown) => {
        if (active) setError(errorMessage(caught));
      },
    );
    return () => {
      active = false;
    };
  }, [api, invoiceId, version]);

  const matching = loaded?.invoice.status === "MATCHING";
  const working = matching || loaded?.invoice.status === "POSTING"; // the SAPS Worker is about to change it
  useEffect(() => {
    if (!working) return;
    const timer = setInterval(() => setVersion((n) => n + 1), pollMs); // until re-matching or posting has finished (EC-03, SAPS-49)
    return () => clearInterval(timer);
  }, [working, pollMs]);

  if (loaded === null) {
    return error !== null ? (
      <p role="alert" className="banner error">
        {error}
      </p>
    ) : (
      <p>Loading…</p>
    );
  }

  const { invoice, etag } = loaded;
  const member = canHandleExceptions(user.role);
  const claimant = invoice.assignedTo?.id === user.id;
  const inException = invoice.status === "EXCEPTION";
  const manager = user.role === "ACCOUNTING_MANAGER";
  const waiting = invoice.status === "PENDING_APPROVAL"; // SAPS-22
  const route = invoice.approvalRoute ?? null; // SAPS-55
  const level = route?.currentLevel ?? null;
  const canDecide = waiting && level !== null && invoice.canDecideApproval === true; // BR-06, BR-07
  const posting = invoice.status === "POSTING"; // SAPS-49
  const held = invoice.status === "ON_HOLD"; // SAPS-52
  const openCodes = invoice.exceptions.filter((e) => e.status === "OPEN").map((e) => e.code);
  const nonPo = invoice.invoiceType === "NON_PO";
  const reviewing = nonPo && openCodes.includes("EX2"); // "Confirm review" (SAPS-50, DEC-074)
  const reasons = (invoice.approvalReasons ?? []).map((reason) => APPROVAL_REASON_LABEL[reason]);
  const refused = refusedCodes(openCodes);

  async function run(
    action: () => Promise<Versioned | undefined>,
    done: (result: Versioned | undefined) => string | null,
  ) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const result = await action();
      if (result) setLoaded(result);
      setNotice(done(result));
      setMode("view");
    } catch (caught) {
      if (isStale(caught)) {
        setNotice("The invoice changed since you loaded it. It has been reloaded; check it and try again.");
        setMode("view");
      } else {
        setError(errorMessage(caught));
      }
    } finally {
      setBusy(false);
      setVersion((n) => n + 1); // fresh data and history
    }
  }

  const save = (body: InvoiceUpdate) =>
    void run(
      () => api.update(invoiceId, body, etag),
      (result) =>
        result && "rematch" in result && result.rematch
          ? "Saved. Matching runs again with the corrected data."
          : "Saved.",
    );
  const approve = () =>
    void run(
      () => api.decide(invoiceId, "APPROVED", level ?? 1),
      (result) => {
        if (!result) return null;
        const next = result.invoice.approvalRoute?.currentLevel;
        return result.invoice.status === "PENDING_APPROVAL" && next
          ? `Approved at level ${level}. The invoice now waits at level ${next}.`
          : `Approved. The invoice is ${STATUS_LABEL[result.invoice.status].toLowerCase()}.`;
      },
    );
  const accept = () =>
    void run(
      () => api.resolve(invoiceId, etag),
      (result) =>
        result && result.invoice.status !== "MATCHING"
          ? `Review confirmed. Next step: ${STATUS_LABEL[result.invoice.status]}.`
          : "Accepted. Matching runs again; the invoice is posted when it passes.",
    );
  const processNow = () =>
    void run(
      () => api.releaseHold(invoiceId),
      () => "Released. The invoice is processed now.",
    );
  const claim = () =>
    void run(
      () => api.claim(invoiceId),
      () => "You claimed this invoice.",
    );
  const release = () =>
    void run(
      async () => {
        await api.release(invoiceId);
        return undefined;
      },
      () => "The claim was released.",
    );
  function reject(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (reason.trim() === "") {
      setError("Enter the reason for the rejection.");
      return;
    }
    void run(
      // A manager rejects through the approval, a member in exception handling (SAPS-22 BR-05, SAPS-20 BR-08).
      () =>
        waiting
          ? api.decide(invoiceId, "REJECTED", level ?? 1, reason.trim())
          : api.reject(invoiceId, reason.trim()),
      () => "The invoice was rejected.",
    );
  }

  return (
    <article className="stack" aria-label="Invoice">
      <a href={href(queue === "invoices" && backQuery ? `invoices?${backQuery}` : queue)}>
        ← {QUEUE_LABEL[queue]}
      </a>
      <header className="invoice-head">
        <h2>
          {text(invoice.invoiceNumber)} <span className="muted">{text(invoice.vendorName)}</span>
        </h2>
        <span className={`badge status ${invoice.status.toLowerCase()}`}>{STATUS_LABEL[invoice.status]}</span>
        <span>Total {decimal(invoice.totalAmount)} USD</span>
        {(inException || invoice.assignedTo != null) && (
          <span>Claimed by {invoice.assignedTo?.displayName ?? "nobody"}</span>
        )}
      </header>

      {matching && (
        <p className="banner info" role="status">
          Re-matching in progress…
        </p>
      )}
      {waiting && (
        <p className="banner info" role="status">
          {waitingText(canDecide, route)}
          {reasons.length > 0 && ` Reason: ${reasons.join("; ")}.`}
        </p>
      )}
      {held && (
        <p className="banner info" role="status">
          {manager
            ? "This invoice was received in a closed period and is on hold. It is processed when the period ends, or now with Process now."
            : "This invoice was received in a closed period and is on hold. It is processed when the period ends."}
        </p>
      )}
      {posting && (
        <p className="banner info" role="status">
          This invoice is waiting to be posted to the ERP.
        </p>
      )}
      {invoice.status === "POSTED" && (
        <p className="banner info" role="status">
          Posted to the ERP: document {text(invoice.erpDocumentNumber)}
          {invoice.postedAt ? ` on ${timestamp(invoice.postedAt)}` : ""}.
        </p>
      )}
      {invoice.status === "PENDING_REVIEW" && (
        <p className="banner info" role="status">
          This invoice is Pending review, a state of an earlier version. It is posted to the ERP shortly.
        </p>
      )}
      {invoice.status === "COMPLETED" && (
        <p className="banner info" role="status">
          This invoice is Completed (an earlier version): it was ready for posting outside the system.
        </p>
      )}
      {invoice.status === "REJECTED" && (
        <p className="banner info" role="status">
          This invoice is Rejected{invoice.rejectedReason ? `: ${invoice.rejectedReason}` : "."}
        </p>
      )}
      {notice !== null && (
        <p className="banner success" role="status">
          {notice}
        </p>
      )}
      {error !== null && (
        <p className="banner error" role="alert">
          {error}
        </p>
      )}

      {held && manager && mode === "view" && (
        <div className="actions" aria-label="On hold">
          <button type="button" className="primary" disabled={busy} onClick={processNow}>
            Process now
          </button>
        </div>
      )}

      {canDecide && mode === "view" && (
        <div className="actions" aria-label="Approval">
          <button type="button" className="primary" disabled={busy} onClick={approve}>
            Approve
          </button>
          <button type="button" className="danger" disabled={busy} onClick={() => setMode("reject")}>
            Reject
          </button>
        </div>
      )}

      {inException && mode === "view" && (
        <div className="actions" aria-label="Actions">
          {member && invoice.assignedTo == null && (
            <button type="button" className="primary" disabled={busy} onClick={claim}>
              Claim
            </button>
          )}
          {member && claimant && (
            <>
              <button type="button" className="primary" disabled={busy} onClick={() => setMode("edit")}>
                Correct data
              </button>
              <button
                type="button"
                disabled={busy || refused.length > 0}
                title={refused.length > 0 ? `${refused.join(", ")} cannot be accepted as is` : undefined}
                onClick={accept}
              >
                {reviewing ? "Confirm review" : "Accept as is"}
              </button>
              <button type="button" className="danger" disabled={busy} onClick={() => setMode("reject")}>
                Reject
              </button>
            </>
          )}
          {invoice.assignedTo != null && (claimant || !member) && (
            <button type="button" className="secondary" disabled={busy} onClick={release}>
              Release claim
            </button>
          )}
          {member && claimant && refused.length > 0 && (
            <p className="hint">
              {refused.join(", ")} cannot be accepted as is: correct the data or reject the invoice.
            </p>
          )}
        </div>
      )}

      {mode === "edit" && (
        <InvoiceEditForm
          invoice={invoice}
          busy={busy}
          onSave={save}
          onCancel={() => setMode("view")}
          accounting={accounting ?? undefined}
        />
      )}
      {mode === "reject" && (
        <form className="stack" aria-label="Reject invoice" onSubmit={reject}>
          <label>
            Reason
            <textarea maxLength={1000} value={reason} onChange={(e) => setReason(e.target.value)} />
          </label>
          <div className="actions">
            <button type="submit" className="danger" disabled={busy}>
              Reject invoice
            </button>
            <button type="button" className="secondary" onClick={() => setMode("view")}>
              Cancel
            </button>
          </div>
        </form>
      )}

      <div className="split">
        <section className="viewer" aria-label="Invoice file">
          {invoice.file.contentType === "application/pdf" ? (
            <iframe title="Invoice file" src={api.fileUrl(invoiceId)} />
          ) : (
            <img alt="Invoice file" src={api.fileUrl(invoiceId)} />
          )}
        </section>
        <section className="stack">
          <dl className="facts">
            <dt>Vendor</dt>
            <dd>
              {text(invoice.vendorName)} ({text(invoice.vendorCode)})
            </dd>
            <dt>Invoice date</dt>
            <dd>{text(invoice.invoiceDate)}</dd>
            <dt>Invoice type</dt>
            <dd>{text(invoice.invoiceType)}</dd>
            <dt>Subtotal / tax / total</dt>
            <dd>
              {decimal(invoice.subtotalAmount)} / {decimal(invoice.taxAmount)} /{" "}
              {decimal(invoice.totalAmount)} USD
            </dd>
            <dt>File</dt>
            <dd>{invoice.file.name}</dd>
            {invoice.source.channel === "MAIL" && (
              <>
                <dt>Received</dt>
                <dd data-testid="mail-source">
                  Received by mail from {text(invoice.source.mailFrom)} · {text(invoice.source.mailSubject)} ·{" "}
                  {invoice.source.mailReceivedAt ? timestamp(invoice.source.mailReceivedAt) : "—"}
                </dd>
              </>
            )}
            {route != null && (
              <>
                <dt>Approval route</dt>
                <dd>
                  <ol className="route-levels" aria-label="Approval route">
                    {route.levels.map((item) => (
                      <li key={item.level} className={item.level === level ? "current" : undefined}>
                        Level {item.level}:{" "}
                        {item.approvers.length > 0
                          ? item.approvers.map((a) => a.displayName).join(", ")
                          : "any Accounting Manager"}
                        {" — "}
                        {item.decision != null
                          ? `${item.decision.decision === "APPROVED" ? "approved" : "rejected"} by ${item.decision.decidedBy.displayName}${item.decision.asFallback ? " (as fallback)" : ""} on ${timestamp(item.decision.decidedAt)}${item.decision.comment ? `: ${item.decision.comment}` : ""}`
                          : item.level === level
                            ? "waiting"
                            : "—"}
                      </li>
                    ))}
                  </ol>
                </dd>
              </>
            )}
            {route == null && invoice.approval != null && (
              <>
                <dt>Approval</dt>
                <dd>
                  {invoice.approval.decision === "APPROVED" ? "Approved" : "Rejected"} by{" "}
                  {invoice.approval.decidedBy.displayName} on {timestamp(invoice.approval.decidedAt)}
                  {invoice.approval.comment ? `: ${invoice.approval.comment}` : ""}
                </dd>
              </>
            )}
          </dl>

          <h3>Exceptions</h3>
          {invoice.exceptions.length === 0 && <p className="muted">None.</p>}
          <ul className="exceptions">
            {invoice.exceptions.map((exception) => (
              <li key={exception.id} className={exception.status === "OPEN" ? "open" : "resolved"}>
                <span className="badge code">{exception.code}</span>{" "}
                {exceptionText(exception.code, exception.message)}
                {exception.status === "RESOLVED" && (
                  <span className="muted">
                    {" "}
                    (resolved{exception.resolvedBy ? ` by ${exception.resolvedBy.displayName}` : ""}
                    {exception.resolvedAt ? ` on ${timestamp(exception.resolvedAt)}` : ""})
                  </span>
                )}
              </li>
            ))}
          </ul>

          <h3>Lines</h3>
          <table className="data">
            <thead>
              <tr>
                <th>Line</th>
                <th>Description</th>
                <th>PO</th>
                <th>DO number</th>
                {nonPo && <th>GL account</th>}
                {nonPo && <th>Cost center</th>}
                <th className="num">Quantity</th>
                <th className="num">Unit price</th>
                <th className="num">Reference price</th>
                <th className="num">Expected quantity</th>
                <th>Match</th>
              </tr>
            </thead>
            <tbody>
              {invoice.lines.map((line) => (
                <tr key={line.id}>
                  <td>{line.lineNumber}</td>
                  <td>{text(line.description)}</td>
                  <td>
                    {text(line.poNumber)}
                    {line.poLineNumber != null ? ` / ${line.poLineNumber}` : ""}
                  </td>
                  <td>
                    {text(line.doNumber)}
                    {line.matchedDoNumber && line.matchedDoNumber !== line.doNumber
                      ? ` → lot ${line.matchedDoNumber}`
                      : ""}
                  </td>
                  {nonPo && <td>{text(line.glAccount)}</td>}
                  {nonPo && <td>{text(line.costCenter)}</td>}
                  <td className="num">{decimal(line.quantity, 0)}</td>
                  <td className="num">{decimal(line.unitPrice)}</td>
                  <td
                    className="num"
                    title={line.pirUnitPrice == null ? "PO unit price" : "Purchasing info record"}
                  >
                    {decimal(line.pirUnitPrice ?? line.poUnitPrice)}
                  </td>
                  <td className="num">{decimal(line.expectedQuantity, 0)}</td>
                  <td>{line.matchStatus.replace("_", " ").toLowerCase()}</td>
                </tr>
              ))}
            </tbody>
          </table>

          <h3>History</h3>
          <ol className="history">
            {events.map((event) => (
              <li key={event.id}>
                {timestamp(event.occurredAt)} · {event.action} · {event.actor} ·{" "}
                {STATUS_LABEL[event.statusTo]}
              </li>
            ))}
          </ol>
        </section>
      </div>
    </article>
  );
}
