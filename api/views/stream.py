from rest_framework.decorators import api_view, permission_classes
from rest_framework import status, permissions
from rest_framework.response import Response
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_http_methods

from api.pagination import LightCoralPagination
from ..models import Author, Entry, Comment, Like, CommentLike, Follow
from ..serializers import AuthorSerializer, EntrySerializer, CommentSerializer, LikeSerializer, CommentLikeSerializer, FollowSerializer
from django.contrib.auth.models import User
from django.contrib.auth import authenticate, login, logout

@api_view(['GET'])
@permission_classes([permissions.AllowAny])
def stream_view(request):
    """
    GET: Returns the local home stream feed for this node.

    Provides a view of all public entries (newest -> oldest)
    Note: simple version for now - will be updated later.
    """

    viewer_id = None
    if request.user.is_authenticated and hasattr(request.user, 'author'):
        viewer_id = request.user.author.id
    
    is_admin = bool(getattr(request.user, "is_staff", False) or getattr(request.user, "is_superuser", False)) 
    # allow admin to see ALL entries
    entries = None
    if is_admin:
        entries = Entry.objects.order_by('-published')
    else:
        # start with all public entries
        public_qs = Entry.objects.filter(visibility=Entry.VIS_PUBLIC).select_related('author')
        if viewer_id is not None: # NOTE only checking this condition for now since authentication hasn't been implemented (by default every user should have a valid author id)
            # include viewer's self-made entries if viewer is an author
            viewer_author = get_object_or_404(Author, pk=viewer_id)
            owner_qs  = Entry.objects.filter(author=viewer_author).select_related('author').exclude(visibility=Entry.VIS_DELETED)

            # compute mutual-follow author ids (both sides APPROVED)
            followees = set(Follow.objects.filter(follower=viewer_author, status=Follow.STATUS_APPROVED).values_list('followee', flat=True)) # set of all the author_ids current-user follows
            followers  = set(Follow.objects.filter(followee=viewer_author, status=Follow.STATUS_APPROVED).values_list('follower', flat=True)) # set of all the author_ids that follow current-user
            friends_ids = list(followers.intersection(followees)) # set of friends / mutuals (followees that also follow current-user)

            # get unlisted entries from people I follow
            if followees:
                unlisted_qs = Entry.objects.filter(author_id__in=followees, visibility=Entry.VIS_UNLISTED)

                # get friends-only entries from friends
                if friends_ids:
                    friends_qs = Entry.objects.filter(author_id__in=friends_ids, visibility__in=[Entry.VIS_FRIENDS, Entry.VIS_UNLISTED]).select_related('author')
                    # union public + owner's + followee's unlisted +  mutual-friends entries
                    entries = (public_qs | owner_qs | unlisted_qs | friends_qs).distinct().order_by('-published')
                else:
                    # union public + owner's + followee's unlisted entries
                    entries = (public_qs | owner_qs | unlisted_qs).distinct().order_by('-published')
            else:
                entries = (public_qs | owner_qs).distinct().order_by('-published')
        else:
            # Only show public entries to non-authors
            entries = Entry.objects.filter(visibility=Entry.VIS_PUBLIC).select_related('author').order_by('-published')
    
    paginator = LightCoralPagination()
    page = paginator.paginate_queryset(entries, request)
    
    if page is not None:
        serializer = EntrySerializer(page, many=True, context={'request': request})
        # Return a structured response that includes pagination links and the specific "stream" type
        return Response({
            "type": "stream",
            "page_number": paginator.page.number,
            "size": paginator.page.paginator.per_page,
            "count": paginator.page.paginator.count,
            "next": paginator.get_next_link(),
            "previous": paginator.get_previous_link(),
            "items": serializer.data
        }, status=status.HTTP_200_OK)

    serializer = EntrySerializer(entries, many=True, context={'request': request})

    return Response({
        "type": "stream",
        "items": serializer.data
    }, status=status.HTTP_200_OK)
