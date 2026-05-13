/**
 * create_post.js
 *
 * This script handles the client-side logic for creating a new post (entry) and submitting it
 * to the Django REST API endpoint `/api/authors/<author_id>/entries/`.
 * 
 * The primary function is to listen for the submission of a create post form. It performs
 * client-side validation (e.g., checking for content), automatic content type detection
 * (Markdown vs. Plain Text), and constructs the final JSON payload. It then uses an asynchronous POST request to send the data securely to the server, including necessary **CSRF and Authorization headers**.
 * On success, it clears the form and reloads the page to display the new post.
 * 
 * * @dependencies
 * - Global Variable: `window.CURRENT_AUTHOR_ID` (Placeholder for authentication).
 * - External Library: `marked` (Used in the `window.addEventListener("load", ...)` block for client-side Markdown rendering of existing content).
 * - Security: Requires a `csrftoken` cookie for successful POST requests to Django.
 * * @endpoints
 * - POST: `/api/authors/{CURRENT_AUTHOR_ID}/entries/` (To create the new post).
 */
document.addEventListener('DOMContentLoaded', async () => {
  const createPostSection = document.querySelector('.create-post');
  
  // Trying to get ID from the data attribute
  const authorIdFromDOM = createPostSection ? createPostSection.dataset.authorId : null;
  
  // Fall back to the global variable (set in base.html)
  const CURRENT_AUTHOR_ID = authorIdFromDOM || window.CURRENT_AUTHOR_ID;
  
  if (!CURRENT_AUTHOR_ID) {
    // Log a warning and exit if the current user cannot be identified...
    console.warn('No current author ID set.');
    return;
  }

  // --- Elements
  const titleEl   = document.getElementById('post-title');      // <input> (optional)
  const contentEl = document.getElementById('post-content');      // <textarea>
  const visEl     = document.getElementById('post-visibility');   // <select>
  const submitBtn = document.getElementById('post-submit');       // <button>
  const fileEl    = document.getElementById('post-image');       // <input type="file" hidden>
  const nameEl    = document.getElementById('post-image-name');  // <span> for filename
  const iconEl  = document.getElementById('image-icon');        // <img> icon to trigger file picker

  // if the create post form elements dont exist on this page, just exit pls
  // not every page has a create post form and all of our js is registed in base.html so we dont need to worry about it here
  if (!contentEl || !visEl || !submitBtn) {
    return;
  }

  // --- Helpers
  /**
   * Utility function to retrieve the value of a specific cookie.
   * This is crucial for obtaining the 'csrftoken' needed for authenticated 
   * and state-changing requests (POST) to the Django REST Framework 
   * to prevent Cross-Site Request Forgery (CSRF) attacks.
   * @param {string} name - The name of the cookie to retrieve.
   * @returns {string|null} The cookie value, or null if not found.
   */
  function getCookie(name) {
    const value = `; ${document.cookie}`;
    const parts = value.split(`; ${name}=`);
    if (parts.length === 2) return parts.pop().split(';').shift();
    return null;
  }

  /**
   * Determines the content type of a post based on heuristic checks for Markdown syntax.
   * This allows the client to automatically tag content as 'text/markdown' or 'text/plain' 
   * before sending it to the API, allowing the server to handle parsing/rendering appropriately.
   * @param {string} text - The raw content from the textarea.
   * @returns {string} 'text/markdown' or 'text/plain'.
   */
  function detectContentType(text) {
    if (!text) return 'text/plain';
    const mdHeuristics = [
      /^#{1,6}\s/m,               // # headings (must be at start of line: multi-line flag 'm')
      /\*\*.+?\*\*/s,             // **bold** (single-line flag 's' allows matching across newlines if text is very long)
      /[_*]{1,2}.+?[_*]{1,2}/s,   // _italic_ / **bold** (using both * and _)
      /`{1,3}[\s\S]+?`{1,3}/,     // code ticks / fenced
      /\[.+?\]\(.+?\)/,           // [text](url)
      /^>\s/m,                    // blockquote (must be at start of line)
      /^(\s*[-*]\s|\s*\d+\.\s)/m, // lists (unordered: - or * | ordered: 1. 2. etc.)
      /!\[.*?\]\(.+?\)/           // images ![alt text](url)
    ];
    // .some() returns true immediately if any heuristic pattern is matched
    return mdHeuristics.some(re => re.test(text)) ? 'text/markdown' : 'text/plain';
  }

  /**
   * Handles the actual API call to create a new entry (post).
   * It is a reusable function that handles the network request setup.
   * @param {Object} payload - The post data (title, content, type, visibility).
   * @returns {Promise<Response>} The raw response object from the fetch call.
   */
  async function submitEntry(payload) {
    const res = await fetch(`/api/authors/${encodeURIComponent(CURRENT_AUTHOR_ID)}/entries/`, {
      method: 'POST', // Use POST method to create a new resource
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken' : getCookie('csrftoken') || ''
      },
      body: JSON.stringify(payload),
      credentials: 'same-origin'
    });
    return res;
  }

  function readFileAsBase64(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
          const result = reader.result;
          if (result.includes(',')) {
              resolve(result.split(',')[1]); 
          } else {
              resolve(result);
          }
      };
      reader.onerror = reject;
      reader.readAsDataURL(file);
    });
  }
  if (iconEl && fileEl) {
    iconEl.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') fileEl.click(); });
  }
  if (fileEl && nameEl) {
    fileEl.addEventListener('change', () => {
      nameEl.textContent = fileEl.files?.[0]?.name || '';
    });
  }

  // --- Click handler
  submitBtn.addEventListener('click', async () => {
    const title = (titleEl?.value || '').trim();
    const visibility = visEl.value || 'PUBLIC';
    const hasFile = fileEl && fileEl.files && fileEl.files.length > 0;
    const text = (contentEl?.value || '').trim();
    // nothing selected
    if (!hasFile && !text) { alert('Write something or attach an image 🙂'); return; }

    submitBtn.disabled = true;
    try {
      let payload;
      if (fileEl && fileEl.files && fileEl.files[0]) {
        const f = fileEl.files[0];
        const b64 = await readFileAsBase64(f);
        if (!b64) throw new Error('Could not read image.');
        const ct = f.type === 'image/png' ? 'image/png;base64'
               : f.type === 'image/jpeg' ? 'image/jpeg;base64'
               : 'application/base64';
        payload = { contentType: ct, content: b64, visibility };
        if (title) payload.title = title;
      } else {
        const content = (contentEl.value || '').trim();
        if (!content) { alert('Write something first 🙂'); return; }
        payload = { content, contentType: detectContentType(content), visibility };
        if (title) payload.title = title;
      }

      const res = await submitEntry(payload);
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || `Failed to post (HTTP ${res.status})`);
      }
      if (fileEl) fileEl.value = '';
      if (contentEl) contentEl.value = '';
      location.reload();
    } catch (e) {
      console.error(e);
      alert(e.message || 'Failed to create post.');
    } finally {
      submitBtn.disabled = false;
    }
  });
});