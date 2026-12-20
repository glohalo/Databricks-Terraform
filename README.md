# Databricks & Terraform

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
| [Databricks Asset Bundle](bundle/databricks.yml) | Serverless job, [notebook](bundle/embed.py), endpoint, parameters, timeout and concurrency. The Databricks SDK comes with the runtime. |
| [Pipeline](pipeline.py) | Tests, infrastructure plan and apply, bundle validation and deployment, then a storage probe. No model request during deployment. |

The [cleaned article](raw/profesores.txt) retains the Spanish text. I removed the duplicate byline, repeated pull quotes and excess whitespace. The first personal workspace run produced [one 1,024-dimensional vector](examples/profesores.json) from 6,519 characters. The saved example is linked to the exact input by SHA-256. No chunking or vector index is involved.

## Check the project

Run from the root with Python 3.13, Terraform 1.7+ and Databricks CLI 1.13.0. The checks use no workspace credentials. Package and provider installation needs internet access.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe pipeline.py check
```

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
.\.venv\Scripts\python.exe pipeline.py deploy  # both layers and a probe
.\.venv\Scripts\python.exe pipeline.py probe   # only check the two volumes
.\.venv\Scripts\python.exe pipeline.py run     # generate and replace the embedding
```

For a **fresh workspace only**, start in a clean checkout with no existing state or DEMO_JOB_ID. Confirm the schema name is unused and run `python pipeline.py bootstrap` with the virtual environment active. Save the job ID from the bundle summary. The identity needs permission to create the schema, use serverless jobs and query the [embedding endpoint](https://docs.databricks.com/aws/en/machine-learning/foundation-model-apis/supported-models). The probe uses compute. Only a full run requests model inference.

The owner already has access. For a separate runner, `TF_VAR_runner_principal` optionally grants schema use, read access to raw and read/write access to processed. The principal must already have catalog access. This setting does not change the job identity or grant endpoint access.

## CI/CD

[GitHub Actions](.github/workflows/demo.yml) runs tests, Ruff, Terraform checks and CLI schema validation on pull requests and pushes to main. Deployment is opt-in. The local deployment runs the same checks. It rejects resource deletions and replacements, unexpected jobs and changes to the bound job ID. Terraform applies before the bundle. If the second step fails, inspect the error and rerun after fixing it.

The optional deployment job targets a trusted, private repository and a dedicated Windows runner. This keeps the original personal workspace identity and persistent Terraform state. Do not register this runner on a public repository or use it for untrusted pull requests.

1. Protect main and the `personal` environment. Restrict its deployments to main and configure a reviewer. Set up a trusted runner with the `databricks-demo` label, PowerShell 7, Python, Terraform, the Databricks CLI and the same authenticated profile.
2. Set environment variables in GitHub Actions for `DATABRICKS_CONFIG_PROFILE`, `DEMO_CATALOG`, `DEMO_JOB_ID` and `TF_STATE_PATH`. The last value points to the existing absolute path of `infra/terraform.tfstate` outside the disposable runner checkout. Use a single state file. Never commit it, copy it into the runner checkout or run concurrent deployments.
3. Set the repository variable `DEMO_CD_ENABLED` to `true` when ready. Pushes to main and manual dispatches on main then deploy after the checks pass. Leave this off for a public portfolio.

## Migration record

I bound the existing job using [bundle deployment bind](https://docs.databricks.com/aws/en/dev-tools/cli/bundle-commands#databricks-bundle-deployment-bind), then used Terraform [removed blocks](https://developer.hashicorp.com/terraform/language/block/removed) to release the job and notebook without deleting them. The original job ID and previous run history were preserved. The job now references the bundle copy. The old home notebook remains as an inactive copy. Do not bind the job again or run the old Terraform configuration.

Keep local plans, state and credentials private. The demo has no schedule. Each full run overwrites only the demo result in the processed volume.
