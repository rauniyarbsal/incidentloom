import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Dialog } from "./dialog";

describe("Dialog", () => {
  it("labels the modal, traps tab focus, and closes with Escape", () => {
    const close = vi.fn();
    render(
      <Dialog onClose={close} labelledBy="dialog-title">
        <div className="modal-panel">
          <h2 id="dialog-title">Add evidence</h2>
          <button>First action</button>
          <button>Last action</button>
        </div>
      </Dialog>,
    );

    const dialog = screen.getByRole("dialog", { name: "Add evidence" });
    const first = screen.getByRole("button", { name: "First action" });
    const last = screen.getByRole("button", { name: "Last action" });
    expect(dialog).toHaveAttribute("aria-modal", "true");
    expect(first).toHaveFocus();

    last.focus();
    fireEvent.keyDown(document, { key: "Tab" });
    expect(first).toHaveFocus();

    fireEvent.keyDown(document, { key: "Escape" });
    expect(close).toHaveBeenCalledOnce();
  });
});
