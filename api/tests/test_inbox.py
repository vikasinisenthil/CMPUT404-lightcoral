from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APITestCase
from rest_framework import status

from api.views.inbox import make_or_find_remote_author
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

# ======== Inbox Functionality Tests ========
class InboxTests(APITestCase):
    def setUp(self):
        # this is the local user who GETS inbox objs posted to them
        self.local_user = User.objects.create(
            username="local_author", 
            password="123" 
        )
        self.local_author = Author.objects.create(
            django_user=self.local_user,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="Local Author",
            host="http://testserver/api/",
            web="http://testserver/authors/local_author",
            github="https://github.com/local_author"
        )
        
        # the remote nodes all are password protected w basic auth
        # need to auth for @authentication_classes([BasicAuthentication]) otherwise itd fail
        self.remote_node_user = User.objects.create(
            username="remote_node_username", 
        )
        # need to make this seperately bc Django will hash the password otherwise
        self.remote_node_user.set_password("remote_node_password")
        self.remote_node_user.save()

        self.remote_node = Node.objects.create(
            host_url="http://nodebbbb/api/",
            username="remote_node_username",
            password="remote_node_password",
            allow_posts_from_this=True, 
            allow_posts_to_this=True,
            disabled=False
        )
        
        # Source for the following code on setting u basic auth: https://stackoverflow.com/questions/5495452/using-basic-http-access-authentication-in-django-testing-framework. Accessed Nov 13, 2025
        credentials = base64.b64encode(b"remote_node_username:remote_node_password").decode()
        self.client.defaults['HTTP_AUTHORIZATION'] = 'Basic ' + credentials

        author_serial = get_last_serial_from_fqid(self.local_author.id)
        self.local_inbox_url = f"/api/authors/{author_serial}/inbox/"


    def test_inbox_post_entry_creates_entry_in_local(self):
        orig_entry_id = str(uuid4())

        # source for the data here: The CMPUT 404 project description: https://uofa-cmput404.github.io/general/project.html#example-entry-object, Accessed Nov 13, 2025
        entry_data = {
            "type":"entry",
            "title":"An entry title about an entry about web dev",

            # the id is the ORIG url of the node the entry is from
            "id":f"http://nodebbbb/api/authors/222/entries/{orig_entry_id}",
            "web": f"http://nodebbbb/authors/222/entries/{orig_entry_id}", # this could acc be diff than the id though they dont have to be the same, in the spec theyre diff, but I think they can be the same as well
            "description":"This entry discusses stuff",
            "contentType":"text/plain",
            "content":"This is content this is content this is conent",
            "author":{
                "type":"author",
                "id":"http://nodebbbb/api/authors/222",
                "host":"http://nodebbbb/api/",
                "displayName":"Lara Croft",
                "web":"http://nodebbbb/authors/222",
                "github": "http://github.com/laracroft",
                "profileImage": "http://nodebbbb/api/authors/222/entries/217/image"
            },
            "comments": {
                "type": "comments",
                "web":"http://nodebbbb/authors/222/entries/249",
                "id":"http://nodebbbb/api/authors/222/entries/249/comments",
                "src": []
            },
            "likes": {
                "type": "likes",
                "src": []
            },
            "visibility": "PUBLIC",
            "published":"2025-11-13T13:07:04+00:00"
        }

        res = self.client.post(self.local_inbox_url, data=entry_data, format='json')

        self.assertEqual(res.status_code, status.HTTP_201_CREATED)

        local_entry = Entry.objects.get(id=f"http://nodebbbb/api/authors/222/entries/{orig_entry_id}")

        self.assertEqual(local_entry.title, "An entry title about an entry about web dev")

    def test_inbox_post_updated_entry_updates_local_copy(self):
        """
        Tests that POSTing an entry with an existing id (just its normal id)
        updates the local copy instead of creating a new one.
        This directly tests the 're-send on edit' user story.
        """
        orig_entry_id = str(uuid4())
        remote_entry_url = f"http://nodebbbb/api/authors/222/entries/{orig_entry_id}"
        
        # Author payload
        remote_author_data = {
            "type":"author",
            "id":"http://nodebbbb/api/authors/222",
            "host":"http://nodebbbb/api/",
            "displayName":"Lara Croft",
            "web":"http://nodebbbb/authors/222",
            "github": "http://github.com/laracroft",
            "profileImage": "http://nodebbbb/api/authors/222/entries/217/image"
        }
        
        # Original entry payload
        entry_data = {
            "type": "entry",
            "title": "Original Title", # <-- Original
            "id": remote_entry_url,
            "web": remote_entry_url,
            "contentType": "text/plain",
            "content": "This is the original content.", # <-- Original
            "author": remote_author_data,
            "visibility": "PUBLIC",
            "published":"2025-11-13T13:07:04+00:00" 
        }
        
        # Post the first time (CREATE)
        res_create = self.client.post(self.local_inbox_url, data=entry_data, format='json')
        
        # Assert it was created
        self.assertEqual(res_create.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Entry.objects.count(), 1)
        
        # Modify the payload
        entry_data['title'] = "UPDATED Title" # <-- Updated
        entry_data['content'] = "This is the new, updated content." # <-- Updated

        # Post the second time (UPDATE)
        res_update = self.client.post(self.local_inbox_url, data=entry_data, format='json')
        
        # 1. We should get a 200 OK (for update), not 201 CREATED
        self.assertEqual(res_update.status_code, status.HTTP_200_OK)
        
        # still only have one entry in the database
        self.assertEqual(Entry.objects.count(), 1)
        
        # Get that one entry and check its fields
        updated_entry = Entry.objects.get(id=remote_entry_url)
        self.assertEqual(updated_entry.title, "UPDATED Title")
        self.assertEqual(updated_entry.content, "This is the new, updated content.")
        
        # Check that the author is still correct after update
        self.assertEqual(updated_entry.author.displayName, "Lara Croft")
    
    def test_inbox_post_updated_entry_updates_local_copy(self):
        """
        Tests the "happy path" for a resend:
        1. A remote entry is CREATED.
        2. A payload for the SAME entry is sent again with new content.
        3. The local copy should be UPDATED, and no new entry created.
        """
        orig_entry_id = f"http://nodebbbb/api/authors/222/entries/{uuid4()}"
        
        remote_author_data = {
            "type":"author",
            "id":"http://nodebbbb/api/authors/222",
            "host":"http://nodebbbb/api/",
            "displayName":"Lara Croft",
            "web":"http://nodebbbb/authors/222",
        }
        
        # 1. CREATE: Send the original entry
        entry_data = {
            "type": "entry",
            "title": "Original Title", # <-- Original
            "id": orig_entry_id,
            "contentType": "text/plain",
            "content": "This is the original content.", # <-- Original
            "author": remote_author_data,
            "visibility": "PUBLIC",
        }
        res_create = self.client.post(self.local_inbox_url, data=entry_data, format='json')
        self.assertEqual(res_create.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Entry.objects.count(), 1)
        
        # 2. UPDATE: Modify the payload and resend
        entry_data['title'] = "UPDATED Title" # <-- Updated
        entry_data['content'] = "This is the new, updated content." # <-- Updated

        res_update = self.client.post(self.local_inbox_url, data=entry_data, format='json')
        
        # 3. VERIFY: Check for 200 OK (Update) and verify data
        self.assertEqual(res_update.status_code, status.HTTP_200_OK)
        self.assertEqual(Entry.objects.count(), 1) # No new entry was created
        
        updated_entry = Entry.objects.get(id=orig_entry_id)
        self.assertEqual(updated_entry.title, "UPDATED Title")
        self.assertEqual(updated_entry.content, "This is the new, updated content.")
        self.assertEqual(updated_entry.author.displayName, "Lara Croft")

    def test_inbox_post_deleted_entry_soft_deletes_local_copy(self):
        """
        Tests that an update payload with visibility='DELETED' 
        correctly soft-deletes the local copy.
        """
        orig_entry_id = f"http://nodebbbb/api/authors/222/entries/{uuid4()}"
        remote_author_data = {
            "type":"author",
            "id":"http://nodebbbb/api/authors/222",
            "host":"http://nodebbbb/api/",
            "displayName":"Lara Croft",
        }
        
        # 1. CREATE: Send the original entry
        entry_data = {
            "type": "entry",
            "title": "A Post to be Deleted",
            "id": orig_entry_id,
            "contentType": "text/plain",
            "content": "Some content.",
            "author": remote_author_data,
            "visibility": "PUBLIC", 
        }
        res_create = self.client.post(self.local_inbox_url, data=entry_data, format='json')
        self.assertEqual(res_create.status_code, status.HTTP_201_CREATED)

        # 2. DELETE: Modify payload to be a "DELETED" packet
        entry_data['visibility'] = "DELETED" 
        entry_data['title'] = "This title update should be ignored"
        entry_data['content'] = "This content update should be ignored"

        # 3. Post the "delete" update
        res_delete = self.client.post(self.local_inbox_url, data=entry_data, format='json')
        
        # 4. VERIFY: Check for 200 OK and that the post was soft-deleted
        self.assertEqual(res_delete.status_code, status.HTTP_200_OK) 
        self.assertEqual(Entry.objects.count(), 1)
        
        deleted_entry = Entry.objects.get(id=orig_entry_id)
        self.assertEqual(deleted_entry.visibility, Entry.VIS_DELETED)
        
        # Verify other fields were NOT updated
        self.assertEqual(deleted_entry.title, "A Post to be Deleted")
        self.assertEqual(deleted_entry.content, "Some content.")

    def test_inbox_post_updated_entry_hijack_fails(self):
        """
        Tests that an update payload CANNOT change a post's author.
        """
        entry_id = f"http://nodebbbb/api/authors/222/entries/{uuid4()}"
        
        # Author 1 (Lara, ID .../222)
        remote_author_data_lara = {
            "type":"author",
            "id":"http://nodebbbb/api/authors/222",
            "host":"http://nodebbbb/api/",
            "displayName":"Lara Croft",
        }
        
        # Author 2 (Nathan, ID .../333)
        remote_author_data_nathan = {
            "type":"author",
            "id":"http://nodebbbb/api/authors/333",
            "host":"http://nodebbbb/api/",
            "displayName":"Nathan Drake",
        }
        
        # 1. Create the post from Lara
        entry_data = {
            "type": "entry",
            "title": "Lara's Post",
            "id": entry_id,
            "contentType": "text/plain",
            "content": "Original content by Lara.",
            "author": remote_author_data_lara, # <-- Lara
            "visibility": "PUBLIC",
        }
        res_create = self.client.post(self.local_inbox_url, data=entry_data, format='json')
        self.assertEqual(res_create.status_code, status.HTTP_201_CREATED)

        # 2. Modify payload to look like it's from Nathan
        entry_data['title'] = "Hijacked Title"
        entry_data['content'] = "New content by Nathan."
        entry_data['author'] = remote_author_data_nathan # <-- Nathan

        # 3. Post the update
        res_update = self.client.post(self.local_inbox_url, data=entry_data, format='json')
        
        # 4. VERIFY: Assert 200 OK (the update was accepted)
        self.assertEqual(res_update.status_code, status.HTTP_200_OK)

        # 5. VERIFY DB: Check that content updated, but author DID NOT
        self.assertEqual(Entry.objects.count(), 1)
        updated_entry = Entry.objects.get(id=entry_id)
        
        # Content SHOULD update
        self.assertEqual(updated_entry.title, "Hijacked Title")
        self.assertEqual(updated_entry.content, "New content by Nathan.")
        
        # Author SHOULD NOT update
        self.assertEqual(updated_entry.author.id, "http://nodebbbb/api/authors/222", "Author ID should not have changed!")
        self.assertEqual(updated_entry.author.displayName, "Lara Croft", "Author name should not have changed!")

