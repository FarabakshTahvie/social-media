from apps.workflows.models import RunEvent


def emit(run_id, type: str, *, agent: str = "", node: str = "", llm_call_id=None, **payload):
    return RunEvent.objects.create(
        run_id=run_id, type=type, agent=agent, node=node, llm_call_id=llm_call_id, payload=payload
    )


def step(run_id, label: str, **kw):
    return emit(run_id, "step", label=label, **kw)
