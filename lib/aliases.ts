// The line shown under a model's name for the other names it was sold under,
// e.g. "Also known as N55" or "Also known as N60, N65 and N70"
export function alsoKnownAs(aliases: readonly string[] | undefined): string | undefined {
  const names = (aliases ?? []).map((alias) => alias.trim()).filter(Boolean);
  if (names.length === 0) return undefined;

  const list =
    names.length === 1
      ? names[0]
      : `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
  return `Also known as ${list}`;
}
