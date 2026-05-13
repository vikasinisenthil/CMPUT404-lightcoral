
from api.serializers import FollowSerializer
from rest_framework.test import APITestCase
from rest_framework import status
from django.contrib.auth.models import User
from api.models import Author, Entry, Comment, Like, CommentLike, Follow
from django.urls import reverse
from api.views.utils import get_last_serial_from_fqid

"""
This exists to make sure we're all spec compliant.
Source for all API Object example code: https://uofa-cmput404.github.io/general/project.html
"""

class AuthorObjectShapeTest(APITestCase):
    """    
    Expected Author Object Format from the project spec:
    {
        "type": "author",
        "id": "http://nodeaaaa/api/authors/111",
        "host": "http://nodeaaaa/api/",
        "displayName": "Greg Johnson",
        "github": "http://github.com/gjohnson",
        "profileImage": "https://i.imgur.com/k7XVwpB.jpeg",
        "web": "http://nodeaaaa/authors/greg"
    }
    """
    # note I did just copy this setup from our Author tests in the orig tests.py
    def setUp(self):
        self.user1 = User.objects.create_user(username="author_1_displayName", password="123")
        self.author1 = Author.objects.create(
            django_user=self.user1,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="author_1_displayName",
            github="https://github.com/author_1_github",
            profileImage="https://test_profile_pic.jpg",
            host="http://testserver/api/",
            web="http://testserver/authors/author_1_displayName"
        )
        self.client.force_authenticate(user=self.user1)
        self.url = f"/api/authors/{get_last_serial_from_fqid(self.author1.id)}/"
    
    def test_author_object_has_correct_shape(self):
        res = self.client.get(self.url)
        
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["type"], "author")
        self.assertTrue(res.data["id"].startswith("http"))
        self.assertIn("/api/authors/", res.data["id"])
        self.assertTrue(res.data["host"].startswith("http"), "host must be a full URL")
        self.assertTrue(res.data["host"].endswith("/api/"), "host must end with /api/")
        self.assertEqual(res.data["displayName"], "author_1_displayName")
        self.assertIsInstance(res.data["github"], str)
        self.assertTrue(res.data["github"].startswith("http"))
        self.assertTrue(res.data["profileImage"].startswith("http"))
        self.assertTrue(res.data["web"].startswith("http"))
        self.assertIn("/authors/", res.data["web"])

