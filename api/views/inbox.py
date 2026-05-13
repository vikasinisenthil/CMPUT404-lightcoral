from urllib.parse import urlparse
from rest_framework import status
from rest_framework.response import Response
from django.shortcuts import get_object_or_404
from django.utils.timezone import now

from api.views.utils import get_node_w_basic_auth
from ..models import Author, CommentLike, Entry, Node, Follow, Like, Comment
from uuid import uuid4, UUID

"""
For any of these to be called, the node to node authentication must already have been done.
"""
def get_authenticated_remote_node(request):
    return get_node_w_basic_auth(request, Node)

def post_entry_to_inbox(entry_data, remote_author_data):
    
    # need to actually add the remote author to the DB of the authors inbox that its going to
    valid_remote_author_obj = make_or_find_remote_author(remote_author_data)

    visibility = entry_data.get("visibility")
    full_entry_id = entry_data.get("id")
    
    if visibility == "DELETED":
        try:
            local_copy = Entry.objects.get(id=full_entry_id)
        except Entry.DoesNotExist:
            return Response(
                {"detail": "Remote said to delete, but no local copy existed."},
                status = status.HTTP_204_NO_CONTENT,
            )
        # soft delete locally
        local_copy.visibility = Entry.VIS_DELETED
        local_copy.save()

        return Response(
            {"detail": "Remote deletion synced."},
            status=status.HTTP_200_OK
        )
    
    # Handles CREATE or UPDATE of entry
    # normalise camelCase/snake_case from different nodes
    contentType = entry_data.get("contentType") or entry_data.get("contentType")

    try:
        entry = Entry.objects.get(id=full_entry_id)

        # UPDATE
        entry.contentType = contentType
        entry.content = entry_data.get("content")
        entry.title = entry_data.get("title")
        entry.visibility = entry_data.get("visibility")
        entry.save()
        return Response(
            {"detail": "Updated entry in remote inbox!"},
            status=status.HTTP_200_OK
        )

    except Entry.DoesNotExist:
        try:
            Entry.objects.create(
                id=full_entry_id,
                author=valid_remote_author_obj,
                contentType=contentType,
                content=entry_data.get("content"),
                title=entry_data.get("title"),
                visibility=entry_data.get("visibility")
            )
            return Response(
                {"detail": "Posted to the remote inbox!"},
                status=status.HTTP_201_CREATED
            )

        except Exception as e:
            return Response({"detail": f"Failed to create entry: {e}"}, status=400)
            
    except Exception as e:
        return Response({"detail": "Failed to process entry."}, status=500)

def resolve_entry_by_fqid(object_url):
    parsed = urlparse(object_url)
    parts = [p for p in parsed.path.split("/") if p]

    # find "entries/<uuid>"
    if "entries" not in parts:
        return None
    
    entry_serial = parts[parts.index("entries") + 1]

    # try exact match
    try:
        return Entry.objects.get(id=object_url)
    except Entry.DoesNotExist:
        pass

    # fallback: match ending path
    try:
        return Entry.objects.get(id__endswith=f"/entries/{entry_serial}")
    except Entry.DoesNotExist:
        return None
    
