from rest_framework.decorators import api_view, permission_classes, authentication_classes
from rest_framework import status, permissions
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from django.shortcuts import get_object_or_404
from django.utils.http import http_date
from django.utils.timezone import now
from django.views.decorators.http import require_http_methods
from django.http import HttpResponse, HttpResponseNotFound
from rest_framework.authentication import SessionAuthentication, BasicAuthentication

from api.views.inbox import make_or_find_remote_author
from ..models import Author, Entry, Comment, Like, CommentLike, Follow, Node
from ..serializers import AuthorSerializer, EntrySerializer, CommentSerializer, LikeSerializer, CommentLikeSerializer, FollowSerializer
from django.db import IntegrityError
from django.contrib.auth.models import User
import base64, requests
from .utils import get_object_by_serial, get_last_serial_from_fqid
from .remote_discovery import get_all_local_authors_from_node

# I took this from the authors.py file
# Custom SessionAuthentication that doesn't enforce CSRF
class CsrfExemptSessionAuthentication(SessionAuthentication):
    def enforce_csrf(self, request):
        return  # Skip CSRF check

@api_view(['GET'])
@authentication_classes([CsrfExemptSessionAuthentication, BasicAuthentication])
@permission_classes([AllowAny])
def local_entry_detail(request, entry_serial):
    """
    GET: Return a single entry unless it is soft-deleted (404).
    """

    from api.views.authors import get_author_by_serial
    from api.views.utils import get_object_by_serial
    
    entry = get_object_by_serial(request=request, item_type="Entry", model=Entry, object_serial=entry_serial)
    author = entry.author

    # viewer identity
    viewer_author_id = None
    if request.user.is_authenticated and hasattr(request.user, 'author'):
        viewer_author_id = request.user.author.id

    is_admin = bool(getattr(request.user, "is_staff", False) or getattr(request.user, "is_superuser", False))
    is_owner = (viewer_author_id == author.id)

    # check mutual-follow for FRIENDS visibility
    is_friend = False
    if viewer_author_id is not None and not is_owner and not is_admin:
        try:
            viewer = Author.objects.get(pk=viewer_author_id)
        except Author.DoesNotExist:
            viewer = None
        if viewer:
            follows_author = Follow.objects.filter(follower=viewer, followee=author, status=Follow.STATUS_APPROVED).exists()
            author_follows_viewer = Follow.objects.filter(follower=author, followee=viewer, status=Follow.STATUS_APPROVED).exists()
            is_friend = follows_author and author_follows_viewer

    # Hide deleted entries from normal GET clients
    if request.method == 'GET':
        # Only allow ADMIN to see deleted entries
        if entry.visibility == Entry.VIS_DELETED and not is_admin:
            return Response(status=status.HTTP_404_NOT_FOUND)
        elif entry.visibility == Entry.VIS_UNLISTED:
            # Anyone can view if they have the link
            data = EntrySerializer(entry, context={'author': author, 'request': request}).data
            return Response(data, status=200)
        # Only allow admin / author / friends to see FRIENDS_ONLY entries
        elif entry.visibility == Entry.VIS_FRIENDS and not (is_admin or is_owner or is_friend):
            return Response(status=status.HTTP_404_NOT_FOUND)

        data = EntrySerializer(entry, context={'author': author, 'request': request}).data
        return Response(data)

