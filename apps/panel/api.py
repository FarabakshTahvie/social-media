from django.db import transaction
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.llm import router
from apps.llm.errors import AllAttemptsFailed, LLMError
from apps.llm.keytest import test_key
from apps.llm.models import (
    ApiKey,
    LLMCall,
    LLMModel,
    Profile,
    ProfileStep,
    Provider,
    StepKey,
)
from apps.panel.usage import summarize
from apps.services.keytest import test_service_key
from apps.services.models import ServiceKey


class ProviderSerializer(serializers.ModelSerializer):
    class Meta:
        model = Provider
        fields = "__all__"


class ApiKeySerializer(serializers.ModelSerializer):
    secret = serializers.CharField(write_only=True, required=False)  # never returned
    masked = serializers.CharField(read_only=True)

    class Meta:
        model = ApiKey
        fields = [
            "id",
            "provider",
            "label",
            "secret",
            "masked",
            "priority",
            "status",
            "cooldown_until",
            "fail_count",
            "last_error",
            "last_used_at",
        ]
        read_only_fields = ["status", "cooldown_until", "fail_count", "last_error", "last_used_at"]

    def validate(self, attrs):
        if self.instance is None and not attrs.get("secret"):
            raise serializers.ValidationError({"secret": "required"})
        return attrs


class ServiceKeySerializer(ApiKeySerializer):
    class Meta:
        model = ServiceKey
        fields = [
            "id",
            "service",
            "label",
            "secret",
            "masked",
            "priority",
            "status",
            "cooldown_until",
            "fail_count",
            "last_error",
            "last_used_at",
            "calls_total",
        ]
        read_only_fields = [
            "status",
            "cooldown_until",
            "fail_count",
            "last_error",
            "last_used_at",
            "calls_total",
        ]


class LLMModelSerializer(serializers.ModelSerializer):
    class Meta:
        model = LLMModel
        fields = "__all__"


class StepSerializer(serializers.ModelSerializer):
    keys = serializers.SerializerMethodField()
    model_slug = serializers.CharField(source="model.slug", read_only=True)

    class Meta:
        model = ProfileStep
        fields = [
            "id",
            "order",
            "model",
            "model_slug",
            "keys",
            "on_error",
            "effort",
            "params",
            "max_retries_same",
            "timeout_s",
        ]

    def get_keys(self, obj):
        return list(obj.stepkey_set.order_by("order").values_list("key_id", flat=True))


class ProfileSerializer(serializers.ModelSerializer):
    steps = StepSerializer(many=True, read_only=True)

    class Meta:
        model = Profile
        fields = [
            "id",
            "slug",
            "name",
            "description",
            "key_strategy",
            "max_attempts",
            "is_active",
            "steps",
        ]


class StepInput(serializers.Serializer):
    model = serializers.PrimaryKeyRelatedField(queryset=LLMModel.objects.all())
    keys = serializers.ListField(child=serializers.IntegerField(), required=False, default=list)
    on_error = serializers.JSONField(required=False, default=dict)
    effort = serializers.CharField(required=False, allow_blank=True, default="", max_length=20)
    params = serializers.JSONField(required=False, default=dict)
    max_retries_same = serializers.IntegerField(required=False, default=1, min_value=0)
    timeout_s = serializers.IntegerField(required=False, default=120, min_value=5)


class LLMCallListSerializer(serializers.ModelSerializer):
    model_name = serializers.CharField(source="model.display_name", default="", read_only=True)
    key_label = serializers.CharField(source="key.label", default="", read_only=True)

    class Meta:
        model = LLMCall
        exclude = ["request", "response", "params"]


class LLMCallDetailSerializer(LLMCallListSerializer):
    class Meta:
        model = LLMCall
        fields = "__all__"


class ProviderViewSet(viewsets.ModelViewSet):
    queryset = Provider.objects.all()
    serializer_class = ProviderSerializer


