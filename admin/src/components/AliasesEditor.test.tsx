import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import AliasesEditor from "./AliasesEditor";

describe("AliasesEditor", () => {
  it("adds a name with the button or Enter, then clears the box", async () => {
    const user = userEvent.setup();
    const onAdd = vi.fn();
    render(<AliasesEditor aliases={[]} onAdd={onAdd} onRemove={vi.fn()} />);
    const input = screen.getByLabelText("Another name");

    await user.type(input, "N55");
    await user.click(screen.getByText("Add name"));
    await user.type(input, "N55 QD{Enter}");

    expect(onAdd.mock.calls).toEqual([["N55"], ["N55 QD"]]);
    expect(input).toHaveValue("");
  });

  it("ignores a blank name", async () => {
    const user = userEvent.setup();
    const onAdd = vi.fn();
    render(<AliasesEditor aliases={[]} onAdd={onAdd} onRemove={vi.fn()} />);

    await user.type(screen.getByLabelText("Another name"), "   {Enter}");

    expect(onAdd).not.toHaveBeenCalled();
  });

  it("removes a name", async () => {
    const user = userEvent.setup();
    const onRemove = vi.fn();
    render(<AliasesEditor aliases={["N55"]} onAdd={vi.fn()} onRemove={onRemove} />);

    await user.click(screen.getByLabelText("Remove N55"));

    expect(onRemove).toHaveBeenCalledWith("N55");
  });
});
