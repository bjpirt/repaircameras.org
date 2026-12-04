import { describe, it, expect, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import ThumbnailInput from "./ThumbnailInput";

describe("ThumbnailInput", () => {
  it("takes an uploaded image", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<ThumbnailInput preview={null} onChange={onChange} />);
    const image = new File(["jpg"], "cover.jpg", { type: "image/jpeg" });

    await user.upload(screen.getByLabelText("Upload thumbnail"), image);

    expect(onChange).toHaveBeenCalledWith(image, "blob:preview");
  });

  it("takes a pasted image", () => {
    const onChange = vi.fn();
    render(<ThumbnailInput preview={null} onChange={onChange} />);
    const image = new File(["png"], "paste.png", { type: "image/png" });

    fireEvent.paste(screen.getByText("Paste image here or click to upload"), {
      clipboardData: { items: [{ type: "image/png", getAsFile: () => image }] },
    });

    expect(onChange).toHaveBeenCalledWith(image, "blob:preview");
  });

  it("shows the chosen image", () => {
    render(<ThumbnailInput preview="blob:chosen" onChange={vi.fn()} label="Cover" />);
    expect(screen.getByAltText("Cover preview")).toHaveAttribute("src", "blob:chosen");
  });
});
