import requests
from django_q.tasks import schedule
from django_q.models import Schedule
from .models import PollMetadata, Author, Entry
from django.conf import settings
import logging
from .views.authors import send_entry_update_to_remote_nodes

GITHUB_API_URL = 'https://api.github.com/users/{username}/events/public'
GITHUB_API_HEADERS = {'Authorization': f'Bearer {settings.GITHUB_API_KEY}'}
headers = {}
if len(settings.GITHUB_API_KEY) > 0: # make sure you stored github API key in environment
    headers = GITHUB_API_HEADERS
logger = logging.getLogger(__name__)

def create_post_from_activity(author, event):
    #print(f"Creating post for {author.displayName} about new activity: {event['type']}")
    event_type = event.get('type', '')
    repo = event.get('repo', {}).get('name', '')
    payload = event.get('payload', {})
    action = event.get('payload', {}).get('action', event_type) # error
    api_repo_url = event.get('repo', {}).get('url', '')
    more_data = requests.get(api_repo_url, headers=headers).json()
    repo_url = more_data.get('html_url', api_repo_url)

    POST_TEMPLATES = {
        "DiscussionEvent": "{displayName} contributed to a discussion",
        "CommitComment": "{displayName} added a comment",
        "PullRequestEvent": "{displayName} made a pull request",
        "ForkEvent": "{displayName} forked a repository",
        "CreateEvent": "{displayName} created a new repository",
        "PushEvent": "{displayName} pushed a new commit",
        "WatchEvent": "{displayName} starred a repository",
        "DefaultEvent": "Github Activity: {event_type}",
    }

    template_title = POST_TEMPLATES.get(event_type, POST_TEMPLATES["DefaultEvent"])
    
    title = template_title.format(
        event_type=event_type,
        displayName=author.displayName
        )

    body = "<a href='{repo_url}'>{repo}</a>".format(repo_url=repo_url, repo=repo)

    entry = Entry.objects.create(
        author=author,
        title=title,
        content=body,
        contentType="text/html",
        visibility="PUBLIC"
    )
    entry.save()
    send_entry_update_to_remote_nodes(entry)
    """
    'DeleteEvent': {
        'title': '{actor} deleted {payload.ref_type}',
        'body': '{actor} deleted {payload.ref_type} at {payload.ref}'
    },
    'DiscussionEvent': {
        'title': '{actor} {action} a discussion',
        'body': '{actor} {action} a discussion {payload.discussion}'
    },
    'IssuesEvent': {
        'title': '{actor} {payload["issue"]["event"]} issue #{payload.issue} in {repo}',
        'body': '{actor} {action} issue <a href="{issue_url}">{payload.issue}</a>',
    },
    'IssueCommentEvent': {
        'title': '{actor} {action} on an issue in {repo}',
        'body': '{actor} {action} on <a href="{issue_url}">{payload.issue}</a>:\n\n{payload.comment}',
    },
    'ReleaseEvent': {
        'title': '{actor} {action} {tag} in {repo}',
        'body': '{actor} {action} <a href="{payload.release.properties["html_url"]}">{payload.release.title}</a> for <a href="{repo_url}">{repo}</a>',
    },
    'GollumEvent': {
        'title': '{actor} created/updated a wiki page',
        'body': '{actor} created/updated a <a href="{payload.pages[0]["html_url"]}">wiki page</a>'
    },
    """

def github_poll():
    logger.info("GitHub poll task running...")
    # fetch /events/public for each user/author
    authors = Author.objects.filter(github__isnull=False)
    for author in authors:
        #? check only local node authors or do I include remote since we store shallow copies of remote authors? (should be fine since it is public entries)
        if not author.github.startswith('https://github.com/'):
            continue

        # Get or create PollMetadata
        poll_meta, _ = PollMetadata.objects.get_or_create(author=author)

        try:
            response = requests.get(GITHUB_API_URL.format(username=author.github.split('/')[-1]), headers=headers, params={'per_page': 100,})
            response.raise_for_status()
            events = response.json()
        except Exception as e:
            print(f'Unable to fetch github activity for github user: {author.github}\nError: {e}')
            continue

        # Lazy initialization: if last_event_id is None, skip old events
        if poll_meta.last_event_id is None:
            if events:
                poll_meta.last_event_id = events[0]["id"]
                poll_meta.save()
            continue # skip creating posts for historical events

        # Normal polling
        new_events = []
        for event in events:
            if event["id"] == poll_meta.last_event_id:
                break
            new_events.append(event)

        if new_events:
            new_events.reverse() # they come newest first so you would want to post in chronological order
            for event in new_events:
                create_post_from_activity(author, event)
            
            # update last known event id
            poll_meta.last_event_id = new_events[-1]["id"]
            poll_meta.save()
        
    logger.info("Github poll task done.")