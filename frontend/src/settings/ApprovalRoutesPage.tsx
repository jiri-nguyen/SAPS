import { useEffect, useState } from "react";

import { ApiError } from "../api/client";
import type { ApprovalRoutes, ApprovalRoutesApi, CompanyUser, RouteType } from "../api/approvalRoutes";
import { errorMessage } from "../invoices/errors";
import { decimal, timestamp } from "../invoices/format";
import { href } from "../routing";

const MAX_LEVELS = 5; // SAPS-55 BR-02
const TITLE: Record<RouteType, string> = { NON_TRADE_PO: "Non-trade PO invoices", NON_PO: "Non-PO invoices" };

type Levels = string[][]; // approver IDs per level; an empty list = the default route
type Drafts = Record<RouteType, Levels>;
type Errors = Record<string, string>;

function draftsOf(routes: ApprovalRoutes): Drafts {
  const result: Drafts = { NON_TRADE_PO: [], NON_PO: [] };
  for (const route of routes.routes) {
    result[route.invoiceType] = (route.levels ?? []).map((level) => level.approvers.map((a) => a.id));
  }
  return result;
}

/** The Approval routes screen of the Accounting Manager (SAPS-55, UC-11): levels and approvers per invoice type. */
export function ApprovalRoutesPage({ api }: { api: ApprovalRoutesApi }) {
  const [routes, setRoutes] = useState<ApprovalRoutes | null>(null);
  const [users, setUsers] = useState<CompanyUser[]>([]);
  const [drafts, setDrafts] = useState<Drafts>({ NON_TRADE_PO: [], NON_PO: [] });
  const [errors, setErrors] = useState<Partial<Record<RouteType, Errors>>>({});
  const [notice, setNotice] = useState<Partial<Record<RouteType, string>>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    Promise.all([api.get(), api.users()]).then(
      ([loaded, people]) => {
        if (!active) return;
        setRoutes(loaded);
        setUsers(people);
        setDrafts(draftsOf(loaded));
      },
      (caught: unknown) => {
        if (active) setError(errorMessage(caught));
      },
    );
    return () => {
      active = false;
    };
  }, [api]);

  if (routes === null) {
    return error !== null ? (
      <p role="alert" className="banner error">
        {error}
      </p>
    ) : (
      <p className="muted">Loading…</p>
    );
  }

  const nameOf = (id: string) => users.find((u) => u.id === id)?.displayName ?? "Unknown user";
  const known = new Set(users.map((u) => u.id));

  function edit(type: RouteType, change: (levels: Levels) => Levels) {
    setDrafts((current) => ({ ...current, [type]: change(current[type]) }));
    setNotice((current) => ({ ...current, [type]: undefined }));
  }

  async function save(type: RouteType) {
    setBusy(true);
    setError(null);
    setErrors((current) => ({ ...current, [type]: {} }));
    try {
      const result = await api.update(type, drafts[type]);
      setRoutes((current) =>
        current
          ? { ...current, routes: current.routes.map((r) => (r.invoiceType === type ? result.route : r)) }
          : current,
      );
      setDrafts((current) => ({
        ...current,
        [type]: (result.route.levels ?? []).map((l) => l.approvers.map((a) => a.id)),
      }));
      const waiting = result.waitingInvoices;
      setNotice((current) => ({
        ...current,
        [type]:
          waiting > 0
            ? `Saved. ${waiting} invoice${waiting === 1 ? "" : "s"} waiting for approval keep${waiting === 1 ? "s" : ""} the previous route.`
            : "Saved. The route applies to invoices that need approval from now on.",
      }));
    } catch (caught) {
      const named: Errors = {};
      if (caught instanceof ApiError) {
        for (const item of caught.problem?.errors ?? []) {
          if (item.field) named[item.field] = item.message ?? "The route is not valid.";
        }
      }
      if (Object.keys(named).length > 0) setErrors((current) => ({ ...current, [type]: named }));
      else setError(errorMessage(caught));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="stack" aria-label="Approval routes">
      <p className="muted">
        An invoice that needs approval goes through all levels of its route in order. The approval threshold
        is {decimal(routes.approvalThresholdUsd)} USD; change it in{" "}
        <a href={href("matching-settings")}>Matching settings</a>. Trade PO invoices are not approved.
        Invoices already waiting keep the route they entered with.
      </p>
      {error !== null && (
        <p role="alert" className="banner error">
          {error}
        </p>
      )}
      {routes.routes.map((route) => {
        const type = route.invoiceType;
        const levels = drafts[type];
        const fieldErrors = errors[type] ?? {};
        return (
          <form
            key={type}
            className="stack route-form"
            aria-label={`${TITLE[type]} route`}
            onSubmit={(event) => {
              event.preventDefault();
              void save(type);
            }}
          >
            <h3>{TITLE[type]}</h3>
            <p className="muted">
              {route.updatedAt
                ? `Last changed by ${route.updatedBy ?? "—"} on ${timestamp(route.updatedAt)}.`
                : "No route set: one level, decided by any Accounting Manager."}
            </p>
            {fieldErrors.levels !== undefined && (
              <p role="alert" className="field-error">
                {fieldErrors.levels}
              </p>
            )}
            {levels.map((approverIds, index) => {
              const field = `levels[${index}].approverIds`;
              return (
                <fieldset key={index} className="level">
                  <legend>Level {index + 1}</legend>
                  <ul className="approvers">
                    {users.map((user) => (
                      <li key={user.id}>
                        <label>
                          <input
                            type="checkbox"
                            checked={approverIds.includes(user.id)}
                            onChange={(e) =>
                              edit(type, (current) =>
                                current.map((ids, i) =>
                                  i !== index
                                    ? ids
                                    : e.target.checked
                                      ? [...ids, user.id]
                                      : ids.filter((id) => id !== user.id),
                                ),
                              )
                            }
                          />{" "}
                          {user.displayName}{" "}
                          <span className="muted">
                            ({user.role === "ACCOUNTING_MANAGER" ? "Accounting Manager" : "Accounting Member"}
                            )
                          </span>
                        </label>
                      </li>
                    ))}
                  </ul>
                  {approverIds
                    .filter((id) => !known.has(id))
                    .map((id) => (
                      <p key={id} className="hint">
                        {nameOf(id)} has no access any more. Remove them from the level.
                      </p>
                    ))}
                  {fieldErrors[field] !== undefined && (
                    <p role="alert" className="field-error">
                      {fieldErrors[field]}
                    </p>
                  )}
                  <button
                    type="button"
                    className="secondary"
                    onClick={() => edit(type, (current) => current.filter((_, i) => i !== index))}
                  >
                    Remove level {index + 1}
                  </button>
                </fieldset>
              );
            })}
            {levels.length === 0 && (
              <p className="hint">No levels: invoices follow the default route (any Accounting Manager).</p>
            )}
            {notice[type] !== undefined && (
              <p role="status" className="banner success">
                {notice[type]}
              </p>
            )}
            <div className="actions">
              <button
                type="button"
                className="secondary"
                disabled={levels.length >= MAX_LEVELS}
                onClick={() => edit(type, (current) => [...current, []])}
              >
                Add level
              </button>
              <button type="submit" disabled={busy || levels.length === 0}>
                Save route
              </button>
            </div>
          </form>
        );
      })}
    </section>
  );
}
