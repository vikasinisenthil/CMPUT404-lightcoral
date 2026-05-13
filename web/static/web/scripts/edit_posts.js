/**
 * edit_post.js
 * 
 * Handles editing and deleting posts via Django REST API using an entry-specific endpoint.
 * This script manages UI state (loading, saving), data fetching, form population, 
 * change detection, and API communication (GET, PUT, DELETE).
 */

// UI interaction handlers (non-API logic)
const contentTypeSelect = document.getElementById('contentType');
const contentTextarea = document.getElementById('content');
const visibilityButtons = document.querySelectorAll('.btn-visibility');
const visibilityInput = document.getElementById('visibility');

// Handle visibility button clicks
visibilityButtons.forEach(button => {
    button.addEventListener('click', function() {
        // First, remove the 'active' class from ALL visibility buttons
        visibilityButtons.forEach(btn => btn.classList.remove('active'));
        // Then, set the 'active' class on the clicked button to highlight it
        this.classList.add('active');
        // Update the hidden input value to reflect the selected visibility
        visibilityInput.value = this.dataset.visibility;
    });
});

// Configuration - update these based on your setup
const API_BASE_URL = '/api';

// I took this from the create_post.js file
/**
 * Utility function to retrieve the value of a specific cookie.
 * This is crucial for obtaining the 'csrftoken' needed for authenticated 
 * and state-changing requests (PUT/DELETE) to the Django REST Framework 
 * to prevent Cross-Site Request Forgery attacks.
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
 * Attempts to extract the Author ID and Entry ID (post ID) from the URL.
 * It supports two common patterns:
 * 1. Query Parameters: /edit?author_id=...&entry_id=...
 * 2. Path-based Routing: /authors/<author>/posts/<entry>/edit/
 * This is necessary because the API endpoints require these IDs to target the specific resource.
 * @returns {{authorId: string|null, entryId: string|null}} Object containing the extracted IDs.
 */
function getIds() {
  // Try query params first
  const qs = new URLSearchParams(window.location.search);
  const qpAuthor = qs.get('author_id');
  const qpEntry  = qs.get('entry_id');
  if (qpAuthor && qpEntry) return { authorId: qpAuthor, entryId: qpEntry };

  // Parse from path: /authors/<author>/posts/<entry>/edit/
  // The regex captures the author ID in group 1 and the entry ID in group 2.
  const m = window.location.pathname.match(/^\/authors\/([^/]+)\/posts\/([^/]+)\/edit\/?$/);
  if (m) return { authorId: m[1], entryId: m[2] };

  return { authorId: null, entryId: null };
}

/**
 * Retrieves the currently authenticated author's ID.
 * uses the global window.CURRENT_AUTHOR_ID set by Djangos session authentication
 * @returns {string|null} The current author's ID.
 */
function getCurrentAuthorId() {
    return window.CURRENT_AUTHOR_ID || null;
}

/**
 * Fetches the existing entry data from the API to pre-populate the edit form.
 * It uses a GET request to the specific entry endpoint.
 * @param {string} authorId - The ID of the post's author.
 * @param {string} entryId - The ID of the post (entry) to load.
 * @returns {Promise<Object>} The entry data object.
 * @throws {Error} If the network request fails or the API returns an error status (4xx, 5xx).
 */
async function loadEntry(authorId, entryId) {
    try {
        const response = await fetch(`${API_BASE_URL}/authors/${authorId}/entries/${entryId}/`, {
            method: 'GET',
            headers: {
                'Content-Type': 'application/json',
            },
            credentials: 'same-origin'
        });

        if (!response.ok) {
            if (response.status === 404) {
              // Provide specific user feedback for common error states
                throw new Error('Entry not found');
            } else if (response.status === 409) {
              // Assuming 409 might be used for a previously soft-deleted entry
                throw new Error('This entry has been deleted');
            }
            throw new Error(`Failed to load entry: ${response.status}`);
        }

        const data = await response.json();
        return data;
    } catch (error) {
        console.error('Error loading entry:', error);
        throw error; // Re-throw to be handled by the calling function (initializePage)
    }
}

/**
 * Toggles the visibility of the text area vs. the image preview/upload area.
 * @param {string} contentType - The selected content type (e.g., 'text/plain', 'image/png;base64').
 */
