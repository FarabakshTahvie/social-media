import json


def toast(resp, text: str, kind: str = "info"):
    """Queue a toast in the browser through htmx's HX-Trigger event.

    HTTP headers are latin-1, so the payload must stay ASCII: ensure_ascii=True turns
    Persian text into \\uXXXX escapes, which is still valid JSON for htmx's JSON.parse.
    With ensure_ascii=False the header gets MIME-encoded and htmx cannot decode it.
    """
    resp["HX-Trigger"] = json.dumps({"toast": {"kind": kind, "text": text}})
    return resp
