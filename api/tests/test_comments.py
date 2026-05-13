from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APITestCase
from rest_framework import status
from ..models import Author, Entry, Comment, Like, CommentLike, Follow
from django.contrib.auth.models import User
from uuid import UUID, uuid4
import base64
from rest_framework.exceptions import ErrorDetail

import json
from unittest.mock import patch
from django.test import TestCase
from django.urls import reverse
from django.http import HttpResponse
from django.contrib.auth.models import User
from api.models import Author, GitHubActivity, Entry, Node
from api.views.utils import get_last_serial_from_fqid


class CommentByFQIDTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="tester", password="123")
        self.author = Author.objects.create(
            django_user=self.user,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="Tester",
            host="http://testserver/api/",
            web="http://testserver/authors/tester"
        )

        self.entry = Entry.objects.create(author=self.author, title="t", content="t")
        self.comment = Comment.objects.create(author=self.author, entry=self.entry, comment="hello")

        self.url = f"/api/commented/{self.comment.id}/"

    def test_get_comment_by_fqid(self):
        """
        Getting comment by fqid must return the correct comment
        """
        res = self.client.get(self.url)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["comment"], "hello")

    def test_get_comment_fqid_not_found(self):
        """
        Getting comment using invalid fqid must return 404
        """
        bad_url = "/api/commented/http://unknown/comment/"
        res = self.client.get(bad_url)
        self.assertEqual(res.status_code, 404)


class CommentTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="commenter", password="123")
        self.author = Author.objects.create(
            django_user=self.user,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="Commenter",
            host="http://testserver/api/",
            web="http://testserver/authors/commenter"
        )
        self.entry = Entry.objects.create(
            author=self.author,
            title="Comment Test Entry",
            content="Post content",
            visibility=Entry.VIS_PUBLIC
        )

        author_serial = get_last_serial_from_fqid(self.author.id)
        entry_serial = get_last_serial_from_fqid(self.entry.id)
        self.url = f"/api/authors/{author_serial}/entries/{entry_serial}/comments/"
        self.client.force_authenticate(user=self.user)

    def test_post_comment_success(self):
        """
        Posting a valid comment must return 201
        """
        payload = {"comment": "This is my first comment!"}
        res = self.client.post(self.url, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data['comment'], "This is my first comment!")
        self.assertEqual(Comment.objects.count(), 1)

    def test_get_all_comments_for_entry(self):
        """
        Getting comments for an entry must return paginated data
        """
        Comment.objects.create(author=self.author, entry=self.entry, comment="Existing comment")
        res = self.client.get(self.url)

        # ensure endpoint returns list of comments for that entry
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        # checking the pagination formatting
        self.assertIn("src", res.data)
        self.assertIn("count", res.data)
        self.assertEqual(len(res.data["src"]), 1)
        self.assertEqual(res.data["src"][0]['comment'], "Existing comment")
        self.assertEqual(res.data["count"], 1)

    def test_post_comment_needs_auth(self):
        """
        Posting comment without authentication must return 401
        """
        client_no_auth = self.client_class()
        payload = {"comment": "supposed to fail, no auth"}
        res = client_no_auth.post(self.url, data=payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_post_comment_missing_body_returns_400(self):
        """
        Posting empty body must return 400
        """
        payload = {}
        res = self.client.post(self.url, data=payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_post_comment_empty_string_returns_400(self):
        """
        Posting empty comment string must return 400
        """
        payload = {"comment": ""}
        res = self.client.post(self.url, data=payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_post_comment_invalid_entry_returns_404(self):
        """
        Posting to invalid entry id must return 404
        """
        bad_url = f"/api/authors/{get_last_serial_from_fqid(self.author.id)}/entries/999999999999/comments/"
        payload = {"comment": "bad entry id :<"}
        res = self.client.post(bad_url, data=payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

    def test_comment_on_friends_only_entry_as_friend_succeeds(self):
        """
        Commenting on friends only entry as approved friend must succeed
        """
        friends_entry = Entry.objects.create(
            author=self.author,
            title="Friends-only Entry",
            content="Friends-only content",
            visibility=Entry.VIS_FRIENDS
        )

        friend_user = User.objects.create_user(username="buddy", password="123")
        friend_author = Author.objects.create(
            django_user=friend_user,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="Buddy",
            host="http://testserver/api/",
            web="http://testserver/authors/buddy"
        )

        # Make them mutual friends
        Follow.objects.create(follower=self.author, followee=friend_author, status=Follow.STATUS_APPROVED)
        Follow.objects.create(follower=friend_author, followee=self.author, status=Follow.STATUS_APPROVED)

        # Auth as the friend and try to comment
        self.client.force_authenticate(user=friend_user)
        url = f"/api/authors/{get_last_serial_from_fqid(self.author.id)}/entries/{get_last_serial_from_fqid(friends_entry.id)}/comments/"
        payload = {"comment": "bestie comment!"}
        res = self.client.post(url, data=payload, format="json")

        # Ensure comment succeeds
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data["comment"], "bestie comment!")
        self.assertEqual(Comment.objects.count(), 1)

    def test_comment_on_friends_only_entry_without_friendship_returns_403(self):
        """
        Commenting on friends only entry without friendship must return 403
        """
        friends_entry = Entry.objects.create(
            author=self.author,
            title="Friends-only Entry",
            content="Secret stuff",
            visibility=Entry.VIS_FRIENDS
        )

        # Create another user (non-friend)
        stranger_user = User.objects.create_user(username="stranger", password="123")
        Author.objects.create(  # just need the Author linked to the user
            django_user=stranger_user,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="Stranger",
            host="http://testserver/api/",
            web="http://testserver/authors/stranger"
        )

        self.client.force_authenticate(user=stranger_user)

        # Should be forbidden to comment since it's a friends only post
        url = f"/api/authors/{get_last_serial_from_fqid(self.author.id)}/entries/{get_last_serial_from_fqid(friends_entry.id)}/comments/"
        payload = {"comment": "trying to comment but not friends"}
        res = self.client.post(url, data=payload, format="json")

        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)
        self.assertIn("Only friends can comment", res.data["detail"])

    def test_comment_on_deleted_entry_returns_404(self):
        """
        Commenting on deleted entry must return 404
        """
        deleted_entry = Entry.objects.create(
            author=self.author,
            title="Deleted entry",
            content="Gone content",
            visibility=Entry.VIS_DELETED
        )

        self.client.force_authenticate(user=self.user)
        url = f"/api/authors/{get_last_serial_from_fqid(self.author.id)}/entries/{get_last_serial_from_fqid(deleted_entry.id)}/comments/"
        payload = {"comment": "should not be allowed"}

        res = self.client.post(url, data=payload, format="json")

        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)


class EntryCommentsByFQIDTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="tester", password="123")
        self.author = Author.objects.create(
            django_user=self.user,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="Tester",
            host="http://testserver/api/",
            web="http://testserver/authors/tester"
        )

        self.entry = Entry.objects.create(
            author=self.author,
            title="Test Entry",
            content="Some content",
            visibility=Entry.VIS_PUBLIC
        )

        self.comment = Comment.objects.create(
            author=self.author,
            entry=self.entry,
            comment="First comment"
        )

        self.url = f"/api/entries/{self.entry.id}/comments/"

    def test_get_comments_by_fqid_success(self):
        """
        Getting comments by fqid must return correct comments
        """
        res = self.client.get(self.url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["count"], 1)
        self.assertEqual(res.data["src"][0]["comment"], "First comment")

    def test_get_comments_by_fqid_not_found(self):
        """
        Getting comments from invalid fqid must return 404
        """
        res = self.client.get("/api/entries/http://fake/entry/comments/")
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)


class EntrySingleRemoteCommentTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="tester", password="123")
        self.author = Author.objects.create(
            django_user=self.user,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="Tester",
            host="http://testserver/api/",
            web="http://testserver/authors/tester"
        )

        self.entry = Entry.objects.create(
            author=self.author,
            title="Entry",
            content="Content",
            visibility=Entry.VIS_PUBLIC
        )

        self.comment = Comment.objects.create(
            author=self.author,
            entry=self.entry,
            comment="Hello world"
        )

        self.author_serial = get_last_serial_from_fqid(self.author.id)
        self.entry_serial = get_last_serial_from_fqid(self.entry.id)
        self.url = f"/api/authors/{self.author_serial}/entries/{self.entry_serial}/comment/{self.comment.id}/"

    def test_get_single_comment_local(self):
        """
        Getting single local comment must return 200
        """
        res = self.client.get(self.url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["comment"], "Hello world")

    def test_get_single_comment_entry_not_found(self):
        """
        Getting comment from nonexistent entry must return 404
        """
        bad_url = f"/api/authors/{self.author_serial}/entries/999/comment/{self.comment.id}/"
        res = self.client.get(bad_url)
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)


class AuthorCommentedListTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="tester", password="123")
        self.author = Author.objects.create(
            django_user=self.user,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="Tester",
            host="http://testserver/api/",
            web="http://testserver/authors/tester"
        )

        self.entry = Entry.objects.create(
            author=self.author,
            title="Some entry",
            content="stuff"
        )

        self.comment = Comment.objects.create(
            author=self.author,
            entry=self.entry,
            comment="Hi"
        )

        self.author_serial = get_last_serial_from_fqid(self.author.id)
        self.url = f"/api/authors/{self.author_serial}/commented/"

    def test_get_author_commented_list(self):
        """
        Getting list of author's comments must succeed
        """
        res = self.client.get(self.url)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["count"], 1)
        self.assertEqual(res.data["src"][0]["comment"], "Hi")

    def test_post_comment_as_author(self):
        """
        Posting comment as correct author must succeed
        """
        self.client.force_authenticate(self.user)
        payload = {
            "type": "comment",
            "comment": "new comment",
            "contentType": "text/plain",
            "entry": self.entry.id
        }

        res = self.client.post(self.url, payload, format="json")
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["comment"], "new comment")

    def test_post_comment_not_authenticated(self):
        """
        Posting comment without auth must return 401
        """
        payload = {
            "type": "comment",
            "comment": "noauth",
            "entry": self.entry.id
        }
        res = self.client.post(self.url, payload, format="json")
        self.assertEqual(res.status_code, 401)

    def test_post_comment_wrong_author(self):
        """
        Posting comment as wrong author must return 403
        """
        another_user = User.objects.create_user(username="bob", password="123")
        self.client.force_authenticate(another_user)

        payload = {
            "type": "comment",
            "comment": "invalid",
            "entry": self.entry.id
        }

        res = self.client.post(self.url, payload, format="json")
        self.assertEqual(res.status_code, 403)


class AuthorSingleCommentTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="tester", password="123")
        self.author = Author.objects.create(
            django_user=self.user,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="Tester",
            host="http://testserver/api/",
            web="http://testserver/authors/tester"
        )

        self.entry = Entry.objects.create(
            author=self.author,
            title="Entry",
            content="content"
        )

        self.comment = Comment.objects.create(
            author=self.author,
            entry=self.entry,
            comment="abc"
        )

        self.author_serial = get_last_serial_from_fqid(self.author.id)
        self.comment_serial = get_last_serial_from_fqid(self.comment.id)
        self.url = f"/api/authors/{self.author_serial}/commented/{self.comment_serial}/"

    def test_get_single_comment(self):
        """
        Getting single comment must return 200
        """
        res = self.client.get(self.url)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["comment"], "abc")

    def test_get_missing_comment(self):
        """
        Getting missing comment must return 404
        """
        url = f"/api/authors/{self.author_serial}/commented/999999/"
        res = self.client.get(url)
        self.assertEqual(res.status_code, 404)


class CommentPaginationTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="pagetester", password="123")
        self.author = Author.objects.create(
            django_user=self.user,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="PageTester",
            host="http://testserver/api/",
            web="http://testserver/authors/pagetester"
        )

        self.entry = Entry.objects.create(
            author=self.author,
            title="Pagination Post",
            content="Testing pagination",
            visibility=Entry.VIS_PUBLIC
        )

        self.author_serial = get_last_serial_from_fqid(self.author.id)
        self.entry_serial = get_last_serial_from_fqid(self.entry.id)
        self.url = f"/api/authors/{self.author_serial}/entries/{self.entry_serial}/comments/"

        self.client.force_authenticate(user=self.user)

        for i in range(12):
            Comment.objects.create(
                author=self.author,
                entry=self.entry,
                comment=f"Comment #{i}"
            )

    def test_pagination_first_page(self):
        """
        Pagination page 1 must return first batch of comments
        """
        res = self.client.get(self.url + "?page=1")
        self.assertEqual(res.status_code, 200)
        self.assertIn("src", res.data)
        self.assertIn("page_number", res.data)
        self.assertIn("size", res.data)
        self.assertIn("count", res.data)
        self.assertEqual(res.data["page_number"], 1)
        self.assertEqual(res.data["count"], 12)
        self.assertEqual(len(res.data["src"]), res.data["size"])
        self.assertEqual(res.data["src"][0]["comment"], "Comment #11")

    def test_pagination_second_page(self):
        """
        Pagination page 2 must return next batch of comments
        """
        res = self.client.get(self.url + "?page=2")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["page_number"], 2)
        self.assertEqual(len(res.data["src"]), res.data["size"])
        self.assertEqual(res.data["src"][0]["comment"], "Comment #6")

    def test_pagination_last_partial_page(self):
        """
        Pagination page 3 must return final partial set of comments
        """
        res = self.client.get(self.url + "?page=3")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["page_number"], 3)
        self.assertEqual(len(res.data["src"]), 2)
        self.assertEqual(res.data["src"][0]["comment"], "Comment #1")

    def test_page_out_of_range_returns_empty_list(self):
        """
        Pagination past last page must return empty src
        """
        res = self.client.get(self.url + "?page=999")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.data["src"]), 0)

    def test_default_page_if_no_page_param(self):
        """
        Pagination without page param must default to page 1
        """
        res = self.client.get(self.url)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["page_number"], 1)
        self.assertEqual(len(res.data["src"]), res.data["size"])
