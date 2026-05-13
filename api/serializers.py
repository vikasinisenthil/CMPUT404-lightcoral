from rest_framework import serializers
import base64
from .models import Author, Entry, Comment, Like, CommentLike, Node

def _sniff_mime(raw: bytes) -> str:
    if raw[:2] == b'\xFF\xD8': return "image/jpeg"
    if raw[:8] == b'\x89PNG\r\n\x1a\n': return "image/png"
    return "application/octet-stream"

# this automatically makes fields based on the model 
# ref on this if anyone wants: https://www.geeksforgeeks.org/python/modelserializer-in-serializers-django-rest-framework/
class AuthorSerializer(serializers.ModelSerializer):
    type = serializers.SerializerMethodField()
    
    class Meta:
        model = Author
        fields = ['type', 'id', 'displayName', 'profile_description', 'github', 'profileImage', 'host', 'web', 'registration_status', 'published']
        read_only_fields = ['id', 'published', 'host', 'web', 'registration_status']
    
    def get_type(self, obj):
        return "author"
    
class EntrySerializer(serializers.ModelSerializer):
    author = AuthorSerializer(read_only=True)   # nested, read-only
    url = serializers.SerializerMethodField()
    type = serializers.SerializerMethodField()         # "entry" for compatibility
    web = serializers.SerializerMethodField()  # For future frontend URL needs
    image_url = serializers.SerializerMethodField()
    comments = serializers.SerializerMethodField()
    likes = serializers.SerializerMethodField()

    class Meta:
        model = Entry
        fields = [
            'type',
            'id',
            'title',
            'description',
            'contentType',
            'content',
            'author',
            'comments',
            'likes',
            'published',
            'visibility',
            'url',
            'web',
            'image_url',
        ]
        read_only_fields = ['id', 'author', 'url', 'web', 'type', 'published']

    def get_type(self, obj):
        return "entry"

    def get_web(self, obj):
        entry_id_parts = obj.id.rstrip("/").split("/")
        if "authors" in entry_id_parts and "entries" in entry_id_parts:
            authors_idx = entry_id_parts.index('authors')
            entries_idx = entry_id_parts.index('entries')
            
            if authors_idx + 1 < len(entry_id_parts) and entries_idx + 1 < len(entry_id_parts):
                author_serial = entry_id_parts[authors_idx + 1]
                entry_serial = entry_id_parts[entries_idx + 1]
                base = obj.author.host.replace("/api/", "/").rstrip("/")
                return f"{base}/authors/{author_serial}/entries/{entry_serial}"
        
        return f"{obj.author.web}/entries/{obj.id}"
    
    def get_url(self, obj):
        return obj.id
    
    def get_comment_count(self, obj):
        # gets the comment count from the remote entry
        from .models import Node
        import requests
        
        request = self.context.get('request')
        if request:
            local_host = request.build_absolute_uri("/api/").rstrip("/")
            entry_host = obj.author.host.rstrip("/")

            if entry_host == local_host:
                return obj.comments.count()
            
            try:
                origin_node = Node.objects.filter(host_url__startswith=entry_host,disabled=False).first()
                if not origin_node:
                    return obj.comments.count() # fallback for safety
                if origin_node:
                    # getting serials from entry ID
                    entry_id_parts = obj.id.rstrip("/").split("/")
                    if "authors" in entry_id_parts and "entries" in entry_id_parts:
                        authors_idx = entry_id_parts.index('authors')
                        entries_idx = entry_id_parts.index('entries')
                        
                        if authors_idx + 1 < len(entry_id_parts) and entries_idx + 1 < len(entry_id_parts):
                            author_serial = entry_id_parts[authors_idx + 1]
                            entry_serial = entry_id_parts[entries_idx + 1]
                            
                            # getting the commets from origin to get accurate count
                            comments_url = f"{origin_node.host_url.rstrip('/')}/authors/{author_serial}/entries/{entry_serial}/comments/"
                            
                            resp = requests.get(comments_url, auth=(origin_node.username, origin_node.password), timeout=3)
                            
                            if resp.status_code == 200:
                                data = resp.json()
                                # need this elif to handle both paginated and non-paginated responses
                                if "count" in data:
                                    return data["count"]
                                elif "results" in data:
                                    return len(data["results"])
                                elif isinstance(data, list):
                                    return len(data)
            except Exception as e:
                print(f"failed to get the remote comment count: {e}")
        
        return obj.comments.count()
    
    def get_comments(self, obj):
        """Return nested comments object with pagination"""
        request = self.context.get('request')
        
        # Get comments ordered by newest first
        comments = obj.comments.all().order_by('-published')
        
        # Paginate comments (5 per page as per spec)
        from django.core.paginator import Paginator
        paginator = Paginator(comments, 5)
        page_number = request.GET.get('comments_page', 1) if request else 1
        try:
            page_number = int(page_number)
        except (ValueError, TypeError):
            page_number = 1
        
        page_obj = paginator.get_page(page_number)
        
        # Extract serials for URL construction
        entry_id_parts = obj.id.rstrip("/").split("/")
        author_serial = ""
        entry_serial = ""
        
        if "authors" in entry_id_parts and "entries" in entry_id_parts:
            authors_idx = entry_id_parts.index('authors')
            entries_idx = entry_id_parts.index('entries')
            
            if authors_idx + 1 < len(entry_id_parts) and entries_idx + 1 < len(entry_id_parts):
                author_serial = entry_id_parts[authors_idx + 1]
                entry_serial = entry_id_parts[entries_idx + 1]
        
        web_base = obj.author.host.replace("/api/", "/").rstrip("/")
        web_url = f"{web_base}/authors/{author_serial}/entries/{entry_serial}"
        
        comments_data = {
            "type": "comments",
            "web": web_url,
            "id": f"{obj.id}/comments",
            "page_number": page_number,
            "size": 5,
            "count": paginator.count,
            "src": CommentSerializer(page_obj, many=True, context=self.context).data
        }
        
        return comments_data

    def get_likes(self, obj):
        """Return nested likes object with pagination"""
        request = self.context.get('request')
        
        # Get likes ordered by newest first
        likes = obj.likes.all().order_by('-published')
        
        # Paginate likes (50 per page as per spec)
        from django.core.paginator import Paginator
        paginator = Paginator(likes, 50)
        page_number = request.GET.get('likes_page', 1) if request else 1
        try:
            page_number = int(page_number)
        except (ValueError, TypeError):
            page_number = 1
        
        page_obj = paginator.get_page(page_number)
        
        # Extract serials for URL construction
        entry_id_parts = obj.id.rstrip("/").split("/")
        author_serial = ""
        entry_serial = ""
        
        if "authors" in entry_id_parts and "entries" in entry_id_parts:
            authors_idx = entry_id_parts.index('authors')
            entries_idx = entry_id_parts.index('entries')
            
            if authors_idx + 1 < len(entry_id_parts) and entries_idx + 1 < len(entry_id_parts):
                author_serial = entry_id_parts[authors_idx + 1]
                entry_serial = entry_id_parts[entries_idx + 1]
        
        web_base = obj.author.host.replace("/api/", "/").rstrip("/")
        web_url = f"{web_base}/authors/{author_serial}/entries/{entry_serial}"
        
        likes_data = {
            "type": "likes",
            "web": web_url,
            "id": f"{obj.id}/likes",
            "page_number": page_number,
            "size": 50,
            "count": paginator.count,
            "src": LikeSerializer(page_obj, many=True, context=self.context).data
        }
        
        return likes_data

    def validate(self, attrs):
        MAX_IMAGE_BYTES = 10 * 1024 * 1024  # 10MB
        new_ct = attrs.get('contentType', getattr(self.instance, 'contentType', 'text/plain'))
        new_content = attrs.get('content', None)  # IMPORTANT: do not fall back to instance here
        old_ct = getattr(self.instance, 'contentType', None)
        allowed_text = {'text/plain', 'text/markdown'}
        allowed_images = {'image/png;base64', 'image/jpeg;base64', 'application/base64'}
        if new_ct not in (allowed_text | allowed_images):
            raise serializers.ValidationError("Unsupported contentType.")
        # If creating or SWITCHING to an image content type, require content in the payload
        switching_to_image = (new_ct in allowed_images) and (self.instance is None or old_ct not in allowed_images)
        if switching_to_image:
            if not new_content:
                raise serializers.ValidationError(
                    "When setting contentType to an image, you must include base64 data in 'content'."
                )
        # If already an image entry and the update includes 'content', ensure it isn't empty
        if new_ct in allowed_images and ('content' in attrs) and not new_content:
            raise serializers.ValidationError("content must include base64 data for image contentType.")
        if new_ct in allowed_images:
            try:
                raw = base64.b64decode(new_content or "", validate=True)
            except Exception:
                raise serializers.ValidationError("content must be valid base64 for image contentType.")
            if not raw:
                raise serializers.ValidationError("Empty image payload.")
            if len(raw) > MAX_IMAGE_BYTES:
                raise serializers.ValidationError(f"Image too large (>{MAX_IMAGE_BYTES//(1024*1024)}MB).")
        return attrs

    def create(self, validated_data):
        author = self.context['author']  # still set by the view from the URL
        return Entry.objects.create(author=author, **validated_data)
    
    def update(self, instance, validated_data):
        # Does NOT allow changing author/id via payload
        for field in ['title', 'content', 'contentType', 'visibility']:
            if field in validated_data:
                setattr(instance, field, validated_data[field])
        instance.save()
        return instance
    
    def get_image_url(self, obj):
        if not obj.contentType or ('image' not in obj.contentType and obj.contentType != 'application/base64'):
            return None
        request = self.context.get('request')
        base = obj.author.host.rstrip('/')
        path = f"{base}/authors/{obj.author.id}/entries/{obj.id}/image"
        return request.build_absolute_uri(path) if request else path
    
