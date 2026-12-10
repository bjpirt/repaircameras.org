import { describe, it, expect } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import ProductList from "./ProductList";
import { renderRoutes } from "../test-utils";

const routes = [{ path: "/products", element: <ProductList /> }];

describe("ProductList", () => {
  it("lists makes and their products, with each product's type", async () => {
    renderRoutes(routes, "/products");
    expect(await screen.findByRole("link", { name: "Canon" })).toHaveAttribute("href", "/products/canon");
    expect(screen.getByRole("link", { name: /EF 24mm f\/2\.8/ })).toHaveAttribute("href", "/products/canon/ef-24mm-f2-8");
    expect(screen.getByRole("link", { name: /EF 24mm/ })).toHaveTextContent("Lenses");
  });

  it("narrows the list as you search", async () => {
    const user = userEvent.setup();
    renderRoutes(routes, "/products");
    await user.type(await screen.findByLabelText("Search products"), "n55");
    expect(screen.getByRole("link", { name: /F55/ })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /^FE/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Canon" })).not.toBeInTheDocument();
  });
});
