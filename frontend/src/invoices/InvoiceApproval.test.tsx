import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { ApiError } from "../api/client";
import type { ExceptionApi } from "../api/exceptions";
import type { Invoice } from "../api/invoices";
import { MANAGER, MEMBER, fakeExceptionApi, invoiceFixture, versioned } from "../test/invoices";
import { InvoiceDetailPage } from "./InvoiceDetailPage";

/** DS-08: a non-PO invoice above the threshold whose EX2 a member accepted as is. */
function waitingInvoice(overrides: Partial<Invoice> = {}): Invoice {
  const [ex] = invoiceFixture().exceptions;
  return invoiceFixture({
    status: "PENDING_APPROVAL",
    totalAmount: "450.00",
    exceptions: [
      {
        ...(ex as NonNullable<typeof ex>),
        id: "ex-2",
        code: "EX2",
        message: "Non-PO invoice: manual review is required.",
        status: "RESOLVED",
        invoiceLineId: null,
        resolvedBy: { id: MEMBER.id, displayName: MEMBER.displayName },
        resolvedAt: "2026-12-15T09:30:00Z",
      },
    ],
    // SAPS-55: no route was set, so the invoice follows the default route; a manager may decide it
    approvalRoute: {
      defaultRoute: true,
      currentLevel: 1,
      levels: [{ level: 1, approvers: [], decision: null }],
    },
    canDecideApproval: true,
    ...overrides,
  });
}

type Route = NonNullable<Invoice["approvalRoute"]>;
const person = (id: string, displayName: string) => ({ id, displayName });
const decision = (level: number, by: string, asFallback = false) => ({
  id: `a${level}`,
  decision: "APPROVED" as const,
  comment: level === 1 ? "OK 1" : null,
  decidedBy: person(`u-${by}`, by),
  decidedAt: "2026-12-16T10:00:00Z",
  level,
  asFallback,
});

/** The example of the Product Owner: member1 or member2, then member3, then manager1 (SAPS-55). */
function threeLevels(current: number | null, decided: number[] = []): Route {
  const approvers = [
    [person("u1", "Member 1"), person("u2", "Member 2")],
    [person("u3", "Member 3")],
    [person("u4", "Manager 1")],
  ];
  return {
    defaultRoute: false,
    currentLevel: current,
    levels: approvers.map((list, i) => ({
      level: i + 1,
      approvers: list,
      decision: decided.includes(i + 1) ? decision(i + 1, list[0]?.displayName ?? "") : null,
    })),
  };
}

function render_(api: ExceptionApi, user = MANAGER, queue: "approvals" | "exceptions" = "approvals") {
  return render(<InvoiceDetailPage api={api} invoiceId="inv-12" user={user} queue={queue} />);
}

const problem = (status: number, detail: string) =>
  new ApiError(status, { type: "about:blank", title: "x", status, detail });

