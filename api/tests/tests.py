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

# ======== Entry Creation and Listing Tests ========
class EntryCreateTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="Greg", password="123")
        self.author = Author.objects.create(
            django_user=self.user,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="Greg",
            github="https://github.com/greg",
            profileImage=None,
            host="http://testserver/api/",
            web="http://testserver/authors/greg"
        )
        author_serial = get_last_serial_from_fqid(self.author.id)
        self.url = f"/api/authors/{author_serial}/entries/"

        self.user_a1 = User.objects.create_user(username="Steph", password="123")
        self.a1 = Author.objects.create(
            django_user=self.user_a1,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="Steph",
            github=None,
            profileImage=None,
            host="http://testserver/api/",
            web="http://testserver/authors/steph"
        )
        self.user_a2 = User.objects.create_user(username="Tommy", password="123")
        self.a2 = Author.objects.create(
            django_user=self.user_a2,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="Tommy",
            github=None,
            profileImage=None,
            host="http://testserver/api/",
            web="http://testserver/authors/tommy"
        )
        a1_serial = get_last_serial_from_fqid(self.a1.id)
        a2_serial = get_last_serial_from_fqid(self.a2.id)

        self.url_a1 = f"/api/authors/{a1_serial}/entries/"
        self.url_a2 = f"/api/authors/{a2_serial}/entries/"
        self.client.force_authenticate(user=self.user_a1)

    def test_create_markdown_entry(self):
        self.client.force_authenticate(user=self.user)
        payload = {
            "title": "Hello",
            "contentType": "text/markdown",
            "content": "# Hi there",
            "visibility": "PUBLIC"
        }
        res = self.client.post(self.url, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertIn('url', res.data)
        self.assertEqual(res.data['contentType'], 'text/markdown')
        self.assertEqual(res.data['visibility'], 'PUBLIC')
        self.assertTrue(Entry.objects.filter(id=res.data['id']).exists())

    def test_reject_unsupported_contentType(self):
        self.client.force_authenticate(user=self.user)
        payload = {
            "title": "Bad",
            "contentType": "video/mp4",
            "content": "???",
            "visibility": "PUBLIC"
        }
        res = self.client.post(self.url, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_create_image_requires_content(self):
        self.client.force_authenticate(user=self.user)
        payload = {
            "title": "Image",
            "contentType": "image/png;base64",
            "content": "",
            "visibility": "UNLISTED"
        }
        res = self.client.post(self.url, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_create_plain_text_defaults_contentType(self):
        # omit contentType -> should default to text/plain (model default)
        payload = {
            "title": "Plain",
            "content": "hello world",
            "visibility": "PUBLIC"
        }
        res = self.client.post(self.url_a1, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data['contentType'], 'text/plain')

    def test_create_jpeg_image_ok(self):
        self.client.force_authenticate(user=self.user_a1)
        # tiny fake base64 string is fine; we only validate non-empty for images
        payload = {
            "title": "JPEG",
            "contentType": "image/jpeg;base64",
            "content": "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=",  # minimal-ish base64 - source https://gist.github.com/ondrek/7413434, Accessed November 2, 2025. 
            "visibility": "UNLISTED"
        }
        res = self.client.post(self.url_a1, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data['contentType'], 'image/jpeg;base64')

    def test_reject_gif_image_type(self):
        payload = {
            "title": "GIF",
            "contentType": "image/gif;base64",
            "content": "R0lGODdhAQABAIAAAP///////ywAAAAAAQABAAACAkQBADs=",
            "visibility": "PUBLIC"
        }
        res = self.client.post(self.url_a1, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_invalid_visibility_rejected(self):
        payload = {
            "title": "Oops",
            "contentType": "text/plain",
            "content": "nope",
            "visibility": "PRIVATE"  # not in model choices
        }
        res = self.client.post(self.url_a1, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_location_header_and_url_shape(self):
        payload = {
            "title": "Shape",
            "contentType": "text/markdown",
            "content": "## shape test",
            "visibility": "PUBLIC"
        }
        res = self.client.post(self.url_a1, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        # Location header should point to the entry FQID
        self.assertIn('Location', res.headers)
        self.assertTrue(res.headers['Location'].endswith(
            f"/api/authors/{get_last_serial_from_fqid(self.a1.id)}/entries/{get_last_serial_from_fqid(res.data['id'])}"))
        # URL field should match same pattern
        self.assertTrue(res.data['url'].endswith(
            f"/api/authors/{get_last_serial_from_fqid(self.a1.id)}/entries/{get_last_serial_from_fqid(res.data['id'])}"))

    def test_list_returns_only_that_authors_entries(self):
        # create two for a1, one for a2
        for t in ("one", "two"):
            self.client.post(self.url_a1, data={
                "title": t, "contentType": "text/plain", "content": t, "visibility": "PUBLIC"
            }, format='json')

        self.client.force_authenticate(user=self.user_a2)
        self.client.post(self.url_a2, data={
            "title": "third", "contentType": "text/plain", "content": "3", "visibility": "PUBLIC"
        }, format='json')

        list_a1 = self.client.get(self.url_a1)
        list_a2 = self.client.get(self.url_a2)
        self.assertEqual(len(list_a1.data["src"]), 2)
        self.assertEqual(len(list_a2.data["src"]), 1)
        # sanity: all belong to the right author (by URL suffix)
        for item in list_a1.data["src"]:
            a1_serial = get_last_serial_from_fqid(self.a1.id)
            self.assertIn(f"/api/authors/{a1_serial}/entries/", item['url'])

    def test_list_is_reverse_chronological(self):
        # Create three entries in order; expect newest first
        self.client.post(self.url_a1, data={
            "title": "first", "contentType": "text/plain", "content": "1", "visibility": "PUBLIC"
        }, format='json')
        self.client.post(self.url_a1, data={
            "title": "second", "contentType": "text/plain", "content": "2", "visibility": "PUBLIC"
        }, format='json')
        self.client.post(self.url_a1, data={
            "title": "third", "contentType": "text/plain", "content": "3", "visibility": "PUBLIC"
        }, format='json')

        res = self.client.get(self.url_a1)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        titles = [e['title'] for e in res.data["src"]]
        self.assertEqual(titles, ["third", "second", "first"])

    def test_create_markdown_entry_with_image_link(self):
        """Tests successful creation of a Markdown entry that includes an external image link."""
        self.client.force_authenticate(user=self.user)
        
        # Standard Markdown image link syntax
        markdown_content = "Here is an illustration: ![A nice sunset](https://example.com/sunset.jpg)"
        
        payload = {
            "title": "Illustrated Post",
            "contentType": "text/markdown",
            "content": markdown_content,
            "visibility": "PUBLIC"
        }
        
        res = self.client.post(self.url, data=payload, format='json')
        
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        
        self.assertEqual(res.data['content'], markdown_content)
        
        entry = Entry.objects.get(id=res.data['id'])
        self.assertIn("![A nice sunset]", entry.content)
        self.assertEqual(entry.contentType, 'text/markdown')

# ======== End of Entry Creation and Listing Tests ========

# ======== Entry Detail (Get/Put) Tests ========
class EntryEditTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="Lara", password="123")
        self.author = Author.objects.create(
            django_user=self.user,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="Lara",
            github="https://github.com/lara",
            profileImage=None,
            host="http://testserver/api/",
            web="http://testserver/authors/lara"
        )
        self.url_list = f"/api/authors/{get_last_serial_from_fqid(self.author.id)}/entries/"
        self.client.force_authenticate(user=self.user)
        # create an entry to edit
        res = self.client.post(self.url_list, data={
            "title": "Typo Tiem",
            "contentType": "text/plain",
            "content": "The fisrt paragraph.",
            "visibility": "PUBLIC"
        }, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.entry = Entry.objects.get(id=res.data['id'])
        author_serial = get_last_serial_from_fqid(self.author.id)
        entry_serial = get_last_serial_from_fqid(self.entry.id)
        self.url_detail = f"/api/authors/{author_serial}/entries/{entry_serial}/"

    def test_get_single_entry(self):
        res = self.client.get(self.url_detail)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['id'], self.entry.id)
        self.assertIn('url', res.data)

    def test_put_updates_title_and_content(self):
        payload = {
            "title": "Typo Time",               
            "content": "The first paragraph.",   
        }
        res = self.client.put(self.url_detail, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['title'], "Typo Time")
        self.assertEqual(res.data['content'], "The first paragraph.")

    def test_put_rejects_bad_contentType(self):
        payload = {
            "contentType": "video/mp4"
        }
        res = self.client.put(self.url_detail, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_put_image_requires_content_if_switching_to_image(self):
        payload = {
            "contentType": "image/png;base64"
            # no content
        }
        res = self.client.put(self.url_detail, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_404_wrong_author_or_entry(self):
        # wrong author id
        res = self.client.get(f"/api/authors/9999/entries/{get_last_serial_from_fqid(self.entry.id)}/")
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)
        # wrong entry id (new UUID)
        import uuid
        res = self.client.get(f"/api/authors/{get_last_serial_from_fqid(self.author.id)}/entries/{uuid.uuid4()}/")
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

    def test_put_image_requires_content_if_switching_to_image_v2(self):
        # Current entry is text/plain.
        payload = {
            "contentType": "image/png;base64",
            "content": ""  # Missing content
        }
        res = self.client.put(self.url_detail, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
    
    def test_put_switch_image_to_text(self):
        image_res = self.client.post(self.url_list, data={
            "title": "Old Image",
            "contentType": "image/jpeg;base64",
            "content": "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=",
            "visibility": "PUBLIC"
        }, format='json')
        image_serial = get_last_serial_from_fqid(image_res.data['id'])
        image_url = f"{self.url_list}{image_serial}/"
        
        # Update it to text/markdown
        payload = {
            "contentType": "text/markdown",
            "content": "# New Text Content"
        }
        res = self.client.put(image_url, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['contentType'], 'text/markdown')
        self.assertEqual(res.data['content'], '# New Text Content')
# ======== End of Entry Detail (Get/Put) Tests ========

# ======== Markdown/Plaintext Content Type Tests ========
class EntryTextMarkdownTests(APITestCase):
    def setUp(self):
        # fresh DB row per test
        self.user = User.objects.create_user(username="Lara", password="123")
        self.author = Author.objects.create(
            django_user=self.user,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="Lara",
            github=None,
            profileImage=None,
            host="http://testserver/api/",
            web="http://testserver/authors/lara"
        )
        author_serial = get_last_serial_from_fqid(self.author.id)
        self.url = f"/api/authors/{author_serial}/entries/"
        self.client.force_authenticate(user=self.user)

    def test_create_plain_text(self):
        payload = {
            "title": "Plain",
            "contentType": "text/plain",
            "content": "Just text.\nNew line.",
            "visibility": "PUBLIC"
        }
        res = self.client.post(self.url, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data['contentType'], 'text/plain')
        self.assertEqual(res.data['content'], "Just text.\nNew line.")

    def test_create_markdown(self):
        payload = {
            "title": "MD",
            "contentType": "text/markdown",
            "content": "# Heading\n**bold**",
            "visibility": "PUBLIC"
        }
        res = self.client.post(self.url, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data['contentType'], 'text/markdown')

    def test_edit_switch_plain_to_markdown(self):
        # create plain
        create = self.client.post(self.url, data={
            "title": "t",
            "contentType": "text/plain",
            "content": "hello",
            "visibility": "PUBLIC"
        }, format='json')
        eid_serial = get_last_serial_from_fqid(create.data['id'])
        # update to markdown (allowed)
        upd = self.client.put(f"{self.url}{eid_serial}/", data={
            "contentType": "text/markdown",
            "content": "**hi**"
        }, format='json')
        self.assertEqual(upd.status_code, status.HTTP_200_OK)
        self.assertEqual(upd.data['contentType'], 'text/markdown')
        self.assertEqual(upd.data['content'], '**hi**')

# ======== End of Markdown/Plaintext Content Type Tests ========

# ======== Entry Deletion (Soft-Delete) Tests ========
class EntryDeleteTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="Steph", password="123")
        self.author = Author.objects.create(
            django_user=self.user,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="Steph",
            host="http://testserver/api/",
            web="http://testserver/authors/steph",
        )
        self.url_list = f"/api/authors/{get_last_serial_from_fqid(self.author.id)}/entries/"
        self.client.force_authenticate(user=self.user)

        # Create a normal (non-deleted) entry
        res = self.client.post(self.url_list, data={
            "title":"To delete",
            "contentType":"text/plain",
            "content":"bye",
            "visibility":"PUBLIC",
        }, format='json')
        self.entry_id = res.data['id']
        entry_serial = get_last_serial_from_fqid(self.entry_id)  # Extract serial
        self.url_detail = f"{self.url_list}{entry_serial}/"

    def test_delete_marks_deleted_and_hides_from_detail(self):
        # Delete
        res = self.client.delete(self.url_detail)
        self.assertEqual(res.status_code, status.HTTP_204_NO_CONTENT)

        # Detail GET should 404 now
        res = self.client.get(self.url_detail)
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

    def test_deleted_excluded_from_list(self):
        # Delete first
        self.client.delete(self.url_detail)

        # List should not include deleted
        res = self.client.get(self.url_list)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        ids = [e['id'] for e in res.data["src"]]
        self.assertNotIn(self.entry_id, ids)

    def test_delete_is_idempotent(self):
        # First delete
        self.assertEqual(self.client.delete(self.url_detail).status_code, status.HTTP_204_NO_CONTENT)
        # Second delete still 204
        self.assertEqual(self.client.delete(self.url_detail).status_code, status.HTTP_204_NO_CONTENT)

    def test_put_on_deleted_returns_conflict(self):
        # Soft-delete it
        self.client.delete(self.url_detail)

        # Try to edit a deleted entry
        res = self.client.put(self.url_detail, data={"title": "Nope"}, format='json')
        self.assertEqual(res.status_code, status.HTTP_409_CONFLICT)

# ======== End of Entry Deletion (Soft-Delete) Tests ========

# ======== Author Profile Tests ========
class AuthorProfileTests(APITestCase):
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
        self.user2 = User.objects.create_user(username="author_2_displayName", password="123")
        self.author2 = Author.objects.create(
            django_user=self.user2,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="author_2_displayName",
            github=None,
            profileImage=None,
            host="http://testserver/api/",
            web="http://testserver/authors/author_2_displayName"
        )
        self.client.force_authenticate(user=self.user1)

    def test_can_get_author_profile(self):
        url = f"/api/authors/{get_last_serial_from_fqid(self.author1.id)}/"
        res = self.client.get(url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['displayName'], "author_1_displayName")
        self.assertIn('github', res.data)

    def test_author_has_type_field(self):
        url = f"/api/authors/{get_last_serial_from_fqid(self.author1.id)}/"
        res = self.client.get(url)
        self.assertEqual(res.data['type'], 'author')

    def test_update_author_displayName(self):
        url = f"/api/authors/{get_last_serial_from_fqid(self.author1.id)}/"
        payload = {"displayName": "author_1_new_displayName"}
        res = self.client.put(url, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['displayName'], "author_1_new_displayName")
        # double check it saved in db
        self.author1.refresh_from_db()
        self.assertEqual(self.author1.displayName, "author_1_new_displayName")

    def test_update_github_url(self):
        self.client.force_authenticate(user=self.user2)
        url = f"/api/authors/{get_last_serial_from_fqid(self.author2.id)}/"
        payload = {"github": "https://github.com/author_2_new_github"}
        res = self.client.put(url, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['github'], "https://github.com/author_2_new_github")

    def test_cant_update_readonly_fields(self):
        # host and web should be readonly
        url = f"/api/authors/{get_last_serial_from_fqid(self.author1.id)}/"
        old_host = self.author1.host
        payload = {"host": "http://thisisbad.com/"}
        self.client.put(url, data=payload, format='json')
        self.author1.refresh_from_db()
        self.assertEqual(self.author1.host, old_host)

    def test_profileImage_can_be_updated(self):
        self.client.force_authenticate(user=self.user2)
        url = f"/api/authors/{get_last_serial_from_fqid(self.author2.id)}/"
        payload = {"profileImage": "https://test.com/test_profile_pic.png"}
        res = self.client.put(url, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['profileImage'], "https://test.com/test_profile_pic.png")

    def test_profile_description_can_be_updated(self):
        url = f"/api/authors/{get_last_serial_from_fqid(self.author1.id)}/"
        payload = {"profile_description": "This is my new bio! I loveeee 404... so much!...."}
        res = self.client.put(url, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['profile_description'], "This is my new bio! I loveeee 404... so much!....")
        self.author1.refresh_from_db()
        self.assertEqual(self.author1.profile_description, "This is my new bio! I loveeee 404... so much!....")

    def test_404_for_nonexistent_author(self):
        url = "/api/authors/12324342343546/"
        res = self.client.get(url)
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

# ======== End of Author Profile Tests ========


# ======== Author Identity Consistent Tests ========
class AuthorIdentityConsistentTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="author_displayName", password="123")
        self.author = Author.objects.create(
            django_user=self.user,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="author_displayName",
            github="https://github.com/author_github",
            profileImage="https://test_profile_pic.jpg",
            host="http://testserver/api/",
            web="http://testserver/authors/author_displayName"
        )
        self.client.force_authenticate(user=self.user)

    def test_authorId_consistent_after_update(self):
        orig_id = self.author.id
        self.author.displayName = "New disp name"
        self.author.save()
        self.author.refresh_from_db()

        new_id = self.author.id
        self.assertEqual(orig_id, new_id)

        # the web id shouldnt change either
        serial = get_last_serial_from_fqid(str(orig_id))
        self.assertIn(serial, self.author.web)

    def test_web_url_publically_accessible(self):
        """
        Tests 
        """
        self.client.force_authenticate(user=None)

        author_serial = get_last_serial_from_fqid(self.author.id)
        res = self.client.get(f"/authors/{author_serial}/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)

# ======== End of Author Identity Consistent Tests ========

# ======== Author List Tests ========
class AuthorListTests(APITestCase):
    def test_list_all_authors(self):
        # should return all authors that exist
        Author.objects.create(
            displayName="author_displayName",
            host="http://testserver/api/",
            web="http://testserver/authors/author_displayName"
        )
        Author.objects.create(
            displayName="author_displayName_2",
            host="http://testserver/api/",
            web="http://testserver/authors/author_displayName_2"
        )
        
        res = self.client.get("/api/authors/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res.data['authors']), 2)

    def test_author_list_has_correct_fields(self):
        Author.objects.create(
            displayName="author_displayName",
            github="https://github.com/author_displayName",
            host="http://testserver/api/",
            web="http://testserver/authors/author_displayName"
        )
        
        res = self.client.get("/api/authors/")
        author = res.data['authors'][0]
        self.assertIn('displayName', author)
        self.assertIn('github', author)
        self.assertIn('type', author)
        self.assertEqual(author['type'], 'author')

# ======== End of Author List Tests ========

# ======== Stream API Tests ========
class StreamViewTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="streamuser", password="123")
        self.author = Author.objects.create(
            django_user=self.user,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="StreamAuthor",
            host="http://testserver/api/",
            web="http://testserver/authors/streamauthor"
        )
        self.client.force_authenticate(user=self.user)

        # only testing public entries for now
        self.public_entry = Entry.objects.create(
            author=self.author,
            title="Public Entry",
            content="This should appear on stream",
            visibility=Entry.VIS_PUBLIC
        )
        self.url = "/api/stream/"
        self.entry_url = f"/api/authors/{get_last_serial_from_fqid(self.author.id)}/entries/{get_last_serial_from_fqid(self.public_entry.id)}/"

    def test_get_stream_returns_public_entries(self):
        # should return a list of public entries.
        res = self.client.get(self.url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['type'], 'stream')
        items = res.data['items']
        self.assertTrue(len(items) >= 1)
        self.assertEqual(items[0]['title'], "Public Entry")
    
    def test_stream_order_is_reverse_chronological(self):
        # newest public entries should appear first in the stream.
        Entry.objects.create(
            author=self.author,
            title="Newest Public",
            content="Latest one",
            visibility=Entry.VIS_PUBLIC
        )
        res = self.client.get(self.url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        titles = [item['title'] for item in res.data['items']]
        self.assertEqual(titles, ["Newest Public", "Public Entry"])

    def test_author_can_browse_all_public_entries(self):
        # this is an author that has a public post and isnt the curr author (self.author)
        other_author = Author.objects.create(
            displayName="other_author_for_test",
            host="http://testserver/api/",
            web="http://testserver/authors/other_author_for_test"
        )
        other_entry = Entry.objects.create(
            author=other_author,
            title="other_author_for_tests Public Post",
            content="This is from other_author_for_tests public post",
            visibility=Entry.VIS_PUBLIC
        )
        
        api_stream_res = self.client.get(self.url) 
        self.assertEqual(api_stream_res.status_code, status.HTTP_200_OK)
        
        entry_ids = [item['id'] for item in api_stream_res.data['items']]
        self.assertIn(str(self.public_entry.id), entry_ids)
        self.assertIn(str(other_entry.id), entry_ids)
        
        titles = [item['title'] for item in api_stream_res.data['items']]
        self.assertIn("Public Entry", titles)  
        self.assertIn("other_author_for_tests Public Post", titles)

    def test_stream_updates_after_editing_content(self):
        # After editing an entry’s content, the stream should show the new content.
        payload = {"content": "Updated content"}
        res = self.client.put(self.entry_url, data=payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["content"], "Updated content")

        stream_res = self.client.get(self.url)
        self.assertEqual(stream_res.status_code, status.HTTP_200_OK)
        stream_items = stream_res.data["items"]

        matching = [item for item in stream_items if item["id"].endswith(str(self.public_entry.id))]
        self.assertTrue(matching)
        self.assertEqual(matching[0]["content"], "Updated content")

    def test_stream_updates_after_editing_title(self):
        # After editing an entry’s title, the stream should show the new title.
        payload = {"title": "Updated Title"}
        res = self.client.put(self.entry_url, data=payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["title"], "Updated Title")

        stream_res = self.client.get(self.url)
        self.assertEqual(stream_res.status_code, status.HTTP_200_OK)
        stream_items = stream_res.data["items"]

        matching = [item for item in stream_items if item["id"].endswith(str(self.public_entry.id))]
        self.assertTrue(matching)
        self.assertEqual(matching[0]["title"], "Updated Title")

    def test_entry_timestamp_updates_after_edit(self):
        # Ensure updated_at timestamp changes after editing.
        old_updated_at = self.public_entry.updated_at
        payload = {"content": "Timestamp check"}
        res = self.client.put(self.entry_url, data=payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        self.public_entry.refresh_from_db()
        new_updated_at = self.public_entry.updated_at
        self.assertGreater(new_updated_at, old_updated_at)

# ======== End of Stream API Tests ========

# ======== Entry Like API Tests ========
class EntryLikeTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="liker", password="123")
        self.author = Author.objects.create(
            django_user=self.user,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="Liker",
            host="http://testserver/api/",
            web="http://testserver/authors/liker"
        )
        self.entry = Entry.objects.create(
            author=self.author,
            title="Likeable Entry",
            content="Entry content",
            visibility=Entry.VIS_PUBLIC
        )

        author_serial = get_last_serial_from_fqid(self.author.id)
        entry_serial = get_last_serial_from_fqid(self.entry.id) 
        self.url = f"/api/authors/{author_serial}/entries/{entry_serial}/likes"
        self.client.force_authenticate(user=self.user)

    def test_post_like_success(self):
        res = self.client.post(self.url)
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Like.objects.count(), 1)
        self.assertEqual(res.data['type'], "like")

    def test_prevent_duplicate_like(self):
        Like.objects.create(author=self.author, entry=self.entry)

        # second POST should fail with 400
        res = self.client.post(self.url)
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("Already liked", res.data['detail'])

    def test_get_likes_for_entry(self):
        Like.objects.create(author=self.author, entry=self.entry)
        res = self.client.get(self.url)
        
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        
        # Check for pagination structure keys
        self.assertIn("src", res.data)
        self.assertIn("count", res.data)
        self.assertIn("size", res.data)
        self.assertIn("page_number", res.data)

        # Verify default values (assuming default size is 50 from your view)
        self.assertEqual(res.data["count"], 1)
        self.assertEqual(res.data["page_number"], 1)
        self.assertEqual(len(res.data["src"]), 1)
        self.assertEqual(res.data["src"][0]['type'], "like")

    def test_delete_like_success(self):
        # succesful deletion of existing like
        Like.objects.create(author=self.author, entry=self.entry)
        res = self.client.delete(self.url)
        self.assertEqual(res.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(Like.objects.count(), 0)

    def test_delete_like_not_found(self):
        # should return 404 if no like exists
        res = self.client.delete(self.url)
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)
        self.assertIn("Like not found", res.data["detail"])

# ======== End of Entry Like API Tests ========

# ======== Comment Like API Tests ========
class CommentLikeTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="CommentLiker", password="123")
        self.author = Author.objects.create(
            django_user=self.user,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="CommentLiker",
            host="http://testserver/api/",
            web="http://testserver/authors/commentliker"
        )
        self.entry = Entry.objects.create(
            author=self.author,
            title="Comment Like Test Entry",
            content="Entry content",
            visibility=Entry.VIS_PUBLIC
        )
        self.comment = Comment.objects.create(
            author=self.author,
            entry=self.entry,
            comment="This is a comment"
        )

        author_serial = get_last_serial_from_fqid(self.author.id)
        entry_serial = get_last_serial_from_fqid(self.entry.id) 
        comment_serial = get_last_serial_from_fqid(self.comment.id) 
        self.url = f"/api/authors/{author_serial}/comments/{comment_serial}/likes"
        self.client.force_authenticate(user=self.user)

    def test_post_comment_like_success(self):
        # POST should successfully like the comment
        res = self.client.post(self.url)
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(CommentLike.objects.count(), 1)
        self.assertEqual(res.data['type'], "like")

    def test_prevent_duplicate_comment_like(self):
        # same user liking same comment again should raise 400
        CommentLike.objects.create(author=self.author, comment=self.comment)
        res = self.client.post(self.url)
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("Already liked", res.data['detail'])

    def test_get_likes_for_comment(self):
        CommentLike.objects.create(author=self.author, comment=self.comment)
        res = self.client.get(self.url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res.data["src"]), 1)
        self.assertEqual(res.data["src"][0]['type'], "like")

    def test_delete_comment_like_success(self):
        # successful deletion of existing comment like
        CommentLike.objects.create(author=self.author, comment=self.comment)
        res = self.client.delete(self.url)
        self.assertEqual(res.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(CommentLike.objects.count(), 0)

    def test_delete_comment_like_not_found(self):
        # should return 404 if comment like does not exist
        res = self.client.delete(self.url)
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)
        self.assertIn("Like not found", res.data["detail"])

# ======== End of Comment Like API Tests ========

class CommentLikePaginationTests(APITestCase):
    def setUp(self):
        # 1. Create the main author/user (Owner of the post)
        self.user = User.objects.create_user(username="PostOwner", password="123")
        self.author = Author.objects.create(
            host="http://testserver/api/",
            displayName="Post Owner",
            id="http://testserver/api/authors/postowner" 
        )
        
        # 2. Create Entry and Comment
        self.entry = Entry.objects.create(
            author=self.author,
            title="Pagination Test Entry",
            content="Content",
            visibility=Entry.VIS_PUBLIC
        )
        self.comment = Comment.objects.create(
            author=self.author,
            entry=self.entry,
            comment="Comment to be liked"
        )

        # 3. Construct URL
        author_serial = get_last_serial_from_fqid(self.author.id)
        comment_serial = get_last_serial_from_fqid(self.comment.id) 
        self.url = f"/api/authors/{author_serial}/comments/{comment_serial}/likes"
        
        self.client.force_authenticate(user=self.user)

    def create_bulk_likes(self, count):
        """Helper to create 'count' amount of likes from unique authors"""
        for i in range(count):
            # Create unique user/author for each like
            tmp_user = User.objects.create_user(username=f"liker_{i}", password="password")
            tmp_author = Author.objects.create(
                host="http://testserver/api/",
                displayName=f"Liker {i}",
                id=f"http://testserver/api/authors/liker_{i}"
            )
            CommentLike.objects.create(author=tmp_author, comment=self.comment)

    def test_get_comment_likes_pagination_default(self):
        """Test that without params, we get the default page size (assuming 50 in views)"""
        # Create 55 likes
        self.create_bulk_likes(55)

        res = self.client.get(self.url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        
        # Default page size is usually 50
        self.assertEqual(len(res.data['src']), 50) 
        # Total count should still say 55
        self.assertEqual(res.data['count'], 55)

    def test_get_comment_likes_custom_page_size(self):
        """Test requesting a specific page size"""
        self.create_bulk_likes(10)

        # Request size=4
        res = self.client.get(f"{self.url}?size=4")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res.data['src']), 4)
        self.assertEqual(res.data['size'], 4)

    def test_get_comment_likes_second_page(self):
        """Test pagination logic (getting the second page)"""
        self.create_bulk_likes(15)

        # Request Page 1 (size 10)
        res_p1 = self.client.get(f"{self.url}?page=1&size=10")
        self.assertEqual(len(res_p1.data['src']), 10)

        # Request Page 2 (size 10) -> Should have 5 remaining
        res_p2 = self.client.get(f"{self.url}?page=2&size=10")
        self.assertEqual(len(res_p2.data['src']), 5)
        
        # Verify page number in response
        self.assertEqual(res_p2.data['page_number'], 2)
        
# ======== Visibility API Tests ========
class VisibilityTests(APITestCase):
    def setUp(self):
        # test authors
        self.authorUser = User.objects.create_user(username="Alice", password="123")
        self.author = Author.objects.create(
            django_user=self.authorUser,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="Alice",
            host="http://testserver/api/",
            web="http://testserver/authors/alice"
        )
        self.friendUser = User.objects.create_user(username="Bob", password="123")
        self.friend = Author.objects.create(
            django_user=self.friendUser,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="Bob",
            host="http://testserver/api/",
            web="http://testserver/authors/bob"
        )
        self.followerUser = User.objects.create_user(username="Clyde", password="123")
        self.follower = Author.objects.create(
            django_user=self.followerUser,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="Clyde",
            host="http://testserver/api/",
            web="http://testserver/authors/clyde"
        )
        self.otherUser = User.objects.create_user(username="Eve", password="123")
        self.other = Author.objects.create(
            django_user=self.otherUser,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="Eve",
            host="http://testserver/api/",
            web="http://testserver/authors/eve"
        )

        # mock entries for Alice
        self.public = Entry.objects.create(
            author=self.author, title="Pub", content="public", visibility=Entry.VIS_PUBLIC
        )
        self.friends_only = Entry.objects.create(
            author=self.author, title="Friends", content="friends only", visibility=Entry.VIS_FRIENDS
        )
        self.unlisted = Entry.objects.create(
            author=self.author, title="Unlisted", content="unlisted", visibility=Entry.VIS_UNLISTED
        )
        self.deleted = Entry.objects.create(
            author=self.author, title="Deleted", content="deleted", visibility=Entry.VIS_DELETED
        )

        self.url_list = f"/api/authors/{get_last_serial_from_fqid(self.author.id)}/entries/"
        self.stream_url = "/api/stream/"

        # make mutual follow between Alice and Bob (approved)
        Follow.objects.create(follower=self.friend, followee=self.author, status=Follow.STATUS_APPROVED)
        Follow.objects.create(follower=self.author, followee=self.friend, status=Follow.STATUS_APPROVED)
        Follow.objects.create(follower=self.follower, followee=self.author, status=Follow.STATUS_APPROVED)
        self.client.force_authenticate(user=self.authorUser)

    def test_author_owner_sees_all_non_deleted_on_author_list(self):
        # owner should see public, friends-only and unlisted
        res = self.client.get(self.url_list) 
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        vis = {e['visibility'] for e in res.data["src"]}
        self.assertIn(Entry.VIS_PUBLIC, vis)
        self.assertIn(Entry.VIS_FRIENDS, vis)
        self.assertIn(Entry.VIS_UNLISTED, vis)

    def test_anonymous_sees_only_public_on_author_list(self):
        self.client.force_authenticate(user=None)

        res = self.client.get(self.url_list)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        vis = {e['visibility'] for e in res.data["src"]}
        self.assertIn(Entry.VIS_PUBLIC, vis)
        self.assertNotIn(Entry.VIS_FRIENDS, vis)
        self.assertNotIn(Entry.VIS_UNLISTED, vis)
        self.assertNotIn(Entry.VIS_DELETED, vis)

    def test_mutual_friend_sees_friends_and_unlisted_on_stream(self):
        self.client.force_authenticate(user=self.friendUser)

        # Bob is mutual friend -> should see Alice's FRIENDS and UNLISTED in stream
        res = self.client.get(self.stream_url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        vis = {item['visibility'] for item in res.data['items']}
        self.assertIn(Entry.VIS_PUBLIC, vis)
        self.assertIn(Entry.VIS_FRIENDS, vis)
        self.assertIn(Entry.VIS_UNLISTED, vis)
        self.assertNotIn(Entry.VIS_DELETED, vis)

    def test_follower_can_see_public_and_unlisted_on_stream(self):
        # Follower Clyde should only see public and unlisted
        self.client.force_authenticate(user=self.followerUser)
        res = self.client.get(self.stream_url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        vis = {item['visibility'] for item in res.data['items']}
        self.assertIn(Entry.VIS_PUBLIC, vis)
        self.assertIn(Entry.VIS_UNLISTED, vis)
        self.assertNotIn(Entry.VIS_FRIENDS, vis)
        self.assertNotIn(Entry.VIS_DELETED, vis)

    def test_non_friend_cannot_see_friends_or_unlisted_on_stream(self):
        # Eve is neither friend nor owner -> should only see public
        self.client.force_authenticate(user=self.otherUser)
        res = self.client.get(self.stream_url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        vis = {item['visibility'] for item in res.data['items']}
        self.assertIn(Entry.VIS_PUBLIC, vis)
        self.assertNotIn(Entry.VIS_FRIENDS, vis)
        self.assertNotIn(Entry.VIS_UNLISTED, vis)
    
    def test_non_friend_can_see_public_and_unlisted_from_link(self):
        self.client.force_authenticate(user=self.otherUser)

        unlisted_entry_serial = get_last_serial_from_fqid(self.unlisted.id)
        unlisted_url = f"{self.url_list}{unlisted_entry_serial}/"
        unlisted_res = self.client.get(unlisted_url) # get author's unlisted entry
        self.assertEqual(unlisted_res.status_code, status.HTTP_200_OK)
        self.assertEqual(str(self.unlisted.id), unlisted_res.data['id'])

        public_entry_serial = get_last_serial_from_fqid(self.public.id)
        public_url = f"{self.url_list}{public_entry_serial}/"
        public_res = self.client.get(public_url) # get author's unlisted entry
        self.assertEqual(public_res.status_code, status.HTTP_200_OK)
        self.assertEqual(str(self.public.id), public_res.data['id'])

    def test_deleted_entries_hidden_from_owner_and_others_but_visible_to_admin(self):
        # Owner should NOT see the deleted entry in the author's entries list
        self.client.force_authenticate(user=self.authorUser)
        
        res_owner = self.client.get(self.url_list)
        self.assertEqual(res_owner.status_code, status.HTTP_200_OK)
        ids_owner = {e['id'] for e in res_owner.data['src']}
        self.assertNotIn(str(self.deleted.id), ids_owner)

        # Anonymous / other authors should NOT see the deleted entry
        self.client.force_authenticate(user=None)
        res_anon = self.client.get(self.url_list)
        self.assertEqual(res_anon.status_code, status.HTTP_200_OK)
        ids_anon = {e['id'] for e in res_anon.data["src"]}
        self.assertNotIn(str(self.deleted.id), ids_anon)

        # Admin should see deleted entries
        admin = User.objects.create_user(username="admin", email="admin@example.com", password="pass")
        admin.is_staff = True
        admin.is_superuser = True
        admin.save()
        self.client.force_authenticate(user=admin)

        res_admin = self.client.get(self.url_list)
        self.assertEqual(res_admin.status_code, status.HTTP_200_OK)
        ids_admin = {e['id'] for e in res_admin.data["src"]}
        self.assertIn(str(self.deleted.id), ids_admin)
# ======== End of  Visibility API Tests ========

# NOTE: These all need to be updated becuase of the change to the follow end points
# ======== Follower/Following Tests ========
class FollowAPITestCase(APITestCase):
    def setUp(self):
        # Setting up test authors and common URLs
        self.user1 = User.objects.create_user(username="Alice", password="123")
        self.author1 = Author.objects.create(
            displayName="Alice",
            django_user=self.user1,
            registration_status=Author.REG_STATUS_APPROVED,
            host="http://testserver/api/"
        )
        self.user2 = User.objects.create_user(username="Bob", password="123")
        self.author2 = Author.objects.create(
            displayName="Bob",
            django_user=self.user2,
            registration_status=Author.REG_STATUS_APPROVED,
            host="http://testserver/api/"
        )
        self.user3 = User.objects.create_user(username="Charlie", password="123")
        self.author3 = Author.objects.create(
            displayName="Charlie",
            django_user=self.user3,
            registration_status=Author.REG_STATUS_APPROVED,
            host="http://testserver/api/"
        )

        self.author1_serial = get_last_serial_from_fqid(self.author1.id)
        self.author2_serial = get_last_serial_from_fqid(self.author2.id)
        self.author3_serial = get_last_serial_from_fqid(self.author3.id)

        # List followers of author2
        self.followers_url = reverse("handle_followers", args=[self.author2_serial])

        # Follow data for author2
        self.follow_data_url = reverse("author_follow_data", args=[self.author2_serial])

        # Default: authenticate as author1
        self.client.force_authenticate(user=self.user1)

    def test_create_follow_request(self):
        """
        Author1 (logged in) follows Author2 via manage_following (PUT).
        This should create a pending Follow row: author1 -> author2.
        """
        url = reverse("manage_following", args=[self.author1_serial, self.author2_serial])
        response = self.client.put(url, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Follow.objects.count(), 1)

        follow = Follow.objects.first()
        self.assertEqual(follow.follower, self.author1)
        self.assertEqual(follow.followee, self.author2)
        self.assertEqual(follow.status, Follow.STATUS_PENDING)

    def test_duplicate_follow_request(self):
        """
        If a pending follow already exists, trying to follow again should return 400.
        """
        Follow.objects.create(
            follower=self.author1,
            followee=self.author2,
            status=Follow.STATUS_PENDING,
        )

        url = reverse("manage_following", args=[self.author1_serial, self.author2_serial])
        response = self.client.put(url, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        # Still only the original row
        self.assertEqual(Follow.objects.count(), 1)

    def test_get_followers(self):
        # Getting a list of followers for Author2
        Follow.objects.create(
            follower=self.author1,
            followee=self.author2,
            status=Follow.STATUS_APPROVED,
        )
        response = self.client.get(self.followers_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['followers']), 1)

    def test_unfollow(self):
        """
        Unfollowing an author.

        NOTE: unfollow_author is wired via manage_following DELETE, but the
        URL orientation in code is:
            /authors/{followee_serial}/following/{follower_serial}
        """
        Follow.objects.create(
            follower=self.author1,
            followee=self.author2,
            status=Follow.STATUS_APPROVED,
        )

        # followee_serial first, follower_serial second (matches unfollow_author)
        url = reverse("manage_following", args=[self.author2_serial, self.author1_serial])
        response = self.client.delete(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(Follow.objects.count(), 0)

    def test_follow_request_approve(self):
        # Approving a follow request via the spec endpoint:
        # PUT /api/authors/{FOLLOWEE}/followers/{FOLLOWER}
        Follow.objects.create(follower=self.author1, followee=self.author2)

        # Only the followee (author2) can approve
        self.client.force_authenticate(user=self.user2)

        url = reverse("manage_followers", args=[self.author2_serial, self.author1_serial])
        response = self.client.put(url, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        follow = Follow.objects.get(follower=self.author1, followee=self.author2)
        self.assertEqual(follow.status, Follow.STATUS_APPROVED)

    def test_follow_request_reject(self):
        # Rejecting a follow request via DELETE on the followers endpoint
        Follow.objects.create(follower=self.author1, followee=self.author2)

        # Only the followee (author2) can reject
        self.client.force_authenticate(user=self.user2)

        url = reverse("manage_followers", args=[self.author2_serial, self.author1_serial])
        response = self.client.delete(url, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        follow = Follow.objects.get(follower=self.author1, followee=self.author2)
        self.assertEqual(follow.status, Follow.STATUS_REJECTED)


    def test_author_follow_data(self):
        Follow.objects.create(
            follower=self.author1,
            followee=self.author2,
            status=Follow.STATUS_APPROVED,
        )
        response = self.client.get(self.follow_data_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["followers_count"], 1)
        self.assertEqual(response.data["following_count"], 0)

    def test_only_followee_can_approve_request(self):
        # Checks if only the person being followed (followee) can approve the request
        Follow.objects.create(follower=self.author1, followee=self.author2)
        url = reverse("manage_followers", args=[self.author2_serial, self.author1_serial])

        # Author1 (the follower) tries to approve their own request - should fail
        self.client.force_authenticate(user=self.user1)
        response = self.client.put(url, format="json")
        self.assertIn(response.status_code, [status.HTTP_403_FORBIDDEN, status.HTTP_401_UNAUTHORIZED])
        follow = Follow.objects.get(follower=self.author1, followee=self.author2)
        self.assertEqual(follow.status, Follow.STATUS_PENDING)

        # Author2 (the followee) approves - should pass
        self.client.force_authenticate(user=self.user2)
        response = self.client.put(url, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        follow.refresh_from_db()
        self.assertEqual(follow.status, Follow.STATUS_APPROVED)

    def test_only_followee_can_reject_request(self):
        # Checks if only the person being followed (followee) can reject the request
        Follow.objects.create(follower=self.author1, followee=self.author2)
        url = reverse("manage_followers", args=[self.author2_serial, self.author1_serial])

        # Author1 (the follower) tries to reject - should fail
        self.client.force_authenticate(user=self.user1)
        response = self.client.delete(url, format="json")
        self.assertIn(response.status_code, [status.HTTP_403_FORBIDDEN, status.HTTP_401_UNAUTHORIZED])
        follow = Follow.objects.get(follower=self.author1, followee=self.author2)
        self.assertEqual(follow.status, Follow.STATUS_PENDING)

        # Author2 (the followee) rejects - should pass
        self.client.force_authenticate(user=self.user2)
        response = self.client.delete(url, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        follow.refresh_from_db()
        self.assertEqual(follow.status, Follow.STATUS_REJECTED)

    def test_third_party_cannot_approve_request(self):
        # Checks if an uninvolved third party cannot approve someone else's follow request
        Follow.objects.create(follower=self.author1, followee=self.author2)
        url = reverse("manage_followers", args=[self.author2_serial, self.author1_serial])

        # When Author3 (uninvolved party) tries to approve
        self.client.force_authenticate(user=self.user3)
        response = self.client.put(url, format="json")
        self.assertIn(response.status_code, [status.HTTP_403_FORBIDDEN, status.HTTP_401_UNAUTHORIZED])
        follow = Follow.objects.get(follower=self.author1, followee=self.author2)
        self.assertEqual(follow.status, Follow.STATUS_PENDING)

    def test_third_party_cannot_reject_request(self):
        # Checks if an uninvolved third party cannot reject someone else's follow request
        Follow.objects.create(follower=self.author1, followee=self.author2)
        url = reverse("manage_followers", args=[self.author2_serial, self.author1_serial])

        # When Author3 (uninvolved party) tries to reject
        self.client.force_authenticate(user=self.user3)
        response = self.client.delete(url, format="json")
        self.assertIn(response.status_code, [status.HTTP_403_FORBIDDEN, status.HTTP_401_UNAUTHORIZED])
        follow = Follow.objects.get(follower=self.author1, followee=self.author2)
        self.assertEqual(follow.status, Follow.STATUS_PENDING)

    def test_nonexistent_follow_request_approve_returns_404(self):
        # Test that trying to approve a nonexistent follow request returns 404
        self.client.force_authenticate(user=self.user2)  # followee

        # No Follow row exists for author1 -> author2
        url = reverse("manage_followers", args=[self.author2_serial, self.author1_serial])

        response = self.client.put(url, format="json")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_nonexistent_follow_request_reject_returns_404(self):
        # Test that trying to reject a nonexistent follow request returns 404
        self.client.force_authenticate(user=self.user2)  # followee

        # No Follow row exists for author1 -> author2
        url = reverse("manage_followers", args=[self.author2_serial, self.author1_serial])

        response = self.client.delete(url, format="json")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_deleted_follow_request_returns_404(self):
        # Test that acting on a deleted follow request returns 404
        self.client.force_authenticate(user=self.user2)
        follow = Follow.objects.create(follower=self.author1, followee=self.author2)
        url = reverse("manage_followers", args=[self.author2_serial, self.author1_serial])

        # Delete the follow request
        follow.delete()
        response = self.client.put(url, format="json")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


    def test_mutual_approved_following_creates_friendship(self):
        # to check when both authors follow each other (approved), they are friends
        Follow.objects.create(
            follower=self.author1,
            followee=self.author2,
            status=Follow.STATUS_APPROVED
        )

        Follow.objects.create(
            follower=self.author2,
            followee=self.author1,
            status=Follow.STATUS_APPROVED
        )

        self.author1.update_friend_count()
        self.author2.update_friend_count()

        self.client.force_authenticate(user=self.user1)
        response = self.client.get(reverse("author_follow_data", args=[self.author1_serial]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Should have friend_count of 1
        self.assertEqual(response.data["friend_count"], 1)
        # Should be following and followed by author2
        self.assertIn(str(self.author2.id), [str(i) for i in response.data["following"]])
        self.assertIn(str(self.author2.id), [str(i) for i in response.data["followers"]])

        self.client.force_authenticate(user=self.user2)
        response = self.client.get(reverse("author_follow_data", args=[self.author2_serial]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["friend_count"], 1)
        self.assertIn(str(self.author1.id), [str(i) for i in response.data["following"]])
        self.assertIn(str(self.author1.id), [str(i) for i in response.data["followers"]])

    def test_one_way_following_not_friends(self):
        # to check if one-way following does not create friendship
        Follow.objects.create(
            follower=self.author1,
            followee=self.author2,
            status=Follow.STATUS_APPROVED
        )

        self.author1.update_friend_count()
        self.author2.update_friend_count()

        self.client.force_authenticate(user=self.user1)
        response = self.client.get(reverse("author_follow_data", args=[self.author1_serial]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["friend_count"], 0)

    def test_pending_follow_request_not_friends(self):
        # to check that pending requests don't create friendship (both must be approved)
        Follow.objects.create(
            follower=self.author1,
            followee=self.author2,
            status=Follow.STATUS_APPROVED
        )
        Follow.objects.create(
            follower=self.author2,
            followee=self.author1,
            status=Follow.STATUS_PENDING
        )

        self.author1.update_friend_count()
        self.author2.update_friend_count()

        self.client.force_authenticate(user=self.user1)
        response = self.client.get(reverse("author_follow_data", args=[self.author1_serial]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["friend_count"], 0)

    def test_rejected_follow_request_not_friends(self):
        # to check that rejected requests don't create friendship
        Follow.objects.create(
            follower=self.author1,
            followee=self.author2,
            status=Follow.STATUS_APPROVED
        )
        Follow.objects.create(
            follower=self.author2,
            followee=self.author1,
            status=Follow.STATUS_REJECTED
        )

        self.author1.update_friend_count()
        self.author2.update_friend_count()

        self.client.force_authenticate(user=self.user1)
        response = self.client.get(reverse("author_follow_data", args=[self.author1_serial]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["friend_count"], 0)

    def test_unfollowing_removes_friendship(self):
        # to check that when one person unfollows, friendship is broken
        Follow.objects.create(
            follower=self.author1,
            followee=self.author2,
            status=Follow.STATUS_APPROVED
        )
        Follow.objects.create(
            follower=self.author2,
            followee=self.author1,
            status=Follow.STATUS_APPROVED
        )

        self.author1.update_friend_count()
        self.author2.update_friend_count()

        self.client.force_authenticate(user=self.user1)
        response = self.client.get(reverse("author_follow_data", args=[self.author1_serial]))
        self.assertEqual(response.data["friend_count"], 1)

        # Delete author1 -> author2 follow (same weird orientation as test_unfollow)
        url = reverse("manage_following", args=[self.author2_serial, self.author1_serial])
        response = self.client.delete(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.assertEqual(response.data["friend_count"], 0)

        response = self.client.get(reverse("author_follow_data", args=[self.author1_serial]))
        self.assertEqual(response.data["friend_count"], 0)
        self.client.force_authenticate(user=self.user2)
        response = self.client.get(reverse("author_follow_data", args=[self.author2_serial]))
        self.assertEqual(response.data["friend_count"], 0)

# ======== End of Follower/Following Tests ========

# ======== Dedicated Image Retrieval/Update Tests ========
class EntryImageTests(APITestCase):
    def setUp(self):
        # Setup Author 1 (Owner)
        self.user_owner = User.objects.create_user(username="owner", password="123")
        self.author_owner = Author.objects.create(
            django_user=self.user_owner,
            displayName="Owner",
            host="http://testserver/api/"
        )
        # Setup Author 2 (Intruder/Viewer)
        self.user_intruder = User.objects.create_user(username="intruder", password="456")
        self.author_intruder = Author.objects.create(
            django_user=self.user_intruder,
            displayName="Intruder",
            host="http://testserver/api/"
        )
        
        # Base64 for a 1x1 black PNG
        self.image_b64 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAAAAAA6fptVAAAACklEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=" 
        self.image_bytes = base64.b64decode(self.image_b64)
        
        # Helper variables for URL construction
        owner_id = self.author_owner.id
        owner_serial = get_last_serial_from_fqid(self.author_owner.id)
        base_url = f"/api/authors/{owner_serial}/entries/"
        self.url_list = base_url # Defined for text entry post and list endpoint
        
        # --- Create PUBLIC image and set ID/URL ---
        self.client.force_authenticate(user=self.user_owner)
        res_public = self.client.post(base_url, data={
            "title": "Test Image (PUBLIC)",
            "contentType": "image/png;base64",
            "content": self.image_b64,
            "visibility": "PUBLIC"
        }, format='json')
        self.assertEqual(res_public.status_code, status.HTTP_201_CREATED)

        # Defined for the public entry for older tests
        public_entry_serial = get_last_serial_from_fqid(res_public.data['id'])
        self.url_detail = f"{base_url}{public_entry_serial}/"
        self.url_image_data = f"{self.url_detail}image/"
        self.public_image_url = self.url_image_data
        
        # --- Create FRIENDS image and set ID/URL ---
        res_friends = self.client.post(base_url, data={
            "title": "Test Image (FRIENDS)",
            "contentType": "image/png;base64",
            "content": self.image_b64,
            "visibility": "FRIENDS"
        }, format='json')
        self.assertEqual(res_friends.status_code, status.HTTP_201_CREATED)
        friends_entry_serial = get_last_serial_from_fqid(res_friends.data['id'])
        self.friends_image_url = f"{base_url}{friends_entry_serial}/image/"
        
        # --- Create UNLISTED image and set ID/URL ---
        res_unlisted = self.client.post(base_url, data={
            "title": "Test Image (UNLISTED)",
            "contentType": "image/png;base64",
            "content": self.image_b64,
            "visibility": "UNLISTED"
        }, format='json')
        self.assertEqual(res_unlisted.status_code, status.HTTP_201_CREATED)

        unlisted_entry_serial = get_last_serial_from_fqid(res_unlisted.data['id'])
        self.unlisted_image_url = f"{base_url}{unlisted_entry_serial}/image/"
        
        self.client.force_authenticate(user=None)

    def test_get_image_data_success(self):
        """Tests that the dedicated image endpoint returns the raw binary data."""
        res = self.client.get(self.url_image_data)
        
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        
        self.assertEqual(res.headers['Content-Type'], 'image/png')
        
        import base64
        decoded_content = base64.b64decode(self.image_b64)
        self.assertEqual(res.content, decoded_content)
        
    def test_get_image_data_404_if_entry_is_text(self):
        """Tests that requesting image data for a text entry returns 404/400."""
        # Use login for robustness in APITestCase
        self.client.login(username=self.user_owner.username, password='123')
        
        text_res = self.client.post(self.url_list, data={
            "title": "Text Entry",
            "contentType": "text/plain",
            "content": "just text",
            "visibility": "PUBLIC"
        }, format='json')
        
        self.assertEqual(text_res.status_code, status.HTTP_201_CREATED, 
                         f"Failed to create text entry: {text_res.content}")
                         
        text_id = text_res.data['id']
        url_text_image_data = f"/api/authors/{get_last_serial_from_fqid(self.author_owner.id)}/entries/{text_id}/image/"
        
        res = self.client.get(url_text_image_data)
        # Expect 404 since the image endpoint is only for image content types
        self.assertIn(res.status_code, [status.HTTP_404_NOT_FOUND, status.HTTP_400_BAD_REQUEST])
        
    def test_put_updates_image_content(self):
        """Tests updating the base64 content of an existing image entry."""
        self.client.login(username=self.user_owner.username, password='123')
        new_image_b64 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEgQGAhWwCNgAAAABJRU5ErkJggg=="
        
        # Update the entry with new content
        update_res = self.client.put(self.url_detail, data={
            "content": new_image_b64,
            "title": "Updated Image",
            "contentType": "image/png;base64",
            "visibility": "PUBLIC" 
        }, format='json')
        self.assertEqual(update_res.status_code, status.HTTP_200_OK, f"Update failed: {update_res.content}")
        
        image_res = self.client.get(self.public_image_url)
        
        decoded_content = base64.b64decode(new_image_b64)
        self.assertEqual(image_res.content, decoded_content)

    def test_intruder_can_view_public_images(self):
        """Test that an authenticated user can view a public image from another author."""
        self.client.force_authenticate(user=self.user_intruder)
        
        # ACT: Intruder tries to GET the PUBLIC image data
        response = self.client.get(self.public_image_url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK,
                         "Intruder should be able to view public image data.")
        self.assertEqual(response.content, self.image_bytes)
    
    def test_intruder_cannot_view_friends_only_image(self):
        """Test that an authenticated user (who is not a friend) cannot view a friends-only image."""
        self.client.login(username=self.user_intruder.username, password='456')
        
        # ACT: Intruder tries to GET the FRIENDS image data
        response = self.client.get(self.friends_image_url)
        
        # ASSERT: Must fail with 403 Forbidden or 404 Not Found
        self.assertIn(response.status_code, [status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND],
                         "Intruder should NOT be able to view friends-only image data (expected 403/404).")

    def test_unauthenticated_can_view_unlisted(self):
        """Test that an anonymous user cannot view UNLISTED or FRIENDS image data."""
        # Anonymous user (no authentication)
        
        """Test that an anonymous user CAN view UNLISTED image data (public-with-link)."""
        # ACT 1: Anonymous user tries to GET the UNLISTED image data
        response_unlisted = self.client.get(self.unlisted_image_url)
        
        self.assertEqual(response_unlisted.status_code, status.HTTP_200_OK,
                         "Anonymous user failed to view unlisted image data (expected 200).")
        self.assertEqual(response_unlisted.content, self.image_bytes)
        
    def test_unauthenticated_can_view_public_image(self):
        """Test that an anonymous user CAN view a public image."""
        
        # ACT: Anonymous user tries to GET the PUBLIC image data
        response = self.client.get(self.public_image_url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK,
                         "Anonymous user should be able to view public image data.")
        self.assertEqual(response.content, self.image_bytes)

    def test_commonmark_entry_embeds_hosted_image(self):
        """Tests that a text entry (CommonMark) can successfully embed a hosted image entry."""
        # The public_image_url is the canonical link to the hosted image data.
        markdown_content = f'Here is my hosted image: ![Test Image]({self.public_image_url})'
        
        self.client.login(username=self.user_owner.username, password='123')
        
        # Create a new text entry that embeds the image URL
        text_entry_res = self.client.post(self.url_list, data={
            "title": "Post with Embedded Image",
            "contentType": "text/markdown",
            "content": markdown_content,
            "visibility": "PUBLIC"
        }, format='json')
        self.assertEqual(text_entry_res.status_code, status.HTTP_201_CREATED)
        
        text_entry_id = text_entry_res.data['id']
        text_entry_url = f"/api/authors/{get_last_serial_from_fqid(self.author_owner.id)}/entries/{get_last_serial_from_fqid(text_entry_id)}/"
        
        # Simulating another authenticated user reading the CommonMark post (Intruder)
        self.client.logout() # Ensure the previous owner is logged out
        self.client.login(username=self.user_intruder.username, password='456') # Log in as Intruder
        response = self.client.get(text_entry_url)
        
        # The text post must be readable, confirming the link is valid and embedded content works.
        self.assertEqual(response.status_code, status.HTTP_200_OK,
                         "Public CommonMark post containing a hosted image link should be viewable by any authenticated user.")
        self.assertIn(self.public_image_url, response.data['content'])
        
# ======== End of Dedicated Image Retrieval/Update Tests ========

# ======== Login Tests ===============
class LoginTests(APITestCase):
    def setUp(self):
        self.password = "123"
        self.user = User.objects.create_user(username="Hami", password="123")
        self.author = Author.objects.create(
            django_user=self.user,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="Hami",
            github="github.com/hami",
            host="http://testserver/api/",
            web="http://testserver/authors/hari"
        )
        self.url = "/api/authors/login/"

    def test_login_works_with_valid_creds(self):
        """
        Tests that a user can login if they have the right username and password
        """
        payload = {
            "displayName":"Hami",
            "password": "123" 
        }
        res = self.client.post(self.url, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertIn("logged_in_author_id", res.data)
        self.assertEqual(res.data['logged_in_author_id'], self.author.id)

    def test_login_fails_with_wrong_pass(self):
        """
        Tests that a user cannot login if they have the wrong password
        """
        payload = {
            "displayName":"Hami",
            "password": "11" 
        }
        res = self.client.post(self.url, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_login_fails_with_nonreal_user(self):
        """
        Tests that a user cannot login if they have a non existent username (the user doesn't actually exist)
        """
        payload = {
            "displayName":"Hamiii",
            "password": "123" 
        }
        res = self.client.post(self.url, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("displayName", res.data)
        self.assertIn("detail", res.data["displayName"])
        self.assertIn("does not exist", str(res.data["displayName"]["detail"]))

    def test_user_cant_login_until_approved(self):
        """
        Tests that a user can't login even if they have the right username and password if they havent been approved yet
        """
        payload = {
            "displayName":"Hami",
            "password": "123" 
        }

        self.author.registration_status=Author.REG_STATUS_PENDING
        self.author.save()

        res = self.client.post(self.url, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertIn("detail", res.data)
        self.assertEqual(res.data["detail"], "Your account is still pending! Please check back later")

    def test_user_cant_login_until_approved(self):
        """
        Tests that a user can't login if they were rejected by admin
        """
        payload = {
            "displayName":"Hami",
            "password": "123" 
        }

        self.author.registration_status=Author.REG_STATUS_REJECTED
        self.author.save()

        res = self.client.post(self.url, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertIn("detail", res.data)
        self.assertEqual(res.data["detail"], "Your registration was rejected. Our condolences.")

# ======== End of Login Tests ========


# ======= Logout Tests =============
class LogoutTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="Hami", password="123")
        self.author = Author.objects.create(
            django_user=self.user,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="Hami",
            github="github.com/hami",
            host="http://testserver/api/",
            web="http://testserver/authors/hari"
        )
        self.url = "/api/authors/logout/"
        self.client.force_authenticate(user=self.user)

    def test_user_can_logout(self):
        res = self.client.post(self.url)
        self.assertEqual(res.status_code, status.HTTP_204_NO_CONTENT)
        self.assertIn("message", res.data)
        self.assertEqual(res.data["message"], "Logged out successfully!")

# ======== End of Logout Tests ========


# ======== Register Tests ========

class RegisterTests(APITestCase):
    def setUp(self):
        self.password = "123"
        self.username ="Hami"
        self.github="https://github.com/hami"
        self.url = "/api/authors/register/"

    def test_register_makes_new_pending_author(self):
        payload = {
            "displayName": self.username,
	        "password": self.password,
            "github": self.github
            }
        res = self.client.post(self.url, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertIn("message", res.data)
        self.assertEqual(res.data["message"], "Hi! We got your registration request successfully. We'll review it soon :)")
        self.assertIn("author", res.data)
        self.assertEqual(res.data["author"]["displayName"], self.username)
        self.assertEqual(res.data["author"]["registration_status"], "PENDING")

    
    def test_cant_register_duplicate_users(self):
        """
        Tests that if a username is already taken, we won't be able to re-register that user.
        We've made usernames unique because this is how users login (rather than their internal ID)
        """
        payload = {
            "displayName": self.username,
	        "password": self.password,
            "github": self.github
            }
        
        # first register should work
        res = self.client.post(self.url, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertIn("author", res.data)
        self.assertEqual(res.data["author"]["displayName"], self.username)
        self.assertEqual(res.data["author"]["registration_status"], "PENDING")

        # second register should fail
        res = self.client.post(self.url, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("detail", res.data)
        self.assertEqual(res.data["detail"], f"The display name {self.username} is already taken. Please use a different display name")

    def test_that_reg_fails_if_missing_displayName(self):
        payload = {
	        "password": self.password,
            "github": self.github
            }
        
        res = self.client.post(self.url, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("displayName", res.data)
        self.assertEqual(res.data["displayName"], [ErrorDetail(string='This field is required.', code='required')])

    def test_that_reg_fails_if_missing_password(self):
        payload = {
            "displayName": self.username,
            "github": self.github
            }
        
        res = self.client.post(self.url, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("password", res.data)
        self.assertEqual(res.data["password"], [ErrorDetail(string='This field is required.', code='required')])

    def test_that_reg_fails_if_missing_github(self):
        payload = {
            "displayName": self.username,
	        "password": self.password,
            }
        
        res = self.client.post(self.url, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("github", res.data)
        self.assertEqual(res.data["github"], [ErrorDetail(string='This field is required.', code='required')] )

# ======== End of Register Tests ========

# ======== Entry Authorization Tests ========
class EntryAuthorizationTest(TestCase):
    def setUp(self):
        # 1. Setup two distinct authors
        self.author_user = User.objects.create_user(username='postauthor', password='testpassword')
        self.other_user = User.objects.create_user(username='intruder', password='testpassword')
        self.post_author = Author.objects.create(
            django_user=self.author_user,
             displayName='Post Author',
            host="http://testserver/api/")
        self.intruder_author = Author.objects.create(
            django_user=self.other_user,
            displayName='Intruder',
            host="http://testserver/api/")
        
        # 2. Create a post belonging to the post_author
        self.entry = Entry.objects.create(
            author=self.post_author, 
            title='Secret Post', 
            content='Only I can see and change this.',
            contentType='text/plain',
            visibility='PUBLIC'
        )
        author_serial = get_last_serial_from_fqid(self.post_author.id)
        self.url = f'/api/authors/{author_serial}/entries/{get_last_serial_from_fqid(self.entry.id)}/'
        self.update_data = {'content': 'Attempted change!', 'visibility': 'UNLISTED'}

    def test_original_author_can_modify(self):
        # Log in as the original author
        self.client.login(username='postauthor', password='testpassword')
        
        # PUT (Modify)
        response = self.client.put(self.url, data=self.update_data, content_type='application/json')
        self.assertEqual(response.status_code, status.HTTP_200_OK, 
                         f"Original author failed to update post: {response.content}")
        
    def test_original_author_can_delete(self):
        # Log in as the original author
        self.client.login(username='postauthor', password='testpassword')
        # DELETE (Delete)
        response = self.client.delete(self.url)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT,
                         "Original author failed to delete post.")

    def test_other_author_cannot_modify(self):
        # Log in as a different author
        self.client.login(username='intruder', password='testpassword')
        
        # PUT (Attempt to Modify)
        response = self.client.put(self.url, data=self.update_data, content_type='application/json')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, 
                         f"Intruder managed to update the post! Status: {response.status_code}")
    
    def test_other_author_cannot_delete(self):
        # Log in as a different author
        self.client.login(username='intruder', password='testpassword')
        # DELETE (Attempt to Delete)
        response = self.client.delete(self.url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN,
                         f"Intruder managed to delete the post! Status: {response.status_code}")

    def test_anonymous_user_cannot_modify_or_delete(self):
        # Anonymous user (no login)
        
        # PUT (Attempt to Modify)
        response = self.client.put(self.url, data=self.update_data, content_type='application/json')
        # Must return 403 Forbidden (since login is required for session-based auth)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN,
                         "Anonymous user modified post (should be 403).")
    
    def test_anonymous_user_cannot_delete(self):
        # Anonymous user (no login)

        # DELETE (Attempt to Delete)
        response = self.client.delete(self.url)
        # Must return 403 Forbidden
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN,
                         "Anonymous user deleted post (should be 403).")
# ======== End of Entry Authorization Tests ========