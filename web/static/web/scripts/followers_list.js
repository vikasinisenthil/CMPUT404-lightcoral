document.addEventListener("DOMContentLoaded", () => {
  const overlay = document.getElementById("follow-overlay");
  const content = document.getElementById("follow-content");

  if (!overlay || !content) return;

  document.addEventListener("click", async (e) => {
    const hit = e.target.closest(".follow-link");
    if (!hit) return;

    const author_serial = hit.dataset.authorSerial;
    const mode = hit.dataset.mode; // followers / following / friends

    // Temporary loading view
    content.innerHTML = `
      <div class="follow-modal-inner">
        <header class="follow-header">
          <h3 id="follow-modal-title">${mode}</h3>
          <button id="follow-close-btn" class="close-btn">&times;</button>
        </header>
        <div class="follow-line"></div>
        <section id="follow-list" class="follow-list">
          <p class="loading-follow">Loading...</p>
        </section>
      </div>
    `;

    // Loads the real template
    const htmlRes = await fetch(`/authors/${author_serial}/${mode}/modal/`);
    if (htmlRes.ok) {
      const html = await htmlRes.text();
      content.innerHTML = html;
    }

    const list = content.querySelector("#follow-list");
    const title = content.querySelector("#follow-modal-title");
    const closeBtn = content.querySelector("#follow-close-btn");

    title.textContent = mode.charAt(0).toUpperCase() + mode.slice(1);
    let data = [];

    if (mode === "followers") {
      const res = await fetch(`/api/authors/${author_serial}/followers/`);
      if (res.ok) {
        const raw = await res.json();
        console.log("RAW FOLLOWER LIST:", raw);

        const arr = raw.followers || [];
        data = arr; 
      }
    }

    if (mode === "following") {
      const res = await fetch(`/api/authors/${author_serial}/following/`);
      if (res.ok) {
        const raw = await res.json();
        console.log("RAW FOLLOWING LIST:", raw);

        let arr = [];

        if (Array.isArray(raw)) {
          arr = raw
            .map(f => f.object) 
            .filter(Boolean);
        }

        // fallback endpoint: ID list
        else if (raw.following) {
          arr = await Promise.all(
            raw.following.map(async fqid => {
              const serial = fqid.split("/").pop();
              const r = await fetch(`/api/authors/${serial}`);
              return r.ok ? r.json() : null;
            })
          );
          arr = arr.filter(Boolean);
        }

        data = arr;
      }
    }

    if (mode === "friends") {
      const res = await fetch(`/api/authors/${author_serial}/follow_data/`);
      if (res.ok) {
        const d = await res.json();

        console.log("[friends] follow_data:", d);

        const followers = new Set(d.followers);
        const following = new Set(d.following);

        const mutual = [...followers].filter(id => following.has(id));

        data = await Promise.all(
          mutual.map(async fqid => {
            const serial = fqid.split("/").pop(); // safe serial
            if (!serial) return null;

            const r = await fetch(`/api/authors/${serial}`);
            if (!r.ok) return null;

            return r.json();
          })
        );

        data = data.filter(Boolean);
      }
    }

    list.innerHTML = renderFollows(data, mode);

    overlay.classList.remove("hidden");
    overlay.style.display = "flex";
    document.body.classList.add("modal-open");

    closeBtn.addEventListener("click", closeFollowModal);

    overlay.addEventListener("click", (e) => {
      if (e.target === overlay) closeFollowModal();
    });
  });

  function closeFollowModal() {
    /*
     * Hides the modal to close it
     */
    overlay.classList.add("hidden");
    overlay.style.display = "none";
    content.innerHTML = ""; // clean modal
    document.body.classList.remove("modal-open");
  }

  function getSerial(id) {
    /*
     * Extracts the serial from id
     */
    if (!id || typeof id !== "string" || !id.includes("/")) return null;
    return id.split("/").pop();
  }

  function renderFollows(users, mode) {
    /*
     * Renders the list of follower / following / friends
     */
    if (!users || users.length === 0) {
      return `<p>No ${mode} found.</p>`;
    }

    return `
      <section class="follow-results">
        ${users
        .map((u) => {
          const name = u.displayName || "Unnamed";
          const avatar =
            u.profileImage || "/static/web/images/icon-profile.svg";
          const serial = getSerial(u.id);

          if (!serial) return "";

          return `
              <div class="follow-user">
                <img class="profile-pic" src="${avatar}">
                <a href="/authors/${serial}">${name}</a>
              </div>
            `;
        })
        .join("")}
      </section>
    `;
  }
});