@api_view(['GET', 'PUT', 'DELETE'])
@authentication_classes([CsrfExemptSessionAuthentication, BasicAuthentication])
@permission_classes([AllowAny])
def entry_detail(request, author_serial, entry_serial):
    """
    GET: Return a single entry unless it is soft-deleted (404).
    PUT: Partial update in place. If entry is deleted, return 409 Conflict.
    DELETE: Soft-delete (visibility='DELETED'), return 204. Idempotent.
    """
    from api.views.authors import get_author_by_serial
    from api.views.utils import get_object_by_serial
    author = get_author_by_serial(request, author_serial)
    entry = get_object_by_serial(request=request, item_type="Entry", model=Entry, object_serial=entry_serial, author_serial=author_serial)

    # viewer identity
    viewer_author_id = None
    if request.user.is_authenticated and hasattr(request.user, 'author'):
        viewer_author_id = request.user.author.id

    is_admin = bool(getattr(request.user, "is_staff", False) or getattr(request.user, "is_superuser", False))
    is_owner = (viewer_author_id == author.id)

    # Block unauthorized PUT/DELETE
    if request.method in ['PUT', 'DELETE'] and not (is_owner or is_admin):
        return Response(status=403)

    # check mutual-follow for FRIENDS visibility
    is_friend = False
    if viewer_author_id is not None and not is_owner and not is_admin:
        try:
            viewer = Author.objects.get(pk=viewer_author_id)
        except Author.DoesNotExist:
            viewer = None
        if viewer:
            follows_author = Follow.objects.filter(follower=viewer, followee=author, status=Follow.STATUS_APPROVED).exists()
            author_follows_viewer = Follow.objects.filter(follower=author, followee=viewer, status=Follow.STATUS_APPROVED).exists()
            is_friend = follows_author and author_follows_viewer

    # Hide deleted entries from normal GET clients
    if request.method == 'GET':
        # Only allow ADMIN to see deleted entries
        if entry.visibility == Entry.VIS_DELETED and not is_admin:
            return Response(status=status.HTTP_404_NOT_FOUND)
        elif entry.visibility == Entry.VIS_UNLISTED:
            # Anyone can view if they have the link
            data = EntrySerializer(entry, context={'author': author, 'request': request}).data
            return Response(data, status=200)
        # Only allow admin / author / friends to see FRIENDS_ONLY entries
        elif entry.visibility == Entry.VIS_FRIENDS and not (is_admin or is_owner or is_friend):
            return Response(status=status.HTTP_404_NOT_FOUND)

        data = EntrySerializer(entry, context={'author': author, 'request': request}).data
        return Response(data)


    if request.method == 'PUT':
        # Prevent editing a deleted entry (confusing UX otherwise)
        if entry.visibility == Entry.VIS_DELETED:
            return Response(
                {"detail": "This entry has been deleted."},
                status=status.HTTP_409_CONFLICT
            )
        # Partial updates are allowed so authors can change just one field
        serializer = EntrySerializer(entry, data=request.data, partial=True, context={'author': author, 'request': request})
        serializer.is_valid(raise_exception=True)

        # ownership: ensure request.user is this author before allowing update
        if not is_owner and not is_admin:
            return Response({"detail": "You dont have permission to edit this entry ggs."}, status=status.HTTP_403_FORBIDDEN)

        serializer.save()
        # Now, send this updated entry to all followers/friends
        send_entry_update_to_remote_nodes(entry)
        return Response(serializer.data, status=status.HTTP_200_OK)
    
    # DELETE (soft-delete). Idempotent: deleting an already-deleted entry still returns 204.
    if not is_owner and not is_admin:
        return Response({"detail": "You dont have permission to edit this entry ggs."}, status=status.HTTP_403_FORBIDDEN)
    
    if entry.visibility != Entry.VIS_DELETED:
        entry.soft_delete()
        send_delete_to_remote_nodes(entry)
    return Response(status=status.HTTP_204_NO_CONTENT)

def send_delete_to_remote_nodes(entry):
    """
    Ensures all remote nodes that should receive it get a
    delete notification when an entry is deleted.
    """
    local_author = entry.author

    follower_rels = Follow.objects.filter(
        followee=local_author,
        status=Follow.STATUS_APPROVED,
    ).select_related("follower")

    recipients = []

    for rel in follower_rels:
        follower = rel.follower

        if follower.host.rstrip("/") == local_author.host.rstrip("/"):
            continue

        recipients.append(follower)

    if not recipients:
        return

    nodes = Node.objects.filter(disabled=False)
    node_by_host = {n.host_url.rstrip("/"): n for n in nodes}

    payload = {
        "type": "entry",
        "id": entry.id,
        "visibility": "DELETED",
        "author": {
            "type": "author",
            "id": local_author.id,
            "host": local_author.host,
            "displayName": local_author.displayName,
            "github": local_author.github,
            "profileImage": local_author.profileImage,
        }
    }

    for recipient in recipients:
        node = node_by_host.get(recipient.host.rstrip("/"))
        if not node:
            continue

        inbox_url = f"{recipient.id.rstrip('/')}/inbox"  

        try:
            resp = requests.post(
                inbox_url,
                json=payload,
                auth=(node.username, node.password),
                timeout=5,
            )
            print("Sent DELETE", resp.status_code, inbox_url)
        except Exception as e:
            print("DELETE failed", inbox_url, e)