class EntriesSerializer(serializers.Serializer):
    """Serializer for paginated collection of entries (Entries object)"""
    type = serializers.CharField(default="entries", read_only=True)
    page_number = serializers.IntegerField(default=1)
    size = serializers.IntegerField()
    count = serializers.IntegerField()
    src = EntrySerializer(many=True)

class NodeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Node
        fields = ["host_url", "published"]

class CommentSerializer(serializers.ModelSerializer):
    author = AuthorSerializer(read_only=True)
    type = serializers.SerializerMethodField()
    contentType = serializers.CharField(required=False)
    entry = serializers.SerializerMethodField()
    web = serializers.SerializerMethodField()
    likes = serializers.SerializerMethodField()

    class Meta:
        model = Comment 
        fields = [
            'type',
            'id',
            'author',
            'comment',
            'contentType',
            'published',
            'entry',
            'web',
            'likes',
        ]
        read_only_fields = ['id', 'author', 'published']

    def get_type(self, obj):
        return "comment"
    
    def get_entry(self, obj):
        return obj.entry.id

    def get_web(self, obj):
        return obj.web
    
    def validate_comment(self, comment_str):
        if not comment_str or comment_str == "":
            raise serializers.ValidationError("Cannot have an empty comment")
        return comment_str.strip()
    
    def create(self, validated_data):
        author = self.context['author']
        entry = self.context['entry']
        validated_data.setdefault("contentType", "text/plain")
        return Comment.objects.create(author=author, entry=entry, **validated_data)
    
    def get_likes(self, obj):
        recent_likes = obj.likes.order_by('-published')[:5]
        return {
            "type": "likes",
            "id": f"{obj.id}/likes",
            "page_number": 1,
            "size": len(recent_likes),  
            "count": obj.likes.count(),
            "src": CommentLikeLiteSerializer(recent_likes, many=True).data
        }
    
