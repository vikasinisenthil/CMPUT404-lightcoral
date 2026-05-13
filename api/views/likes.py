from urllib.parse import urlparse
import requests
from rest_framework.decorators import api_view, permission_classes, authentication_classes
from rest_framework import status, permissions
from rest_framework.authentication import SessionAuthentication
from rest_framework.response import Response
from django.shortcuts import get_object_or_404
from ..models import Author, Entry, Comment, Follow, Like, CommentLike, Node
from django.db import IntegrityError
from ..serializers import LikeSerializer, LikesSerializer, CommentLikeSerializer
from django.contrib.auth.models import User
from django.core.paginator import Paginator
from api.views.utils import get_object_by_serial, _get_origin_node_for_host, extract_serials_from_entry_fqid, check_node_auth_for_get, get_last_serial_from_fqid, send_to_remote_inbox

@api_view(['GET', 'POST', 'DELETE'])
@authentication_classes([SessionAuthentication])  # session auth for users, nodes checked manually
@permission_classes([permissions.AllowAny])
def entry_likes(request, author_serial, entry_serial):
    """
    GET: Retrieve all likes for a specific entry
         - If entry is remote-origin, proxy GET to origin node and
           fall back to local DB if origin denies/errs.
    POST: Like an entry
    DELETE: Unlike an entry
    """
    # for GET requests, also allow node-to-node auth (need to check manually because nodes aren't Django users)
    auth_error = check_node_auth_for_get(request, Node)
    if auth_error:
        return auth_error
    
    def normalize(serial):
        # handle cases where router accidentally passes an FQID
        return str(serial).split("/")[-1]

    author_serial = normalize(author_serial)
    entry_serial = normalize(entry_serial)

    entry = get_object_by_serial(
        request=request,
        item_type="Entry",
        model=Entry,
        object_serial=entry_serial,
        author_serial=author_serial,
    )

    # Federation developed and debugged with help of Chatgpt, OpenAI, "How federation on likes works for node to node?" 17/11/25
    if request.method == 'GET':
        # We will not get the right amount of likes from the remote. This is due to the fundemental strcture of the federation

        # origin_node = _get_origin_node_for_host(getattr(entry.author, "host", None))
        # If entry comes from a remote node → try asking the origin
        # if origin_node is not None:
        #     fqid = entry.id
        #     origin_author_serial, origin_entry_serial = extract_serials_from_entry_fqid(fqid)

        #     # Forward pagination params to remote node
        #     page = request.GET.get('page', 1)
        #     size = request.GET.get('size', 50)

        #     upstream_url = (
        #         f"{origin_node.host_url.rstrip('/')}/authors/"
        #         f"{origin_author_serial}/entries/{origin_entry_serial}/likes?page={page}&size={size}"
        #     )

        #     try:
        #         upstream_resp = requests.get(
        #             upstream_url,
        #             auth=(origin_node.username, origin_node.password),
        #             timeout=5,
        #         )

        #         if upstream_resp.status_code == 200:
        #             # happy path → trust origin
        #             data = upstream_resp.json() if upstream_resp.content else []
        #             return Response(data, status=status.HTTP_200_OK)
        #         else:
        #             # log + fall back
        #             print(
        #                 f"DEBUG: origin likes returned {upstream_resp.status_code} "
        #                 f"for {upstream_url}, falling back to local DB"
        #             )
        #     except Exception as e:
        #         print("DEBUG: origin likes fetch failed:", upstream_url, e)

        # use local DB
        likes = Like.objects.filter(entry=entry).order_by('-published')

        default_size = 50
        try:
            page_size = int(request.GET.get('size', default_size))
        except (ValueError, TypeError):
            page_size = default_size

        # Determine Page Number
        try:
            page_number = int(request.GET.get('page', 1))
        except (ValueError, TypeError):
            page_number = 1
        
        # Paginate
        paginator = Paginator(likes, page_size)
        page_obj = paginator.get_page(page_number)
        
        # Serialize only the current page
        like_list = LikeSerializer(page_obj, many=True).data

        likes_payload = {
            "type": "likes",
            "id": f"{entry.id.rstrip('/')}/likes",
            "web": entry.author.web,
            "page_number": page_number,
            "size": page_size,
            "count": paginator.count, 
            "src": like_list
        }
        serializer = LikesSerializer(likes_payload)
        return Response(serializer.data, status=status.HTTP_200_OK)

    if not request.user.is_authenticated or not hasattr(request.user, 'author'):
        return Response({"detail": "You have to be logged in to like posts"}, status=status.HTTP_401_UNAUTHORIZED)

    liker = request.user.author

    if request.method == 'POST':
        try:
            like, created = Like.objects.get_or_create(author=liker, entry=entry)
            if not created:
                return Response({'detail': 'Already liked this entry.'}, status=status.HTTP_400_BAD_REQUEST)

            # tell remote node if this is one of its authors
            send_entry_like_to_remote(entry, liker)

            serializer = LikeSerializer(like)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        except IntegrityError:
            return Response({'detail': 'Already liked this entry.'}, status=status.HTTP_400_BAD_REQUEST)

    elif request.method == 'DELETE':
        like = Like.objects.filter(author=liker, entry=entry).first()
        if like:
            like.delete()
            send_entry_unlike_to_remote(entry, liker)
            return Response(status=status.HTTP_204_NO_CONTENT)
        return Response({'detail': 'Like not found.'}, status=status.HTTP_404_NOT_FOUND)

