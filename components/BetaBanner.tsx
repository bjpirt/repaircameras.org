import { SITE_URL } from "../lib/siteUrl";

export function BetaBanner() {
  return (
    <p class="beta-banner">
      <strong>Beta</strong> This is a preview of the new Repair Cameras.{" "}
      <a href={SITE_URL}>Go to the live site</a>
    </p>
  );
}
