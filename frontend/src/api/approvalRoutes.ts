import { apiFetch } from "./client";
import type { components } from "./schema";

export type ApprovalRoutes = components["schemas"]["ApprovalRoutes"];
export type ApprovalRoute = components["schemas"]["ApprovalRoute"];
export type ApprovalRouteSaved = components["schemas"]["ApprovalRouteSaved"];
export type CompanyUser = components["schemas"]["CompanyUser"];
/** The invoice types that have a route (SAPS-55 BR-01). */
export type RouteType = ApprovalRoute["invoiceType"];

/** Approval route operations of the SAPS API (SAPS-55); Accounting Managers only. */
export interface ApprovalRoutesApi {
  get(): Promise<ApprovalRoutes>;
  users(): Promise<CompanyUser[]>;
  /** `levels[i]` holds the approver IDs of level i + 1. */
  update(invoiceType: RouteType, levels: string[][]): Promise<ApprovalRouteSaved>;
}

export function createApprovalRoutesApi(fetchImpl: typeof fetch = fetch): ApprovalRoutesApi {
  return {
    async get() {
      return (await (await apiFetch("/v1/approval-routes", {}, fetchImpl)).json()) as ApprovalRoutes;
    },
    async users() {
      return (await (await apiFetch("/v1/users", {}, fetchImpl)).json()) as CompanyUser[];
    },
    async update(invoiceType, levels) {
      const body: components["schemas"]["ApprovalRouteUpdate"] = {
        levels: levels.map((approverIds) => ({ approverIds })),
      };
      const response = await apiFetch(
        `/v1/approval-routes/${invoiceType}`,
        { method: "PUT", body: JSON.stringify(body) },
        fetchImpl,
      );
      return (await response.json()) as ApprovalRouteSaved;
    },
  };
}
