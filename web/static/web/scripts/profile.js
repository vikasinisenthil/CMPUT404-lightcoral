// wait for page to load then fetch profile data
document.addEventListener('DOMContentLoaded', async () => {
    // have to check if were on the profile page by looking for profile-specific elements
    const profileInfo = document.querySelector('.profile-info h2');
    const profileDescription = document.querySelector('.profile-description');
    
    // online run this on actual profile pages so it doesnt just throw errs
    if (!profileInfo || !profileDescription) {
        return;
    }
    
    // get author id from the data attribute
    const feedSection = document.querySelector('.feed');
    if (!feedSection || !feedSection.dataset.authorId) {
        return;
    }
    
    const authorId = feedSection.dataset.authorId;
    
    try {
        const response = await fetch(`/api/authors/${encodeURIComponent(authorId)}/`);
        if (!response.ok) {
            console.error('Failed to fetch author profile hehe...:', response.status);
            return;
        }
        
        const author = await response.json();
        
        profileInfo.textContent = author.displayName;
        profileDescription.textContent = author.profile_description;

        const profilePicLarge = document.querySelector('.profile-pic-large');
        if (author.profileImage && profilePicLarge) {
            profilePicLarge.src = author.profileImage;
        }
        
        // update github link or hide it
        const githubLink = document.querySelector('.github-link');
        if (githubLink) {
            if (author.github) {
                const githubAnchor = githubLink.querySelector('a');
                githubAnchor.setAttribute('target', '_blank')
                if (githubAnchor) githubAnchor.href = author.github;
            } else {
                githubLink.style.display = 'none';
            }
        }

        const remoteLink = document.querySelector('.remote-profile-link');
        if (remoteLink) {
            // check if author has a web field and is from a different host (remote)
            const currentHost = window.location.origin;
            const isRemote = author.web && !author.web.startsWith(currentHost);
            
            if (isRemote && author.web) {
                const remoteAnchor = remoteLink.querySelector('a');
                if (remoteAnchor) {
                    remoteAnchor.href = author.web;
                }
            } else {
                remoteLink.style.display = 'none';
            }
        }
    } catch (error) {
        console.error('So.. error loading profile , pls debug:', error);
    }

    // Used for refreshing follow counts after follow and unfollow actions
    const followDataResponse = await fetch(`/api/authors/${encodeURIComponent(authorId)}/follow_data/`);
    if (followDataResponse.ok) {
        const followData = await followDataResponse.json();
        document.getElementById('follower_count').textContent = followData.followers_count;
        document.getElementById('following_count').textContent = followData.following_count;
        document.getElementById('friend_count').textContent = followData.friend_count;
    }
});

