document.addEventListener("DOMContentLoaded", () => {
  const logoutButton = document.querySelector(".logout");

  if (!logoutButton) return;

  function getCookie(name) {
    const value = `; ${document.cookie}`;
    const parts = value.split(`; ${name}=`);
    if (parts.length === 2) return parts.pop().split(';').shift();
    return null;
  }

  logoutButton.addEventListener("click", async () => {
    const csrftoken = getCookie('csrftoken') || '' ;

    await fetch('/api/authors/logout/', {
      method: 'POST',
      credentials: 'same-origin',
      headers: {
        'X-CSRFToken': csrftoken 
      }
    });
    window.location.href = '/login/'; // redir to login on logout
  });
});
