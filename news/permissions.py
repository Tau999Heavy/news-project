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
    """Allow the Editor role or group, and system administrators."""

    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.has_editor_access


class IsEditorOrJournalist(BasePermission):
    """Allow editorial users and journalists with ownership-aware article access."""

    def has_permission(self, request, view):
        return request.user.is_authenticated and (
            request.user.has_editor_access
            or request.user.role == "journalist"
        )

    def has_object_permission(self, request, view, obj):
        if request.method == "DELETE":
            return obj.can_be_deleted_by(request.user)
        return obj.can_be_edited_by(request.user)
