// Remembers each contributor's current draft between visits. The draft itself
// lives on GitHub as a branch; this only records which branch it is.

export interface Draft {
  // Whose repo the branch is on: the contributor's fork, or the repo itself
  // for the owner
  forkOwner: string;
  branchName: string;
}

const storageKey = (username: string) => `rc_admin_draft:${username.toLowerCase()}`;

const isDraft = (value: unknown): value is Draft =>
  typeof value === "object" &&
  value !== null &&
  typeof (value as Draft).forkOwner === "string" &&
  typeof (value as Draft).branchName === "string";

// Storage can be unavailable (private browsing, blocked site data), in which
// case the draft just isn't remembered
export function loadDraft(username: string): Draft | null {
  try {
    const stored = localStorage.getItem(storageKey(username));
    const parsed: unknown = stored ? JSON.parse(stored) : null;
    return isDraft(parsed) ? parsed : null;
  } catch {
    return null;
  }
}

export function storeDraft(username: string, draft: Draft): void {
  try {
    localStorage.setItem(storageKey(username), JSON.stringify(draft));
  } catch {
    // Not remembered; the draft still works for this visit
  }
}

export function forgetDraft(username: string): void {
  try {
    localStorage.removeItem(storageKey(username));
  } catch {
    // Nothing to forget
  }
}
