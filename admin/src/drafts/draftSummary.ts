// Names a new draft's branch, e.g. "draft/2026-12-04-k3x9"
export function newDraftBranchName(
  now: Date = new Date(),
  suffix: string = Math.random().toString(36).slice(2, 6),
): string {
  return `draft/${now.toISOString().slice(0, 10)}-${suffix}`;
}

// A commit message's first line, e.g. "Update camera: Nikon FE"
export const subjectOf = (message: string): string => message.split("\n")[0].trim();

// The distinct changes in a draft, in the order they were first saved
export function changeSubjects(messages: string[]): string[] {
  return [...new Set(messages.map(subjectOf).filter(Boolean))];
}

export interface DraftSummary {
  title: string;
  body: string;
}

// The pull request for a draft, described from its saved changes. Commit
// message bodies carry details for the reviewer, such as where to find a file
// that needs uploading.
export function summarizeDraft(messages: string[], username: string): DraftSummary {
  const subjects = changeSubjects(messages);
  const title =
    subjects.length <= 1
      ? subjects[0] ?? "Content updates"
      : `${subjects[0]} and ${subjects.length - 1} more`;

  const details = messages
    .map((message) => message.split("\n").slice(1).join("\n").trim())
    .filter(Boolean);

  const body = [
    "## Changes",
    ...subjects.map((subject) => `- ${subject}`),
    ...(details.length > 0 ? ["", "## Notes for the reviewer", ...[...new Set(details)]] : []),
    "",
    `Submitted via the admin editor by @${username}.`,
  ].join("\n");

  return { title, body };
}