class CommentsSerializer(serializers.Serializer):
    type = serializers.CharField(default="comments", read_only=True)
    id = serializers.CharField()
    web = serializers.CharField()
    page_number = serializers.IntegerField()
    size = serializers.IntegerField()
    count = serializers.IntegerField()
    src = CommentSerializer(many=True)
    
class LikeSerializer(serializers.ModelSerializer):
    author = AuthorSerializer(read_only=True)
    type = serializers.SerializerMethodField()
    object = serializers.SerializerMethodField() 

    class Meta:
        model = Like
        fields = ['type', 'id', 'author', 'published', "object"]
        read_only_fields = ['id', 'author', 'published']

    def get_type(self, obj):
        return "like"
    
    def get_object(self, obj):
        return obj.entry.id
    
class LikesSerializer(serializers.Serializer):
    # need to specify all of these manually bc theres not an actual DB model for this
    type = serializers.CharField()
    id = serializers.CharField(read_only=True)
    web = serializers.CharField()
    page_number = serializers.IntegerField(default=1)
    size = serializers.IntegerField()
    count = serializers.IntegerField()
    src = serializers.ListField(read_only=True)

class CommentLikeSerializer(serializers.ModelSerializer):
    author = AuthorSerializer(read_only=True)
    type = serializers.SerializerMethodField()
    object = serializers.SerializerMethodField() 

    class Meta:
        model = CommentLike
        fields = ['type', 'id', 'author', 'published', "object"]
        read_only_fields = ['id', 'author', 'published']
    
    def get_type(self, obj):
        return "like"

    def get_object(self, obj):
        return obj.comment.id

