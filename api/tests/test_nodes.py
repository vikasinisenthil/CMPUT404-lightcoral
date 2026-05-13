from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APITestCase, APIClient
from rest_framework import status
from ..models import Author, Entry, Comment, Like, CommentLike, Follow, Node
from django.contrib.auth.models import User
from uuid import UUID, uuid4
import base64
from rest_framework.exceptions import ErrorDetail

import json
from unittest.mock import MagicMock, patch
from django.test import TestCase
from django.urls import reverse
from django.http import HttpResponse
from django.contrib.auth.models import User
from api.models import Author, GitHubActivity, Entry, Node, Follow
from api.views.utils import get_last_serial_from_fqid

# ======== Node Management Tests ========
class NodeManagementTests(APITestCase):
    def setUp(self):
        self.adminUser = User.objects.create_superuser(username="AdminUser", password="123")

        self.user = User.objects.create_superuser(username="AuthorUser", password="123")
        self.author = Author.objects.create(
            django_user=self.user,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="hami",
            host="http://testserver/api/",
            web="http://testserver/authors/hami"
        )
        
    def test_admin_user_can_add_nodes(self):
        # theyd use the django admin panel to do this
        newNode = Node.objects.create(
            host_url="http://coolnode.com/api/",
            username="new_node_username",
            password="new_node_password"
            #defaults to allowing posts to and from this
        )

        self.assertEqual(Node.objects.count(), 1)
        self.assertEqual(newNode.host_url,"http://coolnode.com/api/")
    
    def test_admin_user_can_remove_nodes(self):
        # using the admin panel as interface
        # add node
        tempNode = Node.objects.create(
            host_url="http://tempnode.com/api/",
            username="node_username",
            password="node_password"
        )
        self.assertEqual(Node.objects.filter(host_url="http://tempnode.com/api/").count(), 1)

        # remove node
        Node.objects.filter(host_url="http://tempnode.com/api/").delete()
        self.assertEqual(Node.objects.filter(host_url="http://tempnode.com/api/").count(), 0)

# ======== Node-to-Node Delete Sync Tests ========
class NodeDeleteSyncTests(APITestCase):
    def setUp(self):
        # local author on node A
        self.user = User.objects.create_user(username="Local", password="123")
        self.author = Author.objects.create(
            django_user=self.user,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="LocalAuthor",
            host="http://testserver/api/",
            web="http://testserver/authors/local"
        )
        self.client.force_authenticate(user=self.user)

        # entry belonging to local author
        self.entry = Entry.objects.create(
            author=self.author,
            title="DeleteMe",
            content="bye",
            visibility=Entry.VIS_PUBLIC
        )

        # remote node B
        self.node_b = Node.objects.create(
            host_url="http://127.0.0.1:8001/api/",
            username="nodeuser",
            password="nodepass",
            allow_posts_to_this=True,
            allow_posts_from_this=True
        )

        # Create the remote author who lives on node_b
        self.remote_follower = Author.objects.create(
            id="http://127.0.0.1:8001/api/authors/777", # This ID must match the node_b host
            host="http://127.0.0.1:8001/api/",        # This host must match node_b
            displayName="RemoteFollower",
            django_user=None, # It's a remote author
            registration_status=Author.REG_STATUS_APPROVED,
        )
        
        Follow.objects.create(
            follower=self.remote_follower,
            followee=self.author,
            status=Follow.STATUS_APPROVED
        )

        author_serial = get_last_serial_from_fqid(self.author.id)
        self.delete_url = f"/api/authors/{author_serial}/entries/{get_last_serial_from_fqid(self.entry.id)}/"

    @patch("api.views.entries.requests.post") 
    def test_delete_sync_sends_to_remote_inbox(self, mock_post):
        # mock successful POST response
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_post.return_value = mock_response

        res = self.client.delete(self.delete_url)
        self.assertEqual(res.status_code, status.HTTP_204_NO_CONTENT)

        mock_post.assert_called_once()
        
        called_url = mock_post.call_args[0][0]
        self.assertEqual(
            called_url,
            "http://127.0.0.1:8001/api/authors/777/inbox" # This comes from self.remote_follower.id
        )

        # ensure payload contains visibility=DELETED
        payload = mock_post.call_args[1]["json"]
        self.assertEqual(payload["visibility"], "DELETED")
        self.assertEqual(payload["id"], str(self.entry.id))
        
# ======== Node-to-Node Image Tests ========

