import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { initials } from "@/layouts/AppShell";
import { CountUp } from "@/shared/ui";

import { activityLabel, greeting } from "./DashboardPage";

describe("dashboard helpers", () => {
  it("greets by time of day", () => {
    expect(greeting(new Date(2026, 10, 15, 3))).toBe("Boa madrugada");
    expect(greeting(new Date(2026, 10, 15, 9))).toBe("Bom dia");
    expect(greeting(new Date(2026, 10, 15, 14))).toBe("Boa tarde");
    expect(greeting(new Date(2026, 10, 15, 21))).toBe("Boa noite");
  });

  it("humanizes activity actions instead of showing raw codes", () => {
    expect(activityLabel({ action: "IMPORT_CANCELLED" })).toBe("cancelou uma importação");
    expect(activityLabel({ action: "TASK_IMPORTED" })).toBe("importou a tarefa");
    expect(activityLabel({ action: "SOMETHING_NEW" })).toBe("something new");
  });

  it("builds avatar initials", () => {
    expect(initials("Ana Beatriz Gestora")).toBe("AG");
    expect(initials("Ana")).toBe("A");
    expect(initials("")).toBe("?");
    expect(initials(undefined)).toBe("?");
  });

  it("exposes the final value to assistive tech while counting", () => {
    render(<CountUp value={42} duration={0} />);
    expect(screen.getByLabelText("42")).toBeTruthy();
  });
});
