import { describe, expect, it } from "vitest";

import { decimal, exceptionText, refusedCodes, text, timestamp } from "./format";

describe("format", () => {
  it("names the codes that cannot be accepted as is, once and in order", () => {
    expect(refusedCodes(["EX10", "EX2", "EX3", "EX3", "EX9", "EX6", "EX7"])).toEqual(["EX3", "EX10"]);
    expect(refusedCodes(["EX13", "EX11", "EX12"])).toEqual(["EX11", "EX12", "EX13"]); // DEC-068
    expect(refusedCodes(["EX14", "EX15", "EX6"])).toEqual([]); // DEC-072, DEC-073
    expect(refusedCodes(["EX2", "EX6"])).toEqual([]);
  });

  it.each([
    ["20.6000", 2, "20.60"],
    ["300.00", 2, "300.00"],
    ["4.000", 0, "4"],
    ["4.500", 0, "4.5"],
    ["12", 2, "12.00"],
    [null, 2, "—"],
    [undefined, 2, "—"],
  ])("shows %s with %i decimals as %s", (value, places, shown) => {
    expect(decimal(value, places)).toBe(shown);
  });

  it("shows timestamps in UTC and empty values as a dash", () => {
    expect(timestamp("2026-12-15T09:30:12.345Z")).toBe("2026-12-15 09:30 UTC");
    expect(text(null)).toBe("—");
    expect(text("")).toBe("—");
    expect(text(3)).toBe("3");
  });

  it("does not repeat the exception title when the message starts with it", () => {
    expect(exceptionText("EX2", "Non-PO invoice: manual review is required.")).toBe(
      "Non-PO invoice: manual review is required.",
    );
    expect(exceptionText("EX14", "Line 1: PO 1100027 is dated 2027-08-10.")).toBe(
      "Late PO: Line 1: PO 1100027 is dated 2027-08-10.",
    ); // DEC-072
    expect(exceptionText("EX15", "The invoice has no invoice date.")).toBe(
      "Delayed invoice: The invoice has no invoice date.",
    ); // DEC-073
    expect(exceptionText("EX6", "Line 1: unit price 20.6 USD differs.")).toBe(
      "Unit price outside tolerance: Line 1: unit price 20.6 USD differs.",
    );
  });
});
