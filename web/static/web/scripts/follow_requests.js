// CSRF helper

console.log("follow_requests.js loaded");

function getCSRFToken() {
  const name = "csrftoken";
  const cookies = document.cookie.split(";");
  for (let cookie of cookies) {
    cookie = cookie.trim();
    if (cookie.startsWith(name + "=")) {
      return cookie.substring(name.length + 1);
    }
  }
  return "";
}

// Track pending requests to prevent duplicates
const pendingRequests = new Set();

// Refreshing follower and following counts
async function refreshFollowCounts(authorId) {
  const author_serial = get_last_serial_from_fqid(authorId)
  const res = await fetch(`/api/authors/${author_serial}/follow_data/`);
  if (res.ok) {
    const data = await res.json();
    const followers = document.getElementById("follower_count");
    const following = document.getElementById("following_count");
    const friends = document.getElementById("friend_count");

    console.log("Refreshing counts for author", author_serial, "- friend count:", data.friend_count);  

    if (followers) followers.textContent = data.followers_count;
    if (following) following.textContent = data.following_count;
    if (friends) friends.textContent = data.friend_count;
  }
}

// Get the profile owner's ID from the page
function getProfileAuthorId() {
  // Check if there's a profile-specific author ID set
  if (window.PROFILE_AUTHOR_ID) {
    return window.PROFILE_AUTHOR_ID;
  }
  // Fallback to current logged-in user
  return window.CURRENT_AUTHOR_ID;
}

// To handle Follow and Unfollow request
document.addEventListener("click", async (e) => {
  const btn = e.target;

  // FOLLOW button
  if (btn.id === "follow-button") {
    const authorId = btn.dataset.authorId;
    const requestKey = `follow-${authorId}`;
    
    if (pendingRequests.has(requestKey)) {
      console.log("Request already in progress");
      return;
    }
    
    pendingRequests.add(requestKey);
    btn.disabled = true;
    
    console.log("Following author:", authorId);

    try {
      const response = await fetch(`/api/authors/${window.CURRENT_AUTHOR_ID}/following/${encodeURIComponent(authorId)}/`, {
        method: "PUT",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": getCSRFToken(),
        },
        credentials: 'same-origin',
        body: JSON.stringify({}),
      });

      if (response.ok) {
        btn.textContent = "Pending";
        btn.disabled = true;
        btn.classList.add("pending");
        await refreshFollowCounts(window.CURRENT_AUTHOR_ID);
      } else {
        const data = await response.json();
        alert(data.detail || "Failed to follow.");
        btn.disabled = false;
      }
    } finally {
      pendingRequests.delete(requestKey);
    }
  }

  // UNFOLLOW button
  else if (btn.id === "unfollow-button") {
    const authorId = btn.dataset.authorId;
    const followerId = window.CURRENT_AUTHOR_ID;
    const requestKey = `unfollow-${authorId}`;
    
    if (pendingRequests.has(requestKey)) {
      console.log("Request already in progress");
      return;
    }
    
    pendingRequests.add(requestKey);
    btn.disabled = true;
    
    console.log("Unfollowing author:", authorId);

    try {
      const response = await fetch(`/api/authors/${encodeURIComponent(authorId)}/followers/${encodeURIComponent(followerId)}/`, {
        method: "DELETE",
        headers: { "X-CSRFToken": getCSRFToken() },
        credentials: 'same-origin',
      });

      if (response.ok) {
        btn.textContent = "Follow";
        btn.id = "follow-button";
        btn.disabled = false;
        btn.classList.remove("pending");
        await refreshFollowCounts(window.CURRENT_AUTHOR_ID);
      } else {
        alert("Failed to unfollow.");
        btn.disabled = false;
      }
    } finally {
      pendingRequests.delete(requestKey);
    }
  }

  // APPROVE request 
  else if (btn.classList.contains("approve-button")) {
    const parent = btn.closest(".follow-request-item");
    if (!parent) return;
    
    const actorId = parent.dataset.actorId; // follower
    const objectId = parent.dataset.objectId; // followee

    const requestKey = `approve-${actorId}`;
    if (pendingRequests.has(requestKey)) {
      console.log("Request already in progress");
      return;
    }
    
    btn.disabled = true;
    await handleFollowRequest(actorId, objectId, "approve", parent);
  } 
  else if (btn.classList.contains("reject-button")) {
    const parent = btn.closest(".follow-request-item");
    if (!parent) return;
    
    const actorId = parent.dataset.actorId; // follower
    const objectId = parent.dataset.objectId; // followee

    const requestKey = `approve-${actorId}`;
    if (pendingRequests.has(requestKey)) {
      console.log("Request already in progress");
      return;
    }
    
    btn.disabled = true;
    await handleFollowRequest(actorId, objectId, "reject", parent);
  }
});

// Helper block for follow requests
async function handleFollowRequest(actorId, objectId, action, item) {
  const requestKey = `${action}-${actorId}`;
  pendingRequests.add(requestKey);
  
  try {
    const encodedActorId = encodeURIComponent(actorId);
    let response; 
    
    if (action === "approve") {
      response = await fetch(`/api/authors/${objectId}/followers/${encodedActorId}/`, {
        method: "PUT",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": getCSRFToken(),
        },
        credentials: 'same-origin'
      });
    } else if (action === "reject") {
      response = await fetch(`/api/authors/${objectId}/followers/${encodedActorId}/`, {
        method: "DELETE",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": getCSRFToken(),
        },
        credentials: 'same-origin',
      });
    }

    if (response.ok) {
      item.remove();
      await refreshFollowCounts(window.CURRENT_AUTHOR_ID);
    } else {
      const data = await response.json();
      alert(data.detail || "Failed to process request.");
      // Re-enable buttons on failure
      item.querySelectorAll("button").forEach(b => b.disabled = false);
    }
  } finally {
    pendingRequests.delete(requestKey);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  if (window.CURRENT_AUTHOR_ID) {
    refreshFollowCounts(window.CURRENT_AUTHOR_ID);
  }
});