class EntryObjectShapeTest(APITestCase):
    """
    Expected Entry Object Format from the project spec (individual entry):
    {
        "type": "entry",
        "title": "An entry title about an entry about web dev",
        "id": "http://nodebbbb/api/authors/222/entries/249",
        "web": "http://nodebbbb/authors/222/entries/293",
        "description": "This entry discusses stuff -- brief",
        "contentType": "text/plain",
        "content": "...",
        "author": { ... full author object ... },
        "comments": {
            "type": "comments",
            "web": "http://nodebbbb/authors/222/entries/249",
            "id": "http://nodebbbb/api/authors/222/entries/249/comments",
            "page_number": 1,
            "size": 5,
            "count": 1023,
            "src": [ ... array of comment objects ... ]
        },
        "likes": {
            "type": "likes",
            "web": "http://nodeaaaa/authors/222/entries/249",
            "id": "http://nodeaaaa/api/authors/222/entries/249/likes",
            "page_number": 1,
            "size": 50,
            "count": 9001,
            "src": [ ... array of like objects ... ]
        },
        "published": "2015-03-09T13:07:04+00:00",
        "visibility": "PUBLIC"
    }
    """
    def setUp(self):
        self.user1 = User.objects.create_user(username="testauthor", password="testpass123")
        self.author1 = Author.objects.create(
            django_user=self.user1,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="testauthor",
            github="https://github.com/testauthor",
            profileImage="https://test_profile_pic.jpg",
            host="http://testserver/api/",
        )
        
        self.entry1 = Entry.objects.create(
            author=self.author1,
            title="Test Entry Title",
            description="Test description",
            content="Test content",
            contentType="text/plain",
            visibility=Entry.VIS_PUBLIC
        )
        
        # Create a comment and like for testing nested objects
        self.comment1 = Comment.objects.create(
            author=self.author1,
            entry=self.entry1,
            comment="Test comment",
            contentType="text/plain"
        )
        
        self.like1 = Like.objects.create(
            author=self.author1,
            entry=self.entry1
        )
        
        self.client.force_authenticate(user=self.user1)
        
        author_serial = get_last_serial_from_fqid(self.author1.id)
        entry_serial = get_last_serial_from_fqid(self.entry1.id)
        self.entry_url = f"/api/authors/{author_serial}/entries/{entry_serial}/"
        self.local_entry_url = f"/api/entries/{entry_serial}/"
    
    def test_local_entry_object_has_correct_shape(self):
        res = self.client.get(self.local_entry_url)
        
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        
        # Test top-level fields
        self.assertEqual(res.data["type"], "entry")
        self.assertTrue(res.data["id"].startswith("http"), "id must be a full URL")
        self.assertIn("/api/authors/", res.data["id"])
        self.assertIn("/entries/", res.data["id"])
        self.assertTrue(res.data["web"].startswith("http"), "web must be a full URL")
        self.assertNotIn("/api/", res.data["web"], "web should not contain /api/")
        self.assertIn("/authors/", res.data["web"])
        self.assertIn("/entries/", res.data["web"])
        self.assertIsInstance(res.data["title"], str)
        self.assertIsInstance(res.data["description"], str)
        self.assertIsInstance(res.data["content"], str)
        self.assertIn(res.data["contentType"], ['text/plain', 'text/markdown', 'image/png;base64', 'image/jpeg;base64', 'application/base64'])
        self.assertIn(res.data["visibility"], ['PUBLIC', 'FRIENDS', 'UNLISTED', 'DELETED'])
        self.assertIn("T", res.data["published"], "published must be ISO 8601 timestamp")
        
        # Test nested author object
        author = res.data["author"]
        self.assertIsInstance(author, dict)
        self.assertEqual(author["type"], "author")
        self.assertTrue(author["id"].startswith("http"))
        self.assertIn("/api/authors/", author["id"])
        self.assertTrue(author["host"].endswith("/api/"))
        self.assertIsInstance(author["displayName"], str)
        self.assertTrue(author["web"].startswith("http"))
        
        # Test nested comments object
        comments = res.data["comments"]
        self.assertIsInstance(comments, dict)
        self.assertEqual(comments["type"], "comments")
        self.assertTrue(comments["id"].startswith("http"))
        self.assertIn("/comments", comments["id"])
        self.assertTrue(comments["web"].startswith("http"))
        self.assertIsInstance(comments["page_number"], int)
        self.assertGreaterEqual(comments["page_number"], 1, "page_number should be 1-based")
        self.assertEqual(comments["size"], 5, "comments size should be 5")
        self.assertIsInstance(comments["count"], int)
        self.assertIsInstance(comments["src"], list)
        
        # Test nested likes object
        likes = res.data["likes"]
        self.assertIsInstance(likes, dict)
        self.assertEqual(likes["type"], "likes")
        self.assertTrue(likes["id"].startswith("http"))
        self.assertIn("/likes", likes["id"])
        self.assertTrue(likes["web"].startswith("http"))
        self.assertIsInstance(likes["page_number"], int)
        self.assertGreaterEqual(likes["page_number"], 1, "page_number should be 1-based")
        self.assertEqual(likes["size"], 50, "likes size should be 50")
        self.assertIsInstance(likes["count"], int)
        self.assertIsInstance(likes["src"], list)

    def test_entry_object_has_correct_shape(self):
        res = self.client.get(self.entry_url)
        local_res = self.client.get(self.local_entry_url)
        
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        
        # Test top-level fields
        self.assertEqual(res.data["type"], "entry")
        self.assertTrue(res.data["id"].startswith("http"), "id must be a full URL")
        self.assertIn("/api/authors/", res.data["id"])
        self.assertIn("/entries/", res.data["id"])
        self.assertTrue(res.data["web"].startswith("http"), "web must be a full URL")
        self.assertNotIn("/api/", res.data["web"], "web should not contain /api/")
        self.assertIn("/authors/", res.data["web"])
        self.assertIn("/entries/", res.data["web"])
        self.assertIsInstance(res.data["title"], str)
        self.assertIsInstance(res.data["description"], str)
        self.assertIsInstance(res.data["content"], str)
        self.assertIn(res.data["contentType"], ['text/plain', 'text/markdown', 'image/png;base64', 'image/jpeg;base64', 'application/base64'])
        self.assertIn(res.data["visibility"], ['PUBLIC', 'FRIENDS', 'UNLISTED', 'DELETED'])
        self.assertIn("T", res.data["published"], "published must be ISO 8601 timestamp")
        
        # Test nested author object
        author = res.data["author"]
        self.assertIsInstance(author, dict)
        self.assertEqual(author["type"], "author")
        self.assertTrue(author["id"].startswith("http"))
        self.assertIn("/api/authors/", author["id"])
        self.assertTrue(author["host"].endswith("/api/"))
        self.assertIsInstance(author["displayName"], str)
        self.assertTrue(author["web"].startswith("http"))
        
        # Test nested comments object
        comments = res.data["comments"]
        self.assertIsInstance(comments, dict)
        self.assertEqual(comments["type"], "comments")
        self.assertTrue(comments["id"].startswith("http"))
        self.assertIn("/comments", comments["id"])
        self.assertTrue(comments["web"].startswith("http"))
        self.assertIsInstance(comments["page_number"], int)
        self.assertGreaterEqual(comments["page_number"], 1, "page_number should be 1-based")
        self.assertEqual(comments["size"], 5, "comments size should be 5")
        self.assertIsInstance(comments["count"], int)
        self.assertIsInstance(comments["src"], list)
        
        # Test nested likes object
        likes = res.data["likes"]
        self.assertIsInstance(likes, dict)
        self.assertEqual(likes["type"], "likes")
        self.assertTrue(likes["id"].startswith("http"))
        self.assertIn("/likes", likes["id"])
        self.assertTrue(likes["web"].startswith("http"))
        self.assertIsInstance(likes["page_number"], int)
        self.assertGreaterEqual(likes["page_number"], 1, "page_number should be 1-based")
        self.assertEqual(likes["size"], 50, "likes size should be 50")
        self.assertIsInstance(likes["count"], int)
        self.assertIsInstance(likes["src"], list)