def send_entry_update_to_remote_nodes(entry):
    """
    Send this entry to all *remote* followers (and remote friends for FRIENDS visibility).
    Payload matches what /authors/{serial}/inbox expects, including type="entry".
    """
    print(f"[send_entry_update_to_remote_nodes] HIT for entry: {entry.id}")
    print(f"[send_entry_update_to_remote_nodes] Entry visibility: {entry.visibility}")
    
    local_author = entry.author
    print(f"[send_entry_update_to_remote_nodes] Local author: {local_author.displayName} ({local_author.host})")

    # Figure out who should receive this entry
    follower_rels = Follow.objects.filter(
        followee=local_author,
        status=Follow.STATUS_APPROVED,
    ).select_related("follower")
    
    print(f"[send_entry_update_to_remote_nodes] Found {follower_rels.count()} approved followers")

    recipients = []
    for rel in follower_rels:
        follower = rel.follower

        # skip local followers; they already see entries directly from DB
        if follower.host.rstrip("/") == local_author.host.rstrip("/"):
            print(f"[send_entry_update_to_remote_nodes]   Skipping local follower: {follower.displayName}")
            continue

        if entry.visibility == Entry.VIS_FRIENDS:
            # only send to mutuals
            is_mutual = Follow.objects.filter(
                follower=local_author,
                followee=follower,
                status=Follow.STATUS_APPROVED,
            ).exists()
            if not is_mutual:
                print(f"[send_entry_update_to_remote_nodes]   Skipping non-mutual: {follower.displayName}")
                continue

        print(f"[send_entry_update_to_remote_nodes]   Adding recipient: {follower.displayName} ({follower.host})")
        recipients.append(follower)

    if not recipients:
        print(f"[send_entry_update_to_remote_nodes] No remote recipients to send to")
        return
    
    print(f"[send_entry_update_to_remote_nodes] Total recipients to send to: {len(recipients)}")

    # Map host -> Node for credentials
    nodes = Node.objects.filter(disabled=False)
    node_by_host = {}
    
    print(f"[send_entry_update_to_remote_nodes] Building node map from {nodes.count()} enabled nodes...")
    for n in nodes:
        base_host = n.host_url.rstrip("/").replace("/api", "")
        node_by_host[base_host] = n
        print(f"[send_entry_update_to_remote_nodes]   Node: {n.host_url} -> base: {base_host}")

    # Build the payload our inbox expects
    author_payload = {
        "type": "author",
        "id": local_author.id,
        "host": local_author.host,
        "displayName": local_author.displayName,
        "github": local_author.github,
        "profileImage": local_author.profileImage,
        "web": local_author.web,
    }

    payload = {
        "type": "entry",   # THIS is critical for author_inbox
        "id": entry.id,
        "title": entry.title,
        "description": getattr(entry, "description", ""),
        "contentType": entry.contentType,
        "content": entry.content,
        "visibility": entry.visibility,
        "author": author_payload,
    }
    
    print(f"[send_entry_update_to_remote_nodes] Payload type: {payload['type']}, entry id: {payload['id']}")

    for recipient in recipients:
        print(f"\n[send_entry_update_to_remote_nodes] Processing recipient: {recipient.displayName}")
        print(f"[send_entry_update_to_remote_nodes]   Recipient host: {recipient.host}")
        
        recipient_base = recipient.host.rstrip("/").replace("/api", "")
        print(f"[send_entry_update_to_remote_nodes]   Recipient base: {recipient_base}")
        
        node = node_by_host.get(recipient_base)

        if not node:
            print(f"[send_entry_update_to_remote_nodes]   No node config found for host {recipient_base}")
            continue
            
        if not node.allow_posts_to_this:
            print(f"[send_entry_update_to_remote_nodes]   Node found but allow_posts_to_this=False")
            continue
        
        print(f"[send_entry_update_to_remote_nodes]   Using node: {node.host_url} (username: {node.username})")

        inbox_url = f"{recipient.id.rstrip('/')}/inbox"
        print(f"[send_entry_update_to_remote_nodes]   Inbox URL: {inbox_url}")

        try:
            resp = requests.post(
                inbox_url,
                json=payload,
                auth=(node.username, node.password),
                timeout=5,
            )
            print(f"[send_entry_update_to_remote_nodes]   Response status: {resp.status_code}")
            print(f"[send_entry_update_to_remote_nodes]   Response body: {resp.text[:200]}")
            
            if resp.status_code >= 400:
                print(f"[send_entry_update_to_remote_nodes]   FAILED to send entry to {inbox_url}")
            else:
                print(f"[send_entry_update_to_remote_nodes]   SUCCESS sending entry to {recipient.displayName}")
        except Exception as e:
            print(f"[send_entry_update_to_remote_nodes]   EXCEPTION sending to {recipient.displayName}: {e}")

def get_authenticated_remote_node(request):
    from api.views.utils import get_node_w_basic_auth
    return get_node_w_basic_auth(request, Node)

def _viewer_author_id_from_request(request):
    """
    Returns the logged-in author's ID OR a pseudo-ID for remote nodes
    to allow visibility checks for incoming requests.
    """

    # Local authenticated user
    if request.user.is_authenticated:
        try:
            return request.user.author.id
        except:
            return None

    # Remote node authenticated through Basic Auth
    node = get_authenticated_remote_node(request)
    if node:
        request.is_remote_node = True   # Attach flag for visibility logic
        return None  # Don't pretend to be any author

    return None