function toggleContentTypeUI(contentType) {
    const isImage = contentType.startsWith('image/');
    
    const imageGroup = document.getElementById('imageGroup');
    const textContentGroup = document.getElementById('textContentGroup'); // Assumes you wrapped content in a group
    
    if (!textContentGroup) { // Fallback if HTML structure wasn't fully updated
        // Use individual elements if group isn't found
        const contentArea = document.getElementById('content');
        const contentLabel = document.querySelector('label[for="content"]');
        
        if (isImage) {
            contentArea.style.display = 'none';
            if (contentLabel) contentLabel.style.display = 'none';
            imageGroup.style.display = 'block';
        } else {
            contentArea.style.display = 'block';
            if (contentLabel) contentLabel.style.display = 'block';
            imageGroup.style.display = 'none';
        }
    } else {
        if (isImage) {
            textContentGroup.style.display = 'none';
            imageGroup.style.display = 'block';
            contentTypeSelect.disabled = true; // Prevent switching type while editing an image
        } else {
            textContentGroup.style.display = 'block';
            imageGroup.style.display = 'none';
            contentTypeSelect.disabled = false;
        }
    }
}
contentTypeSelect.addEventListener('change', function() {
    // When the user changes the dropdown, update the UI
    // Only text/markdown is selectable in the dropdown for now
    const selectedValue = this.value === 'markdown' ? 'text/markdown' : 'text/plain';
    
    // Pass the new type to the UI toggler
    toggleContentTypeUI(selectedValue);
});
/**
 * Populates the HTML form fields with the data retrieved from the API.
 * This ensures the user starts editing with the current, live version of the post.
 * @param {Object} entryData - The post data object returned by loadEntry.
 */
function populateForm(entryData) {
    document.getElementById('title').value = entryData.title || '';
    document.getElementById('content').value = entryData.content || '';
    // Determine the value for the HTML <select> element
    let selectValue;
    // Set content type
    const contentType = entryData.contentType || 'text/plain';
    if (contentType.startsWith('image/')) {
        selectValue = 'text'; // Default to 'text' in the dropdown for images
        
        // Construct the URL for the image preview
        const imagePreview = document.getElementById('imagePreview');
        const authorId = entryData.author.id; // Assuming author ID is available here
        const entryId = entryData.id;
        // IMPORTANT: Use the dedicated image endpoint to load the image data
        const imageURL = `${API_BASE_URL}/authors/${authorId}/entries/${entryId}/image/`;
        imagePreview.src = imageURL;
        
        // Store the content (Base64 string) for the PUT request if no new file is uploaded
        document.getElementById('imageContent').value = entryData.content || '';
    } else if (contentType === 'text/markdown') {
        selectValue = 'markdown';
    } else {
        selectValue = 'text';
    }
    document.getElementById('contentType').value = selectValue;
    toggleContentTypeUI(contentType);

    // Set visibility
    const visibility = entryData.visibility || 'PUBLIC';
    const visibilityMap = {
        'PUBLIC': 'public',
        'UNLISTED': 'unlisted',
        'FRIENDS': 'friends'
    };
    
    const visibilityValue = visibilityMap[visibility] || 'public';
    document.querySelectorAll('.btn-visibility').forEach(btn => {
        btn.classList.remove('active');
        if (btn.dataset.visibility === visibilityValue) {
            btn.classList.add('active');
        }
    });
    document.getElementById('visibility').value = visibilityValue;

    // Store original data for comparison later.
    // This is vital for the hasChanges() function and for the unsaved changes warning, 
    // avoiding unnecessary API calls if nothing was modified.
    window.originalData = {
        title: entryData.title || '',
        content: entryData.content || '',
        contentType: contentType,
        visibility: visibility
    };
}

/**
 * Compares the current form state against the initially loaded data (window.originalData).
 * @returns {boolean} True if any field has been modified, false otherwise.
 */
function hasChanges() {
    if (!window.originalData) return false;

    // Retrieve current form values
    const currentTitle = document.getElementById('title').value;
    // NEW: Get image related states
    const imageFile = document.getElementById('imageFile');
    const newFileSelected = imageFile && imageFile.files.length > 0;
    const isOriginalImage = window.originalData.contentType.startsWith('image/');

    const visibilityMap = { /* ... */ };
    const currentVisibility = visibilityMap[document.getElementById('visibility').value];
    
    // Check for differences in tracked fields
    const titleChanged = currentTitle !== window.originalData.title;
    const visibilityChanged = currentVisibility !== window.originalData.visibility;

    // NEW CONTENT CHECK LOGIC START //
    let contentChanged = false;
    
    if (isOriginalImage) {
        // If original was an image: content is only changed if a new file is uploaded
        contentChanged = newFileSelected;
    } else {
        // If original was text/markdown:
        const currentContent = document.getElementById('content').value;
        const currentContentType = document.getElementById('contentType').value === 'markdown' 
            ? 'text/markdown' : 'text/plain';
            
        const typeChanged = currentContentType !== window.originalData.contentType;
        const textChanged = currentContent !== window.originalData.content;
        
        contentChanged = typeChanged || textChanged; 
    }
    // NEW CONTENT CHECK LOGIC END //

    return (titleChanged || contentChanged || visibilityChanged);
}

