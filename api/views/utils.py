from rest_framework.decorators import api_view, permission_classes
from rest_framework import status, permissions
from rest_framework.response import Response
from django.contrib.auth.models import User
from django.views.decorators.csrf import ensure_csrf_cookie
from urllib.parse import urlparse
from django.shortcuts import get_object_or_404
import uuid
from typing import Literal
from rest_framework.authentication import get_authorization_header
import base64

@api_view(['GET'])
@permission_classes([permissions.AllowAny])
@ensure_csrf_cookie
def get_csrf_for_api(request):
    return Response({"detail": "The CSFR Cookie has been set now."})

def extract_github_username(github_url):
    if not github_url:
        return None
    try:
        path = urlparse(github_url).path.strip('/')
        return path.split('/')[0] if path else None
    except Exception as e:
        return None  # Catching all exceptions for better error handling

def get_last_serial_from_fqid(fqid:str):
    return fqid.rstrip("/").split("/")[-1]

def find_node_by_host(target_host, Node):
    target_base = target_host.rstrip('/').replace('/api', '')
    print(f"[find_node_by_host] Looking for node with base: {target_base}")
    
    origin_node = None
    for node in Node.objects.filter(disabled=False):
        node_base = node.host_url.rstrip('/').replace('/api', '')
        print(f"[find_node_by_host] Checking node: {node.host_url} -> base: {node_base}")
        
        if node_base == target_base or target_base.startswith(node_base):
            origin_node = node
            print(f"[find_node_by_host] MATCH FOUND: {node.host_url}")
            break
    
    if not origin_node:
        print(f"[find_node_by_host] No node found for base: {target_base}")
    
    return origin_node

def make_fqid(host_url, author_serial, resource_type, resource_id=None):
    """
    Returns a fully qualified ID for any resource type

    eg. make_fqid("http://nodeaaaa/api/", "111", "Author") 
    """
    if resource_id is None:
        resource_id = uuid.uuid4()
    
    base_url = f"{host_url.rstrip('/')}/authors/{author_serial}"

    if resource_type == "Author":
        return base_url
    elif resource_type == "Entry":
        return f"{base_url}/entries/{resource_id}"
    elif resource_type == "Comment":
        return f"{base_url}/commented/{resource_id}"
    elif resource_type == "Like":
        return f"{base_url}/liked/{resource_id}"
    elif resource_type == "CommentLike":
        return f"{base_url}/liked/{resource_id}"
    else:
        raise ValueError(f"Unknown resource type: {resource_type}")

from django.shortcuts import get_object_or_404 as dj_get_object_or_404

def _get_origin_node_for_host(host: str):
    """
    Given an author.host (e.g. 'http://127.0.0.1:8000/api/'),
    return the Node row IF that host is a remote node

    On the origin node there is no Node whose host_url
    starts with its own host, so this returns None there
    """
    from ..models import Node
    if not host:
        return None
    clean = host.rstrip("/")
    return Node.objects.filter(host_url__startswith=clean).first()

def extract_serials_from_entry_fqid(fqid: str):
    """
    fqid looks like:
    http://127.0.0.1:8000/api/authors/<AUTHOR_SERIAL>/entries/<ENTRY_SERIAL>
    """
    parts = fqid.rstrip("/").split("/")
    entry_serial = parts[-1]      # last segment
    author_serial = parts[-3]     # segment before "entries"
    return author_serial, entry_serial

def get_object_by_serial(
    request,
    model,
    object_serial: str,
    item_type: str,
    author_serial: str | None = None,
):
    """
    Resolve an object (Entry, Comment, etc.) given the short 'serial' from the URL.

    Handles BOTH:
      - local UUID/PK objects
      - remote objects whose primary key is a *full FQID* like:
        http://host/api/authors/<author>/entries/<uuid>

    Parameters
    ----------
    object_serial : str
        The last path segment (e.g. entry UUID, comment UUID), OR a full FQID.
    item_type : str
        "Entry", "Comment", etc. Used to build the correct suffix.
    author_serial : str | None
        Optional author serial so we can disambiguate if needed.
    """

    # 1) If the caller passes a full FQID, just look it up directly
    if object_serial.startswith("http://") or object_serial.startswith("https://"):
        return dj_get_object_or_404(model, pk=object_serial)

    # 2) Try exact PK match (for local UUID/int primary keys)
    try:
        return model.objects.get(pk=object_serial)
    except model.DoesNotExist:
        pass

    # 3) Fallback: match by tail of the FQID (remote case)
    #    Build the suffix pattern based on item type.
    if item_type == "Entry":
        suffix = f"/entries/{object_serial}"
    elif item_type == "Comment":
        suffix = f"/commented/{object_serial}"
    else:
        # generic fallback; e.g. "/<serial>"
        suffix = f"/{object_serial}"

    qs = model.objects.filter(id__endswith=suffix)

    # If we know the author serial, further narrow by the author's FQID tail.
    if author_serial and hasattr(model, "author"):
        qs = qs.filter(author__id__endswith=f"/authors/{author_serial}")

    # This will 404 if zero or >1 results, which is what we want
    return dj_get_object_or_404(qs)



