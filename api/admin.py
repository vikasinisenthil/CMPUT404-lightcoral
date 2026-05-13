from django.contrib import admin
from .models import Author, Entry, Comment, Like, CommentLike, Follow, Node, PollMetadata

class AuthorAdmin(admin.ModelAdmin):
    list_display = ['id', 'displayName', 'profile_description', 'registration_status', 'github', 'published']
    search_fields = ['displayName']
    list_filter = ['registration_status', 'published']  # need to filter by status so 2 see pending registrations easily
    list_editable = ['registration_status'] # admins need to approve regs so status should be editable
    ordering = ['displayName'] # want to see duplicates easily
    
class EntryAdmin(admin.ModelAdmin):
    list_display = ['id', 'title', 'author', 'visibility', 'published']
    list_filter = ['visibility']  # filter by visibility to find public ones easier
    search_fields = ['title']

class CommentAdmin(admin.ModelAdmin):
    list_display = ['id', 'author', 'entry', 'comment', 'published']
    search_fields = ['author__displayName', 'comment']
    list_filter = ['published']

class LikeAdmin(admin.ModelAdmin):
    list_display = ['id', 'author', 'entry', 'published']
    search_fields = ['author__displayName', 'entry__title']
    list_filter = ['published']

class CommentLikeAdmin(admin.ModelAdmin):
    list_display = ['id', 'author', 'comment', 'published']
    search_fields = ['author__displayName', 'comment__comment']
    list_filter = ['published']

class FollowAdmin(admin.ModelAdmin):
    list_display = ['id', 'follower', 'followee', 'status', 'published']
    search_fields = ['author__displayName', 'follower__displayName']
    list_filter = ['status']
    list_editable = ['status']

    @admin.action(description='Approve selected follow requests')
    def approve_follows(self, request, queryset):
        queryset.update(status=Follow.STATUS_APPROVED)
        return f"{self.follower.displayName} follows {self.followee.displayName} is approved."

    @admin.action(description='Reject selected follow requests')
    def reject_follows(self, request, queryset):
        queryset.update(status=Follow.STATUS_REJECTED)
        return f"{self.follower.displayName} follow request to {self.followee.displayName} is rejected."
    
class NodeAdmin(admin.ModelAdmin):
    list_display = ['host_url', 'disabled','published', 'allow_posts_from_this', 'allow_posts_to_this']
    list_filter = ['allow_posts_from_this', 'allow_posts_to_this'] 
    search_fields = ['host_url', 'username']
    list_editable = ['disabled', 'allow_posts_from_this', 'allow_posts_to_this'] 

class PollMetadataAdmin(admin.ModelAdmin):
    list_display = ['author', 'last_event_id']


admin.site.register(Author, AuthorAdmin)
admin.site.register(Entry, EntryAdmin)
admin.site.register(Comment, CommentAdmin)
admin.site.register(Like, LikeAdmin)
admin.site.register(CommentLike, CommentLikeAdmin)
admin.site.register(Follow, FollowAdmin)
admin.site.register(Node, NodeAdmin)
admin.site.register(PollMetadata, PollMetadataAdmin)