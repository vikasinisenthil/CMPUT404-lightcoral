from django.shortcuts import get_object_or_404
from api.models import Author
from api.views.utils import get_last_serial_from_fqid

def current_author(request):
    """
    this is a context processor to add current_author to all templates automatically so we dont have to manually pass it in every view, and we just manage auth through this file directly
    """
    if not request.user.is_authenticated:
        return  {'current_author': None, "current_author_serial": None}
    
    # the django_user needs to have an Author obj associated with it (defensive since when we first made Author objs we didn't have the django_user for auth)
    try:
        if hasattr(request.user, 'author'):
            curr_auth = request.user.author
            curr_auth_serial = get_last_serial_from_fqid(curr_auth.id)
            return {
                'current_author': curr_auth,
                "current_author_serial": curr_auth_serial
                }
    except Author.DoesNotExist:
        pass
    
    return {'current_author': None, "current_author_serial": None}

