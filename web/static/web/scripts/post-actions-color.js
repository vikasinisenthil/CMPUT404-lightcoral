function toggleActionColors() {
  const commentButtons = document.querySelectorAll(".comment-button img");
  const repostButtons = document.querySelectorAll(".repost-button img");
  const imageIcon = document.querySelector(".selections img")
  const likeIcon = document.querySelector(".like-button-inactive img");

  if (!commentButtons.length && !repostButtons.length) return;

  const currentTheme = window.CURRENT_THEME || localStorage.getItem('theme') || 'dark';
  commentButtons.forEach((commentIcon) => {
    const commentSrcDark = commentIcon.dataset.commentSrc;
    const commentSrcLight = commentIcon.dataset.commentSrcLight;

    commentIcon.src = currentTheme === 'light'
      ? commentSrcLight
      : commentSrcDark;
  });

  repostButtons.forEach((repostIcon) => {
    const repostSrcDark = repostIcon.dataset.repostSrc;
    const repostSrcLight = repostIcon.dataset.repostSrcLight;

    repostIcon.src = currentTheme === 'light'
      ? repostSrcLight
      : repostSrcDark;
  });

  if (imageIcon) {
    const imageSrcDark = imageIcon.dataset.imageSrc;
    const imageSrcLight = imageIcon.dataset.imageSrcLight;
    imageIcon.src = currentTheme === 'light'
      ? imageSrcLight
      : imageSrcDark;
  }

  if (likeIcon) {
    const likeSrcDark = likeIcon.dataset.likeSrc;
    const likeSrcLight = likeIcon.dataset.likeSrcLight;
    likeIcon.src = currentTheme === 'light'
      ? likeSrcLight
      : likeSrcDark;
  }

}

document.addEventListener('DOMContentLoaded', () => {
  const savedTheme = localStorage.getItem('theme') || 'dark';
  window.CURRENT_THEME = savedTheme;
  document.documentElement.setAttribute('data-theme', savedTheme);

  // Ensure smooth color change
  requestAnimationFrame(() => {
    toggleActionColors();
  });

  // Ensures dynamically added have the right color
  const observer = new MutationObserver(() => toggleActionColors());
  observer.observe(document.body, { childList: true, subtree: true });
});

window.addEventListener('storage', (e) => {
  if (e.key === 'theme') {
    window.CURRENT_THEME = e.newValue;
    toggleActionColors();
  }
});
