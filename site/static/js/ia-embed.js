// Open the Internet Archive reader where the cover is, across the page, so IA's
// viewer scripts only load for readers who ask for them.
const readLinks = document.querySelectorAll("[data-ia-embed]");
readLinks.forEach((link) => {
  link.addEventListener("click", (event) => {
    // Opening it in a new tab still goes to the Internet Archive
    if (event.metaKey || event.ctrlKey || event.shiftKey) return;
    event.preventDefault();
    const iframe = document.createElement("iframe");
    iframe.src = link.dataset.iaEmbed;
    iframe.title = link.dataset.iaTitle;
    iframe.className = "iaReader-embed";
    iframe.setAttribute("allowfullscreen", "");
    const cover = document.querySelector(".fileCover");
    cover.replaceChildren(iframe);
    cover.classList.add("fileCover-reading");
    document.querySelector(".fileRead").remove();
    cover.scrollIntoView({ block: "nearest" });
    iframe.focus();
  });
});
