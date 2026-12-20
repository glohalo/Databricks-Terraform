# Databricks & Terraform

[Install the package](#install-the-python-package) · [Deploy the job](#deploy-or-run) · [Releases](https://github.com/glohalo/Databricks-Terraform/releases)

One Spanish article, one document embedding. I used *El rol de los profesores en la era digital* by Gloria Carrascal (12 April 2025) to test whether a job can verify its input and storage before making a model request.

```text
Terraform                         Databricks bundle
  workspace.embedding_demo          job: Databricks & Terraform
  ├─ raw/profesores.txt ──────────► check SHA-256, UTF-8 and storage
  │                                     │
  │                                probe_only? ── yes → stop
  │                                     │ no
  │                                embed the article once
  └─ processed/profesores.json ◄── verify one numeric vector
```

| Layer | What it owns |
| --- | --- |
| [Terraform](infra/main.tf) | Schema, managed volumes, article upload, deletion protection and optional grants. Outputs supply the two paths and input hash. |
| [Python package](src/document_workflow/) | [Validation](src/document_workflow/validation.py) checks the source bytes and storage. [Processing](src/document_workflow/processing.py) runs the workflow. [Embeddings](src/document_workflow/embeddings.py) calls the model and checks the vector. |
| [Databricks Asset Bundle](bundle/databricks.yml) | Syncs the wheel and deploys the [notebook](bundle/embed.py), job parameters and serverless environment. |
| [Pipeline](pipeline.py) | Tests, infrastructure plan and apply, bundle validation and deployment, then a storage probe. No model request during deployment. |

The [cleaned article](raw/profesores.txt) retains the Spanish text. I removed the duplicate byline, repeated pull quotes and excess whitespace. The first personal workspace run produced [one 1,024-dimensional vector](examples/profesores.json) from 6,519 characters. The saved example is linked to the exact input by SHA-256. No chunking or vector index is involved.

## Install the Python package

[Download v0.1.0 from GitHub Releases](https://github.com/glohalo/Databricks-Terraform/releases/tag/v0.1.0) or install the wheel directly in a Python 3.10+ environment. You can use the validation functions locally without a Databricks account.

```bash
python -m pip install "https://github.com/glohalo/Databricks-Terraform/releases/download/v0.1.0/document_workflow-0.1.0-py3-none-any.whl#sha256=f29f39e380beda35e6ea4512a4d369f12bbae941b19f51e94ad2e41d74a2c6a1"
```

With uv, use `uv pip install` in place of `python -m pip install` in an activated virtual environment. Both commands check the wheel against the [published SHA-256 checksum](https://github.com/glohalo/Databricks-Terraform/releases/download/v0.1.0/SHA256SUMS).

Verify that all three modules import and the installed version is `0.1.0`.

```bash
python -c "from importlib.metadata import version; from document_workflow import processing, validation, embeddings; print(version('document-workflow'))"
```

The wheel contains the Python library. For Terraform, the Databricks job and the example files, use the [full project ZIP](https://github.com/glohalo/Databricks-Terraform/releases/download/v0.1.0/Databricks-Terraform-0.1.0.zip) and follow [Deploy or run](#deploy-or-run). The deployed notebook uses the Databricks SDK provided by its runtime.

## Check the project

Run from the root with [uv](https://docs.astral.sh/uv/), Python 3.13, Terraform 1.7+ and Databricks CLI 1.13.0. Checks run without workspace credentials. Package and provider installation needs internet access.

```powershell
uv sync --locked
uv run --locked python pipeline.py check
```

[pyproject.toml](pyproject.toml) defines the package and development tools. Commit [uv.lock](uv.lock) whenever dependencies change. The wheel contains the Python modules from `src/document_workflow`. The Databricks runtime supplies the SDK for model inference.

The [package test](tests/test_package.py) builds a wheel and runs the notebook in an isolated Python interpreter without site packages or the source checkout. Both deployment paths build the wheel in `bundle/wheels/` before planning. The bundle syncs it into workspace files. The pipeline checks the uploaded size before the serverless job installs it. The probe returns the installed version, the imported module names and the document hash. The deployment fails if they differ from the expected values. Bump the package version for each new wheel release to avoid stale serverless caches.

## Deploy or run

Choose a named CLI profile and existing catalog. Use the same identity and local state on every deployment. The bundle stores its state in the deployer's home directory. A different user gets a separate deployment.

```powershell
$env:DATABRICKS_CONFIG_PROFILE = "personal"  # replace with your CLI profile
$env:TF_VAR_catalog = "workspace"
databricks current-user me --profile $env:DATABRICKS_CONFIG_PROFILE
```

For the **existing deployment**, use the job ID shown in Jobs & Pipelines. Run only the command you need.

```powershell
$env:DEMO_JOB_ID = "<existing job ID>"
uv run --locked python pipeline.py deploy  # both layers and a probe
uv run --locked python pipeline.py probe   # only check the two volumes
uv run --locked python pipeline.py run     # generate and replace the embedding
```

For a **fresh workspace only**, start in a clean checkout with no existing state or DEMO_JOB_ID. Confirm the schema name is unused and run `uv run --locked python pipeline.py bootstrap`. Save the job ID from the bundle summary. The identity needs permission to create the schema, use serverless jobs and query the [embedding endpoint](https://docs.databricks.com/aws/en/machine-learning/foundation-model-apis/supported-models). The probe uses compute. Only a full run requests model inference.

The owner already has access. For a separate runner, `TF_VAR_runner_principal` optionally grants schema use, read access to raw and read/write access to processed. The principal must already have catalog access. This setting does not change the job identity or grant endpoint access.

## CI/CD

[GitHub Actions](.github/workflows/demo.yml) uses the same uv lockfile for both jobs. CI checks the Python package, the saved example, Terraform and the bundle schema. Deployment installs only the runtime dependencies. Pull requests run only these checks on hosted runners, without workspace secrets.

After checks pass, the owner can deploy from main by pushing a commit or starting the workflow manually. [The deployment step](deploy_bundle.py) verifies the document digest and the bound job ID, applies the saved bundle plan and runs a storage probe. It rejects a new job, deletion or replacement. The probe consumes compute without requesting another embedding. The job still uses the original personal workspace identity.

### Infrastructure changes

Terraform state stays on the deployment machine. Run the local deployment command above for changes to infrastructure, permissions or the article. Update the three output secrets below if their values changed. A runner with a fresh checkout never applies a second copy of this infrastructure.

### GitHub configuration

- Restrict the `personal` environment to the `main` branch. Set the repository variable `DEMO_CD_ENABLED` to `true` only after configuring the environment.
- Store `DATABRICKS_HOST`, `DEMO_JOB_ID` and `DATABRICKS_TOKEN` as environment secrets. Use a short-lived workspace token scoped to `jobs` and `workspace`. Keep tokens out of files and command arguments.
- Store the Terraform outputs `raw_file`, `source_hash` and `output_dir` as environment secrets `RAW_FILE`, `SOURCE_HASH` and `OUTPUT_DIR`.
- Renew the token before it expires or turn off deployment by setting `DEMO_CD_ENABLED` to `false`. CI continues independently. Treat changes to workflow and deployment code as privileged changes.

The workflow is restricted to this repository. A fork needs its own environment, owner check, workspace and deployment.

## Migration record

I bound the existing job using [bundle deployment bind](https://docs.databricks.com/aws/en/dev-tools/cli/bundle-commands#databricks-bundle-deployment-bind), then used Terraform [removed blocks](https://developer.hashicorp.com/terraform/language/block/removed) to release the job and notebook without deleting them. The original job ID and previous run history were preserved. The job now references the bundle copy. The old home notebook remains as an inactive copy. Do not bind the job again or run the old Terraform configuration.

Keep local plans, state and credentials private. The demo has no schedule. Each full run overwrites only the demo result in the processed volume.
