/* 
This is the JS for getting the post information from the backend API
It works for getting eithern just the logged in users posts (/api/authors/${authorId}/entries/), or all public posts (when it just calls the api/stream)
*/

document.addEventListener('DOMContentLoaded', async () => {
  // grab the main feed section which has data attributes we need
  const feedSection = document.querySelector('.feed');

  const postsContainerUl = document.getElementById('posts-container');

  // this is the hidden template to clne for each post 
  const postCardTemplate = document.getElementById('post-template');

  const loadMoreBtn = document.createElement('button');
  loadMoreBtn.textContent = "Load More";
  loadMoreBtn.style.cssText = "display: none; margin: 20px auto; padding: 10px 20px; cursor: pointer;"; 
  loadMoreBtn.className = "btn btn-secondary"; // Matches your likely bootstrap theme
  if (postsContainerUl) {
      postsContainerUl.after(loadMoreBtn);
  }
  
  let nextPageUrl = null;

  // if these elements don't exist on this page, just exit early
  // not every page needs to load posts
  if (!feedSection || !postsContainerUl || !postCardTemplate) {
    return;
  }

  const pageType = feedSection.dataset.postsPage;
  const currentAuthorId = feedSection.dataset.authorId;

  const CURRENT_AUTHOR_ID = window.CURRENT_AUTHOR_ID; // from base.html

  // --- CSRF helper (same pattern as create_post.js)
  function getCookie(name) {
    const value = `; ${document.cookie}`;
    const parts = value.split(`; ${name}=`);
    if (parts.length === 2) return parts.pop().split(';').shift();
    return null;
  }

  // checking the type of posts that we want, since we display them differently depending on if its only the users posts, or all public posts
  let apiEndpointUrl;
  const curr_window_author_serial = CURRENT_AUTHOR_ID  ? get_last_serial_from_fqid(CURRENT_AUTHOR_ID) : null;
  const curr_author_serial = currentAuthorId ? get_last_serial_from_fqid(currentAuthorId) : null;
  switch (pageType) {
    case 'my_posts':
      apiEndpointUrl = `/api/authors/${curr_window_author_serial}/entries/`;
      break;
    case 'home_feed':
      apiEndpointUrl = '/api/stream/';
      break;
    case 'unique':
      entryId = feedSection.dataset.entryId
      apiEndpointUrl = `/api/authors/${curr_author_serial}/entries/${entryId}/`
      break;
    case 'profile_posts':
      apiEndpointUrl = `/api/authors/${curr_author_serial}/entries/`
      break;
    default:
      return;
      break;
  }

  async function fetchPosts(url, isAppend = false) {
    try {
      if (isAppend) {
        loadMoreBtn.textContent = "Loading...";
        loadMoreBtn.disabled = true;
      }

      const response = await fetch(url, {
        method: 'GET',
        headers: {
          'X-CSRFToken': getCookie('csrftoken') || '',
          'Accept': 'application/json'
        },
        credentials: 'same-origin'
      });
      if (!response.ok) throw new Error(`fetch failed: ${response.status}`);

      const responseData = await response.json();

      // [NEW] Save the next page URL from the response (if it exists)
      nextPageUrl = responseData.next || null;

      // the stream endpoint wraps entries in an object, author entries returns a plain array
      let postsArray;
      if (pageType === 'unique') {
        postsArray = [responseData];
      } else {
        // Check for items/src wrapper, or fall back to the data itself if it's a plain array
        postsArray = responseData.items || responseData.src || (Array.isArray(responseData) ? responseData : []);
      }

      // [MODIFIED] Only clear the container if this is the INITIAL load (not appending)
      if (!isAppend) {
        postsContainerUl.innerHTML = '';
      }

      if ((!postsArray || postsArray.length === 0) && !isAppend) {
        postsContainerUl.innerHTML = '<li class="no-posts-message">No posts yet</li>';
        return;
      }

      // need 2 clone template for each post
      postsArray.forEach(singlePost => {
        const clonedPostCard = postCardTemplate.content.cloneNode(true);
        const postAuthorId = singlePost.author.id?.toString().split('/').pop();

        const articleElement = clonedPostCard.querySelector('.post');
        articleElement.dataset.postId = singlePost.id;
        articleElement.dataset.authorId = postAuthorId;

        const entry_serial = get_last_serial_from_fqid(singlePost.id);

        clonedPostCard.querySelector('.post-title').textContent = singlePost.title || 'untitled';
        clonedPostCard.querySelector('.post-title').setAttribute('href', `/authors/${postAuthorId}/entries/${entry_serial}/`);
        clonedPostCard.querySelector('.post-title').addEventListener('click', (e) => clipBoard(e.target.getAttribute('href')))

        clonedPostCard.querySelector('.author-link').textContent = singlePost.author.displayName;

        // going to their local ver, going to remote sites for this is a bit iffy, but will clarify with TA l8r
        // old ver if we need to revert: clonedPostCard.querySelector('.author-link').setAttribute('href', singlePost.author.web);
        const authorSerial = singlePost.author.id?.toString().split('/').pop();
        clonedPostCard.querySelector('.author-link').setAttribute('href', `/authors/${authorSerial}`);
        
        if (singlePost.author.profileImage) {
          clonedPostCard.querySelector('.profile-pic').src = singlePost.author.profileImage;
        }

        const isImagePost = singlePost.contentType && (
            singlePost.contentType.includes('image') || 
            singlePost.contentType === 'application/base64'
        );
        if (isImagePost) {
          const postImageElement = clonedPostCard.querySelector('.post-image');
          const entry_serial = get_last_serial_from_fqid(singlePost.id);
          const author_serial = get_last_serial_from_fqid(singlePost.author.id);
          const imageSource = `/api/authors/${author_serial}/entries/${entry_serial}/image`;
          postImageElement.src = imageSource;
          postImageElement.style.display = 'block';
        } else {
          // for text/markdown content, were using the md-content div
          const contentDiv = clonedPostCard.querySelector('.md-content');
          contentDiv.textContent = singlePost.content;
          contentDiv.dataset.ct = singlePost.contentType;
          contentDiv.style.display = 'block';
        }

        const commentCountEl = clonedPostCard.querySelector('.comment-count');
        const likeCountEl = clonedPostCard.querySelector('.like-count');

        // strip to UUID only
        const entryId = singlePost.id.toString().split('/').pop();

        // set like count directly from API
        likeCountEl.textContent = singlePost.like_count || 0;

        if (commentCountEl) {
          const nestedComments = singlePost.comments;
          const count = nestedComments?.count ?? 0;
          commentCountEl.textContent = count;
        }

        // setting data attributes on like button so likes.js can use them
        const likeButtonImage = clonedPostCard.querySelector('.like-button img');

        likeButtonImage.dataset.authorId = postAuthorId;
        likeButtonImage.dataset.entryId = entryId;

        // setting data attributes on comment button so comments.js can use them
        const commentButton = clonedPostCard.querySelector('.comment-button');
        if (commentButton) {
          commentButton.dataset.authorId = postAuthorId;
          commentButton.dataset.entryId = entryId;
        }

        let localHost = window.location.href.split("/").slice(0, 3).join("/") + /api/;
        const isRemote = singlePost.author.host !== localHost

        const visibilityIcons = {
          PUBLIC: '/static/web/images/icon-public.svg',
          FRIENDS: '/static/web/images/icon-friends.svg',
          UNLISTED: '/static/web/images/icon-unlisted.svg',
        }

        // Visibility label
        const visibilityLabel = clonedPostCard.querySelector('.visibility-label>p')
        let visibilityTag;
        switch(singlePost.visibility) {
          case 'PUBLIC':
            visibilityTag = `
              <img src=${visibilityIcons.PUBLIC} 
                  alt="Public" 
                  class="visibility-icon${isRemote ? " remote" : ""}"
                  title="Public">
            `
            break
          case 'UNLISTED':
            visibilityTag = `
              <img src=${visibilityIcons.UNLISTED}
                  alt="Unlisted" 
                  class="visibility-icon${isRemote ? " remote" : ""}"
                  title="Unlisted">
            `
            break;
          case 'FRIENDS':
            visibilityTag = `
              <img src=${visibilityIcons.FRIENDS} 
                  alt="Friends Only" 
                  class="visibility-icon${isRemote ? " remote" : ""}"
                  title="Friends">
            `
            break;
          case 'DELETED':
            visibilityTag = 'Deleted Post'
            break;
          default:
            visibilityTag = 'Visibility Label not found'
            break;
        }

        visibilityLabel.innerHTML = visibilityTag;
        visibilityLabel.classList.add(`visibility-${singlePost.visibility.toLowerCase()}`);

        // copy button
        const msg = clonedPostCard.querySelector('#copied-msg')
        clonedPostCard.querySelector('.repost-button').addEventListener('click', async () => {
          try {
            await navigator.clipboard.writeText(`${window.location.origin}/authors/${postAuthorId}/entries/${entry_serial}/`);
            msg.style.opacity = 1;
            setTimeout(() => msg.style.opacity = 0, 1200);
          } catch(err) {
          console.error("Failed to copy:", err)
          }
        })

        // show edit button only if user is logged in, on my_posts page and the post belongs to the current user
        const editButton = clonedPostCard.querySelector('.edit-button');
        if (editButton && CURRENT_AUTHOR_ID && pageType === 'my_posts' && postAuthorId === currentAuthorId) {
          editButton.style.display = 'flex';
          editButton.addEventListener('click', () => {
            // Navigate to edit page - adjust URL pattern to match your routes
            window.location.href = `/authors/${postAuthorId}/posts/${entry_serial}/edit/`;
          });
        }

        // wire up delete button (confirm -> API soft delete -> remove from UI)
        const deleteButton = clonedPostCard.querySelector('.delete-button');
        if (deleteButton && CURRENT_AUTHOR_ID && pageType === 'my_posts' && postAuthorId === currentAuthorId) {
          deleteButton.style.display = 'flex';
          deleteButton.addEventListener('click', async () => {
            const ok = window.confirm('Delete this post? This will soft-delete it. You can’t edit it afterwards.');
            if (!ok) return;

            try {
              const csrftoken = getCookie('csrftoken') || '';
              const res = await fetch(`/api/authors/${postAuthorId}/entries/${entry_serial}/`, {
                method: 'DELETE',
                headers: {
                  'X-CSRFToken': csrftoken
                },
                credentials: 'same-origin'
              });

              if (res.status === 204) {
                // Remove the post from the DOM
                const li = articleElement.closest('li');
                if (li) li.remove();
                // Optionally show a small toast/alert
                console.log('Post soft-deleted.');
                return;
              }

              // Handle common error cases
              let detail = '';
              try { detail = (await res.json()).detail || ''; } catch (_) { }
              if (res.status === 409) {
                alert(detail || 'This post has already been deleted.');
              } else if (res.status === 404) {
                alert('Post not found or not visible.');
              } else {
                alert(detail || `Failed to delete (HTTP ${res.status}).`);
              }
            } catch (e) {
              console.error('delete failed:', e);
              alert('Failed to delete the post.');
            }
          });
        }

        const icons = clonedPostCard.querySelectorAll('.like-button img, .repost-button img');
        icons.forEach(icon => {
          console.log("hi")
          icon.addEventListener("click", () => {
            icon.classList.remove("icon-bounce");
            void icon.offsetWidth; // force reflow so animation can replay
            icon.classList.add("icon-bounce");
          });
        });

        // add this filled-in post card to the page
        postsContainerUl.appendChild(clonedPostCard);
      });

      // [NEW] Reset button state and visibility
      loadMoreBtn.textContent = "Load More";
      loadMoreBtn.disabled = false;
      if (nextPageUrl) {
        loadMoreBtn.style.display = 'block';
      } else {
        loadMoreBtn.style.display = 'none';
      }

      function clipBoard(val) {
        navigator.permissions.query({ name: "clipboard-write" }).then(async result => {
          if (result.state === 'granted' || result.state === 'prompt') {
            console.log(val)
            await navigator.clipboard.writeText(val)
          }
        })
      }

    } catch (error) {
      console.error('error loading posts:', error);
      // Only show the error message in the container if it's the first load
      if (!isAppend) postsContainerUl.innerHTML = '<li class="error-message">Failed to load posts</li>';
    }
  }

  // [NEW] Trigger the initial fetch
  if (apiEndpointUrl) {
    fetchPosts(apiEndpointUrl, false);
  }

  // [NEW] Trigger fetch on "Load More" click
  loadMoreBtn.addEventListener('click', () => {
    if (nextPageUrl) {
      fetchPosts(nextPageUrl, true);
    }
  });

});