class EntriesObjectShapeTest(APITestCase):
    """
    Expected Entries object shape:
    {   
        "type": "entries",
        "page_number":23,
        "size":10,
        "count": 9001,
        [
            {
                "type": "entry",
                "title": "An entry title about an entry about web dev",
                "id": "http://nodebbbb/api/authors/222/entries/249",
                "web": "http://nodebbbb/authors/222/entries/293",
                "description": "This entry discusses stuff -- brief",
                "contentType": "text/plain",
                "content": "...",
                "author": { ... full author object ... },
                "comments": {
                    "type": "comments",
                    "web": "http://nodebbbb/authors/222/entries/249",
                    "id": "http://nodebbbb/api/authors/222/entries/249/comments",
                    "page_number": 1,
                    "size": 5,
                    "count": 1023,
                    "src": [ ... array of comment objects ... ]
                },
                "likes": {
                    "type": "likes",
                    "web": "http://nodeaaaa/authors/222/entries/249",
                    "id": "http://nodeaaaa/api/authors/222/entries/249/likes",
                    "page_number": 1,
                    "size": 50,
                    "count": 9001,
                    "src": [ ... array of like objects ... ]
                },
                "published": "2015-03-09T13:07:04+00:00",
                "visibility": "PUBLIC"
            }
        ]
    }
        
    """
    def setUp(self):
        self.user1 = User.objects.create_user(username="testauthor", password="testpass123")
        self.author1 = Author.objects.create(
            django_user=self.user1,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="testauthor",
            github="https://github.com/testauthor",
            profileImage="https://test_profile_pic.jpg",
            host="http://testserver/api/",
        )
        
        self.entry1 = Entry.objects.create(
            author=self.author1,
            title="Test Entry Title",
            description="Test description",
            content="Test content",
            contentType="text/plain",
            visibility=Entry.VIS_PUBLIC
        )
        
        self.client.force_authenticate(user=self.user1)
        
        author_serial = get_last_serial_from_fqid(self.author1.id)
        self.entry_url = f"/api/authors/{author_serial}/entries/"
    
    def test_entries_object_has_correct_shape(self):
        res = self.client.get(self.entry_url)
        
        self.assertEqual(res.status_code, status.HTTP_200_OK)
    
        # testing top-level fields to make sure its wrapped
        self.assertEqual(res.data["type"], "entries")
        self.assertEqual(res.data["page_number"], 1)
        self.assertEqual(res.data["size"], 1)
        self.assertEqual(res.data["count"], 1)
        
