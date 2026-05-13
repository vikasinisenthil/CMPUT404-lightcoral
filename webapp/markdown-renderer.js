import { marked } from "marked";

/**
 * Render markdown for any element with class "md-content".
 * We read text with .textContent (safe), render if data-ct === "text/markdown",
 * otherwise leave it as plain text (or convert newlines to <br>).
 */

function looksLikeMarkdown(s) {
  return [
    /^#{1,6}\s/m,            // headings
    /\*\*.+?\*\*/s,          // bold
    /[_*]{1,2}.+?[_*]{1,2}/s,// italic/bold
    /`{1,3}[\s\S]+?`{1,3}/,  // code ticks/fenced
    /\[.+?\]\(.+?\)/,        // links
    /^>\s/m,                 // blockquote
    /^(\s*[-*]\s|\s*\d+\.\s)/m // lists
  ].some(r => r.test(s || ""));
}

window.addEventListener("load", () => {
  const nodes = document.getElementsByClassName("md-content");
  for (const el of nodes) {
    const ct = (el.dataset.ct || "text/plain").toLowerCase();
    const raw = el.textContent || "";

    const shouldMarkdown =
      ct === "text/markdown" || (ct === "text/plain" && looksLikeMarkdown(raw));

    el.innerHTML = shouldMarkdown
      ? marked.parse(raw)
      : raw.replace(/\n/g, "<br>");
  }
});
