"""Sphinx configuration for offline-buildable News Project documentation."""

import os
import sys
from pathlib import Path

import django

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "news_project.settings")
django.setup()

project = "News Project"
author = "Milan David Svoboda"
copyright = "2026, Milan David Svoboda"
release = "1.0"

extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.napoleon",
    "sphinx.ext.viewcode",
]
autodoc_member_order = "bysource"
autodoc_typehints = "description"
# All project modules are documented at their canonical locations. Following
# imported class aliases can make source backlinks target the alias's module.
viewcode_follow_imported_members = False
autodoc_default_options = {
    "members": True,
    "undoc-members": False,
    "show-inheritance": True,
}
nitpicky = True
exclude_patterns = []
templates_path = []
html_static_path = ["_static"]
html_css_files = ["custom.css"]
html_theme = "sphinx_rtd_theme"
html_title = "News Project documentation"
html_short_title = "News Project"
html_theme_options = {"collapse_navigation": False, "navigation_depth": 3}
html_last_updated_fmt = "%d %B %Y"


def render_external_bases(app, name, obj, options, bases):
    """Keep project bases linked and display external bases as literal names.

    Django and DRF inventories are not bundled with this project. Rendering
    their base classes as code keeps inheritance visible without creating
    unresolved external cross-references or requiring a network connection.
    """
    for index, base in enumerate(bases):
        module = getattr(base, "__module__", "")
        if module and not module.startswith("news.") and module not in {
            "news", "builtins", "typing",
        }:
            qualified = getattr(base, "__qualname__", str(base))
            bases[index] = f"``{module}.{qualified}``"


def setup(app):
    app.connect("autodoc-process-bases", render_external_bases)
    return {"parallel_read_safe": True, "parallel_write_safe": True}