/**
 * Sends the updated entry data to the Django REST API using an HTTP PUT request.
 * PUT is used here to replace the *entire* resource with the new data.
 * @param {string} authorId - The ID of the post's author.
 * @param {string} entryId - The ID of the post being updated.
 * @param {Object} updates - An object containing the fields to update (title, content, etc.).
 * @returns {Promise<Object>} The saved entry data returned by the server.
 * @throws {Error} If the save operation fails, potentially including server-side validation messages.
 */
async function saveEntry(authorId, entryId, updates) {
    try {
        const response = await fetch(`${API_BASE_URL}/authors/${authorId}/entries/${entryId}/`, {
            method: 'PUT',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': getCookie('csrftoken') // Essential for CSRF protection and Django security
            },
            body: JSON.stringify(updates),
            credentials: 'same-origin' // Ensures cookies like csrftoken are sent
        });

        // Custom error handling to extract detailed validation messages from the server response
        if (!response.ok) {
          let msg = `Failed to save: ${response.status}`;
          try {
            const err = await response.json();
            if (typeof err === 'object') {
              msg = Object.entries(err).map(([k,v]) => `${k}: ${Array.isArray(v)? v.join(', '): v}`).join('\n');
            } else if (err.detail) {
              msg = err.detail;
            }
          } catch {}
          throw new Error(msg);
        }

        const data = await response.json();
        return data;
    } catch (error) {
        console.error('Error saving entry:', error);
        throw error;
    }
}

/**
 * Sends a soft-delete request for the entry using an HTTP DELETE method.
 * @param {string} authorId - The ID of the post's author.
 * @param {string} entryId - The ID of the post to delete.
 * @returns {Promise<boolean>} Resolves to true on success (status 204 No Content).
 * @throws {Error} If the delete operation fails.
 */
async function deleteEntry(authorId, entryId) {
    try {
        const response = await fetch(`${API_BASE_URL}/authors/${authorId}/entries/${entryId}/`, {
            method: 'DELETE',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': getCookie('csrftoken')
            },
            credentials: 'same-origin'
        });

        // A successful DELETE typically returns 204 (No Content)
        if (!response.ok && response.status !== 204) {
            throw new Error(`Failed to delete: ${response.status}`);
        }

        return true;
    } catch (error) {
        console.error('Error deleting entry:', error);
        throw error;
    }
}

/**
 * Main function to initialize the edit page.
 * It reads IDs, loads existing data, and populates the form fields.
 */
async function initializePage() {
    const { authorId, entryId } = getIds();

    if (!authorId || !entryId) {
        alert('Missing author ID or entry ID in URL'); // Halt execution if resource IDs are not available
        return;
    }

    try {
        // Show loading state to provide immediate feedback to the user
        document.querySelector('.btn-save').disabled = true;
        document.querySelector('.btn-save').textContent = 'Loading...';

        // Load existing entry and populate the form
        const entryData = await loadEntry(authorId, entryId);
        populateForm(entryData);

        // Re-enable save button after successful load
        document.querySelector('.btn-save').disabled = false;
        document.querySelector('.btn-save').textContent = 'Save Changes';


    } catch (error) {
        alert(`Error loading entry: ${error.message}`);
    }
}

/**
 * Handles the form submission event (when the user clicks the 'Save Changes' button).
 * It prevents default form submission, checks for changes, prepares the update payload,
 * calls the saveEntry API, and handles success/failure feedback.
 * @param {Event} event - The form submit event.
 */
