
document.addEventListener('DOMContentLoaded', () => {
  const loginForm = document.querySelector('.login-form');

  if (!loginForm) return;

  const signupLink = document.querySelector('.signup-link');
  const signupOnlyFields = document.querySelectorAll('.signup-only');
  const submitButton = document.querySelector('.signin-button');
  const toggleText = document.querySelector('.toggle-text');

  loginForm.setAttribute('signup-login-form-mode', 'login');
  toggleText.textContent = "Don't have an account?";

  function getCookie(name) {
    const value = `; ${document.cookie}`;
    const parts = value.split(`; ${name}=`);
    if (parts.length === 2) return parts.pop().split(';').shift();
    return null;
  }

  // just toggling the assets between sign up and sign in 
  signupLink?.addEventListener('click', (signupLoginFormEvent) => {
    signupLoginFormEvent.preventDefault(); // dont refresh the whole page
    const currentMode = loginForm.getAttribute('signup-login-form-mode');
    
    // if they click the signUp link, then toggle between modes
    if (currentMode === 'login') {
      loginForm.setAttribute('signup-login-form-mode', 'signup');
      signupOnlyFields.forEach(field => field.style.display = 'block'); // show the hidden signup fields now
      submitButton.textContent = 'Sign Up';
      signupLink.textContent = 'Sign In';
      toggleText.textContent = 'Already have an account?';
    } else {
      loginForm.setAttribute('signup-login-form-mode', 'login');
      signupOnlyFields.forEach(field => field.style.display = 'none');
      submitButton.textContent = 'Sign In';
      signupLink.textContent = 'Sign Up';
      toggleText.textContent = "Don't have an account?";
    }
  });

  loginForm.addEventListener('submit', async (loginSubmittedEvent) => {
    loginSubmittedEvent.preventDefault(); // dont let the page refresh automatically

    const displayName = (document.getElementById('username')?.value || '').trim();
    const submitted_password = (document.getElementById('password')?.value || '');
    const form_node = loginForm.getAttribute('signup-login-form-mode');

    if (!displayName || !submitted_password) { 
      alert('Please enter a username AND a password'); 
      return; 
    }

    if (form_node === 'signup') {
      const github = (document.getElementById('github')?.value || '').trim();
      const profileImage = (document.getElementById('profileImage')?.value || '').trim();

      const signupResult = await fetch('/api/authors/register/', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRFToken': getCookie('csrftoken') || '',
        },
        credentials: 'same-origin',
        body: JSON.stringify({ 
          displayName: displayName,
          password: submitted_password,
          github: github,
          profileImage: profileImage
        })
      });

      if (signupResult.ok) {
        alert("Registration successful! Please wait for admin approval :)");
        // going back to login mode so they dont try to register again
        loginForm.setAttribute('signup-login-form-mode', 'login');
        signupOnlyFields.forEach(field => field.style.display = 'none');
        submitButton.textContent = 'Sign In';
        signupLink.textContent = 'Sign Up';
        toggleText.textContent = "Don't have an account?";
        loginForm.reset(); // clearing whatever was in the form
      } else {
        const errorData = await signupResult.json();
        alert(errorData.detail);
      }
    } else { // if they wanted to login not sign up
      const loginResult = await fetch('/api/authors/login/', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRFToken': getCookie('csrftoken') || '',
        },
        credentials: 'same-origin',
        body: JSON.stringify({ 
          displayName: displayName,
          password: submitted_password 
        })
      });

      if (loginResult.ok) {
        window.location.href = '/'; // go to home page since logged in now
      } else {
        const reasonForLoginFail = await loginResult.json()
        alert(reasonForLoginFail.detail || "Login failed. Please try again");
      }
    }
  });
});