# Images are stored within entries, so pushing an entry with image content through the inbox is enough to make it visible on this node
class NodeImagePushTests(APITestCase):
    def setUp(self):
        # local author on node A
        self.local_user = User.objects.create_user(username="LocalUser", password="123")
        self.local_author = Author.objects.create(
            django_user=self.local_user,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="LocalAuthor",
            host="http://testserver/api/",
            web="http://testserver/authors/local"
        )
        # authenticate as local author
        import base64
        self.auth_header = 'Basic ' + base64.b64encode(
            b"remoteNodeUser:nodepass"
        ).decode("ascii")

        # remote node B in our Node table
        self.remote_node = Node.objects.create(
            host_url="http://127.0.0.1:8001/api/",
            username="remoteNodeUser",
            password="nodepass",
            allow_posts_to_this=True,
            allow_posts_from_this=True
        )

        # django user used for node auth
        self.remote_user = User.objects.create_user(username="remoteNodeUser", password="nodepass")
        self.client.force_authenticate(user=self.remote_user)

        author_serial = get_last_serial_from_fqid(self.local_author.id)
        self.inbox_url = f"/api/authors/{author_serial}/inbox/"

    def test_image_entry_pushed_via_inbox_is_stored_and_visible(self):
        # fake image bytes
        raw_image = b"fake-image-bytes"
        b64_image = base64.b64encode(raw_image).decode("ascii")

        remote_author_id = f"http://127.0.0.1:8001/api/authors/{uuid4()}"
        remote_entry_fqid = f"{remote_author_id}/entries/{uuid4()}"

        payload = {
            "type": "entry",
            "id": remote_entry_fqid,
            "title": "Remote image post",
            "contentType": "image/png;base64",
            "content": b64_image,
            "visibility": "PUBLIC",
            "author": {
                "id": remote_author_id,
                "host": "http://127.0.0.1:8001/api/",
                "displayName": "RemoteAuthor",
                "profileImage": "",
                "github": "",
            },
        }
    
        # push to local inbox as remote node
        res = self.client.post(self.inbox_url, data=payload, format="json", HTTP_AUTHORIZATION=self.auth_header)
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)

        # remote author copy should exist locally
        remote_copy = Author.objects.get(
            id=remote_author_id,
            host="http://127.0.0.1:8001"
        )

        # entry should be stored for that remote author
        entry = Entry.objects.get(author=remote_copy)
        self.assertEqual(entry.contentType, "image/png;base64")
        self.assertEqual(entry.content, b64_image)
        self.assertEqual(entry.visibility, Entry.VIS_PUBLIC)
        self.assertEqual(entry.id, remote_entry_fqid)

        author_serial = get_last_serial_from_fqid(remote_copy.id)
        list_url = f"/api/authors/{author_serial}/entries/"

        res2 = self.client.get(list_url)
        self.assertEqual(res2.status_code, status.HTTP_200_OK)

        data = res2.json()
        self.assertEqual(len(data["src"]), 1)

        entry_json = data["src"][0]
        self.assertEqual(entry_json["contentType"], "image/png;base64")
        self.assertEqual(entry_json["content"], b64_image)
        self.assertEqual(entry_json["visibility"], "PUBLIC")
        # image_url should be present for image entries
        self.assertIsNotNone(entry_json["image_url"])


class NodeDisableTests(APITestCase):
    
    def setUp(self):
        self.admin_user = User.objects.create_superuser(username="admin", password="123")

        # create a sample node to test disabling
        self.node = Node.objects.create(
            host_url="http://testnode.com/api/",
            username="nodeuser",
            password="nodepass",
            disabled=False
        )

    def test_node_can_be_disabled(self):
        self.node.disabled = True
        self.node.save()
        self.assertTrue(self.node.disabled)

    def test_admin_can_disable_node(self):
        self.node.disable_connection()
        self.node.refresh_from_db()
        self.assertTrue(self.node.disabled)
        self.assertFalse(self.node.allow_posts_from_this)
        self.assertFalse(self.node.allow_posts_to_this)

    def test_disabled_node_blocks_interaction(self):
        self.node.disable_connection()

        # login as admin to test endpoint
        self.client.login(username="admin", password="123")

        url = reverse("node-test-connection", kwargs={"node_id": self.node.id})
        response = self.client.get(url)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["detail"], "Node connection disabled")

class DisabledNodeInteractionTests(APITestCase):
    def setUp(self):
        # create admin user
        self.admin_user = User.objects.create_superuser(username="admin", password="123")
        self.client.login(username="admin", password="123")

        # create a sample node
        self.node = Node.objects.create(
            host_url="http://testnode.com/api/",
            username="nodeuser",
            password="nodepass",
            disabled=True,  # mark as disabled
            allow_posts_from_this=False,
            allow_posts_to_this=False
        )

    def test_disabled_node_blocks_test_connection(self):
        """
        Accessing the test connection endpoint for a disabled node should return 400
        """
        url = reverse("node-test-connection", kwargs={"node_id": self.node.id})
        response = self.client.get(url)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["detail"], "Node connection disabled")

