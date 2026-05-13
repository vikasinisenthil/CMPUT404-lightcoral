from rest_framework.decorators import api_view, permission_classes
from rest_framework import status, permissions
from rest_framework.response import Response
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_http_methods
from ..models import Author, Node, Entry, Comment, Like, CommentLike, Follow
from ..serializers import AuthorSerializer, EntrySerializer, CommentSerializer, LikeSerializer, CommentLikeSerializer, FollowSerializer, FollowActionSerializer
from django.contrib.auth.models import User
from django.contrib.auth import authenticate, login, logout
import requests
from requests.auth import HTTPBasicAuth
from api.serializers import AuthorSerializer 

from urllib.parse import unquote
from django.http import Http404
from api.views.authors import get_author_by_serial


def get_author_by_identifier(request, author_identifier: str) -> Author:
    """
    Handles both:
      - local serials like "16"
      - full FQID URLs like "http://127.0.0.1:8001/api/authors/vdjsrrrrwjfnwi3432"
    """
    # decode %3A, %2F, etc.
    author_identifier = unquote(author_identifier)

    # If it looks like a full URL, treat it as the FQID primary key.
    if author_identifier.startswith("http://") or author_identifier.startswith("https://"):
        try:
            return Author.objects.get(pk=author_identifier)
        except Author.DoesNotExist:
            # Debugging info if needed
            print("DEBUG: could not find author with id =", author_identifier)
            print("DEBUG: existing author ids:", list(Author.objects.values_list("id", flat=True)))
            raise Http404("Author not found")

    # Otherwise, assume it's a local serial (e.g. "16") and reuse your existing helper
    return get_author_by_serial(request, author_identifier)

def send_follow_to_remote_inbox(follower: Author, followee: Author) -> None:
    """
    Send a 'follow' activity to the remote author's inbox, if followee is remote.
    Does nothing if followee is on the same host.
    """
    # Figuring out our local base host
    # If followee.host matches our own /api/ base, treat as local and return.
    # build our own host from any known Author if needed; but simplest:
    # we'll use follower.host as the local base (works if your authors' host is your node).
    print(f"[send_follow_to_remote_inbox] HIT")

    local_base = follower.host.rstrip("/")

    remote_base = followee.host.rstrip("/")

    if remote_base == local_base:
        print("[send_follow_to_remote_inbox] LOCAL FOLLOW")
        # local follow, nothing to send remotely
        return

    # Find Node matching remote host
    print(f"[send_follow_to_remote_inbox] Looking for Node for followee.host: '{followee.host}'")
    
    followee_base = followee.host.rstrip('/').replace('/api', '')
    print(f"[send_follow_to_remote_inbox] Followee base (normalized): '{followee_base}'")
    
    node = None
    all_nodes = Node.objects.filter(disabled=False)
    print(f"[send_follow_to_remote_inbox] Checking enabled nodes...")
    
    for n in all_nodes:
        node_base = n.host_url.rstrip('/').replace('/api', '')
        print(f"[send_follow_to_remote_inbox] Node host_url: '{n.host_url}' -> base: '{node_base}'")
        
        if n.host_url.rstrip('/') == followee.host.rstrip('/'):
            print(f"[send_follow_to_remote_inbox] EXACT MATCH!")
            node = n
            break
        
        # Try base domain match
        if node_base == followee_base:
            print(f"[send_follow_to_remote_inbox] BASE MATCH!")
            node = n
            break
    
    if not node:
        print(f"[send_follow_to_remote_inbox] No Node found for host: {followee.host}")
        return
    
    print(f"[send_follow_to_remote_inbox] Using Node: {node.host_url} (username: {node.username})")

    if node.disabled or not node.allow_posts_to_this:
        return
    
    if not node.allow_posts_to_this:
        return

    # Build inbox URL: followee.id is like "https://remote/api/authors/NNN"
    # We want "https://remote/api/authors/NNN/inbox/"
    from api.views.utils import get_last_serial_from_fqid

    followee_serial = get_last_serial_from_fqid(followee.id)
    inbox_url = f"{followee.id.rstrip('/')}/inbox"
    
    print(f"[send_follow_to_remote_inbox] Followee ID: '{followee.id}'")
    print(f"[send_follow_to_remote_inbox] Constructed inbox URL: '{inbox_url}'")

    # Build follow JSON as per spec
    follower_data = AuthorSerializer(follower).data
    followee_data = AuthorSerializer(followee).data

    print(follower_data)

    payload = {
        "type": "follow",
        "summary": f"{follower_data.get('displayName')} wants to follow {followee_data.get('displayName')}",
        "actor": {
            "type": "author",
            "id": follower_data["id"],
            "host": follower_data["host"],
            "displayName": follower_data["displayName"],
            "github": follower_data.get("github"),
            "profileImage": follower_data.get("profileImage"),
            "web": follower_data.get("web"),
        },
        "object": {
            "type": "author",
            "id": followee_data["id"],
            "host": followee_data["host"],
            "displayName": followee_data["displayName"],
            "github": followee_data.get("github"),
            "profileImage": followee_data.get("profileImage"),
            "web": followee_data.get("web"),
        },
    }
    print(f"[send_follow_to_remote_inbox] Payload: {payload}")
    print(f"[send_follow_to_remote_inbox] Sending POST to inbox_url: '{inbox_url}'")
    print(f"[send_follow_to_remote_inbox] Using auth username: '{node.username}'")

    try:
        resp = requests.post(
            inbox_url,
            json=payload,
            auth=HTTPBasicAuth(node.username, node.password),
            timeout=10,
        )
        
        print(f"[send_follow_to_remote_inbox] Response status: {resp.status_code}")
        print(f"[send_follow_to_remote_inbox] Response body: {resp.text}")
        
        if resp.status_code >= 400:
            print(f"[send_follow_to_remote_inbox] FAILED with status {resp.status_code}")
        else:
            print(f"[send_follow_to_remote_inbox] SUCCESS")
            
    except Exception as e:
        print(f"debug ERROR IN SENDING REMOTE FOLLOW: {e}")
        # Swallow errors; from A's point of view, we "sent" it.
        pass