describe("approval on the invoice page (SAPS-22)", () => {
  it("shows the manager what was accepted as is, and who accepted it", async () => {
    render_(fakeExceptionApi({ getVersioned: vi.fn().mockResolvedValue(versioned(waitingInvoice())) }));
    expect(await screen.findByText("This invoice waits for your decision.")).toBeInTheDocument(); // one level: no "level 1 of 1"
    expect(screen.getByText(/Non-PO invoice: manual review is required/)).toBeInTheDocument();
    expect(screen.getByText(/resolved by Accounting Member 1 on 2026-12-15 09:30 UTC/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "← Approval queue" })).toHaveAttribute("href", "#/approvals");
    expect(screen.queryByText(/Non-PO invoice: Non-PO invoice/)).not.toBeInTheDocument(); // the title is not repeated
    expect(screen.queryByText(/Claimed by/)).not.toBeInTheDocument(); // only meaningful in exception handling
    expect(screen.queryByRole("button", { name: "Correct data" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Accept as is" })).not.toBeInTheDocument();
  });

  it("approves and says that the invoice is posted next (SAPS-49)", async () => {
    const decide = vi.fn().mockResolvedValue(versioned(invoiceFixture({ status: "POSTING" })));
    render_(
      fakeExceptionApi({ getVersioned: vi.fn().mockResolvedValue(versioned(waitingInvoice())), decide }),
    );
    await userEvent.setup().click(await screen.findByRole("button", { name: "Approve" }));
    expect(decide).toHaveBeenCalledWith("inv-12", "APPROVED", 1);
    expect(await screen.findByText("Approved. The invoice is posting.")).toBeInTheDocument();
  });

  it("rejects with a comment, and asks for one first", async () => {
    const decide = vi.fn().mockResolvedValue(versioned(invoiceFixture({ status: "REJECTED" })));
    render_(
      fakeExceptionApi({ getVersioned: vi.fn().mockResolvedValue(versioned(waitingInvoice())), decide }),
    );
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Reject" }));
    await user.click(screen.getByRole("button", { name: "Reject invoice" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Enter the reason for the rejection.");
    expect(decide).not.toHaveBeenCalled();
    await user.type(screen.getByRole("textbox", { name: "Reason" }), "  Price is not agreed. ");
    await user.click(screen.getByRole("button", { name: "Reject invoice" }));
    expect(decide).toHaveBeenCalledWith("inv-12", "REJECTED", 1, "Price is not agreed.");
    expect(await screen.findByText("The invoice was rejected.")).toBeInTheDocument();
  });

  it("says when another manager decided first", async () => {
    const decide = vi
      .fn()
      .mockRejectedValue(problem(409, "The invoice does not wait for approval (status Posting)."));
    const getVersioned = vi
      .fn()
      .mockResolvedValueOnce(versioned(waitingInvoice()))
      .mockResolvedValue(versioned(invoiceFixture({ status: "POSTING" })));
    render_(fakeExceptionApi({ getVersioned, decide }));
    await userEvent.setup().click(await screen.findByRole("button", { name: "Approve" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("does not wait for approval (status Posting)");
    expect(await screen.findByText("This invoice is waiting to be posted to the ERP.")).toBeInTheDocument(); // the other manager approved it: next step SAPS-49
    expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
  });

  it("shows a member that the invoice waits for a manager, with no decision buttons", async () => {
    render_(
      fakeExceptionApi({
        getVersioned: vi.fn().mockResolvedValue(versioned(waitingInvoice({ canDecideApproval: false }))),
      }),
      MEMBER,
      "exceptions",
    );
    expect(
      await screen.findByText("This invoice waits for approval by an Accounting Manager."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "← Exception queue" })).toBeInTheDocument();
  });

  it("shows the decision that was made, with its comment", async () => {
    const decided = waitingInvoice({
      approvalRoute: null, // an invoice decided before SAPS-55 has no route
      status: "REJECTED",
      approval: {
        id: "a1",
        decision: "REJECTED",
        comment: "Price is not agreed.",
        decidedBy: { id: MANAGER.id, displayName: MANAGER.displayName },
        decidedAt: "2026-12-15T10:00:00Z",
        level: 1,
        asFallback: false,
      },
    });
    render_(fakeExceptionApi({ getVersioned: vi.fn().mockResolvedValue(versioned(decided)) }));
    expect(
      await screen.findByText(
        /Rejected by Accounting Manager 1 on 2026-12-15 10:00 UTC: Price is not agreed\./,
      ),
    ).toBeInTheDocument();
    const approved = waitingInvoice({
      approvalRoute: null,
      status: "PENDING_REVIEW",
      approval: {
        id: "a2",
        decision: "APPROVED",
        comment: null,
        decidedBy: { id: MANAGER.id, displayName: "Accounting Manager 1" },
        decidedAt: "2026-12-15T10:00:00Z",
        level: 1,
        asFallback: false,
      },
    });
    render_(fakeExceptionApi({ getVersioned: vi.fn().mockResolvedValue(versioned(approved)) }));
    expect(
      await screen.findByText(/Approved by Accounting Manager 1 on 2026-12-15 10:00 UTC$/),
    ).toBeInTheDocument();
  });

  it("shows the levels, who decides each and what was decided (SAPS-55 BR-10)", async () => {
    const invoice = waitingInvoice({ approvalRoute: threeLevels(2, [1]), canDecideApproval: false });
    render_(fakeExceptionApi({ getVersioned: vi.fn().mockResolvedValue(versioned(invoice)) }), MANAGER);
    expect(
      await screen.findByText("This invoice waits for approval by Member 3 at level 2 of 3."),
    ).toBeInTheDocument();
    const levels = screen.getByRole("list", { name: "Approval route" });
    expect(levels).toHaveTextContent(
      /Level 1: Member 1, Member 2 — approved by Member 1 on 2026-12-16 10:00 UTC: OK 1/,
    );
    expect(levels).toHaveTextContent(/Level 2: Member 3 — waiting/);
    expect(levels).toHaveTextContent(/Level 3: Manager 1 — —/);
    expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument(); // not for this user now
  });

  it("lets a named member decide their level and sends that level", async () => {
    const decide = vi
      .fn()
      .mockResolvedValue(
        versioned(waitingInvoice({ approvalRoute: threeLevels(2, [1]), canDecideApproval: false })),
      );
    const invoice = waitingInvoice({ approvalRoute: threeLevels(1) });
    render_(
      fakeExceptionApi({ getVersioned: vi.fn().mockResolvedValue(versioned(invoice)), decide }),
      MEMBER,
    );
    expect(
      await screen.findByText("This invoice waits for your decision at level 1 of 3."),
    ).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole("button", { name: "Approve" }));
    expect(decide).toHaveBeenCalledWith("inv-12", "APPROVED", 1);
    expect(
      await screen.findByText("Approved at level 1. The invoice now waits at level 2."),
    ).toBeInTheDocument();
  });

  it("marks a decision of a manager who is not named as a fallback", async () => {
    const route = threeLevels(2, [1]);
    const first = route.levels[0];
    if (first) first.decision = decision(1, "Manager 2", true);
    const invoice = waitingInvoice({ approvalRoute: route, canDecideApproval: false });
    render_(fakeExceptionApi({ getVersioned: vi.fn().mockResolvedValue(versioned(invoice)) }));
    expect(await screen.findByText(/approved by Manager 2 \(as fallback\)/)).toBeInTheDocument();
  });

  it("rejects at the current level", async () => {
    const decide = vi.fn().mockResolvedValue(versioned(invoiceFixture({ status: "REJECTED" })));
    const invoice = waitingInvoice({ approvalRoute: threeLevels(2, [1]) });
    render_(fakeExceptionApi({ getVersioned: vi.fn().mockResolvedValue(versioned(invoice)), decide }));
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Reject" }));
    await user.type(screen.getByRole("textbox", { name: "Reason" }), "No.");
    await user.click(screen.getByRole("button", { name: "Reject invoice" }));
    expect(decide).toHaveBeenCalledWith("inv-12", "REJECTED", 2, "No.");
  });
});
