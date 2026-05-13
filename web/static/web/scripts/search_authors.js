function getCookie(name) {
  const value = `; ${document.cookie}`;
  const parts = value.split(`; ${name}=`);
  if (parts.length === 2) return parts.pop().split(";").shift();
  return null;
}

document.addEventListener("DOMContentLoaded", () => {
  const authorSearchInput = document.querySelector("#author-search-input");
  const authorSearchResults = document.querySelector("#author-search-results");
  const authorSearchButton = document.querySelector("#author-search-button");
  const authorSearchResTemplate = document.querySelector("#author-search-template");

  if (!authorSearchInput || !authorSearchResults || !authorSearchButton) {
    return;
  }

  const csrfToken = getCookie("csrftoken");
  const currAuthorSerial = window.CURRENT_AUTHOR_ID; // the local serial from body data

  // --- SEARCH CLICK ---
  authorSearchButton.addEventListener("click", async () => {
    const authorQuery = authorSearchInput.value.trim();
    if (!authorQuery) {
      authorSearchResults.style.display = "none";
      return;
    }
    
    authorSearchResults.textContent = "Searching...";

    try {
      const res = await fetch("/api/authors/?search=" + encodeURIComponent(authorQuery));
      const authorsData = await res.json();
      const matchingAuthors = authorsData.authors || [];

      // Filter out the current local author (by serial)
      const authorsNoCurr = matchingAuthors.filter((author) => {
        return author.id !== currAuthorSerial;
      });

      if (authorsNoCurr.length === 0) {
        authorSearchResults.textContent = "No authors matching.";
        return;
      }

      // Clear old results
      authorSearchResults.innerHTML = "";

      for (const foundAuthor of authorsNoCurr) {
        const authorHtmlClone = authorSearchResTemplate.content.cloneNode(true);

        const li = authorHtmlClone.querySelector(".search-res-item");
        const authorPic = authorHtmlClone.querySelector(".search-res-pic");
        const authorNameLink = authorHtmlClone.querySelector(".search-res-name");
        const authorHostEl = authorHtmlClone.querySelector(".search-res-host");

        // Store full FQID so we can POST /follow/ to it
        li.dataset.authorId = foundAuthor.id;

        authorPic.src = foundAuthor.profileImage || "/static/web/images/icon-profile.svg";
        authorPic.alt = foundAuthor.displayName;

        const serial = foundAuthor.id.split("/").pop();
        authorNameLink.href = `/authors/${serial}`;
        authorNameLink.textContent = foundAuthor.displayName;

        // show which node this author is from
        authorHostEl.textContent = foundAuthor.host || "";

        authorSearchResults.appendChild(authorHtmlClone);
      }
    } catch (err) {
      console.warn("Error fetching authors:", err);
      authorSearchResults.textContent = "Error while searching.";
    }
  });

  // --- FOLLOW BUTTON CLICK (event delegation on the results container) ---
  authorSearchResults.addEventListener("click", async (event) => {
    const followBtn = event.target.closest(".search-res-follow-btn");
    if (!followBtn) return;

    const li = followBtn.closest(".search-res-item");
    if (!li) return;

    const remoteAuthorId = li.dataset.authorId; // full FQID
    if (!remoteAuthorId) {
      console.warn("Missing data-author-id on search result item.");
      return;
    }

    try {
      followBtn.disabled = true;
      followBtn.textContent = "Following...";

      const res = await fetch(
        `/api/authors/${window.CURRENT_AUTHOR_ID}/following/${encodeURIComponent(remoteAuthorId)}/`, 
        {
          method: "PUT",
          headers: {
            "X-CSRFToken": csrfToken,
            "Content-Type": "application/json",
          },
          credentials: "same-origin"
        }
      );

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        console.warn("Follow error:", res.status, errData);
        followBtn.disabled = false;
        followBtn.textContent = "Follow";
        alert(errData.detail || "Could not send follow request.");
        return;
      }

      const data = await res.json();
      console.log("Follow success:", data);
      followBtn.textContent = "Requested";
      followBtn.disabled = true;
    } catch (err) {
      console.warn("Network error sending follow:", err);
      followBtn.disabled = false;
      followBtn.textContent = "Follow";
      alert("Network error sending follow request.");
    }
  });
});
