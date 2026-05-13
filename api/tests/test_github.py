from django.test import TestCase
from .. import github
from ..models import Author, Entry, PollMetadata
from django.contrib.auth.models import User
from lightcoral.settings import GITHUB_API_KEY
import requests

class GithubTestCase(TestCase):
    def setUp(self):
        # create user&author
        self.user = User.objects.create(username="user1", password="123")
        self.author = Author.objects.create(
            django_user=self.user,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="user1",
            host="http://testserver/api",
            web="http://testserver/authors/user1",
            github="https://github.com/tomiwaorimoloye"
        )

        # make gh_api fetch response
        GITHUB_API_URL = 'https://api.github.com/users/{username}/events/public'
        headers = {}
        if len(GITHUB_API_KEY) > 0:
            headers = {'Authorization': f'Bearer {GITHUB_API_KEY}'}
        response = requests.get(GITHUB_API_URL.format(username=self.author.github.split('/')[-1]), headers=headers, params={'per_page': 100,})
        response.raise_for_status()
        self.events = response.json()

    def test_create_post_from_activity(self):
        self.assertEqual(Entry.objects.filter(author=self.author).count(), 0)
        mock_event = self.events[0]

        github.create_post_from_activity(self.author, mock_event)
        self.assertEqual(Entry.objects.filter(author=self.author).count(), 1)

    def test_github_poll(self):
        self.assertEqual(Entry.objects.filter(author=self.author).count(), 0)

        # make last poll 3 events ago
        mock_poll_meta = PollMetadata.objects.create(author=self.author, last_event_id=self.events[3]['id'])

        github.github_poll()
        self.assertEqual(Entry.objects.filter(author=self.author).count(), 3)

    def test_poll_meta_data(self):
        # make last poll 3 events ago
        poll_meta = PollMetadata.objects.create(author=self.author, last_event_id=self.events[3]['id'])

        self.assertEqual(poll_meta.last_event_id, self.events[3]['id'])
        github.github_poll()
        updated_poll_meta = PollMetadata.objects.filter(author=self.author).first()
        # ensure poll data is updated to latest event
        self.assertEqual(updated_poll_meta.last_event_id, self.events[0]['id'])