@api_view(['GET', 'POST', 'DELETE'])
@authentication_classes([SessionAuthentication]) 
@permission_classes([permissions.AllowAny])
def comment_likes(request, author_serial, comment_serial):
    """
    GET: Retrieve all likes for a specific comment
         - If comment is remote-origin, proxy GET to origin node
    POST: Like a comment
    DELETE: Unlike a comment
    """
    auth_error = check_node_auth_for_get(request, Node)
    if auth_error:
        return auth_error
    
    # note, fedeation logic gotten from how we federate likes
    # does this comment exist locally or not
    try:
        comment = get_object_by_serial(
            request=request,
            model=Comment,
            object_serial=comment_serial,
            item_type="Comment",
            author_serial=author_serial,
        )
    except:
        # if couldnt find the comment locally then proxy to remote node bc its from there
        comment = None

    if request.method == 'GET':
        # get pagination params
        try:
            page_number = int(request.GET.get('page', 1))
        except (ValueError, TypeError):
            page_number = 1

        try:
            page_size = int(request.GET.get('size', 50))
        except (ValueError, TypeError):
            page_size = 50

        if comment:
            origin_node = _get_origin_node_for_host(getattr(comment.author, "host", None))

            if origin_node is not None:
                # then the comment is remote so then we have to proxy to the origin node for complete like list for the comment likes
                origin_comment_serial = get_last_serial_from_fqid(comment.id)
                origin_author_serial = get_last_serial_from_fqid(comment.author.id)
                
                upstream_url = (f"{origin_node.host_url.rstrip('/')}/authors/{origin_author_serial}/comments/{origin_comment_serial}/likes"
                                f"?page={page_number}&size={page_size}")

                # note, I took this logic following the same federation pattern that likes uses 
                try:
                    upstream_resp = requests.get(
                        upstream_url,
                        auth=(origin_node.username, origin_node.password),
                        timeout=5,
                    )
                    if upstream_resp.status_code == 200:
                        data = upstream_resp.json() if upstream_resp.content else []
                        return Response(data, status=status.HTTP_200_OK)
                    else:
                        print(f"the remote gave back {upstream_resp.status_code} for {upstream_url}")
                except Exception as e:
                    print(f"failed to fetch comment likes from origin: {upstream_url}, {e}")

            # if fetch failed just return local likes
            likes = CommentLike.objects.filter(comment=comment)
            # Paginate
            paginator = Paginator(likes, page_size)
            page_obj = paginator.get_page(page_number)
            like_list = CommentLikeSerializer(page_obj, many=True).data 

            likes_payload = {
                "type": "likes",
                "id": f"{comment.id.rstrip('/')}/likes",
                "web": comment.author.web,
                "page_number": page_number,
                "size": page_size,
                "count": paginator.count,
                "src": like_list
            }
            serializer = LikesSerializer(likes_payload)
            return Response(serializer.data, status=status.HTTP_200_OK)
        
        # comment wasnt found locally, its remote 
        author = Author.objects.filter(id__endswith=f"/authors/{author_serial}").first()
        if author:
            origin_node = _get_origin_node_for_host(author.host)
            if origin_node:
                upstream_url = (f"{origin_node.host_url.rstrip('/')}/authors/{origin_author_serial}/comments/{origin_comment_serial}/likes"
                                f"?page={page_number}&size={page_size}")
                try:
                    upstream_resp = requests.get(
                        upstream_url,
                        auth=(origin_node.username, origin_node.password),
                        timeout=5,
                    )
                    if upstream_resp.status_code == 200:
                        data = upstream_resp.json() if upstream_resp.content else []
                        return Response(data, status=status.HTTP_200_OK)
                except Exception as e:
                    print(f"failed to fetch remote comment likes: {e}")
        
        return Response([], status=status.HTTP_200_OK)

    if not request.user.is_authenticated or not hasattr(request.user, 'author'):
        return Response({"detail": "You have to be logged in to like comments"}, status=status.HTTP_401_UNAUTHORIZED)

    liker = request.user.author
    
    # check the comment author and if they're remote or not
    if comment:
        comment_author = comment.author
        comment_fqid = comment.id
    else:
        # comment not cached locally (isnt in our db ), look up author
        comment_author = Author.objects.filter(id__endswith=f"/authors/{author_serial}").first()
        if not comment_author:
            return Response({"detail": "Comment author wasnt found"}, status=status.HTTP_404_NOT_FOUND)
        comment_fqid = f"{comment_author.id.rstrip('/')}/commented/{comment_serial}"
    
    # check if comment author is remote
    liker_host = liker.host.rstrip("/")
    comment_author_host = comment_author.host.rstrip("/")
    is_remote = liker_host != comment_author_host
    
    if request.method == 'POST':
        # only create local like if comment is cached (which means the post and comment are from US on our local othewise it wouldn't be in our db)
        if comment:
            try:
                existing_like = CommentLike.objects.filter(author=liker, comment=comment).first()
                if existing_like:
                    return Response({'detail': 'Already liked this comment.'}, status=status.HTTP_400_BAD_REQUEST)
                like = CommentLike.objects.create(author=liker, comment=comment)

            except IntegrityError:
                return Response({'detail': 'Already liked this comment.'}, status=status.HTTP_400_BAD_REQUEST)
        
        # send to remote inbox if needed
        if is_remote:
            origin_node = _get_origin_node_for_host(comment_author.host)
            if not origin_node:
                return Response({"detail": "Remote node wasnt configured"}, status=status.HTTP_404_NOT_FOUND)
            
            inbox_url = f"{comment_author.id.rstrip('/')}/inbox"
            payload = {
                "type": "like",
                "summary": f"{liker.displayName} liked your comment",
                "object": comment_fqid,
                "author": {
                    "id": liker.id,
                    "host": liker.host,
                    "displayName": liker.displayName,
                    "github": liker.github or "",
                    "profileImage": liker.profileImage or "",
                },
            }
            
            success, status_code, response_text = send_to_remote_inbox(inbox_url, payload, origin_node, "comment like")
            if not success:
                return Response(
                    {"detail": f"Remote node gave back {status_code}: {response_text[:100]}"},
                    status=status.HTTP_502_BAD_GATEWAY if status_code != 500 else status.HTTP_500_INTERNAL_SERVER_ERROR
                )
        
        if comment:
            serializer = CommentLikeSerializer(like)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        else:
            return Response({"detail": "Like sent to remote node"}, status=status.HTTP_201_CREATED)
    
    elif request.method == 'DELETE':
        # only delete local like if comment is cached (the entry was on OUR node)
        if comment:
            like = CommentLike.objects.filter(author=liker, comment=comment).first()
            if not like:
                return Response({'detail': 'Like not found.'}, status=status.HTTP_404_NOT_FOUND)
            like.delete()
        
        # send to remote inbox if its remote so it can delete the like
        if is_remote:
            origin_node = _get_origin_node_for_host(comment_author.host)
            if not origin_node:
                return Response({"detail": "Remote node wasnt configured"}, status=status.HTTP_404_NOT_FOUND)
            
            inbox_url = f"{comment_author.id.rstrip('/')}/inbox"
            payload = {
                "type": "like",
                "summary": f"{liker.displayName} unliked your comment",
                "object": comment_fqid,
                "deleted": True,
                "author": {
                    "id": liker.id,
                    "host": liker.host,
                    "displayName": liker.displayName,
                    "github": liker.github or "",
                    "profileImage": liker.profileImage or "",
                },
            }
            
            success, status_code, response_text = send_to_remote_inbox(inbox_url, payload, origin_node, "comment unlike")
            if not success:
                return Response(
                    {"detail": f"Remote node gave back {status_code}: {response_text[:100]}"},
                    status=status.HTTP_502_BAD_GATEWAY if status_code != 500 else status.HTTP_500_INTERNAL_SERVER_ERROR
                )
        
        return Response(status=status.HTTP_204_NO_CONTENT)


