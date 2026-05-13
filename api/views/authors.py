from rest_framework.decorators import api_view, permission_classes, authentication_classes
from rest_framework import status, permissions
from rest_framework.response import Response
from rest_framework.authentication import SessionAuthentication, BasicAuthentication
from django.views.decorators.http import require_http_methods
from ..models import Author, Entry, Node, Like, CommentLike
from ..serializers import AuthorSerializer, CommentLikeSerializer, CommentSerializer, EntrySerializer, LikeSerializer, LikesSerializer
from django.contrib.auth.models import User
from django.contrib.auth import authenticate, login, logout
from ..serializers import AuthorSerializer, LoginSerializer, SignUpSerializer
from .entries import send_entry_update_to_remote_nodes
from django.db import IntegrityError
from .inbox import make_or_find_remote_author, post_entry_to_inbox, post_like_to_inbox, post_comment_to_inbox, post_follow_to_inbox
from django.core.exceptions import ObjectDoesNotExist
from api.views.utils import  extract_github_username, make_fqid, get_object_or_404, get_node_w_basic_auth
from .remote_discovery import import_remote_authors_by_search
from django.http import Http404

# Custom SessionAuthentication that doesn't enforce CSRF
class CsrfExemptSessionAuthentication(SessionAuthentication):
    def enforce_csrf(self, request):
        return  # Skip CSRF check

from rest_framework import viewsets
from ..models import Author
from ..serializers import AuthorSerializer
class AuthorViewSet(viewsets.ModelViewSet):
    queryset = Author.objects.all()
    serializer_class = AuthorSerializer

# Author specific helpers 
def find_author_by_github_username(username):
    if not username:
        return None
    username = username.lower().strip()
    for author in Author.objects.exclude(github__isnull=True):  # Ensuring the github field exists
        gh_username = extract_github_username(author.github)
        if gh_username and gh_username.lower() == username:
            return author
    return None

def get_author_by_serial(request, author_serial):
    """
    Given an author serial (e.g. "111", "Alice", our UUIDs, etc.) this builds the fquid for the author and gets them as an object.
    This works for both local and remote authors.
    """

    if author_serial.startswith("http://") or author_serial.startswith("https://"):
        return get_object_or_404(Author, pk=author_serial)
    
    # reference used: https://www.geeksforgeeks.org/python/get-the-absolute-url-with-domain-in-django/, accessed Nov 15, 2025
    base_host = request.build_absolute_uri('/api/') # this takes the host and adds api to it
    author_id = make_fqid(base_host, author_serial, "Author")
    
    try:
        return Author.objects.get(pk=author_id)
    except Author.DoesNotExist:
        pass
    
    # note: took this logic from get_objs_by_serial
    # fallback: try to find by matching the tail of FQID for remote authors
    qs = Author.objects.filter(id__endswith=f"/authors/{author_serial}")
    
    if qs.count() == 1:
        return qs.first()
    elif qs.count() > 1:
        # if theres multiple matches then go with the local one
        for author in qs:
            if author.id == author_id:
                return author
        return qs.first()
    
    raise Http404(f"Couldnt find an author with the serial {author_serial}")
# end of author helpers 

@api_view(['GET'])
@authentication_classes([])
@permission_classes([permissions.AllowAny])
def author_list(request):
    all_authors = Author.objects.all()
    search_query = request.GET.get("search", None)

    is_node_req = request.GET.get("is_node_query", "false")
    is_node_req = ( is_node_req == "true") # bool

    if search_query and not is_node_req:
        # 1. Pull in remote authors that match this search term
        import_remote_authors_by_search(search_query)

    # 2. Now filter *all* authors (local + remote) by displayName
    if search_query:
        all_authors = Author.objects.filter(displayName__icontains=search_query)
        
    serializer = AuthorSerializer(all_authors, many=True)
    return Response({
        "type": "authors",
        "authors": serializer.data
    })

