"""Custom permission classes for the News Project."""

from rest_framework.permissions import (
    BasePermission,
)


class IsReader(BasePermission):
    """Allow readers only."""

    def has_permission(
        self,
        request,
        view,
    ):

        return (
            request.user.is_authenticated
            and request.user.role
            == "reader"
        )


class IsJournalist(BasePermission):
    """Allow journalists only."""

    def has_permission(
        self,
        request,
        view
    ):
        return (
            request.user.is_authenticated
            and request.user.role
            == "journalist"
        )


class IsEditor(BasePermission):
    """Allow editors only."""

    def has_permission(
        self,
        request,
        view
    ):
        return (
            request.user.is_authenticated
            and request.user.role
            == "editor"
        )


class IsEditorOrJournalist(
    BasePermission
):
    """Allow editors or journalists."""

    def has_permission(
        self,
        request,
        view
    ):
        return (
            request.user.is_authenticated
            and request.user.role in [
                "editor",
                "journalist",
            ]
        )