class CommentObjectShapeTest(APITestCase):
    """
    {
        "type": "comment",
        "author": {
            "type": "author",
            "id": "http://nodeaaaa/api/authors/111",
            "web": "http://nodeaaaa/authors/greg",
            "host": "http://nodeaaaa/api/",
            "displayName": "Greg Johnson",
            "github": "http://github.com/gjohnson",
            "profileImage": "https://i.imgur.com/k7XVwpB.jpeg"
        },
        "comment": "Sick Olde English",
        "contentType": "text/markdown",
        "published": "2015-03-09T13:07:04+00:00",
        "id": "http://nodeaaaa/api/authors/111/commented/130",
        "entry": "http://nodebbbb/api/authors/222/entries/249",
        "likes": {
            "type": "likes",
            "web": "http://nodeaaaa/authors/222/entries/249",
            "id": "http://nodeaaaa/api/authors/111/commented/130/likes",
            "page_number": 1,
            "size": 50,
            "count": 9001,
            "src": [ ... array of like objects ... ]
        }
    }
    """
    def setUp(self):
        self.user = User.objects.create_user(username="A", password="123")
        self.author = Author.objects.create(
            django_user=self.user,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="A",
            host="http://testserver/api/",
            web="http://testserver/authors/a"
        )
        self.client.force_authenticate(user=self.user)

        self.entry = Entry.objects.create(
            author=self.author,
            title="Test Entry",
            content="Hello",
            visibility=Entry.VIS_PUBLIC
        )

        author_serial = get_last_serial_from_fqid(self.author.id)
        entry_serial = get_last_serial_from_fqid(self.entry.id)
        self.url = f"/api/authors/{author_serial}/entries/{entry_serial}/comments/"

    def test_comments_get_shape(self):
        # Create sample comments
        Comment.objects.create(author=self.author, entry=self.entry, comment="hi 1")
        Comment.objects.create(author=self.author, entry=self.entry, comment="hi 2")

        res = self.client.get(self.url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        # top-level keys expected by the spec
        expected_top_keys = {
            "type", "id", "web", "page_number", "size", "count", "src"
        }
        self.assertTrue(expected_top_keys.issubset(res.data.keys()))

        # comment list must be a list
        self.assertIsInstance(res.data["src"], list)
        self.assertEqual(res.data["count"], 2)

        # validate a single comment object in src[]
        comment_obj = res.data["src"][0]
        expected_comment_keys = {
            "type", "id", "author", "comment",
            "contentType", "published", "entry", "web", "likes"
        }
        self.assertTrue(expected_comment_keys.issubset(comment_obj.keys()))

        # validate likes object shape
        likes_obj = comment_obj["likes"]
        expected_likes_keys = {
            "type", "id", "page_number", "size", "count", "src"
        }
        self.assertTrue(expected_likes_keys.issubset(likes_obj.keys()))

class FollowersSpecTests(APITestCase):
    def setUp(self):
        # Local followee user + author
        self.user = User.objects.create_user(username="u1", password="pw")
        self.followee = Author.objects.create(
            displayName="Followee",
            django_user=self.user,
            registration_status=Author.REG_STATUS_APPROVED,
            host="http://testserver/api/",
        )

        # Local follower user + author (so they can authenticate & follow)
        self.follower_user = User.objects.create_user(username="u2", password="pw")
        self.follower = Author.objects.create(
            displayName="Follower",
            django_user=self.follower_user,
            registration_status=Author.REG_STATUS_APPROVED,
            host="http://testserver/api/",
        )

        self.followee_serial = get_last_serial_from_fqid(self.followee.id)
        self.follower_serial = get_last_serial_from_fqid(self.follower.id)

    def test_followers_list_object_shape(self):
        """
        GET /api/authors/{AUTHOR_SERIAL}/followers/

        Should return a list of 'follow' activity objects with:
        - type = 'follow'
        - followers = [list of author objects]
        """
        # Create an APPROVED follow so the followers list has something
        Follow.objects.create(
            follower=self.follower,
            followee=self.followee,
            status=Follow.STATUS_APPROVED,
        )

        url = reverse("handle_followers", args=[self.followee_serial])
        self.client.force_authenticate(user=self.user)
        res = self.client.get(url)
        data = res.data

        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(data['followers']), 1)

        author_obj = data['followers'][0]

        # response shape
        self.assertEqual(data.get("type", None).lower(), "followers")
        self.assertIn('followers', data)
        self.assertIsInstance(data.get('followers', None), list)

        # actor/object look like authors
        self.assertEqual(author_obj.get("type", None).lower(), "author")
        self.assertIn('id', author_obj)
        self.assertIn('host', author_obj)
        self.assertIn('displayName', author_obj)
        self.assertIn('web', author_obj)
        self.assertIn('github', author_obj)

