from urllib.parse import urlparse
from rest_framework.decorators import api_view, permission_classes, authentication_classes
from rest_framework.response import Response
from rest_framework import status, permissions
from rest_framework.authentication import SessionAuthentication
from django.shortcuts import get_object_or_404
from ..models import Author, Entry, Comment, Follow, Node
from ..serializers import CommentSerializer, EntrySerializer
from ..pagination import paginate_comments
from api.views.authors import get_author_by_serial
from api.views.utils import get_node_w_basic_auth, get_object_by_serial, _get_origin_node_for_host, extract_serials_from_entry_fqid, check_node_auth_for_get, send_to_remote_inbox
import requests
from django.core.paginator import Paginator

@api_view(['GET', 'POST'])
@authentication_classes([SessionAuthentication])  # session auth for users, nodes checked manually
@permission_classes([permissions.AllowAny])
def entry_comments(request, author_serial, entry_serial):
    """
    GET: Retrieve paginated comments for a specific entry.
    POST: Add a new comment to an entry.
    """
    # for GET requests, also allow node-to-node auth (need to check manually because nodes aren't Django users)
    auth_error = check_node_auth_for_get(request, Node)
    if auth_error:
        return auth_error
    
    author = get_author_by_serial(request, author_serial)
    entry = get_object_by_serial(request=request, item_type="Entry", model=Entry, object_serial=entry_serial, author_serial=author_serial)

    if request.method == 'GET':
        # # need to ask the origin node for comments if this entry came from there 
        # origin_node = _get_origin_node_for_host(getattr(entry.author, "host", None))
                
        # if origin_node is not None:
        #     fqid = entry.id
        #     origin_author_serial, origin_entry_serial = extract_serials_from_entry_fqid(fqid)
        #     # note, this logic is following the same federation pattern that likes uses 
        #     upstream_url = f"{origin_node.host_url.rstrip('/')}/authors/{origin_author_serial}/entries/{origin_entry_serial}/comments/"
            
        #     try:
        #         upstream_resp = requests.get(
        #             upstream_url,
        #             auth=(origin_node.username, origin_node.password),
        #             timeout=5,
        #         )
                
        #         if upstream_resp.status_code == 200:
        #             data = upstream_resp.json() if upstream_resp.content else {"results": []}                    
        #             remote_items = data.get("src") or data.get("results") or []

        #             entry_web = EntrySerializer(entry, context={"request": request}).data["web"]

        #             # allows us to handle any remote node regardless of how they paginate
        #             normalized = {
        #                 "type": "comments",
        #                 "id": request.build_absolute_uri(),
        #                 "web": entry_web,
        #                 "page_number": int(request.GET.get("page", 1)),
        #                 "size": int(request.GET.get("size", 5)),
        #                 "count": data.get("count", len(remote_items)),
        #                 "src": remote_items,
        #             }

        #             return Response(normalized, status=status.HTTP_200_OK)

        #         else:
        #             print(f"origin comments came back with: {upstream_resp.status_code} for {upstream_url}, falling back to local DB")
        #     except Exception as e:
        #         print("origin comments fetch failed:", upstream_url, e)
        
        # fallback to local comments if origin node isn't available or errored
        ordered = Comment.objects.filter(entry=entry).order_by("-published")

        return Response(
            paginate_comments(
                request,
                ordered,
                entry_web=EntrySerializer(entry, context={"request": request}).data["web"]
            ),
            status=status.HTTP_200_OK
        )
        
    elif request.method == 'POST':
        if not request.user.is_authenticated or not hasattr(request.user, "author"):
            return Response(
                {"detail": "You must be logged in to post a comment."},
                status=status.HTTP_401_UNAUTHORIZED
            )
        
        if entry.visibility == Entry.VIS_DELETED:
            return Response(
                {"detail": "Cannot comment on a deleted entry."},
                status=status.HTTP_404_NOT_FOUND
            )
    
        comment_author = request.user.author

        if entry.visibility == Entry.VIS_FRIENDS:
            viewer = request.user.author

            # allow self-comments even if not "friends" with yourself
            if entry.author != viewer:
                follows = Follow.objects.filter(
                    follower=viewer, followee=author, status=Follow.STATUS_APPROVED
                ).exists()
                followed_back = Follow.objects.filter(
                    follower=author, followee=viewer, status=Follow.STATUS_APPROVED
                ).exists()

                if not (follows and followed_back):
                    return Response(
                        {"detail": "Only friends can comment on this entry."},
                        status=status.HTTP_403_FORBIDDEN
                    )
            
        serializer = CommentSerializer(
            data=request.data,
            context={'author': comment_author, 'entry': entry}
        )
        serializer.is_valid(raise_exception=True)
        comment = serializer.save()
        
        # send the comment to the remote node's inbox so they actually see it
        send_comment_to_remote(entry, comment, comment_author)
        
        return Response(serializer.data, status=status.HTTP_201_CREATED)

