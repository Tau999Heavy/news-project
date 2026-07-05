"""Admin configuration for the news application."""

from django.contrib import admin

from .models import (
    CustomUser,
    Publisher,
    Article,
    Newsletter,
    ApprovedArticleLog,
)


admin.site.register(CustomUser)
admin.site.register(Publisher)
admin.site.register(Article)
admin.site.register(Newsletter)
admin.site.register(ApprovedArticleLog)
