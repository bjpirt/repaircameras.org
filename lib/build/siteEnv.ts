// Which site is being built: the live one, or the beta at
// beta.repaircameras.org (SITE_ENV=beta), which search engines are kept out of
// and which has no admin.

type Env = Record<string, string | undefined>;

export const isBeta = (env: Env = process.env): boolean => {
  const siteEnv = env.SITE_ENV;
  if (!siteEnv) return false;
  if (siteEnv === "beta") return true;
  // A misspelt value would otherwise build a beta that search engines index
  throw new Error(`SITE_ENV is "${siteEnv}": it must be "beta", or unset for the live site`);
};
