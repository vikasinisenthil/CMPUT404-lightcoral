document.addEventListener('DOMContentLoaded', async () => {
  const authorId = window.CURRENT_AUTHOR_ID;
  
  if (!authorId) {
    console.error('no author id found');
    return;
  }

  // first need to loaf current profile data into form
  try {
    const response = await fetch(authorId);
    if (!response.ok) throw new Error('failed to load profile');
    
    const author = await response.json();
    
    document.getElementById('displayName').value = author.displayName || '';
    document.getElementById('profile_description').value = author.profile_description || '';
    document.getElementById('github').value = author.github || '';
    document.getElementById('profileImage').value = author.profileImage || '';
  } catch (error) {
    console.error('error loading profile:', error);
    alert('failed to load profile data');
  }

  // handle form submission
  document.getElementById('editing-profile-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    
    const formData = {
      displayName: document.getElementById('displayName').value,
      profile_description: document.getElementById('profile_description').value,
      github: document.getElementById('github').value,
      profileImage: document.getElementById('profileImage').value
    };

    try {
      const curr_author_serial = authorId ? get_last_serial_from_fqid(authorId) : null;
      const response = await fetch(`/api/authors/${curr_author_serial}/`, {
        method: 'PUT',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRFToken': getCookie('csrftoken')
        },
        credentials: 'same-origin',
        body: JSON.stringify(formData)
      });

      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        console.error('api error:', errorData);
        throw new Error(`failed to update profile: ${response.status}`);
      }
      
      alert('Your profile has been updated successfully! Woot woot');
      window.location.href = `/authors/${curr_author_serial}/`;
    } catch (error) {
      console.error('error updating profile:', error);
      alert('Opps, failed to update profile. Likely a cookies problem');
    }
  });
});

// I took this from the create_post.js file
function getCookie(name) {
  const value = `; ${document.cookie}`;
  const parts = value.split(`; ${name}=`);
  if (parts.length === 2) return parts.pop().split(';').shift();
  return null;
}