class InboxNodeCredentialTests(APITestCase):
    # note, this is the same setup as above, I just wanted to spliy up the classes
    def setUp(self):
        # this is the local user who GETS inbox objs posted to them
        self.local_user = User.objects.create(
            username="local_author", 
            password="123" 
        )
        self.local_author = Author.objects.create(
            django_user=self.local_user,
            registration_status=Author.REG_STATUS_APPROVED,
            displayName="Local Author",
            host="http://testserver/api/",
            web="http://testserver/authors/local_author",
            github="https://github.com/local_author"
        )
        self.local_author_serial = get_last_serial_from_fqid(self.local_author.id)
        self.local_inbox_url = f"{self.local_author.id}/inbox/"

        # the remote nodes all are password protected w basic auth
        # need to auth for @authentication_classes([BasicAuthentication]) otherwise itd fail
        self.remote_node_user = User.objects.create(
            username="remote_node_username", 
        )
        # need to make this seperately bc Django will hash the password otherwise
        self.remote_node_user.set_password("remote_node_password")
        self.remote_node_user.save()

        self.remote_node = Node.objects.create(
            host_url="http://nodebbbb/api/",
            username="remote_node_username",
            password="remote_node_password",
            allow_posts_from_this=True, 
            allow_posts_to_this=True,
            disabled=False
        )
        
        self.remote_author_data = {
            "type":"author",
            "id":"http://nodebbbb/api/authors/333",
            "host":"http://nodebbbb/api/",
            "displayName":"Hami",
            "web": "http://nodebbbb/authors/333",
            "github": "http://github.com/hami",
            "profileImage": "http://nodebbbb/api/authors/333/entries/217/idk"
        }

        # Source for the following code on setting u basic auth: https://stackoverflow.com/questions/5495452/using-basic-http-access-authentication-in-django-testing-framework. Accessed Nov 13, 2025
        credentials = base64.b64encode(b"remote_node_username:remote_node_password").decode()
        self.client.defaults['HTTP_AUTHORIZATION'] = 'Basic ' + credentials

        author_serial = get_last_serial_from_fqid(self.local_author.id)
        self.local_inbox_url = f"/api/authors/{author_serial}/inbox/"

    def test_that_inbox_takes_valid_node(self):
        remote_entry_id = f"{self.remote_author_data['id']}/entries/{uuid4()}"
        remote_entry_data = {
            "type": "entry",
            "title": "Hamis's Post",
            "id": remote_entry_id,
            "contentType": "text/plain",
            "content": "Very cool very awesome.",
            "author": self.remote_author_data,
            "visibility": "PUBLIC",
        }

        res = self.client.post(self.local_inbox_url, data=remote_entry_data, format="json")
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)

    def test_that_inbox_rejects_wrong_creds(self):
        bad_creds = base64.b64encode(b"wrong_user:wrong_pass").decode()
        self.client.defaults['HTTP_AUTHORIZATION'] = 'Basic ' + bad_creds
        
        remote_entry_id = f"{self.remote_author_data['id']}/entries/{uuid4()}"
        remote_entry_data = {
            "type": "entry",
            "title": "Hamis's Post",
            "id": remote_entry_id,
            "contentType": "text/plain",
            "content": "Very cool very awesome.",
            "author": self.remote_author_data,
            "visibility": "PUBLIC",
        }

        res = self.client.post(self.local_inbox_url, data=remote_entry_data, format="json")
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_that_inbox_rejects_disabled_node(self):
        good_creds = base64.b64encode(b"remote_node_username:remote_node_password").decode()
        self.client.defaults['HTTP_AUTHORIZATION'] = 'Basic ' + good_creds
        
        self.remote_node.disabled = True
        self.remote_node.save()

        remote_entry_id = f"{self.remote_author_data['id']}/entries/{uuid4()}"
        remote_entry_data = {
            "type": "entry",
            "title": "Hamis's Post",
            "id": remote_entry_id,
            "contentType": "text/plain",
            "content": "Very cool very awesome.",
            "author": self.remote_author_data,
            "visibility": "PUBLIC",
        }

        res = self.client.post(self.local_inbox_url, data=remote_entry_data, format="json")
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_that_inbox_rejects_not_allowed_nodes(self): 
        self.remote_node.allow_posts_from_this = False
        self.remote_node.save()

        remote_entry_id = f"{self.remote_author_data['id']}/entries/{uuid4()}"
        remote_entry_data = {
            "type": "entry",
            "title": "Hamis's Post",
            "id": remote_entry_id,
            "contentType": "text/plain",
            "content": "Very cool very awesome.",
            "author": self.remote_author_data,
            "visibility": "PUBLIC",
        }

        res = self.client.post(self.local_inbox_url, data=remote_entry_data, format="json")
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