class FollowObjectShapeSpecTests(APITestCase):
    def setUp(self):
        # Local followee user + author
        self.user = User.objects.create_user(username="u1", password="pw")
        self.followee = Author.objects.create(
            displayName="Followee",
            django_user=self.user,
            registration_status=Author.REG_STATUS_APPROVED,
            host="http://testserver/api/",
        )

        # Local follower user + author (so they can authenticate & follow)
        self.follower_user = User.objects.create_user(username="u2", password="pw")
        self.follower = Author.objects.create(
            displayName="Follower",
            django_user=self.follower_user,
            registration_status=Author.REG_STATUS_APPROVED,
            host="http://testserver/api/",
        )

        self.followee_serial = get_last_serial_from_fqid(self.followee.id)
        self.follower_serial = get_last_serial_from_fqid(self.follower.id)

        # NOTE: no Follow created here – each test sets up what it needs

    def test_put_generates_follow_request(self):
        """
        PUT /api/authors/{AUTHOR_SERIAL}/following/{FOREIGN_AUTHOR_FQID}
        """
        url = reverse("manage_following", args=[self.follower_serial, self.followee_serial])

        # Auth as follower
        self.client.force_authenticate(user=self.follower_user)
        res = self.client.put(url, format="json")

        # For local->local, code uses STATUS_PENDING
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        follow = Follow.objects.get(follower=self.follower, followee=self.followee)
        self.assertEqual(follow.status, Follow.STATUS_PENDING)

class FollowersEndpointSpecTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="u1", password="pw")
        self.follower_user = User.objects.create_user(username="u2", password="pw")

        self.followee = Author.objects.create(
            displayName="Followee",
            django_user=self.user,
            registration_status=Author.REG_STATUS_APPROVED,
            host="http://testserver/api/",
        )
        self.follower = Author.objects.create(
            displayName="Follower",
            django_user=self.follower_user,
            registration_status=Author.REG_STATUS_APPROVED,
            host="http://testserver/api/",
        )

        self.followee_serial = get_last_serial_from_fqid(self.followee.id)
        self.follower_fqid = str(self.follower.id)

    def _followers_detail_url(self):
        return reverse("manage_followers", args=[self.followee_serial, self.follower_fqid])

    def test_put_accepts_follower_and_approves_request(self):
        """
        PUT /api/authors/{AUTHOR_SERIAL}/followers/{FOREIGN_AUTHOR_FQID}
        """
        Follow.objects.create(
            follower=self.follower,
            followee=self.followee,
            status=Follow.STATUS_PENDING,
        )

        self.client.force_authenticate(user=self.user)  # followee
        res = self.client.put(self._followers_detail_url(), format="json")

        self.assertEqual(res.status_code, status.HTTP_200_OK)
        follow = Follow.objects.get(follower=self.follower, followee=self.followee)
        self.assertEqual(follow.status, Follow.STATUS_APPROVED)


class FollowingListSpecTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="u1", password="pw")
        self.author = Author.objects.create(
            displayName="User",
            django_user=self.user,
            registration_status=Author.REG_STATUS_APPROVED,
            host="http://testserver/api/",
        )
        self.other = Author.objects.create(
            displayName="Other",
            django_user=None,
            registration_status=Author.REG_STATUS_APPROVED,
            host="http://testserver/api/",
        )
        self.author_serial = get_last_serial_from_fqid(self.author.id)

        Follow.objects.create(
            follower=self.author,
            followee=self.other,
            status=Follow.STATUS_APPROVED,
        )

    def test_get_following_returns_list_of_follows(self):
        """
        GET /api/authors/{AUTHOR_SERIAL}/following
        """
        url = reverse("get_following_list", args=[self.author_serial])
        self.client.force_authenticate(user=self.user)
        res = self.client.get(url)

        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(len(res.data), 1)

        follow_obj = res.data[0]

        self.assertEqual(follow_obj.get("type").lower(), "follow")
        self.assertIn("summary", follow_obj)
        self.assertIn("actor", follow_obj)
        self.assertIn("object", follow_obj)

        actor = follow_obj["actor"]
        obj = follow_obj["object"]

        self.assertEqual(actor["id"], str(self.author.id))
        self.assertEqual(actor["displayName"], self.author.displayName)
        self.assertEqual(obj["id"], str(self.other.id))
        self.assertEqual(obj["displayName"], self.other.displayName)


