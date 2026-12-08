from django.core.management.base import BaseCommand
from django.db import transaction

from apps.llm import seed
from apps.llm.models import LLMModel, Profile, ProfileStep, Provider


class Command(BaseCommand):
    help = "Create default providers, models and profiles (idempotent, never touches keys)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--force",
            action="store_true",
            help="Overwrite models and rebuild steps of seeded profiles.",
        )

    @transaction.atomic
    def handle(self, *args, force=False, **opts):
        providers = {}
        for d in seed.PROVIDERS:
            d = dict(d)
            slug = d.pop("slug")
            if force:
                obj, _ = Provider.objects.update_or_create(slug=slug, defaults=d)
            else:
                obj, _ = Provider.objects.get_or_create(slug=slug, defaults=d)
            providers[obj.slug] = obj
        for d in seed.MODELS:
            d = dict(d)
            slug, prov = d.pop("slug"), providers[d.pop("provider")]
            if force:
                LLMModel.objects.update_or_create(slug=slug, defaults={"provider": prov, **d})
            else:
                LLMModel.objects.get_or_create(slug=slug, defaults={"provider": prov, **d})
        for slug, (name, strategy, model_slugs) in seed.PROFILES.items():
            profile, created = Profile.objects.get_or_create(
                slug=slug, defaults={"name": name, "key_strategy": strategy}
            )
            if created or force:
                profile.steps.all().delete()
                for order, entry in enumerate(model_slugs, start=1):
                    ms, effort = (entry, "") if isinstance(entry, str) else entry
                    ProfileStep.objects.create(
                        profile=profile,
                        order=order,
                        model=LLMModel.objects.get(slug=ms),
                        effort=effort,
                    )
        self.stdout.write(
            self.style.SUCCESS(
                f"providers={Provider.objects.count()} models={LLMModel.objects.count()} "
                f"profiles={Profile.objects.count()}"
            )
        )
