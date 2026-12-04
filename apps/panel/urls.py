from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.panel import api, views

router = DefaultRouter()
router.register("providers", api.ProviderViewSet)
router.register("keys", api.ApiKeyViewSet)
router.register("service-keys", api.ServiceKeyViewSet)
router.register("models", api.LLMModelViewSet)
router.register("profiles", api.ProfileViewSet)
router.register("calls", api.LLMCallViewSet)

urlpatterns = [
    # JSON API (DRF): automation, scripts, future clients
    path("api/", include(router.urls)),
    path("api/usage/", api.UsageView.as_view()),
    path("api/playground/", api.PlaygroundView.as_view()),
    # HTML pages + htmx fragments (server-rendered)
    path("", views.playground, name="panel-home"),
    path("playground/", views.playground, name="panel-playground"),
    path("playground/send/", views.playground_send, name="panel-pg-send"),
    path("calls/<int:pk>/", views.call_detail, name="panel-call"),
    path("keys/", views.keys, name="panel-keys"),
    path("keys/<str:kind>/create/", views.key_create, name="panel-key-create"),
    path("keys/<str:kind>/<int:pk>/<str:action>/", views.key_action, name="panel-key-action"),
    path("models/", views.profiles, name="panel-models"),
    path("profiles/<int:pk>/<str:action>/", views.profile_action, name="panel-profile-action"),
    path("usage/", views.usage, name="panel-usage"),
    path("usage/table/", views.usage_table, name="panel-usage-table"),
]
