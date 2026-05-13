# LightCoral API Documentation

| REST Method | API Endpoint                                 | What it does                                                      |
|-------------|----------------------------------------------|-------------------------------------------------------------------|
| GET         | /api/                                        | Root endpoint (just a welcome message)                            |
| GET         | /api/authors/                                | Get all authors on this node                                      |
| GET         | /api/authors/{id}/                           | Get a specific author's profile                                   |
| PUT         | /api/authors/{id}/                           | Update an author's profile                                        |
| GET         | /api/authors/{id}/entries/                   | Get all entries by an author                                      |
| POST        | /api/authors/{id}/entries/                   | Create a new entry for an author                                  |
| GET         | /api/authors/{id}/entries/{entry_id}/        | Get a specific entry                                              |
| PUT         | /api/authors/{id}/entries/{entry_id}/        | Update an entry                                                   |
| DELETE      | /api/authors/{id}/entries/{entry_id}/        | Delete a specific entry                                           |
| GET         | /api/authors/{id}/followers/                 | Get the list of followers for a specific author                   |
| POST        | /api/authors/{author_id}/follow/             | Send a follow request to another author                           |
| DELETE      | /api/authors/{author_id}/followers/{follower_id}/ | Unfollow an author                                           |
| POST        | /api/follow_requests/{follow_id}/action/     | Approve or reject a pending follow request                        |
| GET         | /api/authors/{author_id}/follow_data/        | Get an author's follow data (followers, following, mutual follows) |
| GET         | /api/stream/                                 | Get the public stream of all entries                             |
| POST        | /api/authors/register/                       | Register a new author                                             |
| GET         | /api/authors/{author_id}/entries/{entry_id}/comments/ | Get all comments on a specific entry                           |
| POST        | /api/authors/{author_id}/entries/{entry_id}/comments/ | Add a comment to an entry                                       |
| GET         | /api/authors/{author_id}/entries/{entry_id}/likes | Get all likes on a specific entry                                |
| POST        | /api/authors/{author_id}/entries/{entry_id}/likes | Like a specific entry                                           |
| DELETE      | /api/authors/{author_id}/entries/{entry_id}/likes | Remove a like from an entry                                      |
| GET         | /api/authors/{author_id}/comments/{comment_id}/likes | Get all likes on a specific comment                              |
| POST        | /api/authors/{author_id}/comments/{comment_id}/likes | Like a specific comment                                          |
| DELETE      | /api/authors/{author_id}/comments/{comment_id}/likes | Remove a like from a comment                                     |



All of our endpoints are in more detail below.

## Base API
### GET /api/

When to use this:
Basically just to check if the API is up and running. It's a landing page so you don't get a 404 when you visit the base URL.

Why use it:
Check if the server is running, or just to see a friendly message instead of an error page.

Why its not overly relevant:
It doesn't really do anything useful, it's just a welcome message. All the actual functionality is in the other endpoints.

Response example:
```json
{
   "message": "Hi! This is the API for the LightCoral Social Network. Please refer to the API_DOCUMENTATION.md for more information on our endpoints."
}
```
Response fields:
- `message` (string): Just a welcome text to let you know you hit the API

Example request:
```bash
curl http://localhost:8000/api/
```



### GET /api/authors/
When to use this:
To retrieve a list of all authors who are registered on the node

Why use it:
It is useful for displaying lists of authors on this particular node, or selecting the author for creating entries

Response example:

```json
{
    "type": "authors",
    "authors": [
        {
            "displayName": "Jane Smith",
            "github": "https://github.com/janesmith",
            "profileImage": "https://example.ca/path/image1.jpg",
            "registration_status": "APPROVED",
            "host": "http://localhost:8000/api/",
            "web": "http://localhost:8000/authors/janesmith"
        },
        {
            "displayName": "Robert Jones",
            "github": "https://github.com/robertjones",
            "profileImage": "https://example.ca/path/image2.jpg",
            "registration_status": "PENDING",
            "host": "http://localhost:8000/api/",
            "web": "http://localhost:8000/authors/robertjones"
        }
    ]
}
```