def serialize_comments_object(request, comments_qs):
    """
    Build the standard comments object: try to infer entry_web from first comment (if it exists)
    """
    entry_web = None
    first = comments_qs.first()
    if first:
        entry_web = EntrySerializer(
            first.entry, context={"request": request}
        ).data["web"]

    return paginate_comments(
        request=request,
        qs=comments_qs,
        entry_web=entry_web,
    )

@api_view(['GET'])
@permission_classes([permissions.AllowAny])
def author_commented_list_fqid(request, author_fqid):
    """
    GET (local only): List comments made by an author using their full FQID
    """
    try:
        author = Author.objects.get(pk=author_fqid)
    except Author.DoesNotExist:
        return Response({"detail": "Author not found"}, status=404)

    comments = Comment.objects.filter(author=author).order_by('-published')
    return Response(serialize_comments_object(request, comments))

@api_view(['GET', 'POST'])
@permission_classes([permissions.AllowAny])
def author_commented_list(request, author_serial):
    """
    GET (local + remote): list all comments the author has made
    POST: create a new comment and forward it to the entry's inbox
    """
    try:
        author = get_author_by_serial(request, author_serial)
    except Author.DoesNotExist:
        return Response({"detail": "Author not found"}, status=404)

    if request.method == 'GET':
        comments = Comment.objects.filter(author=author).order_by('-published')
        return Response(serialize_comments_object(request, comments))

    body = request.data

    if not request.user.is_authenticated:
        return Response({"detail": "Authentication required."}, status=401)

    # Logged in but user has no linked Author
    if not hasattr(request.user, 'author'):
        return Response({"detail": "No author profile associated with user."}, status=403)

    # Logged in, has author, but wrong author 
    if request.user.author.id != author.id:
        return Response({"detail": "You can only comment as yourself."}, status=403)

    if body.get("type") != "comment":
        return Response({"detail": "Invalid type"}, status=400)

    if "comment" not in body or "entry" not in body:
        return Response({"detail": "Missing comment or entry field"}, status=400)

    entry_fqid = body["entry"]

    # parse the entry fqid for host + serials
    parsed = urlparse(entry_fqid)
    entry_host = f"{parsed.scheme}://{parsed.netloc}/"
    entry_path = parsed.path.strip('/').split('/')

    # expecting authors/<serial>/entries/<serial>
    try:
        idx = entry_path.index("authors")
        entry_author_serial = entry_path[idx + 1]
        idx2 = entry_path.index("entries")
        entry_serial = entry_path[idx2 + 1]
    except (ValueError, IndexError):
        return Response({"detail": "Invalid entry fqid"}, status=400)

    # determine if entry is LOCAL or REMOTE
    local_host = request.build_absolute_uri('/api/')
    is_local = entry_fqid.startswith(local_host)

    # build the entry object from entry_fqid
    entry_obj = Entry.objects.filter(id=entry_fqid).first()

    serializer = CommentSerializer(
        data=body,
        context={"author": author, "entry": entry_obj}
    )
    serializer.is_valid(raise_exception=True)
    new_comment = serializer.save()

    # forward to remote node if REMOTE
    if not is_local:
        inbox_url = f"{entry_host}api/authors/{entry_author_serial}/inbox/"

        try:
            auth = get_node_w_basic_auth(request, Node)
            requests.post(
                inbox_url,
                json=serializer.data,
                auth=auth,
                timeout=5
            )
        except Exception as e:
            print("Forwarding failed:", e)

    # return the created comment
    return Response(serializer.data, status=201)

@api_view(['GET'])
@permission_classes([permissions.AllowAny])
def author_single_comment(request, author_serial, comment_serial):
    """
    GET (local or remote):
        Return a single comment made by the author with given SERIAL.
        Correctly resolves both local and remote comments.
    """
    try:
        comment = get_object_by_serial(
            request=request,
            model=Comment,
            object_serial=comment_serial,
            item_type="Comment",
            author_serial=author_serial
        )
    except:
        return Response({"detail": "Comment not found"}, status=404)

    serialized = CommentSerializer(comment).data
    return Response(serialized, status=200)