class NodeEnableTests(APITestCase):
    def setUp(self):
        self.admin_user = User.objects.create_superuser(username="admin", password="123")
        self.client.login(username="admin", password="123")

        self.node = Node.objects.create(
            host_url="http://testenable.com/api/",
            username="nodeuser",
            password="nodepass",
            disabled=True,
            allow_posts_from_this=False,
            allow_posts_to_this=False
        )

    def test_admin_can_enable_node(self):
        # enable node
        self.node.enable_connection()
        self.node.refresh_from_db()

        self.assertFalse(self.node.disabled)
        self.assertTrue(self.node.allow_posts_from_this)
        self.assertTrue(self.node.allow_posts_to_this)


class EntryDistributionTests(APITestCase):
    def setUp(self):
        self.local_api = "http://local-node/api/"
        self.remote_api = "http://remote-node/api"

        self.local_user = User.objects.create_user(
            username="local_user",
            password="password123"
        )

        self.local_author = Author.objects.create(
            django_user=self.local_user,
            id=f"{self.local_api}authors/local-uuid",
            host=self.local_api,
            web="http://local-node/authors/local-uuid",
            displayName="local_user",
            registration_status=Author.REG_STATUS_APPROVED,
        )

        self.local_serial = "local-uuid"

        self.remote_author = Author.objects.create(
            django_user=None,
            id=f"{self.remote_api}/authors/remote-uuid",
            host=f"{self.remote_api}/",
            web="http://remote-node/authors/remote-uuid",
            displayName="remote_user",
            registration_status=Author.REG_STATUS_APPROVED,
        )

        self.other_remote_author = Author.objects.create(
            django_user=None,
            id=f"{self.remote_api}/authors/other-remote",
            host=f"{self.remote_api}/",
            web="http://remote-node/authors/other-remote",
            displayName="other_remote",
            registration_status=Author.REG_STATUS_APPROVED,
        )

        self.remote_node = Node.objects.create(
            host_url=f"{self.remote_api}",
            username="remoteuser",
            password="remotepass",
            allow_posts_to_this=True,
            allow_posts_from_this=True,
            disabled=False,
        )

        self.client = APIClient()
        self.client.force_authenticate(self.local_user)

        # using the variable that actually exists
        self.author_entries_url = f"/api/authors/{self.local_serial}/entries/"

    # checking if PUBLIC entries go to remote followers' inboxes
    @patch("api.views.entries.requests.post")
    def test_public_entry_sent_to_remote_follower_inbox(self, mock_post):
        """
        Given a PUBLIC entry by local_author, and a remote Author that follows local_author (APPROVED Follow),
        When local_author creates an entry, the system sends the entry to the remote author's inbox.
        """
        # remote_author following local_author
        Follow.objects.create(
            follower=self.remote_author,
            followee=self.local_author,
            status=Follow.STATUS_APPROVED,
        )

        payload = {
            "title": "Public post",
            "content": "Hello remote followers!",
            "contentType": "text/plain",
            "visibility": "PUBLIC",
        }

        resp = self.client.post(self.author_entries_url, payload, format="json")
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)

        # send_entry_update_to_remote_nodes should have called requests.post
        self.assertTrue(mock_post.called, "requests.post was never called")

        expected_inbox_url = f"{self.remote_author.id.rstrip('/')}/inbox"

        found = False
        for call in mock_post.call_args_list:
            args, kwargs = call
            url = args[0]
            json_body = kwargs.get("json", {})
            if url == expected_inbox_url and json_body.get("type") == "entry":
                found = True
                break

        self.assertTrue(
            found,
            f"Expected a POST to {expected_inbox_url} with type='entry'. "
            f"Actual calls: {mock_post.call_args_list}",
        )

    # checking if FRIENDS-only entries go ONLY to mutual remote friends
    @patch("api.views.entries.requests.post")
    def test_friends_entry_sent_only_to_mutual_remote_friend(self, mock_post):
        """
        Given a FRIENDS-only entry by local_author, remote_author is a mutual friend (local_author <-> remote_author), and other_remote_author only follows local_author (non-mutual),
        When local_author creates a FRIENDS entry, the entry is sent to remote_author's inbox, and NOT sent to other_remote_author's inbox.
        """
        # mutual friendship with remote_author
        Follow.objects.create(
            follower=self.remote_author,
            followee=self.local_author,
            status=Follow.STATUS_APPROVED,
        )
        Follow.objects.create(
            follower=self.local_author,
            followee=self.remote_author,
            status=Follow.STATUS_APPROVED,
        )

        # non-mutual follower
        Follow.objects.create(
            follower=self.other_remote_author,
            followee=self.local_author,
            status=Follow.STATUS_APPROVED,
        )

        payload = {
            "title": "Friends-only post",
            "content": "Only mutual friends should see this",
            "contentType": "text/plain",
            "visibility": "FRIENDS",
        }

        resp = self.client.post(self.author_entries_url, payload, format="json")
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)

        inbox_mutual = f"{self.remote_author.id.rstrip('/')}/inbox"
        inbox_non_mutual = f"{self.other_remote_author.id.rstrip('/')}/inbox"

        sent_urls = [call[0][0] for call in mock_post.call_args_list]

        # MUST send to the mutual friend
        self.assertIn(
            inbox_mutual,
            sent_urls,
            f"FRIENDS-only entry was not sent to mutual friend inbox {inbox_mutual}",
        )

        # MUST NOT send to the non-mutual follower
        self.assertNotIn(
            inbox_non_mutual,
            sent_urls,
            f"FRIENDS-only entry should NOT be sent to non-mutual follower inbox {inbox_non_mutual}",
        )

    # checking that PUBLIC entries are NOT sent to remote non-followers
    @patch("api.views.entries.requests.post")
    def test_public_entry_not_sent_to_remote_non_follower(self, mock_post):
        """
        Given a PUBLIC entry by local_author, and a remote Author that does NOT follow local_author,
        When local_author creates an entry, the system does NOT send the entry to that remote author's inbox.
        """
        payload = {
            "title": "Another public post",
            "content": "Still public",
            "contentType": "text/plain",
            "visibility": "PUBLIC",
        }

        resp = self.client.post(self.author_entries_url, payload, format="json")
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)

        inbox_url = f"{self.remote_author.id.rstrip('/')}/inbox/"
        sent_urls = [call[0][0] for call in mock_post.call_args_list]

        self.assertNotIn(
            inbox_url,
            sent_urls,
            "Non-follower remote_author should not receive the PUBLIC entry.",
        )


