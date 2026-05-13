from rest_framework.decorators import api_view, permission_classes
from rest_framework import status, permissions
from rest_framework.response import Response
from django.shortcuts import get_object_or_404
from django.utils.http import http_date
from django.utils.timezone import now
from django.views.decorators.http import require_http_methods
from django.http import HttpResponse, HttpResponseNotFound
from ..models import Author, Entry, Comment, Like, CommentLike, Follow
from django.db import IntegrityError
from django.contrib.auth.models import User
from django.contrib.auth import authenticate, login, logout
import base64
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie

import json
from django.http import JsonResponse, HttpResponseBadRequest
from django.views.decorators.csrf import csrf_exempt
from django.utils.crypto import constant_time_compare
from django.conf import settings
from django.contrib.auth.models import User
from ..models import GitHubActivity, Author

import json
import hmac
import hashlib
from urllib.parse import urlparse
from django.conf import settings
from django.http import JsonResponse, HttpResponseBadRequest
from django.views.decorators.csrf import csrf_exempt
from django.utils.crypto import constant_time_compare
from ..models import Author, Entry, GitHubActivity

#GitHub
def extract_github_username(github_url):
    """Extract username from GitHub URL like https://github.com/username"""
    if not github_url:
        return None
    try:
        path = urlparse(github_url).path.strip('/')
        return path.split('/')[0] if path else None
    except Exception:
        return None


def verify_github_signature(payload, signature):
    """Verify that the webhook request came from GitHub"""
    secret = getattr(settings, 'GITHUB_WEBHOOK_SECRET', None)

    if not secret:
        print("⚠️ WARNING: No GITHUB_WEBHOOK_SECRET set. Accepting all webhooks!")
        return True  # Accept all requests if no secret configured
    
    if not secret or not signature or not signature.startswith('sha256='):
        return False
    try:
        _, signature_hash = signature.split('=')
    except ValueError:
        return False
    
    # GitHub now uses sha256 by default
    mac = hmac.new(secret.encode(), msg=payload, digestmod=hashlib.sha256)
    return constant_time_compare(signature_hash, mac.hexdigest())


def find_author_by_github_username(username):
    """Find an Author by their GitHub username"""
    if not username:
        return None
    username = username.lower().strip()
    for author in Author.objects.exclude(github__isnull=True):
        gh_username = extract_github_username(author.github)
        if gh_username and gh_username.lower() == username:
            return author
    return None


@csrf_exempt
def github_webhook(request):
    """
    Main webhook endpoint for GitHub events.
    POST /api/github-webhook/
    """
    if request.method != 'POST':
        return HttpResponseBadRequest("Invalid HTTP method.")
    
    # Parse payload
    try:
        payload = json.loads(request.body.decode('utf-8'))
    except json.JSONDecodeError:
        return HttpResponseBadRequest("Invalid JSON payload.")
    
    # Get event type
    event_type = request.headers.get('X-GitHub-Event', '').strip().lower()
    
    # Find handler
    handler = EVENT_HANDLERS.get(event_type)
    
    if handler:
        return handler(payload)
    
    return JsonResponse({
        "detail": f"Event type '{event_type}' received but not handled. Supported: {', '.join(EVENT_HANDLERS.keys())}"
    }, status=200)


def handle_event(payload, event_type, extra_fields=None):
    """
    Centralized event handler that:
    1. Extracts event data
    2. Stores GitHubActivity record
    3. Finds the Author
    4. Creates a PUBLIC Entry
    """
    try:
        # Extract common fields
        repository = payload.get('repository', {})
        repository_name = repository.get('name', 'Unknown Repository')
        repository_url = repository.get('html_url', '')
        
        sender = payload.get('sender', {})
        pusher_name = sender.get('login', 'Unknown User')
        
        # Extract event-specific data
        head_commit = payload.get('head_commit', {})
        commit_message = head_commit.get('message', '')
        commit_url = head_commit.get('url', '')
        
        pull_request = payload.get('pull_request', {})
        pr_url = pull_request.get('html_url', '')
        pr_title = pull_request.get('title', '')
        pr_action = payload.get('action', '')
        
        issue = payload.get('issue', {})
        issue_url = issue.get('html_url', '')
        issue_title = issue.get('title', '')
        issue_action = payload.get('action', '')
        
        release = payload.get('release', {})
        release_url = release.get('html_url', '')
        release_name = release.get('name', release.get('tag_name', ''))
        
    except Exception as e:
        return HttpResponseBadRequest(f"Error parsing payload: {e}")
    
    # Store GitHub Activity record
    activity = GitHubActivity.objects.create(
        repository_name=repository_name,
        pusher_name=pusher_name,
        event_type=event_type,
        commit_message=commit_message or None,
        commit_url=commit_url or None,
        pull_request_url=pr_url or None,
        issue_url=issue_url or None,
        release_url=release_url or None,
    )
    
    # Find the author linked to this GitHub username
    author = find_author_by_github_username(pusher_name)
    if not author:
        return JsonResponse({
            "detail": f"No Author linked to GitHub username '{pusher_name}'. Activity stored but no entry created.",
            "activity_id": str(activity.id) if hasattr(activity, 'id') else None
        }, status=200)
    
    # Generate entry title and content based on event type
    entry_title, entry_content = generate_entry_content(
        event_type=event_type,
        repository_name=repository_name,
        repository_url=repository_url,
        pusher_name=pusher_name,
        commit_message=commit_message,
        commit_url=commit_url,
        pr_title=pr_title,
        pr_url=pr_url,
        pr_action=pr_action,
        issue_title=issue_title,
        issue_url=issue_url,
        issue_action=issue_action,
        release_name=release_name,
        release_url=release_url,
    )
    
    # Create a PUBLIC entry so it shows up in the feed
    entry = Entry.objects.create(
        author=author,
        title=entry_title,
        content=entry_content,
        contentType='text/markdown',  # Using markdown for links
        visibility=Entry.VIS_PUBLIC,   # CRITICAL: Make it public!
    )
    
    return JsonResponse({
        "detail": f"{event_type.title()} event processed successfully.",
        "author_id": author.id,
        "entry_id": str(entry.id),
        "activity_id": str(activity.id) if hasattr(activity, 'id') else None
    }, status=200)