class FollowingEndpointSpecTests(APITestCase):
    def setUp(self):
        self.followee_user = User.objects.create_user(username="followee", password="pw")
        self.follower_user = User.objects.create_user(username="follower", password="pw")

        self.followee = Author.objects.create(
            displayName="Followee",
            django_user=self.followee_user,
            registration_status=Author.REG_STATUS_APPROVED,
            host="http://testserver/api/",
        )
        self.follower = Author.objects.create(
            displayName="Follower",
            django_user=self.follower_user,
            registration_status=Author.REG_STATUS_APPROVED,
            host="http://testserver/api/",
        )

        self.followee_serial = get_last_serial_from_fqid(self.followee.id)
        self.follower_fqid = str(self.follower.id)

    def _following_detail_url(self):
        return reverse("manage_following", args=[self.followee_serial, self.follower_fqid])
    
    def test_delete_unfollows_and_returns_200(self):
        # Set up: follower is following followee
        Follow.objects.create(
            follower=self.follower,
            followee=self.followee,
            status=Follow.STATUS_APPROVED,
        )

        # Unfollow should be done by the follower, not the followee
        self.client.force_authenticate(user=self.follower_user)
        res = self.client.delete(self._following_detail_url())

        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertFalse(
            Follow.objects.filter(
                follower=self.follower,
                followee=self.followee,
            ).exists()
        )

    def test_get_following_returns_author_when_approved(self):
        Follow.objects.create(
            follower=self.follower,
            followee=self.followee,
            status=Follow.STATUS_APPROVED,
        )

        self.client.force_authenticate(user=self.followee_user)
        res = self.client.get(self._following_detail_url())

        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["id"], str(self.follower.id))
        self.assertEqual(res.data["displayName"], self.follower.displayName)

    def test_get_following_404_when_not_approved(self):
        # no APPROVED follow row
        self.client.force_authenticate(user=self.followee_user)
        res = self.client.get(self._following_detail_url())

        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)




class TestAuthorAPI(APITestCase):
    def setUp(self):
        # Create authors (one as a logged-in user and another to follow)
        self.author1 = Author.objects.create(displayName="Greg Johnson", github="http://github.com/gjohnson", profileImage="https://i.imgur.com/k7XVwpB.jpeg", host="http://nodeaaaa/api/", web="http://nodeaaaa/authors/greg")
        self.author2 = Author.objects.create(displayName="Lara Croft", github="http://github.com/laracroft", profileImage="http://i.imgur.com/lara.jpg", host="http://nodebbbb/api/", web="http://nodebbbb/authors/lara")
        
        # Create a user and associate it with author1
        self.user = User.objects.create_user(username="greg", password="password123")
        self.user.author = self.author1
        self.user.save()

        # Create an entry for testing comments and likes
        self.entry = Entry.objects.create(author=self.author1, title="Test Post", content="Test content", visibility=Entry.VIS_PUBLIC)

        # Create a comment on the entry
        self.comment = Comment.objects.create(entry=self.entry, author=self.author2, comment="Great post!")  # Assuming 'comment' is the correct field name

        # Login the user
        self.client.login(username="greg", password="password123")

    


    def test_get_likes_for_entry(self):
        """
        Test getting all likes for an entry (should return a list of likes)
        """
        # Create a like for this entry
        Like.objects.create(author=self.author1, entry=self.entry)

        url = reverse('entry_likes', kwargs={'author_serial': self.author1.id.split('/')[-1], 'entry_serial': self.entry.id.split('/')[-1]})
        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['src']), 1)  # Ensure we have 1 like
        self.assertEqual(response.data['src'][0]['author']['displayName'], "Greg Johnson")

    

    def test_get_followers(self):
        """
        Test retrieving a list of followers for an author
        """
        # Create follow relationships
        Follow.objects.create(follower=self.author1, followee=self.author2, status=Follow.STATUS_APPROVED)

        url = reverse('handle_followers', kwargs={'author_serial': self.author2.id.split('/')[-1]})
        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self