@api_view(['GET', 'PUT'])
@permission_classes([permissions.AllowAny]) # GET is public but PUT requires auth
def author_profile(request, author_serial):
    """
    GET: Retrieve a single author's profile
    PUT: Update the author's profile (displayName, github, profileImage),the permissions for this require an author to be logged in already to send a PUT request here.
    """
    author = get_author_by_serial(request, author_serial)

    if request.method == "GET":
        serializer = AuthorSerializer(author)
        return Response(serializer.data)
    elif request.method == "PUT":
        if not request.user.is_authenticated or not hasattr(request.user, "author"):
            return Response(
                {"detail": "You must be logged in update your profile."},
                status=status.HTTP_401_UNAUTHORIZED
            )
        
        if request.user.author.id != author.id:
            return Response(
                {"detail": "You can only update your own profile."},
                status=status.HTTP_403_FORBIDDEN
            )
        
        serializer = AuthorSerializer(author, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


@api_view(['GET'])
@permission_classes([permissions.AllowAny]) 
def author_profile_fqid(request, author_fqid):
    """
    GETS an authors profile using their FQID
    """
    author = get_author_by_serial(request, author_fqid)

    serializer = AuthorSerializer(author)
    return Response(serializer.data)


@api_view(['POST'])
@authentication_classes([CsrfExemptSessionAuthentication, BasicAuthentication])
@permission_classes([permissions.AllowAny])
def author_login(request):
    """
    POST: This tries to login a user and globally set their authentication if possible.
    """
    # reference used for understanding Django auth: https://docs.djangoproject.com/en/5.2/topics/auth/default/, accessed October 30, 2025
    serializer = LoginSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    displayName = request.data.get('displayName')
    password_submitted = request.data.get('password')

    try:
        author = Author.objects.get(displayName=displayName)
    except Author.DoesNotExist:
        return Response(
            {"detail": f"No author with displayName={displayName}"},
            status=status.HTTP_400_BAD_REQUEST
        )
    django_user = authenticate(request, username=displayName, password=password_submitted)

    if not django_user: 
        return Response(
            {"detail": "Incorrect password recieved. Please try again"},
            status=status.HTTP_401_UNAUTHORIZED
        )

    if not hasattr(django_user, "author"):
        return Response(
            {"detail": "No author is actually linked to this Django user. Server error."},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        ) 
    
    logged_in_author = django_user.author
    
    if logged_in_author.registration_status == Author.REG_STATUS_PENDING:
        return Response(
            {"detail": "Your account is still pending! Please check back later"},
            status=status.HTTP_401_UNAUTHORIZED
        )
    elif logged_in_author.registration_status == Author.REG_STATUS_REJECTED:
        return Response(
            {"detail": "Your registration was rejected. Our condolences."},
            status=status.HTTP_401_UNAUTHORIZED
        )
    
    # if everything is valid now then they can just be logged in (since the approval status is thus accepted)
    login(request=request, user=django_user)

    logged_in_author_serialized = AuthorSerializer(logged_in_author)

    # they're succesfully login in so just returning the author object 
    return Response({
        "message": "Logged in successfully!",
        "logged_in_author_id": logged_in_author.id, 
        "author": logged_in_author_serialized.data
    }, 
    status=status.HTTP_200_OK)

@api_view(['POST'])
@authentication_classes([CsrfExemptSessionAuthentication, BasicAuthentication])
def author_logout(request):
    logout(request=request)
    return Response({
        "message": "Logged out successfully!"
    }, 
    status=status.HTTP_204_NO_CONTENT)

@api_view(['POST'])
@authentication_classes([CsrfExemptSessionAuthentication, BasicAuthentication])
@permission_classes([permissions.AllowAny])
def author_registration(request):
    """
    POST: This registers a new author then sets status to pending for admin approval
    """
    serializer = SignUpSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    displayName = request.data.get('displayName')
    github = request.data.get('github')
    raw_password = request.data.get('password')
    profileImage = request.data.get('profileImage')
    
    if not displayName:
        return Response(
            {"detail": "Please add a display name to register your LightCoral account."},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    try:
        django_user = User.objects.create_user(username=displayName, password=raw_password)
    except IntegrityError:
        return Response(
            {"detail": f"The display name {displayName} is already taken. Please use a different display name"},
            status=status.HTTP_400_BAD_REQUEST
        )

    # need to generate host and web urls based on this node
    base_host = request.build_absolute_uri('/api/')
    
    # create with pending status so admin has to approve
    new_author = Author.objects.create(
        django_user=django_user,
        displayName=displayName,
        github=github,
        profileImage=profileImage,
        host=base_host,
        web="", #will set once I actually have the id from making this
        registration_status=Author.REG_STATUS_PENDING
    )

    new_author.web = request.build_absolute_uri(f"/authors/{new_author.id}")
    new_author.save()
    
    new_author_serializer = AuthorSerializer(new_author)

    return Response({
        "message": "Hi! We got your registration request successfully. We'll review it soon :)",
        "author": new_author_serializer.data
    }, status=status.HTTP_201_CREATED)

@api_view(['GET', 'POST'])
@permission_classes([permissions.AllowAny])   
def author_entries(request, author_serial):
    author = get_author_by_serial(request, author_serial)

    # getting the viewer identity from the authenticated session (shout django again)
    viewer_author_id = None
    if request.user.is_authenticated and hasattr(request.user, 'author'):
        viewer_author_id = request.user.author.id
    
    is_admin = bool(getattr(request.user, "is_staff", False) or getattr(request.user, "is_superuser", False))
    is_owner = (viewer_author_id == author.id)

    if request.method == 'GET':
        # Admin shoul be able to see deleted entries
        if is_admin:
            # adding select_related bc otherwise our site is slow because we get the N+1 query issue where for each entry of the author, we make a bunch of looping SUB queries. Ref: https://medium.com/@fahimad/understanding-the-n-1-query-problem-in-django-a-practical-guide-with-examples-9192d06fa09f, Accessed October 20, 2025
            qs = Entry.objects.filter(author=author).select_related('author').order_by('-published')
        # Owner is not allowed to see deleted entries
        elif is_owner:
            qs = Entry.objects.filter(author=author).select_related('author').exclude(visibility=Entry.VIS_DELETED).order_by('-published')
        # only allowed to see public entries if neither admin nor owner
        else:
            qs = Entry.objects.filter(author=author, visibility=Entry.VIS_PUBLIC).select_related('author').order_by('-published')

        data = EntrySerializer(qs, many=True, context={'author': author, 'request': request}).data
        return Response({
            "type":"entries",
            "page_number":1, # TODO pls fix once pagniation is here,
            "size": len(data), # TODO pls fix once pagniation is here,
            "count": len(data),  
            "src": data
            })

    # POST (Create New Entry)
    if not request.user.is_authenticated or not hasattr(request.user, 'author'):
        return Response({"detail": "You have to be logged in to make an entry"}, status=status.HTTP_401_UNAUTHORIZED)
    
    if request.user.author.id != author.id:
        return Response(
            {"detail": "You can only create posts for yourself why even try this pls dont do this again."},
            status=status.HTTP_403_FORBIDDEN
        )
    
    serializer = EntrySerializer(data=request.data, context={'author': author, 'request': request})
    serializer.is_valid(raise_exception=True)

    #new update: for sending to remote nodes when a new entry is made
    new_entry=serializer.save()
    send_entry_update_to_remote_nodes(new_entry)

    return Response(serializer.data, status=status.HTTP_201_CREATED,
                    headers={'Location': serializer.data['url']})


@api_view(['GET'])
@permission_classes([permissions.AllowAny])   
def get_author_liked(request, author_serial):
    author = get_author_by_serial(request, author_serial)

    # getting the viewer identity from the authenticated session (shout django again)
    viewer_author_id = None
    if request.user.is_authenticated and hasattr(request.user, 'author'):
        viewer_author_id = request.user.author.id

    entries_liked = Like.objects.filter(author=author).order_by('-published')
    comments_liked = CommentLike.objects.filter(author=author).order_by('-published')

    all_likes = []
    for like in entries_liked:
        all_likes.append(LikeSerializer(like).data)

    for like in comments_liked:
        all_likes.append(CommentLikeSerializer(like).data)

    all_likes.sort(key=lambda obj: obj.get("published"), reverse=True) 
    likes_payload = {
        "type": "likes",
        "id": f"{author.id.rstrip('/')}/liked",
        "web": f"{author.web.rstrip('/')}", # lowkey idk what this would be for ALL likes so just using author wrb
        "page_number":1, # TODO pls fix once pagniation is here,
        "size": len(all_likes),
        "count": len(all_likes),
        "src": all_likes
        }

    serializer = LikesSerializer(likes_payload)
    return Response(serializer.data, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([permissions.AllowAny])   
def get_author_liked_fqid (request, author_fqid):
    author = get_author_by_serial(request, author_fqid) # this will just give back the get_obj_or_404

    entries_liked = Like.objects.filter(author=author).order_by('-published')
    comments_liked = CommentLike.objects.filter(author=author).order_by('-published')

    all_likes = []
    for like in entries_liked:
        all_likes.append(LikeSerializer(like).data)

    for like in comments_liked:
        all_likes.append(CommentLikeSerializer(like).data)

    all_likes.sort(key=lambda obj: obj.get("published"), reverse=True) 
    likes_payload = {
        "type": "likes",
        "id": f"{author.id.rstrip('/')}/liked",
        "web": f"{author.web.rstrip('/')}", # lowkey idk what this would be for ALL likes so just using author wrb
        "page_number":1, # TODO pls fix once pagniation is here,
        "size": len(all_likes),
        "count": len(all_likes),
        "src": all_likes
        }

    serializer = LikesSerializer(likes_payload)
    return Response(serializer.data, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([permissions.AllowAny])   
def get_author_single_like(request, author_serial, like_serial):
    author = get_author_by_serial(request, author_serial)
    
    entry_like = Like.objects.filter(author=author, id__endswith=f"/{like_serial}").first()
    if entry_like:
        serializer = LikeSerializer(entry_like)
        return Response(serializer.data, status=status.HTTP_200_OK)
    

    comment_like = CommentLike.objects.filter(author=author, id__endswith=f"/{like_serial}").first()
    if comment_like:
        serializer = CommentLikeSerializer(comment_like)
        return Response(serializer.data, status=status.HTTP_200_OK)

    return Response(
        {"detail": f"No like with id={like_serial} found"},
        status=status.HTTP_404_NOT_FOUND
    )

@api_view(['POST'])
@authentication_classes([]) # not using default auth!! using custom get_node_w_basic_auth helper
@permission_classes([permissions.AllowAny])   
def author_inbox(request, author_serial):
    """
    Handles the inbox logic, like getting updates on the people I follow and notifications I should be aware of.
    """

    authed_remote_node_thats_sending_to_me = get_node_w_basic_auth(request, Node)
    if not authed_remote_node_thats_sending_to_me:
        return Response(
            {"detail": "Node credentials arent valid."},
            status=status.HTTP_401_UNAUTHORIZED
        )
    
    # if the node DOES exist, can I get posts from this remote node that I trust already
    if not authed_remote_node_thats_sending_to_me.allow_posts_from_this:
        return Response(
        {"detail": "Your node is not allowed to send posts to this server."},
        status=status.HTTP_403_FORBIDDEN
    )

    author_thats_recieving = get_author_by_serial(request, author_serial)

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
        # for eveything else the author isnt nested so it can just be pulled out
        remote_author_data = request.data.get("author")
        if not remote_author_data:
            return Response(
                {"detail": "Missing the author field in the inbox request"},
                status=status.HTTP_400_BAD_REQUEST
            )
    
    remote_host = remote_author_data.get("host") # this is auto made for all our authors, so don't need to null check

    authed_node_base = authed_remote_node_thats_sending_to_me.host_url.rstrip("/").replace("/api", "")
    incoming_host_base = (remote_host.rstrip("/").replace("/api", "") if remote_host else "")

    if authed_node_base != incoming_host_base:
        # note, this exists bc during testing I realized without this, the auth is actually pointless 
        return Response(
            {"detail": f"Node authentication mismatch. Authenticated as {authed_node_base} but trying to send from {incoming_host_base}"},
            status=status.HTTP_403_FORBIDDEN
        )

    if inbox_obj_type == "entry":
        return post_entry_to_inbox(request.data, remote_author_data)
    
    elif inbox_obj_type == "follow":
        return post_follow_to_inbox(request.data, author_thats_recieving, remote_author_data)
    
    elif inbox_obj_type == "like":
        return post_like_to_inbox(request.data, remote_author_data)
    
    elif inbox_obj_type == "comment":
        return post_comment_to_inbox(request.data, remote_author_data)
    
    else:
        return Response(
            {"detail": f"Bad object type send to the /inbox endpoint: {inbox_obj_type}"},
            status=status.HTTP_400_BAD_REQUEST
        )

@api_view(["GET"])
def test_node_connection(request, node_id):
    try:
        node = Node.objects.get(id=node_id)
    except Node.DoesNotExist:
        return Response({"detail": "Node not found"}, status=404)

    if node.disabled:
        return Response({"detail": "Node connection disabled"}, status=400)

    return Response({"detail": "OK"})