from rest_framework.decorators import api_view, permission_classes
from rest_framework import status, permissions
from rest_framework.response import Response
from django.shortcuts import get_object_or_404
from django.utils.http import http_date
from django.utils.timezone import now
from django.views.decorators.http import require_http_methods
from django.http import HttpResponse, HttpResponseNotFound
from ..models import Author, Entry, Comment, Like, CommentLike, Follow
from ..serializers import AuthorSerializer, EntrySerializer, CommentSerializer, LikeSerializer, CommentLikeSerializer, FollowSerializer
from django.db import IntegrityError
from django.contrib.auth.models import User
from django.contrib.auth import authenticate, login, logout
import base64
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie

import json
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from django.conf import settings
from django.utils.crypto import constant_time_compare

@api_view(['GET'])
@permission_classes([permissions.AllowAny])
def api_root(request):
    """
    API root endpoint, just a welcome message so its not a 404
    """
    return Response({
        "message": "Hi! This is the API for the LightCoral Social Network. Please refer to the API_DOCUMENTATION.md for more information on our endpoints.",
    })

@api_view(['GET'])
@permission_classes([permissions.AllowAny])
@ensure_csrf_cookie
def get_csrf_for_api(request):
    return Response({"detail": "The CSFR Cookie has been set now."})
#TODO implement follow request using general Inbox POST method