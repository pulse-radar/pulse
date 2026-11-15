import { describe, expect, it } from "vitest";

import { applyMove } from "./api";
import type { TaskItem } from "./types";

const t = (id: string, status: TaskItem["status"], position: number) =>
  ({ id, status, position, version: 1 }) as TaskItem;

describe("applyMove (optimistic Kanban reorder)", () => {
  const board = [t("a", "TODO", 0), t("b", "TODO", 1), t("c", "TODO", 2), t("x", "BLOCKED", 0)];

  it("moves a card to another column at the dropped index and renumbers both columns", () => {
    const out = applyMove(board, "b", "BLOCKED", 0);
    const col = (s: string) => out.filter((i) => i.status === s).sort((p, q) => p.position - q.position).map((i) => i.id);
    expect(col("BLOCKED")).toEqual(["b", "x"]);
    expect(col("TODO")).toEqual(["a", "c"]);
    expect(out.find((i) => i.id === "b")?.version).toBe(2);
  });

  it("appends to the end of an empty column", () => {
    const out = applyMove(board, "a", "IN_REVIEW", 99);
    expect(out.find((i) => i.id === "a")).toMatchObject({ status: "IN_REVIEW", position: 0 });
  });

  it("reorders inside the same column like the server", () => {
    const out = applyMove(board, "a", "TODO", 2);
    const col = out.filter((i) => i.status === "TODO").sort((p, q) => p.position - q.position).map((i) => i.id);
    expect(col).toEqual(["b", "c", "a"]);
  });
});
