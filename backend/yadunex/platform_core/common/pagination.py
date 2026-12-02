from rest_framework import pagination
from rest_framework.response import Response


class DefaultPagination(pagination.PageNumberPagination):
    page_size = 50
    page_size_query_param = "page_size"
    max_page_size = 200

    def get_paginated_response(self, data):
        return Response(
            {
                "data": data,
                "page": {
                    "number": self.page.number,
                    "size": self.get_page_size(self.request),
                    "total": self.page.paginator.count,
                    "has_more": self.page.has_next(),
                },
            }
        )