def generate_entry_content(event_type, repository_name, repository_url, pusher_name, 
                          commit_message='', commit_url='', pr_title='', pr_url='', 
                          pr_action='', issue_title='', issue_url='', issue_action='',
                          release_name='', release_url=''):
    """Generate appropriate title and markdown content for each event type"""
    
    if event_type == 'push':
        title = f"📝 Pushed to {repository_name}"
        content = f"**New commits to [{repository_name}]({repository_url})**\n\n"
        if commit_message:
            content += f"Latest commit: _{commit_message}_\n\n"
        if commit_url:
            content += f"[View commit]({commit_url})"
        return title, content
    
    elif event_type == 'pull_request':
        action_emoji = {
            'opened': '🆕',
            'closed': '✅',
            'reopened': '🔄',
            'merged': '🎉'
        }.get(pr_action, '🔀')
        title = f"{action_emoji} Pull Request {pr_action} in {repository_name}"
        content = f"**Pull Request {pr_action}**\n\n"
        if pr_title:
            content += f"**{pr_title}**\n\n"
        content += f"Repository: [{repository_name}]({repository_url})\n\n"
        if pr_url:
            content += f"[View Pull Request]({pr_url})"
        return title, content
    
    elif event_type == 'issues':
        action_emoji = {
            'opened': '🐛',
            'closed': '✅',
            'reopened': '🔄'
        }.get(issue_action, '📋')
        title = f"{action_emoji} Issue {issue_action} in {repository_name}"
        content = f"**Issue {issue_action}**\n\n"
        if issue_title:
            content += f"**{issue_title}**\n\n"
        content += f"Repository: [{repository_name}]({repository_url})\n\n"
        if issue_url:
            content += f"[View Issue]({issue_url})"
        return title, content
    
    elif event_type == 'fork':
        title = f"🍴 Forked {repository_name}"
        content = f"**Forked a repository!**\n\n"
        content += f"Repository: [{repository_name}]({repository_url})\n\n"
        content += "Someone found this project interesting enough to fork it!"
        return title, content
    
    elif event_type == 'release':
        title = f"🚀 Released {release_name} in {repository_name}"
        content = f"**New Release: {release_name}**\n\n"
        content += f"Repository: [{repository_name}]({repository_url})\n\n"
        if release_url:
            content += f"[View Release]({release_url})"
        return title, content
    
    elif event_type == 'commit_comment':
        title = f"💬 Commented on a commit in {repository_name}"
        content = f"**New comment on commit**\n\n"
        content += f"Repository: [{repository_name}]({repository_url})\n\n"
        if commit_url:
            content += f"[View Comment]({commit_url})"
        return title, content
    
    else:
        title = f"GitHub activity in {repository_name}"
        content = f"**{event_type.replace('_', ' ').title()}**\n\n"
        content += f"Repository: [{repository_name}]({repository_url})"
        return title, content


# Handlers for different event types
def handle_push_event(payload):
    return handle_event(payload, 'push')


def handle_pull_request_event(payload):
    return handle_event(payload, 'pull_request')


def handle_issues_event(payload):
    return handle_event(payload, 'issues')


def handle_fork_event(payload):
    return handle_event(payload, 'fork')


def handle_commit_comment_event(payload):
    return handle_event(payload, 'commit_comment')


def handle_release_event(payload):
    return handle_event(payload, 'release')

# Event type to handler mapping
EVENT_HANDLERS = {
    'push': handle_push_event,
    'pull_request': handle_pull_request_event,
    'issues': handle_issues_event,
    'fork': handle_fork_event,
    'commit_comment': handle_commit_comment_event,
    'release': handle_release_event,
}