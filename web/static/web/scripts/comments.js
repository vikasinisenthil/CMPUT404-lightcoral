document.addEventListener('DOMContentLoaded', async () => {
  const overlay = document.getElementById('comment-overlay');
  const content = document.getElementById('comment-content');

  // prevent errors on pages without overlay
  if (!overlay || !content) return;

  function renderMarkdown(root = content) {
    // helper for markdown rendering
    if (!window.marked) return;
    root.querySelectorAll('.md-content').forEach(el => {
      if (el.dataset.ct === 'text/markdown') {
        el.innerHTML = window.marked.parse(el.textContent);
      }
    });
  }

  document.addEventListener('click', async (e) => {
    // Use event delegation so dynamically loaded comment buttons still work
    const btn = e.target.closest('.comment-button');
    if (!btn) return;

    const authorId = btn.dataset.authorId;
    const entryId = btn.dataset.entryId;

    if (!authorId || !entryId) {
      console.warn("Missing dataset on comment button", btn);
      return;
    }

    const author_serial = get_last_serial_from_fqid(authorId);
    const entry_serial = get_last_serial_from_fqid(entryId);

    try {
      const htmlRes = await fetch(`/authors/${author_serial}/entries/${entry_serial}/comments/`);
      if (!htmlRes.ok) throw new Error('Failed to load comment modal');
      const html = await htmlRes.text();
      content.innerHTML = html;

      const postBody = content.querySelector('.post-content');
      if (postBody && postBody.dataset.ct === 'text/markdown') {
        postBody.innerHTML = window.marked.parse(postBody.innerText);
      }

      const res = await fetch(`/api/authors/${author_serial}/entries/${entry_serial}/comments/?page=1&size=5`);
      
      if (!res.ok) {
        const commentsContainer = content.querySelector("#comments-container");
        if (res.status === 403 && commentsContainer) {
          commentsContainer.innerHTML = `<p class="error-text">Only friends can view or post comments on this entry.</p>`;
          overlay.classList.remove("hidden");
          overlay.style.display = "flex";
          document.body.classList.add("modal-open");
          return;
        }
        if (res.status === 404 && commentsContainer) {
          commentsContainer.innerHTML = `<p class="error-text">Comments unavailable — this post might be deleted.</p>`;
          overlay.classList.remove("hidden");
          overlay.style.display = "flex";
          document.body.classList.add("modal-open");
          return;
        }
        if (res.status === 401) {
          window.location.href = "/login/";
          return;
        }
        throw new Error(`Failed to fetch comments: ${res.status}`);
      }
      const data = await res.json();

      const comments = data.src;  

      const commentsContainer = content.querySelector('#comments-container');
      if (commentsContainer) {
        // compute if we should enable "load more"
        const hasMore = data.count > comments.length;

        // store current page number
        commentsContainer.dataset.page = data.page_number;
        commentsContainer.dataset.hasMore = hasMore ? '1' : '0';

        commentsContainer.innerHTML = renderComments(comments, author_serial, entry_serial, hasMore);
      }

      renderMarkdown(content);

      overlay.classList.remove('hidden');
      overlay.style.display = 'flex';
      document.body.classList.add('modal-open');
    } catch (err) {
      console.error('Error fetching comment modal:', err);
    }
  });

  overlay.addEventListener('click', (e) => {
    if (e.target === overlay) {
      overlay.classList.add('hidden');
      overlay.style.display = 'none';
      document.body.classList.remove('modal-open');
      content.innerHTML = '';
    }
  });

  // handle new comment submissions
  document.addEventListener('submit', async (e) => {
    const form = e.target.closest('.comment-form');
    if (!form) return;

    e.preventDefault();

    const entryId = form.dataset.entryId;
    const postAuthorId = form.dataset.authorId;
    const text = form.querySelector('textarea').value.trim();
    if (!text) return;

    const post_author_serial = get_last_serial_from_fqid(postAuthorId);
    const entry_serial = get_last_serial_from_fqid(entryId);

    try {
      const res = await fetch(`/api/authors/${post_author_serial}/entries/${entry_serial}/comments/`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRFToken': document.cookie.split('; ')
            .find(r => r.startsWith('csrftoken='))?.split('=')[1],
        },
        credentials: 'same-origin',
        body: JSON.stringify({ comment: text }),
      });

      if (res.status === 403) {
          alert("You’re not allowed to comment on this entry.");
          return;
      }

      if (res.ok) {
        const refreshed = await fetch(`/api/authors/${post_author_serial}/entries/${entry_serial}/comments/`);
        const newData = await refreshed.json();

        const newComments = newData.src;

        const commentsContainer = content.querySelector('#comments-container');
        if (commentsContainer) {
          const hasMore = newData.count > newComments.length;
          commentsContainer.innerHTML = renderComments(newComments, post_author_serial, entry_serial, hasMore);
          commentsContainer.dataset.hasMore = hasMore ? '1' : '0';
          commentsContainer.dataset.page = 1;
        }

        renderMarkdown(content);

        form.querySelector('textarea').value = '';
      } else {
        console.warn('Failed to post comment:', res.status);
      }
    } catch (err) {
      console.error('Error posting comment:', err);
    }
  });

  document.addEventListener('click', async (e) => {
    const btn = e.target.closest('.load-more-comments');
    if (!btn) return;

    // find the container that holds our comment list
    const commentsContainer = content.querySelector('#comments-container');
    if (!commentsContainer) return;

    // check if more comments even exist
    const page = parseInt(commentsContainer.dataset.page || '1', 10);
    const hasMore = commentsContainer.dataset.hasMore === '1';
    if (!hasMore) return;

    const nextPage = page + 1;
    const post_author_serial = btn.dataset.postAuthorId;
    const entry_serial = btn.dataset.entryId;

    // build backend URL using page-based pagination
    const url = `/api/authors/${post_author_serial}/entries/${entry_serial}/comments/?page=${nextPage}`;

    try {
      const res = await fetch(url);
      if (!res.ok) {
        console.warn("load-more failed with status:", res.status);
        return;
      }

      const data = await res.json();
      const newComments = data.src;

      // insert adjacent HTML ensure we append the new comments
      const list = commentsContainer.querySelector('.comments-section');
      if (list) {
        list.insertAdjacentHTML(
          'beforeend',
          newComments.map(c => {
            const a = c.author || {};
            const name = a.displayName || 'unknown';
            const avatar = a.profileImage || '/static/web/images/icon-profile.svg';
            const comment_author_serial = a.id ? a.id.split('/').pop() : post_author_serial;
            const comment_serial = c.id ? c.id.split('/').pop() : '';

            return `
              <div class="comment">
                <section class="comment-info">
                  <img class="profile-pic" src="${avatar}" alt="profile picture">
                  <div>
                    <p><strong>${name}</strong></p>
                    <p>${c.comment}</p>
                  </div>
                </section>
                <data class="meta-comment-likes">
                  <button class="comment-like-button">
                    <img
                      src="/static/web/images/icon-like.svg"
                      data-like-src="/static/web/images/icon-like.svg"
                      data-like-src-light="/static/web/images/icon-like-light.svg"
                      data-liked-src="/static/web/images/icon-liked.svg"
                      data-liked-src-light="/static/web/images/icon-liked-light.svg"
                      alt="Like comment icon"
                      data-author-id="${comment_author_serial}"
                      data-entry-id="${entry_serial}"
                      data-comment-id="${comment_serial}"
                    >
                  </button>
                  <p class="comment-like-count">${c.likes?.count ?? 0}</p>
                </data>
              </div>
            `;
          }).join('')
        );
      }

      // update markdown after inserting the new HTML
      renderMarkdown(list);

      // update paging
      commentsContainer.dataset.page = nextPage;

      const total = data.count;
      const size = data.size;

      // if still more comments remain
      const stillMore = total > nextPage * size;
      commentsContainer.dataset.hasMore = stillMore ? '1' : '0';

      // remove Load More button if done
      if (!stillMore) {
        btn.remove();
      }

    } catch (err) {
      console.error('load more comments failed', err);
    }
  });


  function renderComments(comments, post_author_serial, entry_serial, hasMore = false) {
    /*
     * Turns JSON into HTML format to be inserted into the overlay
     */
    if (!comments.length) {
      return `<p>No comments yet.</p>`;
    }

    return `
    <section class="comments-section">
      ${comments.map(c => {
      const a = c.author || {};
      const name = a.displayName || a.displayName || 'unknown';
      const avatar = a.profileImage || a.profileImage || '/static/web/images/icon-profile.svg';
      const comment_author_serial = a.id ? a.id.toString().split('/').pop() : post_author_serial;
      const comment_serial = get_last_serial_from_fqid(c.id);

      return `
          <div class="comment">
            <section class="comment-info">
              <img class="profile-pic"
                   src="${avatar}"
                   alt="profile picture">
              <div>
                <p><strong>${name}</strong></p>
                <p>${c.comment}</p>
              </div>
            </section>

            <data class="meta-comment-likes">
              <button class="comment-like-button">
                <img
                  src="/static/web/images/icon-like.svg"
                  data-like-src="/static/web/images/icon-like.svg"
                  data-like-src-light="/static/web/images/icon-like-light.svg"
                  data-liked-src="/static/web/images/icon-liked.svg"
                  data-liked-src-light="/static/web/images/icon-liked-light.svg"
                  alt="Like comment icon"
                  data-author-id="${comment_author_serial}"
                  data-entry-id="${entry_serial}"
                  data-comment-id="${comment_serial}"
                >
              </button>

              <p class="comment-like-count">${c.likes?.count ?? 0}</p>

            </data>
          </div>
        `;
    }).join('')}
    </section>
    ${hasMore ? `<button class="load-more-comments" data-entry-id="${entry_serial}" data-post-author-id="${post_author_serial}">Load more</button>` : ''}
  `;
  }

  // bounce effect for comment-like icons
  document.addEventListener("click", (e) => {
    const icon = e.target.closest(".comment-like-button img");
    if (!icon) return;

    icon.classList.remove("icon-bounce");
    void icon.offsetWidth;
    icon.classList.add("icon-bounce");
  });
});