Response fields:
- `authors` (array): Type of the response, "authors", to be modified
- `displayName` (string): The author's display name
- `github` (string): Shows github username
- `profileImage` (string): The URL to the author's profile image
- `registration_status` (string): Shows if the user has been approved or the request is still pending
- `host` (string): The base host URL for the API
- `web` (string): The URL to the author's web profile

Example request:
```bash
curl http://localhost:8000/api/authors/
```



### GET /api/authors/{id}/
When to use this:
To retrieve a specific authors profile

Why use it:
Used when we need to display the authors details or when linking to their entries

Response example:
```json
{
    "displayName": "Jane Smith",
    "github": "https://github.com/janesmith",
    "profileImage": "https://example.ca/path/image.jpg",
    "status": "approved",
    "host": "http://localhost:8000/api/",
    "web": "http://localhost:8000/authors/janesmith"
}
```

Response fields:
- `displayName` (string): The author's display name
- `github` (string): Shows github username
- `profileImage` (string): The URL to the author's profile image
- `registration_status` (string): Shows if the user has been approved or the request is still pending
- `host` (string): The base host URL for the API
- `web` (string): The URL to the author's web profile

Example request:
```bash
curl http://localhost:8000/api/authors/1265/
```



### PUT /api/authors/{id}/
When to use this: 
To update an existing authors profile

Why use it:
Enables the option to edit profiles so that author information can be updated as needed

Response example:
```json
{
    "displayName": "Robert Jones",
    "github": "https://github.com/robertjones",
    "profileImage": "https://example.ca/path/image2.jpg",
    "registration_status": "APPROVED",
    "host": "http://localhost:8000/api/",
    "web": "http://localhost:8000/authors/newrobertj"
}
```

Response fields:
- `displayName` (string): The author's display name
- `github` (string): Shows github username
- `profileImage` (string): The URL to the author's profile image
- `registration_status` (string): Shows if the user has been approved or the request is still pending
- `host` (string): The base host URL for the API
- `web` (string): The URL to the author's web profile


Example request:
```bash
curl -X PUT http://localhost:8000/api/authors/1268/ -d '{"displayName": "Robert Jones", "github": "https://github.com/newrobertj"}'
```



### GET /api/authors/{id}/entries/
When to use this:
To fetch all entries written by a specific author

Why use it:
Used when listing entries written by this specific author

Response example:
```json
{
    "entries": [
        {
            "title": "My First Post",
            "content": "This is the content of my first post!",
            "published": "2024-06-18T14:12:00Z",
            "visibility": "PUBLIC"
        },
        {
            "title": "Private Thoughts",
            "content": "These are some private thoughts I don't want others to read.",
            "published": "2025-09-19T10:30:00Z",
            "visibility": "PRIVATE"
        }
    ]
}
```

Response fields:
- `entries` (array): A list of entries made by the author, each containing the following
- `title` (string): The title of the entry
- `content` (string): The content of the entry
- `published` (string): Timestamp when the entry was created
- `visibility` (string): Visibility status of the entry

Example request:
```bash
curl http://localhost:8000/api/authors/1265/entries/
```



### POST /api/authors/{id}/entries/
When to use this:
To create a new entry for an author

Why use it:
It allows authors to publish new content

Response example:
```json
{
    "title": "New Post Title",
    "content": "Content of the new post.",
    "published": "2023-11-14T16:35:55Z",
    "visibility": "PUBLIC",
    "url": "http://localhost:8000/api/authors/1256/entries/8276230/"
}
```

Response fields:
- `title` (string): The title of the entry
- `content` (string): The content of the entry
- `published` (string): Timestamp when the entry was created
- `visibility` (string): Visibility status of the entry

