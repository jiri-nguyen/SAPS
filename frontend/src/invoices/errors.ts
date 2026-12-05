import { ApiError } from "../api/client";

/** The problem detail of an API error, or a general message (network and other errors). */
/** SAPS-48 BR-06: the SAPS API answers 503 when MuleSoft or the ERP cannot be reached. */
export const ERP_UNAVAILABLE = "The ERP cannot be reached. Try again in a few minutes.";

export function errorMessage(caught: unknown): string {
  if (isErpUnavailable(caught) && !caught.problem?.detail) return ERP_UNAVAILABLE;
  if (caught instanceof ApiError && caught.status !== 0) {
    // field errors (422) are listed after the detail, e.g. what a non-PO review still misses (SAPS-50)
    const errors = (caught.problem as { errors?: { message: string }[] } | undefined)?.errors ?? [];
    return [caught.message, ...errors.map((e) => e.message)].join(" ");
  }
  return "Something went wrong. Check the connection and try again.";
}

export function isStale(caught: unknown): boolean {
  return caught instanceof ApiError && caught.status === 412;
}

export function isErpUnavailable(caught: unknown): caught is ApiError {
  return caught instanceof ApiError && caught.status === 503;
}
