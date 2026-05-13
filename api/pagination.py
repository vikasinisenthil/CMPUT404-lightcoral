from rest_framework.pagination import PageNumberPagination

from api.serializers import CommentSerializer
from api.serializers import CommentsSerializer


class LightCoralPagination(PageNumberPagination):
    """
    Our pagination helper with 1-based indexing (Django already does one based indexing) 
    """
    # reference used: Pagination Documentation, https://www.django-rest-framework.org/api-guide/pagination/, Accessed November 2, 2025
    page_size = 3  
    page_size_query_param = 'size'  #  his is how we do ?size=40
    max_page_size = 100 
    page_query_param = 'page'  # this is how we do ?page=4

def paginate_comments(request, qs, entry_web=None):
    """
    Returns spec-format pagination for comments:
    type, id, web, page_number, size, count, src
    """
    try:
        page_number = int(request.GET.get("page", 1))
    except:
        page_number = 1

    try:
        size = int(request.GET.get("size", 5))
    except:
        size = 5

    start = (page_number - 1) * size
    end = start + size

    total = qs.count()
    items = qs[start:end]

    # build the structure to feed into serializer
    raw = {
        "id": request.build_absolute_uri(),
        "web": entry_web,
        "page_number": page_number,
        "size": size,
        "count": total,
        "src": items,  # pass QS items, serializer handles mapping
    }

    serializer = CommentsSerializer(raw)
    return serializer.data