Example request:
```bash
curl -X POST http://localhost:8000/api/authors/1256/entries/ -d '{"title": "New Post Title", "content": "Content of the new post.", "visibility": "PUBLIC"}'

```



### GET /api/authors/{id}/entries/{entry_id}/
When to use this:
To retrieve a specific entry

Why use it:
Used when displaying full content of an entry

Response example:
```json
{
    "title": "My First Post",
    "content": "This is the content of my first post!",
    "published": "2023-11-14T16:35:55Z",
    "visibility": "PUBLIC"
}
```

Response fields:
- `title` (string): The title of the entry
- `content` (string): The content of the entry
- `published` (string): Timestamp when the entry was created
- `visibility` (string): Visibility status of the entry

Example request:
```bash
curl http://localhost:8000/api/authors/1265/entries/8276230/
```



### PUT /api/authors/{id}/entries/{entry_id}/
When to use this:
To update an existing entry

Why use it:
Enables authors to revise or correct their published content 

Response example:
```json
{
    "title": "Updated Post Title",
    "content": "Updated content of the post.",
    "visibility": "PRIVATE"
}
```

Response fields:
- `title` (string): The title of the entry
- `content` (string): The content of the entry
- `visibility` (string): Visibility status of the entry

Example request:
```bash
curl -X PUT http://localhost:8000/api/authors/1265/entries/8276230/ -d '{"title": "Updated Post Title", "content": "Updated content of the post.", "visibility": "PRIVATE"}'

```

### GET /api/authors/{author_id}/followers/
When to use this:
To see the lift of followers for an author.

Why use it:
Enables the author to check who follows them and displays on the followers section on the author's profile page.

Response example:
```json
{
    "id": 2,
    "follower": 3,
    "followee": 5,
    "status": "APPROVED",
    "published": "2025-10-18"
}
```

Response fields:
`id` (int): unique id of the follow relationship
`follower` (int): id of the author who follows 
`followee` (int): id of the author being followed
`status` (string): status of the follow request
`published` (string): date when the follow was created

Example request:
```bash
curl http://localhost:8000/api/authors/5/followers/
```


### DELETE /api/authors/{author_id}/followers/{follwer_id}/
When to use this:
To unfollow an author. 

Why use it:
It is used when a user wants to stop following an author.

Response example:
```json
{
    "message": 2,
    "followers_count": 8,
    "following_count": 6,
}
```

Response fields:
`message` (string): confirmation message
`followers_count` (int): number of followers. 
`following_count` (int): number of authors the user follows.

Example request:
```bash
curl -X DELETE http://localhost:8000/api/authors/5/followers/3
```

### POST /api/authors/{author_id}/follow/
When to use this:
Sends a follow request. 

Why use it:
It is used when the user clicks on the follow button on another author's profile.

Response example:
```json
{
    "follower_id": 3,
}
```

Response fields:
`follower_id` (int): id of the author sending the request.

Example request:
```bash
curl -X POST http://localhost:8000/api/authors/5/follow/
```

### POST /api/follow_requests/{follow_id}/action/
When to use this:
Approves or rejects a pending follow request. 

Why use it:
It is used by authors for allowing incoming follow requests.

Response example:
```json
{
    "action": "APPROVE",
}, 
{
    "action": "REJECT",
}, 
{
    "message": "Follw request approved.",
    "following_count": 12,
    "followers_count": 9
}
```

Response fields:
`action` (string): either 'APPROVE' or 'REJECT' to decide on incoming follow request.
`message` (string): confirmation message
`following_count` (int): Author's following count after the action
`followers_count` (int): Author's followers count after the action

Example request:
```bash
curl -X POST http://localhost:8000/api/follow_requests/5/action/
```

### GET /api/authors/{author_id}/follow_data/
When to use this:
Displays all follow related data of an author. 

Why use it:
It is used to see the following, follower, and friends of the author.

