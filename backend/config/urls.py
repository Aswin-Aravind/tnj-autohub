from pathlib import Path
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import FileResponse, Http404
from django.urls import include, path, re_path
from django.views.static import serve
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView


def spa_index(request):
    index_file = Path(settings.FRONTEND_DIST_DIR) / "index.html"
    if not index_file.exists():
        raise Http404("Frontend build not found. Run 'npm run build' inside frontend/.")
    return FileResponse(open(index_file, "rb"), content_type="text/html")


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/", include("hub.urls")),
]

media_prefix = settings.MEDIA_URL.lstrip("/")
if media_prefix:
    urlpatterns += [
        re_path(
            rf"^{media_prefix}(?P<path>.*)$",
            serve,
            {"document_root": str(settings.MEDIA_ROOT)},
        )
    ]

# Serve built React frontend (single-URL mode for tunnels and free cloud hosting)
dist_dir = Path(settings.FRONTEND_DIST_DIR)
if dist_dir.exists():
    urlpatterns += [
        re_path(
            r"^assets/(?P<path>.*)$",
            serve,
            {"document_root": str(dist_dir / "assets")},
        ),
        path(
            "logo.png",
            serve,
            {"path": "logo.png", "document_root": str(dist_dir)},
        ),
        path(
            "sw.js",
            serve,
            {"path": "sw.js", "document_root": str(dist_dir)},
        ),
        re_path(r"^(?!api/|admin/|media/|static/|sw\.js$).*$", spa_index, name="spa-index"),
    ]
