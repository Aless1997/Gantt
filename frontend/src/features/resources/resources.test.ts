import { describe, expect, it } from "vitest";
import { rowsToItems } from "../gantt/AssignmentsEditor";
import { satClass } from "./LoadView";

describe("rowsToItems", () => {
  it("usa le unità percentuali o le ore se modificate", () => {
    expect(
      rowsToItems([
        { resource_id: 1, units: "50", hours: "", hoursEdited: false, role: " Saldatore " },
        { resource_id: 2, units: "", hours: "12,5", hoursEdited: true, role: "" },
        { resource_id: "", units: "100", hours: "", hoursEdited: false, role: "" },
      ]),
    ).toEqual([
      { resource_id: 1, units: 0.5, role: "Saldatore" },
      { resource_id: 2, work_hours: 12.5, role: null },
    ]);
  });
  it("segnala valori non validi", () => {
    expect(typeof rowsToItems([{ resource_id: 1, units: "0", hours: "", hoursEdited: false, role: "" }])).toBe("string");
    expect(typeof rowsToItems([{ resource_id: 1, units: "", hours: "x", hoursEdited: true, role: "" }])).toBe("string");
  });
});

describe("satClass", () => {
  const c = (available: number, assigned: number, overload = 0) => ({
    available, assigned, saturation: available ? (assigned / available) * 100 : null, overload_hours: overload, overloaded_days: overload ? 1 : 0,
  });
  it("classifica la saturazione", () => {
    expect(satClass(c(0, 0))).toBe("sat-off");
    expect(satClass(c(8, 0))).toBe("sat-idle");
    expect(satClass(c(8, 4))).toBe("sat-ok");
    expect(satClass(c(8, 8))).toBe("sat-high");
    expect(satClass(c(8, 12, 4))).toBe("sat-over");
    expect(satClass(c(0, 4, 4))).toBe("sat-over");
  });
});
