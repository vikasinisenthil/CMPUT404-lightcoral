import requests
from requests.auth import HTTPBasicAuth

from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework import status, permissions

from ..models import Node
from .inbox import make_or_find_remote_author


@api_view(["POST"])
@permission_classes([permissions.IsAdminUser])  # only staff can trigger sync; change if you like
def sync_authors_from_node(request, node_id):
    """
    Import / update ALL authors from a remote node into this node.

    - Looks up the Node row by `node_id`
    - Calls that node's /authors/ endpoint
    - For each returned author, calls make_or_find_remote_author(...)
    """

    # 1. Look up the Node
    try:
        node = Node.objects.get(id=node_id)
    except Node.DoesNotExist:
        return Response(
            {"detail": "Node not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

    if node.disabled:
        return Response(
            {"detail": "Node is disabled."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # 2. Build remote /authors/ URL
    remote_base = node.host_url.rstrip("/")  # e.g. "http://127.0.0.1:8001/api"
    url = f"{remote_base}/authors/"

    # 3. Call remote node with HTTP Basic Auth
    try:
        resp = requests.get(
            url,
            auth=HTTPBasicAuth(node.username, node.password),
            timeout=10,
        )
    except Exception as e:
        return Response(
            {"detail": f"Error contacting remote node: {e}"},
            status=status.HTTP_502_BAD_GATEWAY,
        )

    if resp.status_code != 200:
        return Response(
            {
                "detail": f"Remote node returned {resp.status_code}",
                "body": resp.text,
            },
            status=status.HTTP_502_BAD_GATEWAY,
        )

    # 4. Parse response and import authors
    payload = resp.json()
    authors = payload.get("authors", [])

    imported_count = 0
    for remote_author_data in authors:
        try:
            make_or_find_remote_author(remote_author_data)
            imported_count += 1
        except Exception as e:
            # If one author fails, log it and continue
            # In real life you'd use logging; for now we just skip.
            print("Error importing remote author:", e)

    return Response(
        {
            "detail": f"Imported/updated {imported_count} authors from node {node.host_url}",
            "count": imported_count,
        },
        status=status.HTTP_200_OK,
    )