Response example:
```json
{
    "type": "follow_data",
    "author": "Alice",
    "followers": [2, 3, 8], 
    "following": [1, 7, 9], 
    "mutual_follows": [3], 
    "following_count": 5,
    "followers_count": 4
}
```

Response fields:
`type` (string): the type of the response
`author` (string): display name of author
`followers` (array[int]): list of follower IDs
`following` (array[int]): list of following IDs
`mutual_follows` (array[int]): list of authors who are friends
`following_count` (int): number of authors followed
`followers_count` (int): number of followers

Example request:
```bash
curl http://localhost:8000/api/authors/5/follow_data/
```

### GET /api/stream/
When to use this:
Displays the public stream of entries for this node. Public entries appear from newest to oldest.

Why use it:
It allows you to view a list of all public entries across the platform.

Response Example:
```json
{
    "type": "stream",
    "items": [
        {
            "id": 1,
            "author": "Alice",
            "content": "This is a public post.",
            "published": "2025-10-18T12:30:00Z",
            "visibility": "public"
        },
        {
            "id": 2,
            "author": "Bob",
            "content": "Another public entry.",
            "published": "2025-10-17T15:45:00Z",
            "visibility": "public"
        }
    ]
}
```

Response Fields:
- type (string): The type of the response.
- items (array): A list of entry objects.
  - id (int): The entry ID.
  - author (string): Author of the entry.
  - content (string): Content of the entry.
  - published (string): Date and time when the entry was created.
  - visibility (string): Visibility of the entry (e.g., "public").

Example Request:
```bash
curl http://localhost:8000/api/stream/
```




### POST /api/authors/register/
When to use this:
Registers a new author into the system. The registration status is initially set to pending for admin approval.

Why use it:
It is used to create a new author account in the system.

Response Example:
```json
{
    "message": "Hi! We got your registration request successfully. We'll review it soon :)",
    "author": {
        "id": 5,
        "displayName": "Alice",
        "github": "https://github.com/alice",
        "profileImage": "http://example.com/alice.jpg",
        "registration_status": "pending"
    }
}
```

Response Fields:
- message (string): A success message.
- author (object): The newly registered author details.
  - id (int): Author's unique ID.
  - displayName (string): Display name of the author.
  - github (string): GitHub URL of the author.
  - profileImage (string): URL of the author's profile image.
  - registration_status (string): Registration status of the author (e.g., "pending").

Example Request:
```bash
curl -X POST http://localhost:8000/api/authors/register/ -d '{"displayName": "Alice", "github": "https://github.com/alice", "profileImage": "http://example.ca/alice.jpg"}'
```


### DELETE /api/authors/{author_id}/entries/{entry_id}/
When to use this:
Deletes a specific entry for an author.

Why use it:
It is used to remove a particular entry made by an author.

Response Example:
```json
{
    "detail": "Entry deleted successfully."
}
```

Response Fields:
- detail (string): Confirmation message that the entry was deleted.

Example Request:
```bash
curl -X DELETE http://localhost:8000/api/authors/5/entries/3/
```



GET /api/authors/{author_id}/entries/{entry_id}/comments/
When to use this:
Retrieve all comments for a specific entry.

Why use it:
It allows you to view all comments on a particular entry.

Response Example:
```json
{
    "type": "comments",
    "comments": [
        {
            "id": 1,
            "author": "Bob",
            "content": "Great post!",
            "published": "2025-10-18T13:00:00Z"
        },
        {
            "id": 2,
            "author": "Charlie",
            "content": "I agree, very insightful.",
            "published": "2025-10-18T14:00:00Z"
        }
    ]
}
```

Response Fields:
- type (string): The type of the response.
- comments (array): A list of comment objects.
  - id (int): The comment ID.
  - author (string): Author of the comment.
  - content (string): Content of the comment.
  - published (string): Date and time when the comment was created.

Example Request:
```bash
curl http://localhost:8000/api/authors/5/entries/3/comments/
```


### POST /api/authors/{author_id}/entries/{entry_id}/comments/
When to use this:
Adds a new comment to an entry.