class CommentLikeLiteSerializer(serializers.ModelSerializer):
    type = serializers.SerializerMethodField()
    author = AuthorSerializer(read_only=True)
    object = serializers.SerializerMethodField()

    class Meta:
        model = CommentLike
        fields = ['type', 'id', 'author', 'published', 'object']

    def get_type(self, obj):
        return "like"

    def get_object(self, obj):
        return obj.comment.id

class FollowSerializer(serializers.ModelSerializer):
    actor = AuthorSerializer(source="follower", read_only=True) # follower - not changing the full model name in case I actually just break everything. Our db can keep the follower followee names, just change them in the serializer
    object = AuthorSerializer(source="followee", read_only=True) 
    type = serializers.SerializerMethodField()
    summary = serializers.SerializerMethodField()

    class Meta:
        model = __import__('api').models.Follow  # avoid circular import in top-level file import order
        fields = ['type', 'summary', 'actor', 'object']
        read_only_fields = ['id', 'actor', 'object', 'published']

    def get_type(self, obj):
        return "follow"

    def get_followee(self, obj):
        return obj.followee.id
    
    def get_summary(self, obj):
        return f"{obj.follower.displayName} wants to follow {obj.followee.displayName}"

class FollowActionSerializer(serializers.Serializer): 
    """ Serializer for (approve/reject) follow actions """ 
    # reference used for getting the fields: https://www.geeksforgeeks.org/python/choice-selection-fields-in-serializers-django-rest-framework/, accessed November 2, 2025 
    action = serializers.ChoiceField( 
        choices=["approve", "reject"],
        required=True, 
        error_messages={ "invalid_choice": "Invalid action. Must be 'approve' or 'reject'" })
    

class LoginSerializer(serializers.Serializer):
    """
    Serializer for validating the login payload
    """
    displayName = serializers.CharField(
        required=True #defaults to allow_null=False already
    )
    
    password = serializers.CharField(
        required=True,
        write_only=True, # password should not be sent back in api responses,
        style={"input_type": "password"}
    )

    def validate_displayName(self, disp_name):
        """
        Checking if the display name exists. 
        """
        from .models import Author

        displayName_exists = Author.objects.filter(
            displayName=disp_name
        ).exists()
        if not displayName_exists:
            raise serializers.ValidationError(
                {"detail": f"The display name {disp_name} does not exist."})
        
        return disp_name
    
class SignUpSerializer(serializers.Serializer):
    """
    Serializer to handle signup payload
    """
    displayName = serializers.CharField(
        required=True #defaults to allow_null=False already
    )
    
    password = serializers.CharField(
        required=True,
        write_only=True, # password should not be sent back in api responses,
        style={"input_type": "password"}
    )

    github = serializers.URLField(
        required=True 
    ) 

    profileImage = serializers.URLField(
        required=False,
        allow_blank=True
    )

    def validate_name_is_unique(self, displayName):
        """
        Checking if the display name already exists. (We're using these for login so they need to be unique)
        """
        from .models import Author

        displayName_exists = Author.objects.filter(
            displayName=displayName
        ).exists()
        if displayName_exists:
            raise serializers.ValidationError(
                f"The display name {displayName} is already taken. Please choose a different display name"
            )
        return displayName