@api_view(['GET'])
@permission_classes([permissions.AllowAny])
def get_following_list(request, author_serial):
    """
    GET: A list of who an author follows
    """
    if not request.user.is_authenticated:
        return Response(
            {"detail": "You must be logged in to get the list of who an author follows"},
            status=status.HTTP_401_UNAUTHORIZED
        )
    
    author = get_author_by_identifier(request, author_serial)

    qs = Follow.objects.filter(follower=author, status=Follow.STATUS_APPROVED).order_by('-published')
    serializer = FollowSerializer(qs, many=True)
    return Response(serializer.data, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([permissions.AllowAny])
def handle_followers(request, author_serial):
    """
    GET: list approved followers for an author
    !?POST: create a follow
    """
    followee = get_author_by_identifier(request, author_serial)
    # GET: Return list of followers
    if request.method == 'GET':
        followers = set()
        for follow_obj in Follow.objects.select_related('follower').filter(followee=followee, status=Follow.STATUS_APPROVED).order_by('-published'):
            followers.add(follow_obj.follower)
        author_serializer = AuthorSerializer(followers, many=True)
        authors = author_serializer.data

        res = {
            "type": "followers",
            "followers": authors
        }
        return Response(res, status=status.HTTP_200_OK)

def remove_follower(request, author_serial, follower_serial):
    """
    DELETE: Removes the curr author from following the other author
    """
    logged_in_author = request.user.author
    
    followee = get_author_by_identifier(request, author_serial)
    follower = get_author_by_identifier(request, follower_serial)
    
    if logged_in_author.id != follower.id:
        return Response(
            {"detail": "You can only remove followers for yourself, dont try this again please."},
            status=status.HTTP_403_FORBIDDEN
        )
    
    rel = Follow.objects.filter(follower=follower, followee=followee).first()
    if not rel:
        return Response(status=status.HTTP_404_NOT_FOUND)
    
    # Delete the follow relationship
    rel.delete()
    
    # Update friend counts for BOTH users (they might have been friends)
    follower.update_friend_count()
    followee.update_friend_count()
    
    # Get updated counts
    followers_count = Follow.objects.filter(followee=followee, status=Follow.STATUS_APPROVED).count()
    following_count = Follow.objects.filter(follower=follower, status=Follow.STATUS_APPROVED).count()
    
    return Response({
        "message": "Removed follower successfully.",
        "followers_count": followers_count,
        "following_count": following_count,
        "friend_count": follower.friend_count,
    }, status=status.HTTP_200_OK)

def check_if_following(request, author_serial, follower_fqid):
    """
    DELETE: Removes the curr author from following the other author
    """    
    followee = get_author_by_identifier(request, author_serial)
    follower = get_author_by_identifier(request, follower_fqid)
    
    if not request.user.is_authenticated:
        return Response(
            {"detail": "You must be logged in to check if people are following each other"},
            status=status.HTTP_401_UNAUTHORIZED
        )
    
    
    rel = Follow.objects.filter(follower=follower, followee=followee, status=Follow.STATUS_APPROVED).first()
    if not rel:
        return Response(
            {"detail": f"Author {author_serial} is not following author {follower_fqid}."},
            status=status.HTTP_404_NOT_FOUND
        )
    
    # returning the other author if they do follow them
    serializer = AuthorSerializer(follower)
    return Response(serializer.data, status=status.HTTP_200_OK)

@api_view(['GET', 'POST'])
@permission_classes([permissions.AllowAny])
def followers_view(request, author_serial):
    """
    GET: list approved followers for an author
    POST: create a follow
    """
    followee = get_author_by_identifier(request, author_serial)
    # GET: Return list of followers
    if request.method == 'GET':
        qs = Follow.objects.filter(followee=followee, status=Follow.STATUS_APPROVED).order_by('-published')
        serializer = FollowSerializer(qs, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

def unfollow_author(request, author_serial, follower_serial):
    """
    DELETE: unfollow an author
    """
    logged_in_author = request.user.author
    followee = get_author_by_identifier(request, author_serial)
    follower = get_author_by_identifier(request, follower_serial)
    
    if logged_in_author.id != follower.id:
        return Response(
            {"detail": "You can only unfollow for yourself, dont try this again please."},
            status=status.HTTP_403_FORBIDDEN
        )
    
    rel = Follow.objects.filter(follower=follower, followee=followee).first()
    if not rel:
        return Response(status=status.HTTP_404_NOT_FOUND)
    
    # Delete the follow relationship
    rel.delete()
    
    # Update friend counts for BOTH users
    follower.update_friend_count()
    followee.update_friend_count()
    
    # Get updated counts
    followers_count = Follow.objects.filter(followee=followee, status=Follow.STATUS_APPROVED).count()
    following_count = Follow.objects.filter(follower=follower, status=Follow.STATUS_APPROVED).count()
    
    return Response({
        "message": "Unfollowed successfully.",
        "followers_count": followers_count,
        "following_count": following_count,
        "friend_count": follower.friend_count,
    }, status=status.HTTP_200_OK)

def follow_author(request, author_identifier):
    """
    POST: Sends a follow request from the follower to followee.
    """
    followee = get_author_by_identifier(request, author_identifier)
    follower = request.user.author
    
    if follower.id == followee.id:
        return Response(
            {"detail": "You cannot follow yourself."},
            status=status.HTTP_400_BAD_REQUEST
        )

    is_remote_follow = follower.host.rstrip('/') != followee.host.rstrip('/')

    # Check if follow relationship already exists
    existing_follow_relation = Follow.objects.filter(
        follower=follower,
        followee=followee
    ).first()
    
    if existing_follow_relation:
        # If you're already approved anywhere, you're following.
        if existing_follow_relation.status == Follow.STATUS_APPROVED:
            return Response(
                {"detail": "Youre already following this author :)"},
                status=status.HTTP_400_BAD_REQUEST
            )

        # If it's a remote follow and somehow still pending, just upgrade it.
        if is_remote_follow and existing_follow_relation.status == Follow.STATUS_PENDING:
            existing_follow_relation.status = Follow.STATUS_APPROVED
            existing_follow_relation.save()
            # we can still (re)send the follow to remote inbox just in case
            send_follow_to_remote_inbox(follower, followee)

            serializer = FollowSerializer(existing_follow_relation)
            return Response({
                "message": "You are now following this author.",
                "follow": serializer.data,
                "followers_count": Follow.objects.filter(
                    followee=followee,
                    status=Follow.STATUS_APPROVED
                ).count(),
                "following_count": Follow.objects.filter(
                    follower=follower,
                    status=Follow.STATUS_APPROVED
                ).count(),
                "friend_count": follower.friend_count,
            }, status=status.HTTP_200_OK)

        if existing_follow_relation.status == Follow.STATUS_PENDING:
            return Response(
                {"detail": "Your follow request is still pending. Pls wait!"},
                status=status.HTTP_400_BAD_REQUEST
            )

        if existing_follow_relation.status == Follow.STATUS_REJECTED:
            # Allow retry
            existing_follow_relation.status = (
                Follow.STATUS_APPROVED if is_remote_follow else Follow.STATUS_PENDING
            )
            existing_follow_relation.save()
            send_follow_to_remote_inbox(follower, followee)
            serializer = FollowSerializer(existing_follow_relation)
            return Response({
                "message": "Follow request resent.",
                "follow": serializer.data,
                "followers_count": Follow.objects.filter(
                    followee=followee,
                    status=Follow.STATUS_APPROVED
                ).count(),
                "following_count": Follow.objects.filter(
                    follower=follower,
                    status=Follow.STATUS_APPROVED
                ).count(),
                "friend_count": follower.friend_count,
            }, status=status.HTTP_200_OK)

    # status depends on local vs remote
    status_value = (
        Follow.STATUS_APPROVED if is_remote_follow else Follow.STATUS_PENDING
    )

    follow = Follow.objects.create(
        follower=follower,
        followee=followee,
        status=status_value,
    )

    # if followee is remote, send follow object to their inbox
    send_follow_to_remote_inbox(follower, followee)

    serializer = FollowSerializer(follow)
    followers_count = Follow.objects.filter(
        followee=followee,
        status=Follow.STATUS_APPROVED
    ).count()
    following_count = Follow.objects.filter(
        follower=follower,
        status=Follow.STATUS_APPROVED
    ).count()

    return Response({
        "message": (
            "Follow request sent."
            if not is_remote_follow
            else "You are now following this remote author."
        ),
        "follow": serializer.data,
        "followers_count": followers_count,
        "following_count": following_count,
        "friend_count": follower.friend_count,
    }, status=status.HTTP_201_CREATED)

def handle_follow_request(request, actor_id, object_id):
    """
    POST: Approve or reject a follow request.
    """
    authenticated_author = request.user.author
    
    actor = get_author_by_identifier(request, actor_id)  # follower
    object_author = get_author_by_identifier(request, object_id)  # followee
    
    if authenticated_author.id != object_author.id:
        return Response(
            {"detail": "You can only manage follow requests for yourself."},
            status=status.HTTP_403_FORBIDDEN
        )

    follow = Follow.objects.filter(follower=actor, followee=object_author).first()
    if not follow:
        return Response({"detail": "Follow request not found."}, status=status.HTTP_404_NOT_FOUND)
    
    action = request.data.get("action")
    if action not in ["approve", "reject"]:
        return Response({"detail": "Invalid action."}, status=status.HTTP_400_BAD_REQUEST)
    
    if action == "approve":
        # Approve the follow request
        follow.status = Follow.STATUS_APPROVED
        follow.save()
        
        # Check if there's a reciprocal follow and handle it
        reciprocal = Follow.objects.filter(
            follower=follow.followee,
            followee=follow.follower
        ).first()
            
        if reciprocal and reciprocal.status != Follow.STATUS_APPROVED:
            reciprocal.status = Follow.STATUS_APPROVED
            reciprocal.save()
            # No else: Don't auto-create reciprocal - wait for the other user to follow back
            
        # NOW update friend counts after both relationships are saved
        follow.follower.update_friend_count()
        follow.followee.update_friend_count()
        
        message = "Follow request approved."
    else:
        # Reject the follow request
        follow.status = Follow.STATUS_REJECTED
        follow.save()
        
        # Update friend counts in case they were friends before
        follow.follower.update_friend_count()
        follow.followee.update_friend_count()
        
        message = "Follow request rejected."
    
    author = follow.followee
    
    # Get updated counts
    followers_count = Follow.objects.filter(followee=author, status=Follow.STATUS_APPROVED).count()
    following_count = Follow.objects.filter(follower=author, status=Follow.STATUS_APPROVED).count()
    
    return Response({
        "message": message,
        "followers_count": followers_count,
        "following_count": following_count,
        "friend_count_follower": follow.follower.friend_count,
        "friend_count_followee": follow.followee.friend_count,
    }, status=status.HTTP_200_OK)

@api_view(['GET'])
@permission_classes([permissions.AllowAny])
def author_follow_data(request, author_serial):
    """
    Returns the author's followers, following, and friend counts.
    Friends = mutual APPROVED follows.
    """
    author = get_author_by_identifier(request, author_serial)
    
    # Fetch APPROVED followers and following
    followers_qs = Author.objects.filter(
        following__followee=author,
        following__status=Follow.STATUS_APPROVED
    )
    following_qs = Author.objects.filter(
        followers__follower=author,
        followers__status=Follow.STATUS_APPROVED
    )

    follower_ids = set(followers_qs.values_list('id', flat=True))
    following_ids = set(following_qs.values_list('id', flat=True))
    mutual_ids = follower_ids.intersection(following_ids)
    friend_count = len(mutual_ids)

    # Optionally keep the cached field in sync
    if author.friend_count != friend_count:
        author.friend_count = friend_count
        author.save(update_fields=["friend_count"])

    return Response({
        "type": "follow_data",
        "author": author.displayName,
        "followers": list(follower_ids),
        "following": list(following_ids),
        "followers_count": len(follower_ids),
        "following_count": len(following_ids),
        "friend_count": friend_count,
    }, status=status.HTTP_200_OK)


@api_view(['GET'])
def get_author_follow_reqs(request, author_serial):
    """
    GET: All the follow requests of a local author
    """
    author = get_author_by_serial(request, author_serial)

    if not request.user.is_authenticated:
        return Response(
            {"detail": "You must be logged in to get author follow requests"},
            status=status.HTTP_401_UNAUTHORIZED
        )
    
    if request.user.author.id != author.id:
        return Response(
            {"detail": "You can only see your own follow requests."},
            status=status.HTTP_403_FORBIDDEN
        )
    
    pending_follows = Follow.objects.filter(
        followee=author, 
        status=Follow.STATUS_PENDING).select_related("follower", "followee").order_by("-published")
    
    serializer = FollowSerializer(pending_follows, many=True)
    return Response(serializer.data, status=status.HTTP_200_OK)

@api_view(['GET', "PUT", "DELETE"])
def manage_followers(request, author_serial, follower_id):
    """
    Handles the interactions beetween local authors and remote authors trying to approve follow reqs each other
    """
    if request.method == "GET":
        print("TODO")
        
    elif request.method == "PUT":
        request.data["action"] = "approve"
        return handle_follow_request(request, follower_id, author_serial)
        
    elif request.method == "DELETE":
        request.data["action"] = "reject"
        return handle_follow_request(request, follower_id, author_serial)


@api_view(['GET', "PUT", "DELETE"])
def manage_following(request, author_serial, followee_id):
    """
    Handles the interactions beetween local authors and remote authors trying to unfollow or follow each other
    """
    # check if the author is following the foreign author
    if request.method == "GET":
        return check_if_following(request, author_serial, followee_id)
        
    elif request.method == "PUT":
        # curr author is going to follow the follower_id
        return follow_author(request, followee_id)

    elif request.method == "DELETE":
        return unfollow_author(request, author_serial, followee_id)
