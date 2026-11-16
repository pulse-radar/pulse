import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";

import type { Attachment } from "./AttachmentsPanel";
import { CommentFilePicker, CommentFiles } from "./CommentAttachments";

function Picker({ onReject }: { onReject: (m: string) => void }) {
  const [files, setFiles] = useState<File[]>([]);
  return <CommentFilePicker files={files} onChange={setFiles} onReject={onReject} />;
}

const file = (name: string, size = 10) => new File([new Uint8Array(size)], name, { type: "image/png" });

describe("Anexos em comentários", () => {
  it("adds, removes and limits files (size and count)", async () => {
    const onReject = vi.fn();
    render(<Picker onReject={onReject} />);
    const input = screen.getByLabelText("Anexar arquivos ao comentário");
    await userEvent.upload(input, [file("a.png"), file("b.png")]);
    expect(screen.getByText("a.png")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Remover a.png" }));
    expect(screen.queryByText("a.png")).toBeNull();

    await userEvent.upload(input, file("grande.png", 11 * 1024 * 1024));
    expect(onReject).toHaveBeenCalledWith("grande.png passa do limite de 10 MB.");
    await userEvent.upload(input, [file("c.png"), file("d.png"), file("e.png"), file("f.png"), file("g.png")]);
    expect(onReject).toHaveBeenLastCalledWith("No máximo 5 arquivos por comentário.");
    expect(screen.getAllByRole("button", { name: /^Remover / })).toHaveLength(5);
  });

  it("shows image thumbnails and file links of a comment", () => {
    const base = { content_type: "", extension: null, uploaded_by_name: "Ana", created_at: "", can_delete: true, comment_id: "c1" };
    const items: Attachment[] = [
      { ...base, id: "a1", file_name: "foto.jpg", is_image: true, size_bytes: 2048 },
      { ...base, id: "a2", file_name: "nota.pdf", is_image: false, size_bytes: 3 * 1024 * 1024 },
    ];
    render(<CommentFiles attachments={items} />);
    expect(screen.getByRole("img", { name: "foto.jpg" }).getAttribute("src")).toContain("/attachments/a1/download?inline=true");
    expect(screen.getByRole("link", { name: /nota\.pdf/ }).getAttribute("href")).toContain("/attachments/a2/download");
    expect(screen.getByText("3,0 MB")).toBeTruthy();
  });
});
