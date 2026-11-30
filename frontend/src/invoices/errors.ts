import { ApiError } from "../api/client";

/** The problem detail of an API error, or a general message (network and other errors). */
export function errorMessage(caught: unknown): string {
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
