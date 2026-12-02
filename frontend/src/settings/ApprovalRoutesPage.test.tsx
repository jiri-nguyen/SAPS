import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { ApprovalRoutes, ApprovalRoutesApi, CompanyUser } from "../api/approvalRoutes";
import { ApiError } from "../api/client";
import { ApprovalRoutesPage } from "./ApprovalRoutesPage";

const USERS: CompanyUser[] = [
  { id: "u1", displayName: "Member 1", role: "ACCOUNTING_MEMBER", active: true },
  { id: "u2", displayName: "Member 2", role: "ACCOUNTING_MEMBER", active: true },
  { id: "u3", displayName: "Manager 1", role: "ACCOUNTING_MANAGER", active: true },
];

const EMPTY: ApprovalRoutes = {
  approvalThresholdUsd: "300.00",
  routes: [
    { invoiceType: "NON_TRADE_PO", levels: null, updatedAt: null, updatedBy: null },
    { invoiceType: "NON_PO", levels: null, updatedAt: null, updatedBy: null },
  ],
};

function fakeApi(overrides: Partial<ApprovalRoutesApi> = {}, routes = EMPTY): ApprovalRoutesApi {
  return {
    get: vi.fn().mockResolvedValue(routes),
    users: vi.fn().mockResolvedValue(USERS),
    update: vi.fn(),
    ...overrides,
  };
}

const form = (name: string) => screen.getByRole("form", { name });

describe("Approval routes screen (SAPS-55, UC-11)", () => {
  it("shows the default route when no route is set, and the threshold", async () => {
    render(<ApprovalRoutesPage api={fakeApi()} />);
    expect(await screen.findByRole("heading", { name: "Non-trade PO invoices" })).toBeInTheDocument();
    expect(screen.getAllByText("No route set: one level, decided by any Accounting Manager.")).toHaveLength(
      2,
    );
    expect(screen.getByText(/The approval threshold is 300\.00 USD/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Matching settings" })).toHaveAttribute(
      "href",
      "#/matching-settings",
    );
    expect(within(form("Non-PO invoices route")).getByRole("button", { name: "Save route" })).toBeDisabled();
  });

  it("builds a route of three levels and saves it with the number of waiting invoices (BR-03, BR-05)", async () => {
    const update = vi.fn().mockResolvedValue({
      route: {
        invoiceType: "NON_TRADE_PO",
        levels: [
          { level: 1, approvers: [USERS[0], USERS[1]] },
          { level: 2, approvers: [USERS[2]] },
        ],
        updatedAt: "2027-03-01T09:00:00Z",
        updatedBy: "Accounting Manager 1",
      },
      waitingInvoices: 2,
    });
    render(<ApprovalRoutesPage api={fakeApi({ update })} />);
    const user = userEvent.setup();
    const nonTrade = await screen.findByRole("form", { name: "Non-trade PO invoices route" });
    await user.click(within(nonTrade).getByRole("button", { name: "Add level" }));
    await user.click(within(nonTrade).getByRole("button", { name: "Add level" }));
    const [first, second] = within(nonTrade).getAllByRole("group");
    await user.click(within(first as HTMLElement).getByRole("checkbox", { name: /Member 1/ }));
    await user.click(within(first as HTMLElement).getByRole("checkbox", { name: /Member 2/ }));
    await user.click(within(second as HTMLElement).getByRole("checkbox", { name: /Manager 1/ }));
    await user.click(within(nonTrade).getByRole("button", { name: "Save route" }));
    expect(update).toHaveBeenCalledWith("NON_TRADE_PO", [["u1", "u2"], ["u3"]]);
    expect(
      await screen.findByText("Saved. 2 invoices waiting for approval keep the previous route."),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Last changed by Accounting Manager 1 on 2027-03-01 09:00 UTC/),
    ).toBeInTheDocument();
  });

  it("allows at most five levels", async () => {
    render(<ApprovalRoutesPage api={fakeApi()} />);
    const user = userEvent.setup();
    const nonPo = await screen.findByRole("form", { name: "Non-PO invoices route" });
    const add = within(nonPo).getByRole("button", { name: "Add level" });
    for (let i = 0; i < 5; i += 1) await user.click(add);
    expect(within(nonPo).getAllByRole("group")).toHaveLength(5);
    expect(add).toBeDisabled();
    await user.click(within(nonPo).getByRole("button", { name: "Remove level 5" }));
    expect(within(nonPo).getAllByRole("group")).toHaveLength(4);
    expect(add).toBeEnabled();
  });

  it("shows the field errors of a refused route next to their level", async () => {
    const problem = new ApiError(422, {
      type: "about:blank",
      title: "x",
      status: 422,
      detail: "The approval route is not valid.",
      errors: [{ field: "levels[0].approverIds", message: "Level 1 needs at least one approver." }],
    });
    render(<ApprovalRoutesPage api={fakeApi({ update: vi.fn().mockRejectedValue(problem) })} />);
    const user = userEvent.setup();
    const nonPo = await screen.findByRole("form", { name: "Non-PO invoices route" });
    await user.click(within(nonPo).getByRole("button", { name: "Add level" }));
    await user.click(within(nonPo).getByRole("button", { name: "Save route" }));
    expect(await within(nonPo).findByRole("alert")).toHaveTextContent("Level 1 needs at least one approver.");
  });

  it("warns about an approver who has no access any more (BR-09)", async () => {
    const routes: ApprovalRoutes = {
      ...EMPTY,
      routes: [
        {
          invoiceType: "NON_TRADE_PO",
          levels: [{ level: 1, approvers: [{ ...USERS[0], active: false } as CompanyUser] }],
          updatedAt: "2027-03-01T09:00:00Z",
          updatedBy: "Accounting Manager 1",
        },
        EMPTY.routes[1] as ApprovalRoutes["routes"][number],
      ],
    };
    // the user list holds active users only, so Member 1 is no longer listed
    render(
      <ApprovalRoutesPage api={fakeApi({ users: vi.fn().mockResolvedValue(USERS.slice(1)) }, routes)} />,
    );
    expect(await screen.findByText(/has no access any more/)).toBeInTheDocument();
  });

  it("shows why the screen cannot load", async () => {
    render(<ApprovalRoutesPage api={fakeApi({ get: vi.fn().mockRejectedValue(new Error("boom")) })} />);
    expect(await screen.findByRole("alert")).toBeInTheDocument();
  });
});
