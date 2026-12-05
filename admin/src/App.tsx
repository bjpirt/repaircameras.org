import { useEffect } from "react";
import {
  createBrowserRouter,
  Navigate,
  RouterProvider,
  Outlet,
  useNavigate,
  useParams,
  type RouteObject,
} from "react-router";
import { isSection } from "@shared/sections";
import { useAuth } from "./hooks/useAuth";
import { takeReturnRoute } from "./returnRoute";
import { SessionProvider } from "./session";
import { ContentIndexProvider } from "./content/ContentIndexContext";
import { DraftProvider } from "./drafts/DraftContext";
import DraftBar from "./drafts/DraftBar";
import ContentList from "./pages/ContentList";
import FileEditor from "./pages/FileEditor";
import LinkEditor from "./pages/LinkEditor";
import ResourceList from "./pages/ResourceList";
import ItemEditor from "./pages/ItemEditor";
import ManufacturerEditor from "./pages/ManufacturerEditor";
import PublicationEditor from "./pages/PublicationEditor";
import "./styles/editor.css";
import "./App.css";

function AuthGate() {
  const { state, login, logout } = useAuth();
  const navigate = useNavigate();

  // Once signed in, go back to the page that was being opened
  const signedIn = state.status === "authenticated";
  useEffect(() => {
    if (!signedIn) return;
    const route = takeReturnRoute();
    if (route) navigate(route, { replace: true });
  }, [signedIn, navigate]);

  if (state.status === "idle") {
    return (
      <div className="login-screen">
        <div className="login-card">
          <h1>Contribute to Repair Cameras</h1>
          <p className="login-intro">
            Help build a free resource for anyone repairing film cameras. You
            can add cameras, lenses and manufacturers, or edit existing pages.
          </p>
          <div className="login-steps">
            <h2>How it works</h2>
            <ol>
              <li>
                Sign in with a free{" "}
                <a
                  href="https://github.com/"
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  GitHub account
                </a>
              </li>
              <li>Make your edits using the online editor</li>
              <li>Submit your changes for review</li>
              <li>
                A site maintainer checks everything over and your changes go
                live
              </li>
            </ol>
          </div>
          <button onClick={login} className="login-button">
            Sign in with GitHub
          </button>
          <p className="login-note">
            GitHub is free to sign up. It's used to identify contributors and
            manage edits.
          </p>
        </div>
      </div>
    );
  }

  if (state.status === "authenticating") {
    return <div className="loading">Signing in...</div>;
  }

  if (state.status === "error") {
    return (
      <div className="error-screen">
        <p>Authentication error: {state.message}</p>
        <button onClick={login}>Try again</button>
      </div>
    );
  }

  return (
    <div className="admin-shell">
      <header className="admin-header">
        <h1>Repair Cameras Admin</h1>
        <div className="user-info">
          <img src={state.user.avatar_url} alt="" width={32} height={32} />
          <span>{state.user.login}</span>
          <button onClick={logout}>Sign out</button>
        </div>
      </header>
      <SessionProvider session={{ token: state.token, username: state.user.login }}>
        <ContentIndexProvider>
          <DraftProvider>
            <main>
              <DraftBar />
              <Outlet />
            </main>
          </DraftProvider>
        </ContentIndexProvider>
      </SessionProvider>
    </div>
  );
}

function NotFound() {
  return (
    <div className="error-screen">
      <p>There's nothing here.</p>
    </div>
  );
}

// Keyed by id, so moving between files or links starts a fresh editor
function FileRoute() {
  return <FileEditor key={useParams().id} />;
}

function LinkRoute() {
  return <LinkEditor key={useParams().id} />;
}

function PublicationRoute() {
  return <PublicationEditor key={useParams().id} />;
}

// Routes mirror the site's URLs, so /cameras/nikon/fe/ on the site is edited
// at /admin/cameras/nikon/fe. Each page is keyed by its address so moving
// between pages starts a fresh editor.
function SectionRoute({ page }: { page: "list" | "newItem" | "manufacturer" | "item" }) {
  const params = useParams();
  const { section } = params;
  if (!isSection(section)) return <NotFound />;

  const key = `${section}/${params.manufacturer ?? ""}/${params.model ?? ""}`;
  switch (page) {
    case "list":
      return <ContentList section={section} />;
    case "newItem":
    case "item":
      return <ItemEditor key={key} section={section} />;
    case "manufacturer":
      return <ManufacturerEditor key={key} section={section} />;
  }
}

export const appRoutes: RouteObject[] = [
  {
    path: "/",
    element: <AuthGate />,
    children: [
      { index: true, element: <Navigate to="/cameras" replace /> },
      { path: "manufacturers/new", element: <ManufacturerEditor /> },
      { path: "files", element: <ResourceList kind="files" /> },
      { path: "files/:id", element: <FileRoute /> },
      { path: "links", element: <ResourceList kind="links" /> },
      { path: "links/:id", element: <LinkRoute /> },
      { path: "publications", element: <ResourceList kind="publications" /> },
      { path: "publications/new", element: <PublicationEditor /> },
      { path: "publications/:id", element: <PublicationRoute /> },
      { path: ":section", element: <SectionRoute page="list" /> },
      { path: ":section/new", element: <SectionRoute page="newItem" /> },
      { path: ":section/:manufacturer", element: <SectionRoute page="manufacturer" /> },
      { path: ":section/:manufacturer/:model", element: <SectionRoute page="item" /> },
      { path: "*", element: <NotFound /> },
    ],
  },
];

const router = createBrowserRouter(appRoutes, { basename: "/admin" });

export default function App() {
  return <RouterProvider router={router} />;
}
