import { describe, expect, it } from "vitest";
import { migratePrefs } from "./prefs";

describe("migratePrefs", () => {
  it("nasconde le colonne nuove per chi aveva preferenze della Fase 1", () => {
    const p = migratePrefs({ zoom: "week", hidden: ["status"] });
    expect(p.zoom).toBe("week");
    expect(p.hidden).toContain("status");
    expect(p.hidden).toContain("float");
    expect(p.hidden).toContain("var_finish");
    expect(p.hidden).not.toContain("duration");
    expect(p.showCritical).toBe(false);
  });
  it("rispetta le scelte su colonne già note", () => {
    const p = migratePrefs({ hidden: [], known: ["float", "status"] } as never);
    expect(p.hidden).not.toContain("float");
    expect(p.hidden).toContain("late_start");
  });
});
