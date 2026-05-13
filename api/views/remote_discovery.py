import requests
from requests.auth import HTTPBasicAuth
from ..models import Node, Author
from .inbox import make_or_find_remote_author

def import_remote_authors_by_search(search_term: str):
    """
    Ask all configured remote nodes for authors matching search_term,
    store/update them locally via make_or_find_remote_author, and
    return the list of Author objects we touched.
    """
    found_authors = []

    for node in Node.objects.filter(disabled=False):
        if not node.allow_posts_to_this:
            continue

        try:
            resp = requests.get(
                f"{node.host_url.rstrip('/')}/api/authors/",
                params={
                    "search": search_term,
                    "is_node_query": "true"}, # NEEd so its not an infinite recursion
                auth=HTTPBasicAuth(node.username, node.password),
                timeout=10,
            )
            resp.raise_for_status()
        except Exception as e:
            # If a node is down or badly configured, just skip it.
            print(f"Failed to search node {node.host_url}: {e}")
            continue

        data = resp.json()
        for raw_author in data.get("authors", []):
            # only import if the author has no django_user and is therefore ACTUALLY remote
            author_id = raw_author.get("id")
            if author_id:
                try:
                    existing = Author.objects.get(id=author_id)
                    if existing.django_user is not None:
                        continue # pls dont import a local author, this will lead to bad nested ideas
                except Author.DoesNotExist:
                    pass
            
            # this caches them in our db
            author = make_or_find_remote_author(raw_author)
            found_authors.append(author)

    return found_authors

def get_all_local_authors_from_node(node):
    """
    Fetch all local authors from a remote node.
    Returns a list of author data dictionaries (does NOT store them).
    """
    remote_base = node.host_url.rstrip("/")
    url = f"{remote_base}/api/authors/"
    
    try:
        resp = requests.get(
            url,
            params={"is_node_query": "true"},  # Prevent recursive queries
            auth=HTTPBasicAuth(node.username, node.password),
            timeout=10,
        )
        resp.raise_for_status()
        
        payload = resp.json()
        authors = payload.get("authors", [])
        
        # Filter to only authors from THIS node
        local_authors = []
        for author_data in authors:
            author_host = author_data.get("host", "").rstrip("/")
            node_host = node.host_url.rstrip("/")
            
            if author_host == node_host:
                local_authors.append(author_data)
        
        print(f"[DEBUG] Found {len(local_authors)} local authors on {node.host_url}")
        return local_authors
        
    except Exception as e:
        print(f"[ERROR] Could not get authors from {node.host_url}: {e}")
        return []
