import { describe, expect, it } from "vitest";
import { TimeScale } from "./timeScale";

const origin = new Date(2026, 11, 7); // lunedì 7/12/2026

describe("TimeScale", () => {
  it("mappa la finestra lavorativa sull'intera colonna del giorno", () => {
    const ts = new TimeScale(origin, new Date(2027, 0, 31), "day");
    expect(ts.x("2026-12-07T08:00:00")).toBe(0);
    expect(ts.x("2026-12-07T17:00:00")).toBe(32);
    expect(ts.x("2026-12-11T17:00:00")).toBe(5 * 32);
    expect(ts.x("2026-12-07T12:30:00")).toBeCloseTo(16);
  });

  it("arrotonda al confine di giorno nei trascinamenti", () => {
    const ts = new TimeScale(origin, new Date(2027, 0, 31), "day");
    expect(ts.dateAt(32 * 3 + 10)).toBe("2026-12-10T00:00:00");
    expect(ts.dateAt(32 * 3 + 20)).toBe("2026-12-11T00:00:00");
  });

  it("zoom ore: passo di 30 minuti", () => {
    const ts = new TimeScale(origin, new Date(2026, 11, 20), "hour");
    const ppd = ts.pxPerDay;
    expect(ts.dateAt(0)).toBe("2026-12-07T08:00:00");
    expect(ts.dateAt(ppd / 2)).toBe("2026-12-07T12:30:00");
    expect(ts.dateAt(ppd + 1)).toBe("2026-12-08T08:00:00");
  });

  it("genera intestazioni coerenti", () => {
    const ts = new TimeScale(origin, new Date(2026, 11, 31), "day");
    const [top, bottom] = ts.headers();
    expect(bottom).toHaveLength(25);
    expect(top[0].label.toLowerCase()).toContain("dicembre");
    const tsW = new TimeScale(origin, new Date(2027, 2, 31), "week");
    expect(tsW.headers()[1][0].label).toMatch(/50/);
  });
});