def send_entry_like_to_remote(entry, liker, deleted=False):
    """
    Sync likes to all remote nodes that have a copy of this entry
    """
    from api.views.utils import find_node_by_host

    liker_host = liker.host.rstrip("/")
    author_host = entry.author.host.rstrip("/")
    
    print(f"[send_entry_like_to_remote] Liker host: {liker_host}")
    print(f"[send_entry_like_to_remote] Entry author host: {author_host}")
    print(f"[send_entry_like_to_remote] Deleted={deleted}")

    # If liker is remote and the entry author is local
    if liker_host != author_host:
        origin_node = find_node_by_host(author_host, Node)
        
        if origin_node:
            _send_like_to_origin(origin_node, entry, liker, deleted)
        else:
            print(f"[send_entry_like_to_remote] Origin node not found for host = {author_host}")
        return

    # If liker is local, find all entry copies except the origin copy
    remote_copies = Entry.objects.filter(id=entry.id).exclude(
        author__host=author_host
    ).select_related("author")

    if not remote_copies:
        print(f"[send_entry_like_to_remote] No remote copies found")
        return

    print(f"[send_entry_like_to_remote] Found {remote_copies.count()} remote copies")
    nodes = Node.objects.filter(disabled=False)
    node_map = {}
    for n in nodes:
        node_base = n.host_url.rstrip("/").replace("/api", "")
        node_map[node_base] = n
    
    print(f"[send_entry_like_to_remote] Built node map with {len(node_map)} nodes")

    liker_payload = {
        "id": liker.id,
        "host": liker.host,
        "displayName": liker.displayName,
        "github": liker.github or "",
        "profileImage": liker.profileImage or "",
    }

    payload = {
        "type": "like",
        "summary": f"{liker.displayName} {'unliked' if deleted else 'liked'} your post",
        "object": entry.id,
        "author": liker_payload,
    }

    if deleted:
        payload["deleted"] = True

    for copy in remote_copies:
        remote_host = copy.author.host.rstrip("/")
        remote_base = remote_host.replace("/api", "")
        node = node_map.get(remote_base)
        
        print(f"[send_entry_like_to_remote] Processing copy from: {copy.author.displayName} (base: {remote_base})")

        if not node:
            print(f"[send_entry_like_to_remote]   No node found for base: {remote_base}")
            continue
            
        print(f"[send_entry_like_to_remote]   Using node: {node.host_url}")
        inbox_url = f"{copy.author.id.rstrip('/')}/inbox"
        print(f"[send_entry_like_to_remote]   Inbox URL: {inbox_url}")

        try:
            resp = requests.post(
                inbox_url,
                json=payload,
                auth=(node.username, node.password),
                timeout=5,
            )
            print(f"[send_entry_like_to_remote]   Response: {resp.status_code}")
        except Exception as e:
            print(f"[send_entry_like_to_remote]   Exception: {e}")