Why use it:
It allows you to comment on an entry.

Response Example:
```json
{
    "id": 3,
    "author": "Alice",
    "content": "Thanks for the feedback!",
    "published": "2025-10-19T09:00:00Z"
}
```

Response Fields:
- id (int): The comment ID.
- author (string): The author of the comment.
- content (string): The content of the comment.
- published (string): The creation timestamp of the comment.

Example Request:
```bash
curl -X POST http://localhost:8000/api/authors/5/entries/3/comments/ -d '{"content": "Thanks for the feedback!"}'
```




### GET /api/authors/{author_id}/entries/{entry_id}/likes
When to use this:
Retrieve all likes for a specific entry.

Why use it:
It allows you to view who liked a particular entry.

Response Example:
```json
{
    "type": "likes",
    "likes": [
        {
            "author": "Bob",
            "published": "2025-10-18T12:30:00Z"
        },
        {
            "author": "Charlie",
            "published": "2025-10-18T13:00:00Z"
        }
    ]
}
```

Response Fields:
- type (string): The type of the response.
- likes (array): A list of like objects.
  - author (string): Author who liked the entry.
  - published (string): The timestamp of the like.

Example Request:
curl http://localhost:8000/api/authors/5/entries/3/likes

---

### POST /api/authors/{author_id}/entries/{entry_id}/likes
When to use this:
Likes a specific entry.

Why use it:
It allows you to like an entry.

Response Example:
```json
{
    "author": "Alice",
    "entry": "This is a public post.",
    "published": "2025-10-19T09:30:00Z"
}
```

Response Fields:
- author (string): The author who liked the entry.
- entry (string): The content of the liked entry.
- published (string): The timestamp of the like.

Example Request:
```bash
curl -X POST http://localhost:8000/api/authors/5/entries/3/likes
```


### DELETE /api/authors/{author_id}/entries/{entry_id}/likes
When to use this:
Unlikes a specific entry.

Why use it:
It allows you to remove a like from an entry.

Response Example:
```json
{
    "detail": "Like removed successfully."
}
```

Response Fields:
- detail (string): Confirmation message that the like was removed.

Example Request:
```bash
curl -X DELETE http://localhost:8000/api/authors/5/entries/3/likes
```


### GET /api/authors/{author_id}/comments/{comment_id}/likes
When to use this:
Retrieve all likes for a specific comment.

Why use it:
It allows you to view who liked a particular comment.

Response Example:
{
    "type": "likes",
    "likes": [
        {
            "author": "Bob",
            "published": "2025-10-18T12:30:00Z"
        },
        {
            "author": "Alice",
            "published": "2025-10-18T13:00:00Z"
        }
    ]
}

Response Fields:
- type (string): The type of the response.
- likes (array): A list of like objects.
  - author (string): Author who liked the comment.
  - published (string): The timestamp of the like.

Example Request:
curl http://localhost:8000/api/authors/5/comments/3/likes

---

### POST /api/authors/{author_id}/comments/{comment_id}/likes
When to use this:
Likes a specific comment.

Why use it:
It allows you to like a comment.

Response Example:
```json
{
    "author": "Alice",
    "comment": "Great post!",
    "published": "2025-10-19T09:30:00Z"
}
```

Response Fields:
- author (string): The author who liked the comment.
- comment (string): The content of the liked comment.
- published (string): The timestamp of the like.

Example Request:
```bash
curl -X POST http://localhost:8000/api/authors/5/comments/3/likes
```



### DELETE /api/authors/{author_id}/comments/{comment_id}/likes
When to use this:
Unlikes a specific comment.

Why use it:
It allows you to remove a like from a comment.

Response Example:
```json
{
    "detail": "Like removed successfully."
}
```

Response Fields:
- detail (string): Confirmation message that the like was removed.

Example Request:
```bash
curl -X DELETE http://localhost:8000/api/authors/5/comments/3/likes
```
