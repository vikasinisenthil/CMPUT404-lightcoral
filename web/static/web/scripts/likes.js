document.addEventListener('DOMContentLoaded', () => {
  function getCookie(name) {
    const value = `; ${document.cookie}`;
    const parts = value.split(`; ${name}=`);
    if (parts.length === 2) return parts.pop().split(';').shift();
    return null;
  }

  async function fetchLikes(author_serial, entry_serial, target_serial, type) {
    /* 
     * Fetch likes for each entry or comment so like stays after reload 
     */
    if (!author_serial || !entry_serial || (type === 'comment' && !target_serial)) {
      console.warn(
        `Missing params needed 2 fetch likes: author_serial=${author_serial}, entry_serial=${entry_serial}, target_serial=${target_serial}, type=${type}`
      );
      return []; 
    }

    const url =
      type === 'entry'
        ? `/api/authors/${author_serial}/entries/${entry_serial}/likes`
        : `/api/authors/${author_serial}/comments/${target_serial}/likes`;

    const res = await fetch(url, {
      credentials: 'same-origin'
    });
    if (!res.ok) {
      console.warn(`failed to fetch ${type} likes: ${res.status}`);
      return [];
    }
    const data = await res.json();
    return data.src;  
  }

  async function toggleLike(author_serial, entry_serial, target_serial, liked, type) {
    /* 
     * Toggle like / unlike in backend depending on current state 
     */
    const method = liked ? 'DELETE' : 'POST';
    const url =
      type === 'entry'
        ? `/api/authors/${author_serial}/entries/${entry_serial}/likes`
        : `/api/authors/${author_serial}/comments/${target_serial}/likes`;

    const res = await fetch(url, {
      method,
      headers: { 
        'Content-Type': 'application/json',
        'X-CSRFToken': getCookie('csrftoken') || '',
      },
      credentials: 'same-origin',
    });
    return res;
  }

  function toggleLikeImage(icon, isLiked, likeImagesLight, likeImagesDark) {
    const currentTheme = window.CURRENT_THEME || localStorage.getItem('theme') || 'dark';
    if (isLiked) {
      icon.src = currentTheme === 'light' ? likeImagesLight[1] : likeImagesDark[1];
      icon.classList.add('liked');
    } else {
      icon.src = currentTheme === 'light' ?
      likeImagesLight[0] : likeImagesDark[0];
      icon.classList.remove('liked');
    }
  }

  const resolveLikeAuthor = (like) => {
    if (!like) return null;

    if (typeof like.author === "string") return like.author;        // full URL
    if (typeof like.author === "object") {
      return like.author.id || like.author.url || like.author.host;
    }

    return null;
  };

  async function setupLikeButton(icon, type) {
    /* 
     * Handles setting initial state + click logic for each like button 
     */
    const likeImagesDark = [
      icon.dataset.likeSrc,
      icon.dataset.likedSrc
    ]
    const likeImagesLight = [
      icon.dataset.likeSrcLight,
      icon.dataset.likedSrcLight
    ]

    const authorId = icon.dataset.authorId;
    const entryId = icon.dataset.entryId;
    const targetId = type === 'entry' ? entryId : icon.dataset.commentId;

    if (!authorId || !entryId) {
      console.warn(`Skipping like button setup, missing data so skippig to not throw: authorId=${authorId}, entryId=${entryId}`);
      return;
    }

    const author_serial = get_last_serial_from_fqid(authorId);
    const entry_serial = get_last_serial_from_fqid(entryId);
    const target_serial = get_last_serial_from_fqid(targetId);

    const metaText = icon.closest(type === 'entry' ? '.post-footer' : '.comment')
      ?.querySelector(type === 'entry' ? '.like-count' : '.comment-like-count');

    try {
      const likes = await fetchLikes(author_serial, entry_serial, target_serial, type);
      const currentUserIdRaw = document.body.dataset.currentAuthorId || "";

      // Normalizer: get both full string + trailing segment
      const normalizeId = (value) => {
        if (!value) return { full: null, serial: null };
        const str = String(value).replace(/\/+$/, ""); // trim trailing slashes
        const parts = str.split("/");
        return {
          full: str,
          serial: parts[parts.length - 1],
        };
      };

      const current = normalizeId(currentUserIdRaw);

      const isLiked = likes.some((like) => {
        if (!like) return false;
        
        const rawAuthor = resolveLikeAuthor(like);
        const likeNorm = normalizeId(rawAuthor);

        // if we’re missing data, nothing to compare
        if (!likeNorm.serial || !current.serial) return false;

        // accept either full-equality OR serial equality
        const fullMatch =
          likeNorm.full && current.full && likeNorm.full === current.full;
        const serialMatch = likeNorm.serial === current.serial;

        return fullMatch || serialMatch;
      });

      toggleLikeImage(icon, isLiked, likeImagesLight, likeImagesDark);

      if (metaText) metaText.textContent = likes.length;
    } catch (err) {
      console.error(`error checking ${type} like status:`, err);
    }

    let isProcessing = false;
    
    // Function below debugged with help of Chatgpt, OpenAI, "How to fix multiple post and delete being sent?" 19/10/25
    if (icon.dataset.likeBound) return;
    icon.dataset.likeBound = 'true';

    icon.addEventListener('click', async () => {
      if (isProcessing) return;
      isProcessing = true;

      const isCurrentlyLiked = icon.classList.contains('liked');

      try {
        const res = await toggleLike(author_serial, entry_serial, target_serial, isCurrentlyLiked, type);

        if (res.ok || res.status === 204) {
          icon.classList.toggle('liked');
          toggleLikeImage(icon, !isCurrentlyLiked, likeImagesLight, likeImagesDark);

          if (metaText) {
            let count = parseInt(metaText.textContent) || 0;
            metaText.textContent = isCurrentlyLiked
              ? Math.max(0, count - 1)
              : count + 1;
          }
        } else if (res.status === 401) {
          window.location.href = "/login/";
          return;
        } else if (res.status === 400) {
          icon.classList.add('liked');
          toggleLikeImage(icon, true, likeImagesLight, likeImagesDark);
          console.warn(`already liked — syncing ${type} state`);
        } else if (res.status === 404) {
          icon.classList.remove('liked');
          toggleLikeImage(icon, false, likeImagesLight, likeImagesDark);
          console.warn(`${type} like not found — syncing state`);
        } else {
          console.error(`failed to toggle ${type} like:`, res.status);
        }
      } catch (err) {
        console.error(`error toggling ${type} like:`, err);
      } finally {
        isProcessing = false;
      }
    });
  }

  // initialize like buttons for entries and comments
  requestAnimationFrame(() => {
    document.querySelectorAll('.like-button img').forEach((icon) => setupLikeButton(icon, 'entry'));
    document.querySelectorAll('.comment-like-button img').forEach((icon) => setupLikeButton(icon, 'comment'));
  });

  // Detects new posts or comments dynamically added to DOM and applies like logic
  const observer = new MutationObserver((mutations) => {
    for (const m of mutations) {
      m.addedNodes.forEach((node) => {
        if (!(node instanceof HTMLElement)) return;
        const entryIcons = node.querySelectorAll?.('.like-button img');
        entryIcons?.forEach((icon) => setupLikeButton(icon, 'entry'));
        const commentIcons = node.querySelectorAll?.('.comment-like-button img');
        commentIcons?.forEach((icon) => setupLikeButton(icon, 'comment'));
      });
    }
  });

  observer.observe(document.body, { childList: true, subtree: true });

  // Ensures live updates to icon colors
  window.addEventListener('storage', (e) => {
    if (e.key === 'theme') {
      window.CURRENT_THEME = e.newValue;

      document.querySelectorAll('.like-button img, .comment-like-button img').forEach((icon) => {
        const isLiked = icon.classList.contains('liked');

        // refresh like and unlike so it shows the right color
        const likeImagesDark = [icon.dataset.likeSrc, icon.dataset.likedSrc];
        const likeImagesLight = [icon.dataset.likeSrcLight, icon.dataset.likedSrcLight];

        toggleLikeImage(icon, isLiked, likeImagesLight, likeImagesDark);
      });
    }
  });
});