def _send_like_to_origin(remote_node, entry, liker, deleted: bool = False):
    """
    does the POST to the author's inbox
    """
    inbox_url = f"{entry.author.id.rstrip('/')}/inbox"

    payload = {
        "type": "like",
        "summary": f"{liker.displayName} {'unliked' if deleted else 'liked'} your post",
        "object": entry.id,
        "author": {
            "id": liker.id,
            "host": liker.host,
            "displayName": liker.displayName,
            "github": liker.github or "",
            "profileImage": liker.profileImage or "",
        },
    }

    if deleted:
        payload["deleted"] = True

    try:
        resp = requests.post(
            inbox_url,
            json=payload,
            auth=(remote_node.username, remote_node.password),
            timeout=5,
        )
    except Exception as e:
        print("DEBUG origin like send failed:", e)


def send_entry_unlike_to_remote(entry, liker):
    """
    Just reuse the same logic with deleted=True
    """
    send_entry_like_to_remote(entry, liker, deleted=True)


def same_origin(url1, url2):
    p1 = urlparse(url1)
    p2 = urlparse(url2)
    return (p1.scheme, p1.hostname, p1.port) == (p2.scheme, p2.hostname, p2.port)


def send_comment_like_to_remote(comment, liker, deleted=False):
    """
    Federate comment likes exactly like entry likes:

    - Remote liker -> send to origin node only
    - Local liker on origin node -> broadcast to all remote nodes that have a copy
    """
    from api.views.utils import find_node_by_host

    liker_host = liker.host.rstrip("/")
    comment_author_host = comment.author.host.rstrip("/")
    
    print(f"[send_comment_like_to_remote] Liker host: {liker_host}")
    print(f"[send_comment_like_to_remote] Comment author host: {comment_author_host}")
    print(f"[send_comment_like_to_remote] Deleted={deleted}")

    # If remote liker, sent to origin
    if liker_host != comment_author_host:
        origin_node = find_node_by_host(comment_author_host, Node)
        
        if origin_node:
            _send_comment_like_to_origin(origin_node, comment, liker, deleted)
        else:
            print(f"[send_comment_like_to_remote] No origin node for host {comment_author_host}")
        return

    # If local liker, send to remote copies
    remote_copies = Comment.objects.filter(id=comment.id).exclude(
        author__host=comment_author_host
    ).select_related("author")

    if not remote_copies:
        print(f"[send_comment_like_to_remote] No remote copies found")
        return

    print(f"[send_comment_like_to_remote] Found {remote_copies.count()} remote copies")

    nodes = {}
    for n in Node.objects.filter(disabled=False):
        node_base = n.host_url.rstrip("/").replace("/api", "")
        nodes[node_base] = n
    
    liker_payload = {
        "id": liker.id, 
        "host": liker.host,
        "displayName": liker.displayName,
        "github": liker.github or "",
        "profileImage": liker.profileImage or "",
    }

    payload = {
        "type": "like",
        "summary": f"{liker.displayName} {'unliked' if deleted else 'liked'} your comment",
        "object": comment.id,
        "author": liker_payload,
    }

    if deleted:
        payload["deleted"] = True

    for copy in remote_copies:
        remote_host = copy.author.host.rstrip("/")
        remote_base = remote_host.replace("/api", "")
        node = nodes.get(remote_base)
        
        print(f"[send_comment_like_to_remote] Processing copy from: {copy.author.displayName} (base: {remote_base})")
        
        if not node:
            print(f"[send_comment_like_to_remote]   No node found for base: {remote_base}")
            continue
        
        print(f"[send_comment_like_to_remote]   Using node: {node.host_url}")
        inbox_url = f"{copy.author.id.rstrip('/')}/inbox"
        print(f"[send_comment_like_to_remote]   Inbox URL: {inbox_url}")

        try:
            resp = requests.post(
                inbox_url,
                json=payload,
                auth=(node.username, node.password),
                timeout=5,
            )
            print(f"[send_comment_like_to_remote]   Response: {resp.status_code}")
        except Exception as e:
            print(f"[send_comment_like_to_remote]   Exception: {e}")


