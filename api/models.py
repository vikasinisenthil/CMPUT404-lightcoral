from django.db import models
import uuid
from django.contrib.auth.models import User
from api.views.utils import get_last_serial_from_fqid, make_fqid

"""
If you update this pls run these after to update the database:
python manage.py makemigrations
python manage.py migrate
"""

# Create your models here.
class Author(models.Model):
    REG_STATUS_PENDING = 'PENDING'
    REG_STATUS_APPROVED = 'APPROVED'
    REG_STATUS_REJECTED = 'REJECTED'
    REG_STATUS_CHOICES = [
        (REG_STATUS_PENDING, 'Pending'),
        (REG_STATUS_APPROVED, 'Approved'),
        (REG_STATUS_REJECTED, 'Rejected'),
    ]
    
    id = models.CharField(max_length=500, primary_key=True)
    
    displayName = models.CharField(max_length=255)
    profile_description = models.TextField(default="", blank=True)
    github = models.URLField(blank=True, null=True)  # github url, optional
    profileImage = models.URLField(blank=True, null=True)  # profile pic url, also optional
    registration_status = models.CharField(max_length=10, choices=REG_STATUS_CHOICES, default=REG_STATUS_PENDING)
    
    # urls - need these for the API responses
    host = models.URLField()  # like "http://nodeaaaa/api/"
    web = models.URLField()  # their profile page url like "http://nodeaaaa/authors/greg"
    
    published = models.DateTimeField(auto_now_add=True)
    friend_count = models.IntegerField(default=0)

    # creating a DjangoUser obj for each Author so we can use Django's built in auth system
    # using the Profile Pattern (reference: "The User-Profile Pattern in Django",  https://www.fusionbox.com/blog/detail/the-user-profile-pattern-in-django/560/, accessed October 30, 2025)
    django_user = models.OneToOneField(User, on_delete=models.CASCADE, null=True, blank=True)

    # Override save to automatically create a web url using ID always
    def save(self, *args, **kwargs):
        # the id needs to be the fqid
        if not self.id:
            local_serial = str(uuid.uuid4())
            self.id = make_fqid(self.host, local_serial, "Author")
        
        # making the web url
        # removing /api/ bc it needs to point to their actual base profile URL
        base_url = self.id.replace('/api/', '/').rstrip('/')
        self.web = base_url
        super().save(*args, **kwargs)

    def update_friend_count(self):
        """
        Recomputes the number of mutual friends (both follow each other and approved).
        """
        approved_following = set(Follow.objects.filter(
            follower=self, status=Follow.STATUS_APPROVED
        ).values_list('followee_id', flat=True))

        approved_followers = set(Follow.objects.filter(
            followee=self, status=Follow.STATUS_APPROVED
        ).values_list('follower_id', flat=True))

        mutual_ids = approved_following.intersection(approved_followers)
        self.friend_count = len(mutual_ids)
        self.save(update_fields=["friend_count"])

    def is_friends_with(self, other: "Author") -> bool:
        """
        Returns True if self and other have APPROVED follows in BOTH directions.
        """
        if not other or not isinstance(other, Author):
            return False

        a_follows_b = Follow.objects.filter(
            follower=self,
            followee=other,
            status=Follow.STATUS_APPROVED,
        ).exists()

        b_follows_a = Follow.objects.filter(
            follower=other,
            followee=self,
            status=Follow.STATUS_APPROVED,
        ).exists()

        return a_follows_b and b_follows_a

class Entry(models.Model):
    """
    A post created by an Author. The primary key here is a UUID which acts as our 'serial'
    for this node (unique locally; other nodes may also use the same UUID values independently).
    """

    # ---- identity
    id = models.CharField(max_length=500, primary_key=True)  #fqid
    author = models.ForeignKey('Author', related_name='entries', on_delete=models.CASCADE)

    # ---- content
    # 'text/plain', 'text/markdown', 'image/png;base64', 'image/jpeg;base64'
    contentType = models.CharField(max_length=50, default='text/plain')
    title = models.CharField(max_length=255, blank=True)
    description = models.TextField(blank=True)
    content = models.TextField(blank=True)   # text OR base64 if contentType is an image

    # ---- visibility
    VIS_PUBLIC = 'PUBLIC'
    VIS_UNLISTED = 'UNLISTED'
    VIS_FRIENDS = 'FRIENDS'
    VIS_DELETED = 'DELETED'
    VISIBILITY_CHOICES = [
        (VIS_PUBLIC, 'Public'),
        (VIS_UNLISTED, 'Unlisted'),
        (VIS_FRIENDS, 'Friends Only'),
        (VIS_DELETED, 'Deleted'),
    ]
    visibility = models.CharField(max_length=10, choices=VISIBILITY_CHOICES, default=VIS_PUBLIC)

    # ---- timestamps
    published = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def soft_delete(self):
        """Mark this entry as deleted without removing the row."""
        self.visibility = self.VIS_DELETED
        # Note: calling save() with update_fields ensures updated_at is written too.
        self.save(update_fields=["visibility", "updated_at"])

    # ---- convenience URLs (computed later by serializers)
    # FQID will effectively be <author.host>api/authors/{author.id}/entries/{id}
    def save(self, *args, **kwargs):
        # the id needs to be the fqid
        if not self.id:
            author_serial = get_last_serial_from_fqid(self.author.id)
            entry_serial = str(uuid.uuid4())
            self.id = make_fqid(self.author.host, author_serial, "Entry", entry_serial)
        super().save(*args, **kwargs)

    class Meta:
        ordering = ['-published']

    def __str__(self):
        return f"{self.author.displayName}: {self.title or str(self.id)}"
    