@api_view(['GET'])
@permission_classes([permissions.AllowAny])
def comment_by_fqid(request, comment_fqid):
    """
    GET (local only): return a single comment by its full FQID
    """

    try:
        comment = Comment.objects.get(id=comment_fqid)
    except Comment.DoesNotExist:
        return Response({"detail": "Comment not found"}, status=404)

    serialized = CommentSerializer(comment).data
    return Response(serialized, status=200)


@api_view(['GET'])
@permission_classes([permissions.AllowAny])
def entry_comments_by_fqid(request, entry_fqid):
    """
    GET (local only): comments for an entry by ENTRY_FQID
    """
    # Try to find the entry locally
    try:
        entry = Entry.objects.get(id=entry_fqid)
    except Entry.DoesNotExist:
        return Response(
            {"detail": "Entry not found"},
            status=status.HTTP_404_NOT_FOUND
        )

    ordered_comments = Comment.objects.filter(entry=entry).order_by("-published")

    entry_web = EntrySerializer(entry, context={"request": request}).data["web"]

    return Response(
        paginate_comments(
            request=request,
            qs=ordered_comments,
            entry_web=entry_web
        ),
        status=status.HTTP_200_OK
    )

@api_view(['GET'])
@permission_classes([permissions.AllowAny])
def entry_single_remote_comment(request, author_serial, entry_serial, remote_comment_fqid):
    """
    GET(local or remote): a single comment under an entry
    """

    try:
        entry = get_object_or_404(
            Entry,
            id__endswith=f"/entries/{entry_serial}",
            author__id__endswith=f"/authors/{author_serial}"
        )
    except Exception as e:
        return Response({"detail": "Entry not found"}, status=404)

    try:
        comment = Comment.objects.get(id=remote_comment_fqid)
    except Comment.DoesNotExist:

        # parse the host of the remote comment
        from urllib.parse import urlparse
        parsed = urlparse(remote_comment_fqid)
        remote_host = f"{parsed.scheme}://{parsed.netloc}"

        try:
            node = Node.objects.get(host_url__startswith=remote_host)
        except Node.DoesNotExist:
            return Response(
                {"detail": "Unknown remote host for comment"},
                status=404
            )

        # send GET request to remote node
        try:
            resp = requests.get(
                remote_comment_fqid,
                auth=(node.username, node.password),
                timeout=5,
            )
            if resp.status_code != 200:
                return Response({"detail": "Remote comment not found"}, status=404)

            remote_data = resp.json()

            return Response(remote_data, status=200)

        except Exception as e:
            return Response({"detail": "Failed to fetch remote comment"}, status=500)

    # local comment -> serialize normally
    data = CommentSerializer(comment).data
    return Response(data, status=200)

def send_comment_to_remote(entry, comment, commenter):
    from api.views.utils import find_node_by_host
    
    commenter_host = commenter.host.rstrip("/")
    entry_author_host = entry.author.host.rstrip("/")

    # if Im commenting on someone else's remote post, send it to their node so they see it
    if commenter_host != entry_author_host:
        origin_node = find_node_by_host(entry_author_host, Node)
        
        if origin_node:
            _send_comment_to_origin(origin_node, entry, comment, commenter)
        else:
            print(f"[send_comment_to_remote] Origin node not found for host = {entry_author_host}")
        return

def _send_comment_to_origin(remote_node, entry, comment, commenter):
    # sends the comment payload to the remote node's inbox by POSTing
    inbox_url = f"{entry.author.id.rstrip('/')}/inbox"
    
    print(f"[_send_comment_to_origin] Sending comment to: {inbox_url}")
    print(f"[_send_comment_to_origin] Using node: {remote_node.host_url} (username: {remote_node.username})")

    payload = {
        "type": "comment",
        "id": comment.id,
        "comment": comment.comment,
        "entry": entry.id,
        "author": {
            "id": commenter.id,
            "host": commenter.host,
            "displayName": commenter.displayName,
            "github": commenter.github or "",
            "profileImage": commenter.profileImage or "",
        },
    }

    send_to_remote_inbox(inbox_url, payload, remote_node, "comment")