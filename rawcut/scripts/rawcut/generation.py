"""Opt-in text-to-image. Reserve the quoted USD amount before inference."""
import base64
import fcntl
import io
import re
import secrets
from decimal import Decimal

from PIL import Image

from .errors import E_PERMISSION, E_PROCESS, E_STATE, E_VALIDATION, StudioError
from .jsonio import atomic_write_bytes, now_iso, read_json, read_yaml, write_json
from .remote import request_json, secret

MODEL = "fal-ai/flux-1/schnell"
ESTIMATE = "https://api.fal.ai/v1/models/pricing/estimate"


def _usd(value):
    if not re.fullmatch(r"\d{1,9}(?:\.\d{1,9})?", str(value)) or Decimal(str(value)) <= 0:
        raise StudioError(E_VALIDATION, "expected a positive USD amount with at most 9 decimals")
    return Decimal(str(value))


def _reserve(ws, project, amount, limit, run_id):
    folder = ws.project_state_dir(project)
    ledger = ws.safe_path(folder / "generation.json")
    with ws.safe_path(folder / "generation.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            entries = read_json(ledger, [])
            if not isinstance(entries, list):
                raise ValueError
            spent = sum((_usd(row["reserved_usd"]) for row in entries), Decimal(0))
        except (ValueError, TypeError, KeyError, StudioError):
            raise StudioError(E_STATE, "cannot verify generation ledger") from None
        if spent + amount > limit:
            raise StudioError(E_PERMISSION, f"USD {limit} project limit exceeded ({spent} reserved, {amount} quoted)")
        entries.append(dict(id=run_id, at=now_iso(), model=MODEL, reserved_usd=str(amount)))
        write_json(ledger, entries)
    return limit - spent - amount


def generate(ws, project, prompt, max_usd, *, execute=False):
    permissions = read_yaml(ws.safe_path(ws.project_state_dir(project) / "intake.yaml"), {}).get("permissions", {})
    if permissions.get("paid_generation") is not True or permissions.get("cloud_upload") is not True:
        raise StudioError(E_PERMISSION, "requires explicit paid_generation and cloud_upload permission in intake")
    if not permissions.get("generation_budget_usd"):
        raise StudioError(E_PERMISSION, "set a positive permissions.generation_budget_usd in intake")
    cap = min(_usd(permissions["generation_budget_usd"]), _usd(max_usd))
    if not prompt.strip() or len(prompt) > 2000:
        raise StudioError(E_VALIDATION, "use a prompt of 1–2000 characters")
    key = secret("FAL_KEY")
    if key in prompt:
        raise StudioError(E_VALIDATION, "do not include credentials in prompts")
    headers = {"Authorization": "Key " + key}
    params = dict(prompt=prompt, image_size={"width": 768, "height": 1024}, num_images=1,
                  output_format="png", sync_mode=True, enable_safety_checker=True)
    quote = request_json(ESTIMATE, headers, {"items": [{"endpoint_id": MODEL, "input": params}]})
    if (quote.get("currency"), quote.get("status"), quote.get("confidence")) != ("USD", "complete", "exact"):
        raise StudioError(E_PERMISSION, "no complete, exact USD quote. Generation cancelled")
    amount = _usd(quote.get("cost_total"))
    if not execute:
        return dict(model=MODEL, quoted_usd=str(amount), project_limit_usd=str(cap), executed=False)
    run_id = secrets.token_hex(12)
    dest = ws.safe_path(ws.misc_dir(project) / "Generated" / (run_id + ".png"))
    side = ws.safe_path(str(dest) + ".provenance.json")
    remaining = _reserve(ws, project, amount, cap, run_id)
    result = request_json(f"https://fal.run/{MODEL}", headers, params)
    try:
        if result.get("has_nsfw_concepts") != [False] or len(result["images"]) != 1:
            raise ValueError
        url = result["images"][0]["url"]
        if not url.startswith("data:image/png;base64,"):
            raise ValueError
        data = base64.b64decode(url.split(",", 1)[1], validate=True)
        with Image.open(io.BytesIO(data)) as im:
            if im.format != "PNG" or im.size != (768, 1024):
                raise ValueError
            im.verify()
    except (AttributeError, TypeError, IndexError, KeyError, ValueError, OSError):
        raise StudioError(E_PROCESS, "blocked or invalid generated image. Budget reservation retained") from None
    meta = dict(source="fal.ai", model=MODEL, synthetic=True, parameters=params, created=now_iso(),
                estimated_usd=str(amount), id=run_id, attribution=f"Synthetic image · {MODEL} via fal.ai",
                restrictions="Verify output rights and provider terms before use.")
    write_json(side, meta)
    atomic_write_bytes(dest, data)
    return dict(path=ws.rel(dest), estimated_usd=str(amount), remaining_usd=str(remaining), executed=True)