class Comment(models.Model):
    """
    A comment on an entry made by an author.
    Used to connect discussions to their related post.
    """
    id = models.CharField(max_length=500, primary_key=True)
    author = models.ForeignKey('Author', on_delete=models.CASCADE)
    entry = models.ForeignKey('Entry', on_delete=models.CASCADE, related_name='comments')
    comment = models.TextField()
    contentType = models.CharField(max_length=50, default="text/plain")
    published = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.author.displayName}: {self.comment[:30]}"
    
    @property
    def web(self):
        author_serial = get_last_serial_from_fqid(self.author.id)
        comment_serial = get_last_serial_from_fqid(self.id)
        base = self.author.host.replace("/api/", "/").rstrip("/")
        return f"{base}/authors/{author_serial}/commented/{comment_serial}"
    
    def save(self, *args, **kwargs):
        if not self.id:
            author_serial = get_last_serial_from_fqid(self.author.id)
            comment_serial = str(uuid.uuid4())
            self.id = make_fqid(self.author.host, author_serial, "Comment", comment_serial)
        super().save(*args, **kwargs)

class Like(models.Model):
    """
    A like on an entry made by an author.
    We store likes seperately to enforce one-like-per-author constraints
    """
    id = models.CharField(max_length=500, primary_key=True)
    author = models.ForeignKey('Author', on_delete=models.CASCADE)
    entry = models.ForeignKey('Entry', on_delete=models.CASCADE, related_name='likes')
    published = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('author', 'entry')
    
    def __str__(self):
        return f"{self.author.displayName} liked {self.entry.title}"

    def save(self, *args, **kwargs):
        if not self.id:
            author_serial = get_last_serial_from_fqid(self.author.id)
            like_serial = str(uuid.uuid4())
            self.id = make_fqid(self.author.host, author_serial, "Like", like_serial)
        super().save(*args, **kwargs)
    
class CommentLike(models.Model):
    """
    A like on a comment made by an author.
    """
    id = models.CharField(max_length=500, primary_key=True)
    author = models.ForeignKey('Author', on_delete=models.CASCADE)
    comment = models.ForeignKey('Comment', on_delete=models.CASCADE, related_name='likes')
    published = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('author', 'comment')

    def __str__(self):
        return f"{self.author.displayName} liked a comment on {self.comment.entry.title}"
    # comment likes need to make their own proper fqid
    def save(self, *args, **kwargs):
        if not self.id:
            author_serial = get_last_serial_from_fqid(self.author.id)
            like_serial = str(uuid.uuid4())
            self.id = make_fqid(self.author.host, author_serial, "CommentLike", like_serial)
        super().save(*args, **kwargs)

# Keep track of relationships between authors
class Follow(models.Model):
    """
    Represents one author following another
    """
    STATUS_PENDING = 'PENDING'
    STATUS_APPROVED = 'APPROVED'
    STATUS_REJECTED = 'REJECTED'
    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_APPROVED, 'Approved'),
        (STATUS_REJECTED, 'Rejected')
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    follower = models.ForeignKey('Author', related_name='following', on_delete=models.CASCADE)
    followee = models.ForeignKey('Author', related_name='followers', on_delete=models.CASCADE)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=STATUS_PENDING)
    published = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('follower', 'followee')

    def __str__(self):
        return f"{self.follower.displayName} -> {self.followee.displayName} ({self.status})"


class GitHubActivity(models.Model):
    """
    Stores GitHub Activities
    """
    GITHUB_EVENT_CHOICES = [
        ('push', 'Push Event'),
        ('pull_request', 'Pull Request Event'),
        ('issues', 'Issues Event'),
        ('fork', 'Fork Event'),
        ('commit_comment', 'Commit Comment Event'),
        ('release', 'Release Event'),
    ]
    
    repository_name = models.CharField(max_length=255)
    pusher_name = models.CharField(max_length=255)  # User who triggered the event
    event_type = models.CharField(max_length=50, choices=GITHUB_EVENT_CHOICES)
    commit_message = models.TextField(null=True, blank=True)  # For commit-related events
    commit_url = models.URLField(null=True, blank=True)  # Link to the commit on GitHub
    pull_request_url = models.URLField(null=True, blank=True)  # Link to the PR (if applicable)
    issue_url = models.URLField(null=True, blank=True)  # Link to the issue (if applicable)
    release_url = models.URLField(null=True, blank=True)  # Link to the release (if applicable)
    published = models.DateTimeField(auto_now_add=True) 
    
    def __str__(self):
        return f"{self.pusher_name} triggered {self.get_event_type_display()} in {self.repository_name}"
    
class Node(models.Model):
    host_url = models.URLField(unique=True) # the url of the remote node

    # need basic pass and username for HTTP basic auth between nodes
    username = models.CharField(max_length=255) 
    password = models.CharField(max_length=255) 

    published = models.DateTimeField(auto_now_add=True) 

    # this is for controlling how any node can interact with the currently signed in node 
    allow_posts_from_this = models.BooleanField(default=True)
    allow_posts_to_this = models.BooleanField(default=True)

    # disabled = True would disconnect the node (checkmark on admin panel)
    disabled = models.BooleanField(default=False)

    def disable_connection(self):
        self.disabled = True
        self.allow_posts_from_this = False
        self.allow_posts_to_this = False
        self.save()

    def enable_connection(self):
        self.disabled = False
        self.allow_posts_from_this = True
        self.allow_posts_to_this = True
        self.save()
        
    def __str__(self):
        return self.host_url
    

class PollMetadata(models.Model):
    author = models.OneToOneField("Author", on_delete=models.CASCADE)
    last_event_id = models.CharField(max_length=50, null=True, blank=True)

    def __str__(self):
        return f"{self.author}: {self.last_event_id}"
