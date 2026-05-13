from api.models import Follow, Node
from api.serializers import FollowSerializer, NodeSerializer

def follow_requests_context(request):
    if request.user.is_authenticated and hasattr(request.user, 'author'):
        follow_requests = Follow.objects.filter(
            followee=request.user.author,
            status=Follow.STATUS_PENDING
        ).select_related("follower", "followee").order_by("-published")

        serializer = FollowSerializer(follow_requests, many=True)
        return {'follow_requests': serializer.data}
    else:
        return {'follow_requests': []}


def connected_nodes_context(request):
    if request.user.is_authenticated and hasattr(request.user, 'author'):
        connected_nodes = Node.objects.filter(
            disabled=False,
        )

        serializer = NodeSerializer(connected_nodes, many=True)
        return {'connected_nodes': serializer.data}
    else:
        return {'connected_nodes': []}
