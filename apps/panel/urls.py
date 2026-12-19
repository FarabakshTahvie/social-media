from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.panel import api, api_runs, views, views_leads, views_resume, views_social

router = DefaultRouter()
router.register("providers", api.ProviderViewSet)
router.register("keys", api.ApiKeyViewSet)
router.register("service-keys", api.ServiceKeyViewSet)
router.register("models", api.LLMModelViewSet)
router.register("profiles", api.ProfileViewSet)
router.register("calls", api.LLMCallViewSet)
router.register("runs", api_runs.RunViewSet)

urlpatterns = [
    # JSON API (DRF): automation, scripts, future clients
    path("api/", include(router.urls)),
    path("api/usage/", api.UsageView.as_view()),
    path("api/playground/", api.PlaygroundView.as_view()),
    path("media/<uuid:run_id>/<path:path>", api_runs.media),
    # HTML pages + htmx fragments (server-rendered)
    path("", views.studio, name="panel-home"),
    path("new/", views.run_new, name="panel-run-create"),
    path("uploads/", views.upload_create, name="panel-upload"),
    path("uploads/<uuid:pk>/", views.upload_file, name="panel-upload-file"),
    path("playground/", views.playground, name="panel-playground"),
    path("lab/", views.lab, name="panel-lab"),
    path("lab/new/", views.lab_new, name="panel-lab-new"),
    path("lab/<uuid:pk>/", views.lab_thread, name="panel-lab-thread"),
    path("lab/<uuid:pk>/send/", views.lab_send, name="panel-lab-send"),
    path("lab/<uuid:pk>/rename/", views.lab_rename, name="panel-lab-rename"),
    path("lab/<uuid:pk>/delete/", views.lab_delete, name="panel-lab-delete"),
    path("calls/<int:pk>/", views.call_detail, name="panel-call"),
    path("keys/", views.keys, name="panel-keys"),
    path("keys/provider/<int:pk>/base-url/", views.provider_base_url, name="panel-provider-url"),
    path("keys/service/<slug:slug>/base-url/", views.service_base_url, name="panel-service-url"),
    path("keys/<str:kind>/create/", views.key_create, name="panel-key-create"),
    path("keys/<str:kind>/<int:pk>/<str:action>/", views.key_action, name="panel-key-action"),
    path("network/", views.network, name="panel-network"),
    path("network/<str:action>/", views.network_action, name="panel-network-action"),
    path("social/", views_social.social, name="panel-social"),
    path("social/telegram/save/", views_social.telegram_save, name="panel-social-telegram-save"),
    path("social/telegram/test/", views_social.telegram_test, name="panel-social-telegram-test"),
    path("social/bale/save/", views_social.bale_save, name="panel-social-bale-save"),
    path("social/bale/test/", views_social.bale_test, name="panel-social-bale-test"),
    path("social/rubika/save/", views_social.rubika_save, name="panel-social-rubika-save"),
    path("social/rubika/test/", views_social.rubika_test, name="panel-social-rubika-test"),
    path("social/eitaa/save/", views_social.eitaa_save, name="panel-social-eitaa-save"),
    path("social/eitaa/test/", views_social.eitaa_test, name="panel-social-eitaa-test"),
    path("social/instagram/save/", views_social.instagram_save, name="panel-social-instagram-save"),
    path("social/instagram/test/", views_social.instagram_test, name="panel-social-instagram-test"),
    path("leads/", views_leads.leads_list, name="panel-leads"),
    path("leads/new/", views_leads.campaign_create, name="panel-leads-new"),
    path("leads/lead/<int:pk>/", views_leads.lead_detail, name="panel-lead-detail"),
    path("leads/<int:pk>/", views_leads.campaign_page, name="panel-lead-campaign"),
    path("leads/<int:pk>/save/", views_leads.campaign_save, name="panel-lead-save"),
    path("leads/<int:pk>/toggle/", views_leads.campaign_toggle, name="panel-lead-toggle"),
    path("leads/<int:pk>/delete/", views_leads.campaign_delete, name="panel-lead-delete"),
    path("leads/<int:pk>/run/", views_leads.campaign_run, name="panel-lead-run"),
    path("leads/<int:pk>/table/", views_leads.campaign_table, name="panel-lead-table"),
    path("leads/<int:pk>/export/", views_leads.campaign_export, name="panel-lead-export"),
    path("resume/", views_resume.resume, name="panel-resume"),
    path("resume/main/", views_resume.resume_main, name="panel-resume-main"),
    path("resume/preview/", views_resume.resume_preview, name="panel-resume-preview"),
    path("resume/thumb/", views_resume.resume_thumb, name="panel-resume-thumb"),
    path("resume/page/<slug:key>/<str:name>", views_resume.resume_page, name="panel-resume-page"),
    path("resume/pdf/", views_resume.resume_pdf, name="panel-resume-pdf"),
    path("resume/theme/", views_resume.resume_theme, name="panel-resume-theme"),
    path("resume/save/", views_resume.resume_save, name="panel-resume-save"),
    path(
        "resume/versions/<int:number>/<str:action>/",
        views_resume.resume_version_action,
        name="panel-resume-version",
    ),
    path("resume/images/", views_resume.resume_image_upload, name="panel-resume-images"),
    path(
        "resume/images/prune/", views_resume.resume_images_prune, name="panel-resume-images-prune"
    ),
    path("resume/image/<str:asset_id>/", views_resume.resume_image, name="panel-resume-image"),
    path(
        "resume/image/<str:asset_id>/delete/",
        views_resume.resume_image_delete,
        name="panel-resume-image-delete",
    ),
    path("resume/chat/", views_resume.resume_chat_new, name="panel-resume-chat-new"),
    path(
        "resume/chat/<uuid:pk>/delete/",
        views_resume.resume_chat_delete,
        name="panel-resume-chat-delete",
    ),
    path(
        "runs/<uuid:pk>/publish/<int:post_id>/approve/",
        views_social.publish_approve,
        name="panel-publish-approve",
    ),
    path(
        "runs/<uuid:pk>/publish/<int:post_id>/reject/",
        views_social.publish_reject,
        name="panel-publish-reject",
    ),
    path("models/", views.profiles, name="panel-models"),
    path("profiles/<int:pk>/<str:action>/", views.profile_action, name="panel-profile-action"),
    path("usage/", views.usage, name="panel-usage"),
    path("usage/table/", views.usage_table, name="panel-usage-table"),
    path("runs/", views.runs, name="panel-runs"),
    path("runs/<uuid:pk>/", views.run_detail, name="panel-run"),
    path("runs/<uuid:pk>/usage/", views.run_usage, name="panel-run-usage"),
    path("runs/<uuid:pk>/flow/", views.run_flow, name="panel-run-flow"),
    path("runs/<uuid:pk>/phase/<int:phase_id>/", views.run_phase, name="panel-run-phase"),
    path("runs/<uuid:pk>/action/<int:eid>/", views.run_action, name="panel-run-action"),
    path("runs/<uuid:pk>/preview/", views.run_preview, name="panel-run-preview"),
    path("runs/<uuid:pk>/download/", views.run_download, name="panel-run-download"),
    path("runs/<uuid:pk>/resume/", views.run_resume, name="panel-run-resume"),
    path("runs/<uuid:pk>/cancel/", views.run_cancel, name="panel-run-cancel"),
    path("runs/<uuid:pk>/continue/", views.run_continue, name="panel-run-continue"),
    path("runs/<uuid:pk>/fail-orphan/", views.run_fail_orphan, name="panel-run-fail-orphan"),
    path("runs/<uuid:pk>/chat/", views.run_chat, name="panel-run-chat"),
    path("skills/", views.skills_page, name="panel-skills"),
    path("skills/upload/", views.skill_upload, name="panel-skill-upload"),
    path("skills/matrix/", views.skill_matrix, name="panel-skill-matrix"),
    path("skills/<slug:slug>/bind/", views.skill_bind, name="panel-skill-bind"),
    path(
        "skills/<slug:slug>/v<int:number>/<str:action>/",
        views.skill_version_action,
        name="panel-skill-action",
    ),
    path("skills/<slug:slug>/logo/", views.skill_logo_upload, name="panel-skill-logo"),
    path(
        "skills/<slug:slug>/v<int:number>/files/<path:path>",
        views.skill_file,
        name="panel-skill-file",
    ),
]
