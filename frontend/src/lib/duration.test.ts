import { describe, expect, it } from "vitest";
import { fmtDuration, fmtLag, fmtPredecessor, fmtWorkDays, parseDuration, parseDurationEx, parsePredecessors } from "./duration";
import { parseItNumber } from "./format";

describe("durate", () => {
  it("interpreta unità diverse", () => {
    expect(parseDuration("3", 8)).toBe(1440);
    expect(parseDuration("1,5g", 8)).toBe(720);
    expect(parseDuration("4h", 8)).toBe(240);
    expect(parseDuration("30 min", 8)).toBe(30);
    expect(parseDuration("2 sett", 8)).toBe(4800);
    expect(parseDuration("-1g", 8)).toBe(-480);
    expect(parseDuration("abc", 8)).toBeNull();
    expect(parseDurationEx("2 gt", 8)).toEqual({ minutes: 2880, elapsed: true });
    expect(parseDurationEx("6ht", 8)).toEqual({ minutes: 360, elapsed: true });
    expect(parseDurationEx("2", 8)).toEqual({ minutes: 960, elapsed: false });
  });

  it("formatta in giorni con virgola", () => {
    expect(fmtDuration(720, 8)).toBe("1,5 g");
    expect(fmtDuration(0, 8)).toBe("0 g");
    expect(fmtLag(960, 8)).toBe("+2 g");
    expect(fmtLag(-240, 8)).toBe("-4 h");
    expect(fmtDuration(2880, 8, true)).toBe("2 gt");
    expect(fmtWorkDays(-960, 8, true)).toBe("-2 g");
    expect(fmtWorkDays(240, 8, true)).toBe("+0,5 g");
  });

  it("interpreta la colonna predecessori", () => {
    expect(parsePredecessors("1.2; 3SS+2g; 4FF-4h", 8)).toEqual([
      { wbs: "1.2", type: "FS", lagMinutes: 0, lagElapsed: false },
      { wbs: "3", type: "SS", lagMinutes: 960, lagElapsed: false },
      { wbs: "4", type: "FF", lagMinutes: -240, lagElapsed: false },
    ]);
    expect(parsePredecessors("2II", 8)).toEqual([{ wbs: "2", type: "SS", lagMinutes: 0, lagElapsed: false }]);
    expect(parsePredecessors("5+3gt", 8)).toEqual([{ wbs: "5", type: "FS", lagMinutes: 4320, lagElapsed: true }]);
    expect(fmtPredecessor("5", "FS", 4320, 8, true)).toBe("5FS+3gt");
    expect(typeof parsePredecessors("xx", 8)).toBe("string");
    expect(fmtPredecessor("3", "SS", 960, 8)).toBe("3SS+2g");
    expect(fmtPredecessor("3", "FS", 0, 8)).toBe("3");
  });

  it("numeri italiani", () => {
    expect(parseItNumber("12.500,50")).toBe(12500.5);
    expect(parseItNumber("3.5")).toBe(3.5);
    expect(parseItNumber("x")).toBeNull();
  });
});
