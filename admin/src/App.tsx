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
import { useAuth } from "./hooks/useAuth";
import { takeReturnRoute } from "./returnRoute";
import { SessionProvider } from "./session";
import { ContentIndexProvider } from "./content/ContentIndexContext";
import { DraftProvider } from "./drafts/DraftContext";
import DraftBar from "./drafts/DraftBar";
import FileEditor from "./pages/FileEditor";
import LinkEditor from "./pages/LinkEditor";
import MakeEditor from "./pages/MakeEditor";
import ProductEditor from "./pages/ProductEditor";
import ProductList from "./pages/ProductList";
import ResourceList from "./pages/ResourceList";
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
            can describe cameras, lenses and other products, add their
            troubleshooting tips and useful links, and edit their makes.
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

// Routes mirror the site's URLs, so /products/nikon/f2/ on the site is edited
// at /admin/products/nikon/f2. Each editor is keyed by its address so moving
// between records starts a fresh one.
function MakeRoute() {
  return <MakeEditor key={useParams().make} />;
}

function ProductRoute() {
  const { make, model } = useParams();
  return <ProductEditor key={`${make}/${model}`} />;
}

export const appRoutes: RouteObject[] = [
  {
    path: "/",
    element: <AuthGate />,
    children: [
      { index: true, element: <Navigate to="/products" replace /> },
      { path: "products", element: <ProductList /> },
      { path: "products/:make", element: <MakeRoute /> },
      { path: "products/:make/:model", element: <ProductRoute /> },
      { path: "files", element: <ResourceList kind="files" /> },
      { path: "files/:id", element: <FileRoute /> },
      { path: "links", element: <ResourceList kind="links" /> },
      { path: "links/:id", element: <LinkRoute /> },
      { path: "publications", element: <ResourceList kind="publications" /> },
      { path: "publications/new", element: <PublicationEditor /> },
      { path: "publications/:id", element: <PublicationRoute /> },
      // The old camera and lens pages are products now
      { path: "cameras/*", element: <Navigate to="/products" replace /> },
      { path: "lenses/*", element: <Navigate to="/products" replace /> },
      { path: "*", element: <NotFound /> },
    ],
  },
];

const router = createBrowserRouter(appRoutes, { basename: "/admin" });

export default function App() {
  return <RouterProvider router={router} />;
}