async function handleSubmit(event) {
    event.preventDefault(); // Stop the default form POST action

    const { authorId, entryId } = getIds();

    // Check if there are changes before sending a request
    if (!hasChanges()) {
        alert('No changes detected');
        // Optionally redirect back
        window.history.back();
        return;
    }

    // Prepare updates by mapping form values back to API format
    const contentTypeValue = document.getElementById('contentType').value;
    const visibilityValue = document.getElementById('visibility').value;

    const visibilityMap = {
        'public': 'PUBLIC',
        'unlisted': 'UNLISTED',
        'friends': 'FRIENDS'
    };

    const updates = {
        title: document.getElementById('title').value,
        content: document.getElementById('content').value,
        contentType: contentTypeValue === 'markdown' ? 'text/markdown' : 'text/plain',
        visibility: visibilityMap[visibilityValue]
    };

    // NEW IMAGE HANDLING LOGIC START //
    const imageFile = document.getElementById('imageFile');
    const isOriginalImage = window.originalData.contentType.startsWith('image/');
    const newFileSelected = imageFile && imageFile.files.length > 0;
    const contentTypeSelectValue = document.getElementById('contentType').value;

    if (isOriginalImage && newFileSelected) {
        // Case 1: Existing image post, new file selected (Replace image)
        const file = imageFile.files[0];
        
        // Await the asynchronous file reading and Base64 conversion
        const base64Content = await new Promise((resolve, reject) => {
            const reader = new FileReader();
            // Get the Base64 part after the comma (e.g., data:image/png;base64,xxxxxx)
            reader.onload = () => resolve(reader.result.split(',')[1]); 
            reader.onerror = error => reject(error);
            reader.readAsDataURL(file);
        });
        
        updates.content = base64Content;
        updates.contentType = file.type + ';base64'; 
        
    } else if (isOriginalImage) {
        // Case 2: Existing image post, NO new file selected (Keep original image)
        // We must send back the original content and type for a successful PUT request.
        updates.contentType = window.originalData.contentType;
        updates.content = window.originalData.content; // Send back the old base64 string
        
    } else {
        // Case 3: Text/Markdown post (Standard update)
        updates.content = document.getElementById('content').value;
        updates.contentType = contentTypeSelectValue === 'markdown' ? 'text/markdown' : 'text/plain';
    }

    try {
        // Disable button to prevent double-submission
        const saveBtn = document.querySelector('.btn-save');
        saveBtn.disabled = true;
        saveBtn.textContent = 'Saving...';

        await saveEntry(authorId, entryId, updates);

        alert('Post saved successfully!');
        
        // Redirect to the entry or author's posts page
        window.location.href = `/authors/${authorId}/posts/`;

    } catch (error) {
        alert(`Error saving post: ${error.message}`);
        
        // Re-enable button on failure to allow the user to try again
        const saveBtn = document.querySelector('.btn-save');
        saveBtn.disabled = false;
        saveBtn.textContent = 'Save Changes';
    }
}

/**
 * Handles the post deletion process.
 * It requires user confirmation before proceeding with the API call.
 */
async function handleDelete() {
    const { authorId, entryId } = getIds();
    // Mandatory confirmation to prevent accidental data loss
    if (!confirm('Are you sure you want to delete this post? This action cannot be undone.')) {
        return;
    }

    try {
        // Disable button during delete to prevent double-submission
        const deleteBtn = document.querySelector('.btn-delete');
        deleteBtn.disabled = true;
        deleteBtn.textContent = 'Deleting...';

        await deleteEntry(authorId, entryId);

        alert('Post deleted successfully!');

        // Redirect to author's posts page
        window.location.href = `/authors/${authorId}/posts/`;

    } catch (error) {
        alert(`Error deleting post: ${error.message}`);
        
        // Re-enable button on failure
        const deleteBtn = document.querySelector('.btn-delete');
        deleteBtn.disabled = false;
        deleteBtn.textContent = 'Delete';
    }
}

/**
 * Sets up a listener to warn the user if they try to leave the page with unsaved changes.
 * This utilizes the 'beforeunload' event and the custom hasChanges() check.
 */
function setupUnsavedWarning() {
    window.addEventListener('beforeunload', (e) => {
        if (hasChanges()) {
          // Standard browser behavior to prompt the user
            e.preventDefault();
            e.returnValue = ''; // Required for some older browsers
            return '';  // Required for some modern browsers
        }
    });
}

// Export functions for use in HTML (if the script is loaded via modules or accessed globally)
// This is done to make core functionality available if event listeners are attached in the HTML itself.
if (typeof window !== 'undefined') {
    window.editPostAPI = {
        initializePage,
        handleSubmit,
        handleDelete,
        hasChanges
    };
}

// Auto-initialize when DOM is ready
document.addEventListener('DOMContentLoaded', () => {
    initializePage();
    setupUnsavedWarning();
    
    // Attach event listeners to the form and delete button
    const form = document.getElementById('editPostForm');
    if (form) {
        // Attach handleSubmit to the form's submit event (triggered by pressing Enter or clicking Save button)
        form.addEventListener('submit', handleSubmit);
    }

    const deleteBtn = document.getElementById('deleteBtn');
    if (deleteBtn) {
      // Attach handleDelete to the dedicated delete button's click event
        deleteBtn.addEventListener('click', handleDelete);
    }
const uploadArea = document.getElementById('imageUploadArea');
    if (toggleUploadBtn && uploadArea) {
        toggleUploadBtn.addEventListener('click', function() {
            // Toggle visibility of the file input area
            const isVisible = uploadArea.style.display === 'block';
            uploadArea.style.display = isVisible ? 'none' : 'block';
            
            // Change button text
            this.textContent = isVisible ? 'Replace Image' : 'Cancel Replacement';
            
            // Clear the file input if the user cancels
            if (isVisible) {
                document.getElementById('imageFile').value = null;
            }
        });
    }
});
