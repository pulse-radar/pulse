import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import { renderWithProviders } from "@/test/utils";

import { describeRecurrence, RecurrencePicker, type RecurrenceRule } from "./RecurrencePicker";

function Harness({ anchor }: { anchor?: Date }) {
  const [rule, setRule] = useState<RecurrenceRule>(null);
  return (
    <>
      <RecurrencePicker value={rule} onChange={setRule} anchor={anchor} />
      <output data-testid="rule">{rule ?? "none"}</output>
    </>
  );
}

describe("RecurrencePicker", () => {
  it("builds the API rules from the choices", async () => {
    // 2026-11-20 is a Friday (weekday 4)
    renderWithProviders(<Harness anchor={new Date("2026-11-20T12:00:00")} />);
    const select = screen.getByLabelText("Repetir");
    await userEvent.selectOptions(select, "WEEKLY");
    expect(screen.getByTestId("rule").textContent).toBe("WEEKLY:4");
    await userEvent.click(screen.getByRole("button", { name: "Seg" }));
    expect(screen.getByTestId("rule").textContent).toBe("WEEKLY:0,4");
    expect(screen.getByText(/Toda segunda e sexta/)).toBeTruthy();

    await userEvent.selectOptions(select, "MONTHLY");
    expect(screen.getByTestId("rule").textContent).toBe("MONTHLY:20");
    await userEvent.selectOptions(select, "WEEKDAYS");
    expect(screen.getByTestId("rule").textContent).toBe("WEEKDAYS");
    await userEvent.selectOptions(select, "NONE");
    expect(screen.getByTestId("rule").textContent).toBe("none");
  });

  it("describes rules in Portuguese", () => {
    expect(describeRecurrence("DAILY")).toBe("Todo dia");
    expect(describeRecurrence("WEEKLY:5")).toBe("Todo sábado");
    expect(describeRecurrence("MONTHLY:5")).toBe("Todo mês no dia 5");
    expect(describeRecurrence(null)).toBeNull();
  });
});
