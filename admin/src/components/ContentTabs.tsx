import { NavLink } from "react-router";

const TABS = [
  { to: "/products", label: "Products" },
  { to: "/files", label: "Files" },
  { to: "/links", label: "Links" },
  { to: "/publications", label: "Publications" },
];

// Switches between the lists of each kind of content
export default function ContentTabs() {
  return (
    <nav className="content-tabs" aria-label="Sections">
      {TABS.map(({ to, label }) => (
        <NavLink key={to} to={to} className="content-tab">
          {label}
        </NavLink>
      ))}
    </nav>
  );
}
