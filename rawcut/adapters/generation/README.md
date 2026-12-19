# Optional image generation

This adapter requests one 768×1024 PNG from [fal FLUX.1 schnell](https://fal.ai/models/fal-ai/flux-1/schnell/api). It sends a text prompt and fixed image settings. Never include private information or keys in a prompt. The prompt will be stored in the local provenance file.

After explicit user authorization for the prompt, provider and spending limit, set `FAL_KEY` in the environment and configure the project's `.studio/projects/P/intake.yaml`. The default budget is zero. Each `bin/rawcut intake -p P` refresh reloads permissions from workspace settings and the project's `project.yaml`, clearing any one-off edits to the intake file.

```yaml
permissions:
  cloud_upload: true
  paid_generation: true
  generation_budget_usd: 0.10
```

Get an estimate first. This sends the prompt to the provider's [pricing API](https://fal.ai/docs/documentation/model-apis/pricing).

```sh
bin/rawcut generate -p P --prompt "Rain on an empty street at dusk" --max-usd 0.10
```

Only add `--execute` to authorize one inference. Rawcut requests a fresh, complete, exact USD quote and reserves that amount in the locked per-project `generation.json` before calling inference. The smaller of the two limits applies to cumulative reservations. Partial estimates and invalid pricing fail closed. An interrupted request retains its reservation because it may have been billed. Reconcile the ledger with the provider before making any manual corrections.

This local limit applies to quoted costs for this project. Provider billing is authoritative. Set a provider-side cap for any strict account-wide limit. Inspect the image and licensing before editing. The adjacent sidecar records the model, parameters, estimate and synthetic origin. Delivery lists generated assets with unresolved commercial rights pending review.

Video generation and voice cloning are outside this adapter. [Local narration and images](../../workflows/studio.md#narration-and-dubbing) need no key or budget. Disclose both as synthetic.
