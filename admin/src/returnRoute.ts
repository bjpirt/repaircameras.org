// Signing in goes to GitHub and comes back to /admin/, which would lose the
// page a contributor was opening (e.g. /cameras/nikon/fe from an "Edit this
// page" link). Remember it before signing in and go back to it afterwards.

const BASE = "/admin";
const RETURN_KEY = "rc_admin_return_to";

// Only paths within the admin, so a stored value can't send anyone elsewhere
const isAdminRoute = (route: string | null): route is string =>
  typeof route === "string" && route.startsWith("/") && !route.startsWith("//");

// The admin route of an address, e.g. "/cameras/nikon/fe"
export function routeOf(location: Pick<Location, "pathname" | "search" | "hash">): string {
  const path = location.pathname.startsWith(BASE) ? location.pathname.slice(BASE.length) : location.pathname;
  return `${path || "/"}${location.search}${location.hash}`;
}

// Session storage can be unavailable; signing in then returns to the start page
export function rememberReturnRoute(route: string): void {
  if (!isAdminRoute(route) || route === "/") return;
  try {
    sessionStorage.setItem(RETURN_KEY, route);
  } catch {
    // Not kept
  }
}

// The remembered route, once: it's forgotten as it's read
export function takeReturnRoute(): string | null {
  try {
    const route = sessionStorage.getItem(RETURN_KEY);
    sessionStorage.removeItem(RETURN_KEY);
    return isAdminRoute(route) ? route : null;
  } catch {
    return null;
  }
}