class LikeObjectShapeTest(APITestCase):
    """
    Expected Like Object Shape:
    {
        "type": "like",
        "id": "http://nodeaaaa/api/likes/999",
        "author": { ... author object ... },
        "published": "timestamp",
        "object": "FULL FQID OF ENTRY"
    }
    """

    def setUp(self):
        self.user = User.objects.create_user(username="tester", password="123")
        self.author = Author.objects.create(
            django_user=self.user,
            displayName="tester",
            registration_status=Author.REG_STATUS_APPROVED,
            host="http://testserver/api/",
        )

        self.client.force_authenticate(user=self.user)

        self.entry = Entry.objects.create(
            author=self.author,
            title="Test",
            content="hi",
            contentType="text/plain",
            visibility=Entry.VIS_PUBLIC
        )

        self.like = Like.objects.create(author=self.author, entry=self.entry)

        # Use the actual route defined in urls.py:
        # path('liked/<path:like_fqid>', likes.get_single_like, name='get_single_like')
        # It expects the FULL FQID (self.like.id), not the serial.
        self.url = reverse("get_single_like", args=[self.like.id])

    def test_like_object_shape(self):
        res = self.client.get(self.url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        data = res.data

        # top-level fields
        self.assertEqual(data["type"], "like")
        self.assertTrue(data["id"].startswith("http"))
        self.assertEqual(data["object"], str(self.entry.id))

        # nested author
        self.assertEqual(data["author"]["type"], "author")
        self.assertEqual(data["author"]["id"], str(self.author.id))

class EntryLikesObjectShapeTest(APITestCase):
    """
    Expected Likes Collection:
    {
        "type": "likes",
        "id": ".../likes",
        "web": ".../authors/{A}/entries/{E}",
        "page_number": 1,
        "size": 50,
        "count": N,
        "src": [ ... like objects ... ]
    }
    """

    def setUp(self):
        self.user = User.objects.create_user(username="tester", password="123")
        self.author = Author.objects.create(
            django_user=self.user,
            displayName="tester",
            registration_status=Author.REG_STATUS_APPROVED,
            host="http://testserver/api/",
        )
        self.client.force_authenticate(user=self.user)

        self.entry = Entry.objects.create(
            author=self.author,
            title="Hello",
            content="hi",
            contentType="text/plain",
            visibility=Entry.VIS_PUBLIC
        )

        Like.objects.create(author=self.author, entry=self.entry)

        a = get_last_serial_from_fqid(self.author.id)
        e = get_last_serial_from_fqid(self.entry.id)

        self.url = reverse("entry_likes", args=[a, e])

    def test_entry_likes_shape(self):
        res = self.client.get(self.url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        likes = res.data

        expected_keys = {
            "type", "id", "web", "page_number", "size", "count", "src"
        }
        self.assertTrue(expected_keys.issubset(likes.keys()))

        self.assertEqual(likes["type"], "likes")
        self.assertIsInstance(likes["src"], list)
        self.assertGreaterEqual(likes["count"], 1)

        # Validate inner like object
        like = likes["src"][0]
        self.assertEqual(like["type"], "like")
        self.assertEqual(like["object"], str(self.entry.id))


class CommentLikeObjectShapeTest(APITestCase):
    """
    Expected Comment Like Object:
    {
        "type": "like",
        "id": "...",
        "author": {...},
        "published": "...",
        "object": COMMENT_FQID
    }
    """

    def setUp(self):
        self.user = User.objects.create_user(username="tester", password="123")
        self.author = Author.objects.create(
            django_user=self.user,
            displayName="tester",
            registration_status=Author.REG_STATUS_APPROVED,
            host="http://testserver/api/",
        )
        self.client.force_authenticate(user=self.user)

        self.entry = Entry.objects.create(
            author=self.author,
            title="Hello",
            content="hi",
            contentType="text/plain",
            visibility=Entry.VIS_PUBLIC
        )

        self.comment = Comment.objects.create(
            author=self.author,
            entry=self.entry,
            comment="hi"
        )

        self.like = CommentLike.objects.create(
            author=self.author,
            comment=self.comment
        )

        # route: authors/<author>/comments/<comment>/likes
        a = get_last_serial_from_fqid(self.author.id)
        c = get_last_serial_from_fqid(self.comment.id)

        self.url = reverse("comment_likes", args=[a, c])

    def test_comment_like_shape(self):
        res = self.client.get(self.url)

        self.assertEqual(res.status_code, status.HTTP_200_OK)
        data = res.data["src"][0]   # comment_likes returns a likes collection

        self.assertEqual(data["type"], "like")
        self.assertEqual(data["object"], str(self.comment.id))
        self.assertEqual(data["author"]["id"], str(self.author.id))


class CommentLikesObjectShapeTest(APITestCase):
    """
    Expected Comment Likes Collection:
    {
        "type": "likes",
        "id": ".../likes",
        "page_number": 1,
        "size": N,
        "count": N,
        "src": [ ... ]
    }
    """

    def setUp(self):
        self.user = User.objects.create_user(username="tester", password="123")
        self.author = Author.objects.create(
            django_user=self.user,
            displayName="tester",
            registration_status=Author.REG_STATUS_APPROVED,
            host="http://testserver/api/",
        )
        self.client.force_authenticate(user=self.user)

        self.entry = Entry.objects.create(
            author=self.author,
            title="Hello",
            content="text",
            contentType="text/plain",
            visibility=Entry.VIS_PUBLIC
        )

        self.comment = Comment.objects.create(
            author=self.author,
            entry=self.entry,
            comment="hi"
        )

        CommentLike.objects.create(
            author=self.author,
            comment=self.comment
        )

        # correct args: author_serial, comment_serial
        a = get_last_serial_from_fqid(self.author.id)
        c = get_last_serial_from_fqid(self.comment.id)

        self.url = reverse("comment_likes", args=[a, c])

    def test_comment_likes_shape(self):
        res = self.client.get(self.url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        likes = res.data

        top_keys = {"type", "id", "page_number", "size", "count", "src"}
        self.assertTrue(top_keys.issubset(likes.keys()))

        self.assertEqual(likes["type"], "likes")
        self.assertGreaterEqual(likes["count"], 1)

        like = likes["src"][0]
        self.assertEqual(like["type"], "like")
        self.assertEqual(like["object"], str(self.comment.id))


class FollowRequestObjectShapeTest(APITestCase):
    """
    Expected Follow Request Object:
    {
        "type": "follow",
        "summary": "X wants to follow Y",
        "actor": { ... full author object ... },
        "object": { ... full author object ... }
    }
    """
    
    def setUp(self):
        # Create two users & authors
        self.user1 = User.objects.create_user(username="user1", password="123")
        self.user2 = User.objects.create_user(username="user2", password="123")
        
        self.author1 = Author.objects.create(
            django_user=self.user1,
            displayName="Alice",
            registration_status=Author.REG_STATUS_APPROVED,
            host="http://testserver/api/",
        )
        self.author2 = Author.objects.create(
            django_user=self.user2,
            displayName="Bob",
            registration_status=Author.REG_STATUS_APPROVED,
            host="http://testserver/api/",
        )
        
        # Authenticate Alice
        self.client.force_authenticate(user=self.user1)
        
        # Extract local serials
        a1 = get_last_serial_from_fqid(self.author1.id)
        a2 = get_last_serial_from_fqid(self.author2.id)
        
        self.url = reverse("manage_following", args=[a1, a2])
        
        # Alice → Bob follow request
        self.client.put(self.url)
        
        # Retrieve created Follow row
        self.follow = Follow.objects.get(
            follower=self.author1,
            followee=self.author2
        )
        
        # Serialize using your FollowSerializer
        self.data = FollowSerializer(self.follow).data
    
    def test_follow_request_shape(self):
        obj = self.data
        
        # Top-level fields
        expected = {"type", "summary", "actor", "object"}
        self.assertTrue(expected.issubset(obj.keys()))
        self.assertEqual(obj["type"], "follow")
        self.assertEqual(obj["summary"], "Alice wants to follow Bob")
        
        # ---- Actor (follower) ----
        actor = obj["actor"]
        self.assertEqual(actor["id"], str(self.author1.id))
        self.assertEqual(actor["displayName"], "Alice")
        self.assertEqual(actor["type"], "author")
        
        # ---- Object (followee) ----
        target = obj["object"]
        self.assertEqual(target["id"], str(self.author2.id))
        self.assertEqual(target["displayName"], "Bob")
        self.assertEqual(target["type"], "author")

        