def _send_comment_like_to_origin(remote_node, comment, liker, deleted=False):
    inbox_url = f"{comment.author.id.rstrip('/')}/inbox"

    payload = {
        "type": "like",
        "summary": f"{liker.displayName} {'unliked' if deleted else 'liked'} your comment",
        "object": comment.id,
        "author": {
            "id": liker.id,
            "host": liker.host,
            "displayName": liker.displayName,
            "github": liker.github or "",
            "profileImage": liker.profileImage or "",
        },
    }

    if deleted:
        payload["deleted"] = True

    try:
        requests.post(
            inbox_url,
            json=payload,
            auth=(remote_node.username, remote_node.password),
            timeout=5,
        )
    except Exception as e:
        print("origin send failed:", e)


@api_view(['GET'])
@permission_classes([permissions.AllowAny])   
def get_single_like(request, like_fqid):
    
    entry_like = Like.objects.filter(id=f"{like_fqid}").first()
    if entry_like:
        serializer = LikeSerializer(entry_like)
        return Response(serializer.data, status=status.HTTP_200_OK)
    

    comment_like = CommentLike.objects.filter(id=f"{like_fqid}").first()
    if comment_like:
        serializer = CommentLikeSerializer(comment_like)
        return Response(serializer.data, status=status.HTTP_200_OK)

    return Response(
        {"detail": f"No like with id={like_fqid} found"},
        status=status.HTTP_404_NOT_FOUND
    )