# reference used to understand how to actually check basic auth: https://stackoverflow.com/questions/73018319/django-rest-framework-authentication-issue, Accessed Nov 15, 2025
# other ref used for understanding BasicAuth: https://www.rfc-editor.org/rfc/rfc7617, Accessed Nov 15, 2025, and https://github.com/encode/django-rest-framework/blob/main/rest_framework/authentication.py 
def get_node_w_basic_auth(request, NodeModel):
    print(f"[get_node_w_basic_auth]")
    print(f"get_node_w_basic_auth] Authorization in headers: {'Authorization' in request.headers}")

    node_auth = get_authorization_header(request).split()
    print(f"[get_node_w_basic_auth] get_authorization_header result: {get_authorization_header(request)}")
    print(f"[get_node_w_basic_auth] Split result: {node_auth}")
    
    if not node_auth or node_auth[0].lower() != b"basic" or len(node_auth) != 2:
        print(f"[get_node_w_basic_auth] AUTH HEADER VALIDATION FAILED")
        return None
    
    try:
        auth_obj = base64.b64decode(node_auth[1])
        decoded_auth = auth_obj.decode("utf-8")
        username, password = decoded_auth.split(':', 1)

        print(f"[get_node_w_basic_auth] Decoded credentials:")
        print(f"[get_node_w_basic_auth] Username: '{username}'")
        print(f"[get_node_w_basic_auth] Password: '{password}'")
        
        inbox_obj_type = request.data.get("type")
    
        # for follows specficically, the author is in the actor field
        if inbox_obj_type == "follow":
            remote_author_data = request.data.get("actor")
            if not remote_author_data:
                return Response(
                    {"detail": "Missing the actor field in the follow request"},
                    status=status.HTTP_400_BAD_REQUEST
                )
        else:
            remote_author_data = request.data.get("author")
            if not remote_author_data:
                return Response(
                    {"detail": "Missing the author field in the inbox request"},
                    status=status.HTTP_400_BAD_REQUEST
                )
        
        remote_host = remote_author_data.get("host") 
        base_domain = remote_host.rstrip('/').replace('/api', '')
        print(f"[get_node_w_basic_auth] Remote host from request: '{remote_host}'")
        print(f"[get_node_w_basic_auth] Base domain extracted: '{base_domain}'")


        nodes =  NodeModel.objects.filter(
            username=username,
            password=password,
            disabled=False
        )
        print(f"[get_node_w_basic_auth] Found {nodes.count()} nodes with username='{username}' and password='{password}'")


        for node in nodes:
            node_base = node.host_url.rstrip('/').replace('/api', '')
            print(f"[get_node_w_basic_auth]   Checking node: host_url='{node.host_url}' -> base='{node_base}'")
            if node_base == base_domain:
                print(f"[get_node_w_basic_auth] ✓ MATCH FOUND! Returning this node")
                return node

        return None  
    except Exception as e:
            print(f"[get_node_w_basic_auth] EXCEPTION: {e}")
            print(f"[get_node_w_basic_auth] WILL RETURN NONE")
            return None


def check_node_auth_for_get(request, NodeModel):
    """
    A helper function to check authentication for GET requests. It allows either session auth (authenticated user) or node-to-node basic auth.
    """
    if request.method == 'GET' and not request.user.is_authenticated:
        node = get_node_w_basic_auth(request, NodeModel)
        if not node or not node.allow_posts_from_this:
            print(f"[get_node_w_basic_auth] FAILED AND GAVE NONE for {request.origin}")
            # neither session auth nor node auth succeeded for GET
            return Response(
                {"detail": "Authentication credentials werent provided or are invalid."},
                status=status.HTTP_403_FORBIDDEN
            )
    return None


def send_to_remote_inbox(inbox_url, payload, node, activity_type="activity"):
    """
    Send activities with payloads (likes, comments, follows, etc.) to remote inboxes to make changes synced. it returns a tuple: (success: bool, status_code: int, response_text: str). Made bc we resuse this logic a decent bit.
    """
    import requests
    
    try:        
        resp = requests.post(
            inbox_url,
            json=payload,
            auth=(node.username, node.password),
            timeout=5,
        )
        
        print(f"Remote inbox returned status {resp.status_code}, body: {resp.text[:200]}")
        
        if resp.status_code in [200, 201]:
            return (True, resp.status_code, resp.text)
        else:
            print(f"ggs error: Remote node returned {resp.status_code} for {activity_type}. Body: {resp.text}")
            return (False, resp.status_code, resp.text)
            
    except Exception as e:
        print(f"Exception: ailed to send {activity_type} to remote: {e}")
        import traceback
        traceback.print_exc()
        return (False, 500, str(e))