def _can_view_entry(request, entry, author):
    """
    Mirrors the checks you do in entry_detail(GET).
    PUBLIC: visible to anyone
    FRIENDS: admin/owner/mutual-follows only
    DELETED: admin only
    UNLISTED: allowed when you hit the URL (your current stream rules already keep it out of public lists)
    """
    is_admin = bool(getattr(request.user, "is_staff", False) or getattr(request.user, "is_superuser", False))
    if entry.visibility == Entry.VIS_DELETED:
        return is_admin

    if entry.visibility == Entry.VIS_PUBLIC:
        return True

    if entry.visibility == Entry.VIS_UNLISTED:
        return True  # reachable-by-URL behavior

    if entry.visibility == Entry.VIS_FRIENDS:
        viewer_author_id = _viewer_author_id_from_request(request)
        is_owner = (viewer_author_id == author.id)
        if is_admin or is_owner:
            return True
        if viewer_author_id is None:
            return False
        try:
            viewer = Author.objects.get(pk=viewer_author_id)
        except Author.DoesNotExist:
            return False
        follows_author = Follow.objects.filter(follower=viewer, followee=author, status=Follow.STATUS_APPROVED).exists()
        author_follows_viewer = Follow.objects.filter(follower=author, followee=viewer, status=Follow.STATUS_APPROVED).exists()
        return follows_author and author_follows_viewer

    return False

def _sniff_mime_from_bytes(raw: bytes) -> str:
    if raw.startswith(b"\xFF\xD8"): return "image/jpeg"
    if raw.startswith(b"\x89PNG\r\n\x1a\n"): return "image/png"
    return "application/octet-stream"

@api_view(['GET'])
@authentication_classes([CsrfExemptSessionAuthentication, BasicAuthentication])
@permission_classes([permissions.AllowAny])
def entry_image_by_ids(request, author_serial, entry_serial):
    """
    GET /api/authors/{author_id}/entries/{entry_id}/image
    Streams the image bytes if the entry is an image and the viewer can see it.
    """
    from api.views.authors import get_author_by_serial
    author = get_author_by_serial(request, author_serial)
    entry = get_object_by_serial(request=request, item_type="Entry", model=Entry, object_serial=entry_serial, author_serial=author_serial)

    # visibility gate
    if not _can_view_entry(request, entry, author):
        return Response(status=status.HTTP_404_NOT_FOUND)

    # ensure it's an image type
    if entry.contentType not in ('image/png;base64', 'image/jpeg;base64', 'application/base64'):
        return Response(status=status.HTTP_404_NOT_FOUND)

    try:
        raw = base64.b64decode(entry.content or "", validate=True)
    except Exception:
        return Response(status=status.HTTP_404_NOT_FOUND)

    if not raw:
        return Response(status=status.HTTP_404_NOT_FOUND)
    
    if entry.contentType == 'application/base64':
        mime = _sniff_mime_from_bytes(raw)
    else:
        mime = entry.contentType.split(";")[0]  # "image/png;base64" -> "image/png"

    resp = HttpResponse(raw, content_type=mime)
    # lightweight caching headers (optional)
    resp['Last-Modified'] = http_date(entry.updated_at.timestamp()) if entry.updated_at else http_date(now().timestamp())
    return resp

@api_view(['GET'])
@authentication_classes([CsrfExemptSessionAuthentication, BasicAuthentication])
@permission_classes([permissions.AllowAny])
def entry_image_by_fqid(request, entry_fqid):
    """
    GET /api/entries/{ENTRY_FQID}/image
    Minimal compatibility: we accept a full URL, extract the UUID at the end,
    and serve the same as /authors/{id}/entries/{uuid}/image if it’s local.
    """
    # naive parse: last path segment is UUID, the one before is author_id
    # Example fqid: http://node/api/authors/123/entries/6be2.../image
    entry_fqid = request.GET.get('fqid')
    
    if not entry_fqid:
        return Response(
            {"detail": "Missing 'fqid' query parameter. Usage: /api/entries/image?fqid=<full_url>"},
            status=status.HTTP_400_BAD_REQUEST
        )
    try:
        parts = [p for p in entry_fqid.split('/') if p]
        authors_idx = parts.index('authors')
        author_serial = int(parts[authors_idx + 1])
        
        # Find 'entries' in the path
        if 'entries' not in parts:
            raise ValueError("Invalid FQID format: missing 'entries'")
        
        entries_idx = parts.index('entries')
        entry_uuid = parts[entries_idx + 1] # .../authors/{author_id}/entries/{uuid}
    except Exception:
        return Response(status=status.HTTP_404_NOT_FOUND)

    # delegate to the IDs endpoint
    return entry_image_by_ids(request, author_serial=author_serial, entry_serial=entry_uuid)