class ApiKeyViewSet(viewsets.ModelViewSet):
    queryset = ApiKey.objects.select_related("provider")
    serializer_class = ApiKeySerializer

    @action(detail=True, methods=["post"])
    def reset(self, request, pk=None):
        k = self.get_object()
        k.status, k.cooldown_until, k.fail_count, k.last_error = "ok", None, 0, ""
        k.save()
        return Response(self.get_serializer(k).data)

    @action(detail=True, methods=["post"])
    def test(self, request, pk=None):
        return Response(test_key(self.get_object()))


class ServiceKeyViewSet(ApiKeyViewSet):
    queryset = ServiceKey.objects.all()
    serializer_class = ServiceKeySerializer

    @action(detail=True, methods=["post"])
    def test(self, request, pk=None):
        return Response(test_service_key(self.get_object()))


class LLMModelViewSet(viewsets.ModelViewSet):
    queryset = LLMModel.objects.select_related("provider")
    serializer_class = LLMModelSerializer


class ProfileViewSet(viewsets.ModelViewSet):
    queryset = Profile.objects.prefetch_related("steps__model")
    serializer_class = ProfileSerializer

    @action(detail=True, methods=["put"])
    def steps(self, request, pk=None):
        """Replace the whole ordered step list atomically (what the drag-and-drop UI sends)."""
        profile = self.get_object()
        ser = StepInput(data=request.data, many=True)
        ser.is_valid(raise_exception=True)
        with transaction.atomic():
            profile.steps.all().delete()
            for order, d in enumerate(ser.validated_data, start=1):
                step = ProfileStep.objects.create(
                    profile=profile,
                    order=order,
                    model=d["model"],
                    on_error=d["on_error"],
                    effort=d["effort"].strip().lower(),
                    params=d["params"],
                    max_retries_same=d["max_retries_same"],
                    timeout_s=d["timeout_s"],
                )
                for i, key_id in enumerate(d["keys"]):
                    StepKey.objects.create(step=step, key_id=key_id, order=i)
        return Response(ProfileSerializer(profile).data)


class LLMCallViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = LLMCall.objects.select_related("model", "key")

    def get_serializer_class(self):
        return LLMCallDetailSerializer if self.action == "retrieve" else LLMCallListSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        p = self.request.query_params
        for f in ("run_id", "profile", "agent"):
            if p.get(f):
                qs = qs.filter(**{f: p[f]})
        if p.get("ok") in ("0", "1"):
            qs = qs.filter(ok=p["ok"] == "1")
        return qs


class UsageView(APIView):
    """Token and cost totals, grouped by model, key and profile. ?run_id=... or ?days=7"""

    def get(self, request):
        return Response(
            summarize(request.query_params.get("run_id"), int(request.query_params.get("days", 7)))
        )


class PlaygroundView(APIView):
    def post(self, request):
        profile = request.data.get("profile", "chat")
        messages = request.data.get("messages") or []
        if not messages:
            return Response({"error": "messages required"}, status=400)
        try:
            res = router.generate(
                profile, messages, params=request.data.get("params"), agent="playground"
            )
        except AllAttemptsFailed as e:
            return Response({"error": "all attempts failed", "attempts": e.attempts}, status=502)
        except LLMError as e:
            return Response({"error": e.kind, "detail": e.message}, status=502)
        call = LLMCall.objects.select_related("model", "key").get(pk=res.call_id)
        return Response(
            {
                "text": res.text,
                "call_id": call.pk,
                "model": call.model.display_name,
                "key": call.key.label,
                "attempt": call.attempt,
                "usage": {
                    "input": res.usage.input_tokens,
                    "output": res.usage.output_tokens,
                    "reasoning": res.usage.reasoning_tokens,
                    "cached": res.usage.cached_tokens,
                },
                "latency_ms": call.latency_ms,
            },
            status=status.HTTP_200_OK,
        )