class RemoteAuthorDedupTests(TestCase):
    def setUp(self):
        Author.objects.all().delete()

    def test_host_normalization_removes_api_suffix(self):
        """
        Test that a host with '/api/' is stored without it.
        This validates the logic works for ANY url, including Heroku ones.
        """
        data = {
            "id": "http://any-node.herokuapp.com/authors/111",
            "host": "http://any-node.herokuapp.com/api/", # Incoming bad format
            "displayName": "Test User",
        }
        
        author = make_or_find_remote_author(data)
        
        self.assertEqual(author.host, "http://any-node.herokuapp.com")
        self.assertEqual(Author.objects.count(), 1)

    def test_updates_existing_bad_host(self):
        """
        Simulating the scenario on Heroku where a bad record ALREADY exists.
        """
        Author.objects.create(
            id="http://herokunode/authors/333",
            host="http://herokunode/api/", # The bad data currently in your DB
            displayName="Legacy User"
        )
        
        # Incoming data 
        new_data = {
            "id": "http://herokunode/authors/333",
            "host": "http://herokunode/api/", # Even if remote sends bad data again...
            "displayName": "Legacy User"
        }
        
        updated_author = make_or_find_remote_author(new_data)
        
        self.assertEqual(Author.objects.count(), 1)
        self.assertEqual(updated_author.host, "http://herokunode")
