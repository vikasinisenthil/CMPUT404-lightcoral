from django.shortcuts import redirect, render, get_object_or_404
from django.views.decorators.csrf import ensure_csrf_cookie
from django.contrib.auth.decorators import login_required
from api.models import Entry, Author, Comment, Follow, make_fqid
from django.http import HttpResponse, JsonResponse
from api.views.utils import get_last_serial_from_fqid
from api.views.authors import get_author_by_serial
from api.views.utils import get_object_by_serial

# Create your views here.
@ensure_csrf_cookie
@login_required(login_url='/login/')
def home(request):
    current_author = None
    
    if hasattr(request.user, 'author'):
        current_author = request.user.author
    return render(request, 'web/home.html', {'current_author': current_author})

@ensure_csrf_cookie
def login_view(request):
    if request.user.is_authenticated:
        return redirect('home')
    
    return render(request, 'web/login.html')

def profile(request, author_serial):
    author = get_author_by_serial(request, author_serial)
    current_author = None
    is_following = False
    has_follow_requested = False

    if request.user.is_authenticated and hasattr(request.user, "author"):
        current_author = request.user.author

        follow_relationships = Follow.objects.filter(
            follower=current_author,
            followee=author
        )

        is_following = follow_relationships.filter(status=Follow.STATUS_APPROVED).exists()
        has_follow_requested = follow_relationships.filter(status=Follow.STATUS_PENDING).exists()

    return render(request, 'web/profile.html', {
        'author_serial': get_last_serial_from_fqid(author.id),
        'num_contribution_squares': range(365),
        'current_author': current_author,
        'is_following': is_following,
        'follow_pending': has_follow_requested
    })

@ensure_csrf_cookie
@login_required(login_url='/login/')
def edit_post(request, author_serial, entry_serial):
    author = get_author_by_serial(request, author_serial)
    entry = get_object_by_serial(request=request, item_type="Entry", model=Entry, object_serial=entry_serial, author_serial=author_serial)
    
    logged_in_author = request.user.author
    
    # authors can only edit their own posts
    if logged_in_author.id != author.id:
        return HttpResponse("You don't have permission to edit this post", status=403)
    
    # Check if entry is deleted - don't allow editing deleted entries
    if entry.visibility == Entry.VIS_DELETED:
        return HttpResponse("This entry has been deleted and cannot be edited.", status=409)
    
    # Pass context to template (though most data will be loaded via JS)
    context = {
        "author_serial": author_serial,
        'entry_id': entry.id,
        'author_name': author.displayName,
    }
    
    return render(request, 'web/individual_assets/edit_post.html', context)

@login_required(login_url='/login/')
def get_all_public_posts(request):
    return render(request, 'web/posts.html', {
        'posts_page': "all_public_posts",
        "author_serial": None,  # no specific author for public posts
    })

@login_required(login_url='/login/')
def get_all_my_posts(request, author_serial):
    return render(request, 'web/posts.html', {
        'posts_page': "my_posts",
        "author_serial": author_serial
    })

@ensure_csrf_cookie
@login_required(login_url='/login/')
def edit_profile(request, author_serial):
    logged_in_author = request.user.author
    author = get_author_by_serial(request, author_serial)

    if author.id != logged_in_author.id:
        # trying to edit someone else's profile, cant do that so go back to their own profile
        return redirect('profile', author_serial=author_serial)
    
    return render(request, 'web/edit_profile.html', {
        "author_serial": author_serial
    })

@login_required(login_url='/login/')
def post_comment_page(request, author_serial, entry_serial):
    entry = get_object_by_serial(request=request, item_type="Entry", model=Entry, object_serial=entry_serial, author_serial=author_serial)
    entry_author_serial = get_last_serial_from_fqid(entry.author.id)

    return render(request, "web/individual_assets/post_comment_card.html", {
        "entry": entry,
        "author_serial": entry_author_serial,
        "entry_serial": entry_serial
    })

@login_required(login_url='/login/')
def followers_modal_page(request, author_serial):
    """
    Returns the HTML card for the followers modal
    """
    author = get_author_by_serial(request, author_serial)

    return render(request, "web/individual_assets/follow_card.html", {
        "title": "Followers",
        "author_serial": author_serial,
    })

@login_required(login_url='/login/')
def following_modal_page(request, author_serial):
    """
    Returns the HTML card for the following modal
    """
    author = get_author_by_serial(request, author_serial)

    return render(request, "web/individual_assets/follow_card.html", {
        "title": "Following",
        "author_serial": author_serial,
    })

@login_required(login_url='/login/')
def friends_modal_page(request, author_serial):
    """
    Returns the HTML card for the mutual friends modal
    """
    author = get_author_by_serial(request, author_serial)

    return render(request, "web/individual_assets/follow_card.html", {
        "title": "Friends",
        "author_serial": author_serial,
    })

def entry_detail(request, author_serial, entry_serial):
    current_author = None
    if request.user.is_authenticated and hasattr(request.user, "author"):
        current_author = request.user.author
    return render(request, "web/posts.html", {
        "author_serial": author_serial,
        "posts_page": "unique",
        "entry_serial": entry_serial,
        "current_author": current_author
    })