import { describe, expect, it, vi } from "vitest";

import { createApprovalRoutesApi } from "./approvalRoutes";

const json = (data: unknown, status = 200) =>
  new Response(JSON.stringify(data), { status, headers: { "Content-Type": "application/json" } });

describe("approval routes API client (SAPS-55)", () => {
  it("reads the routes with getApprovalRoutes", async () => {
    const body = { approvalThresholdUsd: "300.00", routes: [] };
    const fetchImpl = vi.fn().mockResolvedValue(json(body));
    expect(await createApprovalRoutesApi(fetchImpl).get()).toEqual(body);
    expect(fetchImpl).toHaveBeenCalledWith("/v1/approval-routes", expect.anything());
  });

  it("lists the company users with listCompanyUsers", async () => {
    const users = [{ id: "u1", displayName: "Member 1", role: "ACCOUNTING_MEMBER", active: true }];
    const fetchImpl = vi.fn().mockResolvedValue(json(users));
    expect(await createApprovalRoutesApi(fetchImpl).users()).toEqual(users);
    expect(fetchImpl).toHaveBeenCalledWith("/v1/users", expect.anything());
  });

  it("replaces the route of one invoice type with updateApprovalRoute", async () => {
    const saved = { route: { invoiceType: "NON_PO", levels: null }, waitingInvoices: 2 };
    const fetchImpl = vi.fn().mockResolvedValue(json(saved));
    const result = await createApprovalRoutesApi(fetchImpl).update("NON_PO", [["u1", "u2"], ["u3"]]);
    expect(result).toEqual(saved);
    const [path, init] = fetchImpl.mock.calls[0] as [string, RequestInit];
    expect(path).toBe("/v1/approval-routes/NON_PO");
    expect(init.method).toBe("PUT");
    expect(JSON.parse(init.body as string)).toEqual({
      levels: [{ approverIds: ["u1", "u2"] }, { approverIds: ["u3"] }],
    });
  });
});
