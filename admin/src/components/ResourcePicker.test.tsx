import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import ResourcePicker from "./ResourcePicker";

const links = [
  { id: "nikon-fe-video", title: "Nikon FE teardown", url: "https://example.com/fe" },
  { id: "pentax-k1000-youtube", title: "Pentax K1000 repair", url: "https://example.com/k1000" },
];

describe("ResourcePicker", () => {
  it("shows attached links by title", () => {
    render(<ResourcePicker resources={links} placeholder="Search existing links..." selectedIds={["nikon-fe-video", "unknown-id"]} onAdd={vi.fn()} onRemove={vi.fn()} />);
    expect(screen.getByText("Nikon FE teardown")).toBeInTheDocument();
    expect(screen.getByText("unknown-id")).toBeInTheDocument();
  });

  it("finds links by title and attaches one", async () => {
    const user = userEvent.setup();
    const onAdd = vi.fn();
    render(<ResourcePicker resources={links} placeholder="Search existing links..." selectedIds={[]} onAdd={onAdd} onRemove={vi.fn()} />);

    await user.type(screen.getByPlaceholderText("Search existing links..."), "k1000");
    await user.click(screen.getByText("Pentax K1000 repair"));

    expect(onAdd).toHaveBeenCalledWith("pentax-k1000-youtube");
  });

  it("doesn't offer links that are already attached", async () => {
    const user = userEvent.setup();
    render(<ResourcePicker resources={links} placeholder="Search existing links..." selectedIds={["nikon-fe-video"]} onAdd={vi.fn()} onRemove={vi.fn()} />);

    await user.type(screen.getByPlaceholderText("Search existing links..."), "teardown");

    expect(screen.queryByRole("button", { name: "Nikon FE teardown" })).not.toBeInTheDocument();
  });

  it("detaches a link", async () => {
    const user = userEvent.setup();
    const onRemove = vi.fn();
    render(<ResourcePicker resources={links} placeholder="Search existing links..." selectedIds={["nikon-fe-video"]} onAdd={vi.fn()} onRemove={onRemove} />);

    await user.click(screen.getByLabelText("Remove Nikon FE teardown"));

    expect(onRemove).toHaveBeenCalledWith("nikon-fe-video");
  });
});