def post_like_to_inbox(entry_data, remote_author_data):
    object_url = entry_data.get("object")
    if not object_url or not remote_author_data:
        return Response(
            {"detail": "Missing 'object' or 'author' on like activity."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # ensure remote author exists locally
    remote_author = make_or_find_remote_author(remote_author_data)

    is_delete = entry_data.get("deleted", False)

    path = urlparse(object_url).path
    segments = [s for s in path.split("/") if s]

    entry_id = None
    comment_id = None

    if "entries" in segments:
        idx = segments.index("entries")
        if idx + 1 < len(segments):
            entry_id = segments[idx + 1]

    # checking for for both "comments" (API endpoint) and "commented" (actual comment IDs!!)
    if "comments" in segments:
        idx = segments.index("comments")
        if idx + 1 < len(segments):
            comment_id = segments[idx + 1]
    elif "commented" in segments:
        idx = segments.index("commented")
        if idx + 1 < len(segments):
            comment_id = segments[idx + 1]

    # deals with incoming comment like
    if comment_id:
        # find the comment
        try:
            # the id should be the fqid but idk sometimes in our DB its not - this needs to be fixed but for now my patch is to check both
            comment = Comment.objects.get(id=object_url)
        except Comment.DoesNotExist:
            # fallback: try to find by comment_id serial with endswith
            try:
                comment = Comment.objects.get(id__endswith=f"/commented/{comment_id}")
            except Comment.DoesNotExist:
                return Response({"detail": "Target comment not found for like."}, 404)

        if is_delete:
            CommentLike.objects.filter(author=remote_author, comment=comment).delete()
            return Response({"detail": "Comment like removed"}, 200)

        clike, created = CommentLike.objects.get_or_create(
            author=remote_author,
            comment=comment,
        )
        return Response(
            {"type": "like", "detail": "Comment like stored."},
            201 if created else 200,
        )

    # deals with incoming entry like
    if entry_id:
        entry = resolve_entry_by_fqid(object_url)

        if not entry:
            return Response(
                {"detail": "Target entry not found for like."},
                status=status.HTTP_404_NOT_FOUND,
            )

        if is_delete:
            Like.objects.filter(author=remote_author, entry=entry).delete()
            return Response({"detail": "Entry like removed"}, 200)

        like, created = Like.objects.get_or_create(
            author=remote_author,
            entry=entry,
        )
        return Response(
            {"type": "like", "detail": "Entry like stored."},
            201 if created else 200,
        )

    return Response(
        {"detail": "Unsupported like object URL format."},
        400,
    )

def resolve_entry_by_fqid(object_url):
    parsed = urlparse(object_url)
    parts = [p for p in parsed.path.split("/") if p]

    if "entries" not in parts:
        return None
    
    entry_serial = parts[parts.index("entries") + 1]

    # Exact FQID match
    try:
        entry = Entry.objects.get(id=object_url)
        return entry
    except Entry.DoesNotExist:
        print("No FQID match")

    # match based on end of URL
    try:
        entry = Entry.objects.get(id__endswith=f"/entries/{entry_serial}")
        return entry
    except Entry.DoesNotExist:
        print("No match")

    return None

def post_comment_to_inbox(comment_data, remote_author_data):
    remote_author = make_or_find_remote_author(remote_author_data)

    comment_id = comment_data.get("id")
    comment_text = comment_data.get("comment")
    entry_id = comment_data.get("entry")

    if not comment_id or not comment_text or not entry_id:
        return Response(
            {"detail": "Missing 'id', 'comment', or 'entry' on comment activity."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    #finding the entry the comment is actually dor 
    try:
        entry_obj = Entry.objects.get(id=entry_id)
    except Entry.DoesNotExist:
        return Response(
            {"detail": f"Entry not found: {entry_id}"},
            status=status.HTTP_404_NOT_FOUND,
        )
    
    try:
        comment, created = Comment.objects.get_or_create(
            id=comment_id,
            defaults={
                "author": remote_author,
                "entry": entry_obj,
                "comment": comment_text
            }
        )
        
        # if it already existed, update the text in case they edited it (I can do this through the api in insomnia if I send the same ID)
        if not created:
            comment.comment = comment_text
            comment.save()
        
        return Response(
            {"detail": "Comment received by the remote!" if created else "Comment updated on the remote!"},
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )
    except Exception as e:
        print(f"Failed to mak comment in inbox: {e}")
        return Response(
            {"detail": f"Failed to make comment on the remote. error: {e}"},
            status=status.HTTP_400_BAD_REQUEST,
        )

def post_follow_to_inbox(entry_data, author_recieving, remote_author_data):
    """
    Handle an incoming 'follow' activity.

    - actor: remote author that wants to follow
    - object: local author (author_receiving)
    """
    print("[post_follow_to_inbox] HIT")
    # Ensure remote author exists locally
    remote_author = make_or_find_remote_author(remote_author_data)
    print(f"[post_follow_to_inbox] REMOTE AUTHOR: {remote_author}")
    print(f"[post_follow_to_inbox] REMOTE AUTHOR DATA: {remote_author_data}")
    print(f"[post_follow_to_inbox] RECIEVING AUTHOR DATA: {author_recieving}")
    
    # Create or update a Follow row: remote_author -> author_receiving
    follow, created = Follow.objects.get_or_create(
        follower=remote_author,
        followee=author_recieving,
        defaults={"status": Follow.STATUS_PENDING},
    )
    print(f"[post_follow_to_inbox] CREATE STATUS: {remote_author}")

    if not created and follow.status == Follow.STATUS_REJECTED:
        # If they previously got rejected and try again, mark it pending again
        follow.status = Follow.STATUS_PENDING
        follow.save()

    # Update friend counts just in case; they may already be mutual
    remote_author.update_friend_count()
    author_recieving.update_friend_count()

    return Response(
        {
            "detail": "Follow request stored in inbox.",
            "status": follow.status,
        },
        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
    )

def make_or_find_remote_author(remote_author_data):
    """
    Ensure a remote author exists in our local DB and return it.
    """

    raw_id = remote_author_data.get("id")
    raw_host = remote_author_data.get("host")

    if not raw_id or not raw_host:
        # Minimal safety: we *must* have an id + host
        raise ValueError("Remote author missing 'id' or 'host'")
    
    normalized_id = raw_id.rstrip("/")
    normalized_host = raw_host.rstrip("/")
    if normalized_host.endswith("/api"):
        normalized_host = normalized_host[:-4]

    # PREVENT nested FQIDs like http://host/authors/http://host/authors/id - this is actually a problem bc of creating duplicate cached copies
    if "/authors/http" in raw_id or raw_id.count("/authors/") > 1:
        raise ValueError(f"Malformed author ID (nested FQID): {raw_id}")

    # Get author fields
    displayName = remote_author_data.get("displayName", "Remote Author")
    profileImage = remote_author_data.get("profileImage")
    github = remote_author_data.get("github")

    # Create or update the local proxy Author
    # try to get the exisiting author first
    try:
        remote_author = Author.objects.get(id=normalized_id)

        # If author exists and has a django_user, they're local actually and we have bigger problems that this is being called at all
        if remote_author.django_user is not None:
            return remote_author
        
        if remote_author.host != normalized_host:
            print(f"Updating host for {displayName} from {remote_author.host} to {normalized_host}")
            remote_author.host = normalized_host
   
        # if they do exist but dont have a django user (theyre a remote author)
        remote_author.displayName = displayName
        remote_author.profileImage = profileImage
        remote_author.github = github
        remote_author.save()
        return remote_author
    except Author.DoesNotExist:
        remote_author = Author.objects.create(
            id=normalized_id,
            host=normalized_host,
            displayName=displayName,
            profileImage=profileImage,
            github=github,
            django_user=None,  # remote authors never log in here
            registration_status=Author.REG_STATUS_APPROVED,
        )

    return remote_author