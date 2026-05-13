from django.urls import path
from .views import views, comments, authors, entries, follows, stream, utils, likes
from django.urls import path
from rest_framework import routers
from api.views.authors import AuthorViewSet
from rest_framework.schemas import get_schema_view
from drf_yasg.views import get_schema_view as yasg_get_schema_view
from drf_yasg import openapi
from django.urls import path, include, re_path
from rest_framework.routers import DefaultRouter  # Add this import
from rest_framework import permissions
from api.views.authors import test_node_connection
from .views import remote_sync


# OpenAPI schema view setup
schema_view = yasg_get_schema_view(
    openapi.Info(
        title="Project Lightcoral API",
        default_version="v1",
        description="Detailed documentation of the Project Lightcoral API endpoints",
        terms_of_service="https://lightcoral-1317e1def318.herokuapp.com/",
        license=openapi.License(name="MIT License"),
    ),
    public=True,
    permission_classes=(permissions.AllowAny,),
)
router = DefaultRouter()
router.register(r'authors', AuthorViewSet, basename='author')

urlpatterns = [

    # GET the root endpoint -> /api/ (just a welcome message so its not a 404)
    path('', views.api_root, name='api_root'),

    # =========== Author Paths ===================    
    # POST to register a new author -> /api/authors/register/ (creates author with pending status)
    path('authors/register/', authors.author_registration, name='author_registration'),
    
    # POST to try to login an author -> /api/authors/login/
    path('authors/login/', authors.author_login, name='author_login'),
    
    # POST to try to logout an author -> /api/authors/logout/
    path('authors/logout/', authors.author_logout, name='author_logout'),

    # GET all authors -> /api/authors/
    path('authors/', authors.author_list, name='author_list'),

    # GET a specific author's profile -> /api/authors/<author_serial> PUT to update specific author's profile -> /api/authors/<author_serial>/)
    path('authors/<str:author_serial>/', authors.author_profile, name='author_profile'),

    # POST to an authors inbox
    path('authors/<str:author_serial>/inbox/', authors.author_inbox, name='author_inbox'),
    path('authors/<str:author_serial>/inbox', authors.author_inbox, name='author_inbox_no_slash'),

    # GET all entries for a specific author, or POST to create a new entry -> /api/authors/<author_serial>/entries/
    path('authors/<str:author_serial>/entries/', authors.author_entries, name='author_entries'),

    # ============= Stream Paths  ==============

    # GET all public/unlisted entries -> /api/stream/
    path('stream/', stream.stream_view, name='stream'),

    # ============= Comment Paths  ==============

    # GET all comments for an entry, or POST to create a new comment -> /api/authors/<author_serial>/entries/<entry_id>/comments/
    path(
        'authors/<str:author_serial>/entries/<str:entry_serial>/comments/',
        comments.entry_comments,
        name='entry_comments'
    ),

    # GET comments for an entry by ENTRY_FQID (local or remote) -> /api/entries/{ENTRY_FQID}/comments
    path(
        'entries/<path:entry_fqid>/comments/',
        comments.entry_comments_by_fqid,
        name='entry_comments_by_fqid'
    ),

    # GET a single comment under an entry -> /api/authors/{AUTHOR_SERIAL}/entries/{ENTRY_SERIAL}/comment/{REMOTE_COMMENT_FQID}
    path(
        'authors/<str:author_serial>/entries/<str:entry_serial>/comment/<path:remote_comment_fqid>/',
        comments.entry_single_remote_comment,
        name='entry_single_remote_comment'
    ),

    # GET or POST the list of comments an author has made -> /api/authors/{AUTHOR_SERIAL}/commented
    path(
        'authors/<str:author_serial>/commented/',
        comments.author_commented_list,
        name='author_commented_list'
    ),

    # GET list of comments by AUTHOR_FQID (local only) -> /api/authors/{AUTHOR_FQID}/commented
    path(
        'authors/<path:author_fqid>/commented/',
        comments.author_commented_list_fqid,
        name='author_commented_list_fqid'
    ),

    # GET a single comment by author + comment serial -> /api/authors/{AUTHOR_SERIAL}/commented/{COMMENT_SERIAL}
    path(
        'authors/<str:author_serial>/commented/<str:comment_serial>/',
        comments.author_single_comment,
        name='author_single_comment'
    ),

    # GET a single comment by full FQID -> /api/commented/{COMMENT_FQID}
    path(
        'commented/<path:comment_fqid>/',
        comments.comment_by_fqid,
        name='comment_by_fqid'
    ),
         
    # ============= Likes Paths  ==============

    # GET everything an author has ever liked
    path('authors/<str:author_serial>/liked/', authors.get_author_liked, name='author_likes'),
    # GET everything an author has ever liked by FQID
    path('authors/<path:author_fqid>/liked/', authors.get_author_liked_fqid, name='get_author_liked_fqid'),

    # GET a single like by an author
    path('authors/<str:author_serial>/liked/<str:like_serial>', authors.get_author_single_like, name='author_single_like'),

    path('liked/<path:like_fqid>', likes.get_single_like, name='get_single_like'),

    # GET all likes for an entry, or POST to like an entry -> /api/authors/<author_serial>/entries/<entry_id>/likes
    path('authors/<str:author_serial>/entries/<str:entry_serial>/likes', likes.entry_likes, name='entry_likes'),

    # GET all likes for a comment, or POST to like a comment -> /api/authors/<author_serial>/comments/<comment_serial>/likes
    path('authors/<str:author_serial>/comments/<str:comment_serial>/likes', likes.comment_likes, name='comment_likes'),

    # ============= Entry Paths  ==============

    # GET/PUT/DELETE [local, remote] a specific entry to edit for an author -> /api/authors/<author_serial>/entries/<entry_serial>/
    path('authors/<str:author_serial>/entries/<str:entry_serial>/', entries.entry_detail, name='entry_detail'),

    # GET a specific entry [local] -> /api/entries/<entry_serial>/
    path('entries/<str:entry_serial>/', entries.local_entry_detail, name='local_entry_detail'),

    path('authors/<str:author_serial>/entries/<str:entry_serial>/image/', entries.entry_image_by_ids, name='entry_image_by_ids'),

    path('entries/image/', entries.entry_image_by_fqid, name='entry_image_by_fqid'),

     # ============= Follows Paths  ==============

    # Followers endpoints
    # GET list of followers for author -> /api/authors/{author_serial}/followers/
    # POST add a follower for that author
    path('authors/<str:author_serial>/followers/', follows.handle_followers, name='handle_followers'),

    path('authors/<str:author_serial>/following/', follows.get_following_list, name='get_following_list'),

    # GET, PUT, DELETE following relationships
    re_path(r'^authors/(?P<author_serial>.+)/following/(?P<followee_id>.+)/$',follows.manage_following, name='manage_following'),

    # GET follower and following counts for an author -> /api/authors/{author_serial}/follow_data/
    path('authors/<str:author_serial>/follow_data/', follows.author_follow_data, name='author_follow_data'),

    # GET follower requests for an author -> /api/authors/{author_serial}/follow_requests/
    path('authors/<str:author_serial>/follow_requests/', follows.get_author_follow_reqs, name='get_author_follow_reqs'),

    # Followers API: GET, PUT, DELETE the relationships for follow requests. Handles acception and rejection
    re_path(r'^authors/(?P<author_serial>.+)/followers/(?P<follower_id>.+)/$',follows.manage_followers, name='manage_followers'),
    
    # ========== Utils Paths ===================================
    # GET a CSRF token so we can still test the API using Insomia and Postman, otherwise it will fail there (browsers auto handle this but Insomnia doesnt)
    path('csrf/', utils.get_csrf_for_api, name='get_csrf_for_api'),

    # OpenAPI Paths
    path('swagger/', schema_view.with_ui('swagger', cache_timeout=0), name='swagger-schema'),
    path('redoc/', schema_view.with_ui('redoc', cache_timeout=0), name='redoc-schema'),

    path('authors/<int:node_id>/test-connection/', test_node_connection, name='node-test-connection'),
     # POST: import all authors from a Node into this node
    path('nodes/<int:node_id>/sync-authors/', remote_sync.sync_authors_from_node,
         name='sync_authors_from_node'),

    # GET a REMOTE author's profile or just author profile by FQUID -> /api/authors/<author_serial>
    path('authors/<path:author_fqid>/', authors.author_profile_fqid, name='author_profile_fqid'),
]