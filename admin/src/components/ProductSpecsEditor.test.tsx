import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { createInitialState } from "../pages/productEditorReducer";
import { testIndex } from "../test-utils";
import ProductSpecsEditor from "./ProductSpecsEditor";

const show = (mounts: string[]) =>
  render(
    <ProductSpecsEditor
      product={{ ...createInitialState(), productType: "film-cameras", mounts }}
      vocabularies={testIndex().specs}
      removed={[]}
      notes={{ mounts: "none: fixed lens" }}
      onAdd={vi.fn()}
      onRemove={vi.fn()}
      onType={vi.fn()}
    />,
  );

describe("ProductSpecsEditor", () => {
  it("says why a spec is blank", () => {
    show([]);
    expect(screen.getByText("Lens mount is blank after checking (none: fixed lens)")).toBeInTheDocument();
  });

  it("stops saying so once it's filled in", () => {
    show(["nikon-f"]);
    expect(screen.queryByText(/blank after checking/)).not.toBeInTheDocument();
  });
});