class RemoteFollowTests(APITestCase):
    def setUp(self):
        self.local_host = "http://127.0.0.1:8000/api/"
        self.remote_host = "http://127.0.0.1:8001/api/"

        # Local Django user + Author (the follower)
        self.local_user = User.objects.create_user(
            username="local_user",
            password="password123",
        )
        self.local_author = Author.objects.create(
            id=f"{self.local_host}authors/local-user-id",
            django_user=self.local_user,
            host=self.local_host,
            displayName="Local User",
            registration_status=Author.REG_STATUS_APPROVED,
        )

        # Local serial for URL paths
        self.local_serial = self.local_author.id.split("/")[-1]

        # Remote Author
        self.remote_author = Author.objects.create(
            id=f"{self.remote_host}authors/remote-user-id",
            django_user=None,
            host=self.remote_host,
            displayName="Remote User",
            registration_status=Author.REG_STATUS_APPROVED,
        )

        # Node config so send_follow_to_remote_inbox() can find creds
        self.remote_node = Node.objects.create(
            host_url=self.remote_host,
            username="remote-node-user",
            password="remote-node-pass",
            allow_posts_to_this=True,
            disabled=False,
        )

    @patch("api.views.follows.requests.post")
    def test_follow_remote_author_creates_local_approved_follow_and_posts_to_remote_inbox(
        self, mock_post
    ):
        """
        Given a local author and a remote author (different host), when the local author
        hits the follow endpoint (manage_following PUT),
        then a Follow row is created locally with status APPROVED and a follow object
        is POSTed to the remote author's inbox.
        """
        self.client.force_authenticate(user=self.local_user)

        # /api/authors/{local_serial}/following/{REMOTE_FQID}
        url = reverse("manage_following", args=[self.local_serial, self.remote_author.id])
        response = self.client.put(url)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        # Local DB: follower -> remote followee must be APPROVED
        follow = Follow.objects.get(
            follower=self.local_author,
            followee=self.remote_author,
        )
        self.assertEqual(follow.status, Follow.STATUS_APPROVED)

        # Remote call: we should have POSTed exactly once to an /inbox URL
        mock_post.assert_called_once()
        inbox_url = mock_post.call_args[0][0]

        # Your code currently builds ".../inbox" (no trailing slash), so normalize.
        self.assertTrue(
            inbox_url.rstrip("/").endswith("/inbox"),
            f"Expected inbox URL to end with '/inbox' or '/inbox/', got {inbox_url}",
        )

        payload = mock_post.call_args[1]["json"]
        self.assertEqual(payload["type"], "follow")
        self.assertEqual(payload["actor"]["id"], self.local_author.id)
        self.assertEqual(payload["object"]["id"], self.remote_author.id)

    @patch("api.views.follows.requests.post")
    def test_cannot_follow_self(self, mock_post):
        """
        An author cannot follow themselves, even if they try to hit the API directly.
        No Follow row is created and nothing is sent remotely.
        """
        self.client.force_authenticate(user=self.local_user)

        # followee_id is the local author's own FQID
        url = reverse("manage_following", args=[self.local_serial, self.local_author.id])
        response = self.client.put(url)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Follow.objects.count(), 0)
        mock_post.assert_not_called()
