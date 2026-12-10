import MarkdownIt from "markdown-it";

// A record's body as HTML, rendered as Eleventy renders a markdown page
const md = new MarkdownIt({ html: true });

export const renderMarkdown = (body: string): string => (body.trim() ? md.render(body) : "");
