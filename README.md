# Databricks & Terraform

[![Python package](docs/assets/python.svg)](src/document_workflow/) [![uv project settings](docs/assets/uv.svg)](pyproject.toml) [![Terraform resources](docs/assets/terraform.svg)](infra/main.tf) [![Databricks bundle](docs/assets/databricks.svg)](bundle/databricks.yml) [![GitHub Actions workflow](docs/assets/githubactions.svg)](.github/workflows/demo.yml) [![Download release v0.1.0](docs/assets/release.svg)](https://github.com/glohalo/Databricks-Terraform/releases/tag/v0.1.0)

<!-- Technology marks from https://simpleicons.org/ . Each logo belongs to its respective owner. -->

[Live portfolio](https://glohalo.github.io/Databricks-Terraform/) · [Use your own document](#quick-start) · [Architecture](#architecture-and-engineering-decisions) · [Deploy the demo](#deploy-the-complete-infrastructure) · [Tests](#tests-and-deployment-evidence) · [Releases](#release-history)

## Project overview

Turn one UTF-8 text file into one embedding on Databricks. Check the document and storage before making a model request, then save the vector and its source checksum together in Unity Catalog.

**Have a notebook, two volumes and an embedding endpoint?** Follow the quick start. You can use your own file without cloning this repository or running Terraform.

**Want to reproduce the infrastructure?** The [automated demo](#deploy-the-complete-infrastructure) uses [my Spanish article](raw/profesores.txt), *El rol de los profesores en la era digital* by Gloria Carrascal. Terraform, deployment checks and tests still reference `raw/profesores.txt`. Changing a notebook path affects only your notebook run.

<a id="quick-start"></a>

## Quick start — use your own document

### 1. Install the package in a Databricks notebook

Run this in the first Python cell. The URL pins the v0.1.0 wheel and its SHA-256 checksum. If your workspace blocks GitHub downloads, upload the [wheel](https://github.com/glohalo/Databricks-Terraform/releases/download/v0.1.0/document_workflow-0.1.0-py3-none-any.whl) to a volume and use its `/Volumes/...` path with `%pip install`.

```python
%pip install "https://github.com/glohalo/Databricks-Terraform/releases/download/v0.1.0/document_workflow-0.1.0-py3-none-any.whl#sha256=f29f39e380beda35e6ea4512a4d369f12bbae941b19f51e94ad2e41d74a2c6a1"
```

If the new package is unavailable after installation, run `dbutils.library.restartPython()` in a separate cell before continuing. See [Databricks notebook-scoped libraries](https://docs.databricks.com/aws/en/libraries/notebooks-python-libraries).

### 2. Upload a UTF-8 text file

Choose a document small enough for **one request** to your [embedding endpoint](https://docs.databricks.com/aws/en/machine-learning/model-serving/query-embedding-models). The package sends the entire text to that endpoint. It does not split long documents into chunks.

**Before uploading**, run this command on your computer in the folder containing the original file. Save the 64-character result.

```bash
python -c "from hashlib import sha256; from pathlib import Path; print(sha256(Path('my_document.txt').read_bytes()).hexdigest())"
```

In Databricks, choose **New → Add or upload data → Upload files to a volume**. [Upload the original file](https://docs.databricks.com/aws/en/volumes/volume-files) to your input volume and copy its path. Choose an existing output volume too.

| Example path | Access needed |
| --- | --- |
| `/Volumes/my_catalog/my_schema/raw/my_document.txt` | Read the file. Uploading it yourself also requires write access. |
| `/Volumes/my_catalog/my_schema/processed` | Read, write and delete a temporary probe file, then save the result. |

You need `USE CATALOG` and `USE SCHEMA` on the parent objects, the corresponding [volume privileges](https://docs.databricks.com/aws/en/volumes/privileges), and permission to query the endpoint.

### 3. Validate the document and storage

Back in the notebook, replace both paths, the checksum and the endpoint name. Use the checksum from your computer so the probe can detect a change during upload.

```python
from pathlib import Path
from document_workflow import embeddings, processing

settings = {
    "source": Path("/Volumes/my_catalog/my_schema/raw/my_document.txt"),
    "expected_hash": "<SHA-256 of the original file>",
    "output_dir": Path("/Volumes/my_catalog/my_schema/processed"),
    "endpoint": "<embedding-endpoint-name>",
    "predict": embeddings.predict_databricks,
}

probe = processing.run(**settings, probe_only=True)
print(probe["probe"], probe["characters"])
```

Look for `passed` and the character count. This checks file integrity, nonempty UTF-8 text and storage access. It uses compute but makes no model request, so endpoint access is still untested.

### 4. Generate the embedding

Run this cell when you are ready to send the document to the model. The workflow repeats the checks, requests one embedding and verifies the saved JSON.

```python
import json

report = processing.run(**settings, probe_only=False)
output = settings["output_dir"] / (settings["source"].stem + ".json")
saved = json.loads(output.read_text(encoding="utf-8"))

print(output)
print(saved["model"], saved["dimensions"])
assert len(saved["embedding"]) == report["dimensions"]
assert saved["sha256"] == settings["expected_hash"]
```

For this example the output is `/Volumes/my_catalog/my_schema/processed/my_document.json`. It includes the vector, model, dimensions, source filename, checksum and character count. **Another full run with the same filename stem and output folder replaces that JSON file.**

## Architecture and engineering decisions

```mermaid
flowchart TD
    subgraph Storage["Unity Catalog"]
      TF["Terraform · embedding_demo"] --> Raw["raw / profesores.txt"]
      TF --> Out["processed / output volume"]
    end
    subgraph Delivery["GitHub Actions"]
      Tests["Test the Python package"] --> Wheel["Build the wheel with uv"]
      Wheel --> Deploy["Deploy the bundle and verify the upload"]
    end
    Deploy -->|Deployment probe| Job["Databricks job · import the package"]
    Manual["On-demand run"] --> Job
    Job --> Check{"Document and storage checks pass?"}
    Raw -.->|SHA-256 and UTF-8| Check
    Out -.->|Write, read and delete| Check
    Check -->|No| Stop["Stop before inference"]
    Check -->|Yes| Mode{"Probe only?"}
    Mode -->|Yes| Report["Verify version, imports and checksum"]
    Report -->|Mismatch| Stop
    Report -->|Match| Done["Deployment verified · no inference"]
    Mode -->|No| Qwen["Qwen3-Embedding-0.6B"]
    Qwen --> Save["Verify vector and read back saved JSON"]
    classDef success fill:#e1f4eb,stroke:#167464,color:#134539
    classDef error fill:#fff0eb,stroke:#b54831,color:#893318
    class Done,Save success
    class Stop error
```

| Layer | What it owns |
| --- | --- |
| [Terraform](infra/main.tf) | Schema, managed volumes, article upload, deletion protection and optional grants. Outputs supply the two paths and input hash. |
| [Python package](src/document_workflow/) | [Validation](src/document_workflow/validation.py) checks the source bytes and storage. [Processing](src/document_workflow/processing.py) runs the workflow. [Embeddings](src/document_workflow/embeddings.py) calls the model and checks the vector. |
| [Databricks Asset Bundle](bundle/databricks.yml) | Syncs the wheel and deploys the [notebook](bundle/embed.py), job parameters and serverless environment. |
| [Pipeline](pipeline.py) | Tests, infrastructure plan and apply, bundle validation and deployment, then a storage probe. No model request during deployment. |

I separated the storage probe from inference so deployment can verify access without regenerating the embedding. Both deployment paths build the wheel in `bundle/wheels/`, sync it to workspace files and check its uploaded size before starting the job.

<details>
<summary>How I moved the existing job from Terraform to a bundle</summary>

I bound the existing job using [bundle deployment bind](https://docs.databricks.com/aws/en/dev-tools/cli/bundle-commands#databricks-bundle-deployment-bind), then used Terraform [removed blocks](https://developer.hashicorp.com/terraform/language/block/removed) to release the job and notebook without deleting them. The original job ID and previous run history were preserved. The job now references the bundle copy. The old home notebook remains as an inactive copy. Do not bind the job again or run the old Terraform configuration.

</details>

### Why Qwen3-Embedding-0.6B?

I wanted one vector for the entire Spanish article. [Qwen3-Embedding-0.6B](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B) supports more than 100 languages and has a 32K-token context window. I could keep the original Spanish and send the full article in one request through the [Databricks endpoint](https://docs.databricks.com/aws/en/machine-learning/foundation-model-apis/supported-models) `databricks-qwen3-embedding-0-6b`.

The [saved result](examples/profesores.json) contains 1,024 numbers representing the document as a whole. For search results that point to a specific paragraph, I’d embed passages separately and keep their positions in the source.

<a id="deploy-or-run"></a>

## Deploy the complete infrastructure

Clone the repository or extract the [v0.1.0 project ZIP](https://github.com/glohalo/Databricks-Terraform/releases/download/v0.1.0/Databricks-Terraform-0.1.0.zip). Use the full project for the infrastructure and job definitions. Run the [local checks](#check-the-project) from the project root first.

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

Keep local plans, state and credentials private. The demo has no schedule.

<details>
<summary>Configure GitHub Actions for the existing job</summary>

### CI/CD

[GitHub Actions](.github/workflows/demo.yml) uses the same uv lockfile for both jobs. CI checks the Python package, the saved example, Terraform and the bundle schema. Deployment installs only the runtime dependencies. Pull requests run only these checks on hosted runners, without workspace secrets.

After checks pass, the owner can deploy from main by pushing a commit or starting the workflow manually. [The deployment step](deploy_bundle.py) verifies the document digest and the bound job ID, applies the saved bundle plan and runs a storage probe. It rejects a new job, deletion or replacement. The probe consumes compute without requesting another embedding. The job still uses the original personal workspace identity.

#### Infrastructure changes

Terraform state stays on the deployment machine. Run the local deployment command above for changes to infrastructure, permissions or the article. Update the three output secrets below if their values changed. The hosted runner deploys the bundle and leaves Terraform state on the deployment machine.

#### GitHub configuration

- Restrict the `personal` environment to the `main` branch. Set the repository variable `DEMO_CD_ENABLED` to `true` only after configuring the environment.
- Store `DATABRICKS_HOST`, `DEMO_JOB_ID` and `DATABRICKS_TOKEN` as environment secrets. Use a short-lived workspace token scoped to `jobs` and `workspace`. Keep tokens out of files and command arguments.
- Store the Terraform outputs `raw_file`, `source_hash` and `output_dir` as environment secrets `RAW_FILE`, `SOURCE_HASH` and `OUTPUT_DIR`.
- Renew the token before it expires or turn off deployment by setting `DEMO_CD_ENABLED` to `false`. CI continues independently. Treat changes to workflow and deployment code as privileged changes.

The workflow is restricted to this repository. A fork needs its own environment, owner check, workspace and deployment.

</details>

## Tests and deployment evidence

| Check | Verified result |
| --- | --- |
| [Automated tests](https://github.com/glohalo/Databricks-Terraform/actions/runs/50620979405/job/156198332181) | 15 tests passed at v0.1.0, including an isolated wheel import test. |
| [Databricks deployment](https://github.com/glohalo/Databricks-Terraform/actions/runs/50620979405/job/156198439885) | The serverless probe imported all three package modules from version 0.1.0 and verified the article and output volume. |
| [Example embedding](examples/profesores.json) | An earlier full run converted 6,519 characters into one 1,024-dimensional vector. The probe left it unchanged. |

The live results cover the repository example in my personal workspace. I tested the custom-document cells locally with the released wheel, a different UTF-8 file and a simulated endpoint. I have not run them in a second Databricks workspace.

### Check the project

Run from the root with [uv](https://docs.astral.sh/uv/), Python 3.13, Terraform 1.7+ and Databricks CLI 1.13.0. Checks run without workspace credentials. Package and provider installation needs internet access.

```powershell
uv sync --locked
uv run --locked python pipeline.py check
```

[pyproject.toml](pyproject.toml) defines the package and development tools. Commit [uv.lock](uv.lock) whenever dependencies change. The wheel contains the Python modules from `src/document_workflow`. The Databricks runtime supplies the SDK for model inference.

The [package test](tests/test_package.py) runs the notebook in an isolated Python interpreter with the built wheel. The remote probe checks the installed version, imported modules and document hash. Bump the package version for each new wheel release to avoid stale serverless caches.

### Install the Python package

[Download v0.1.0 from GitHub Releases](https://github.com/glohalo/Databricks-Terraform/releases/tag/v0.1.0) or install the wheel directly in a Python 3.10+ environment. You can use the validation functions locally without a Databricks account.

```bash
python -m pip install "https://github.com/glohalo/Databricks-Terraform/releases/download/v0.1.0/document_workflow-0.1.0-py3-none-any.whl#sha256=f29f39e380beda35e6ea4512a4d369f12bbae941b19f51e94ad2e41d74a2c6a1"
```

With uv, use `uv pip install` in place of `python -m pip install` in an activated virtual environment. Both commands check the wheel against the [published SHA-256 checksum](https://github.com/glohalo/Databricks-Terraform/releases/download/v0.1.0/SHA256SUMS).

Verify that all three modules import and the installed version is `0.1.0`.

```bash
python -c "from importlib.metadata import version; from document_workflow import processing, validation, embeddings; print(version('document-workflow'))"
```

## Release history

- [v0.1.0 — Reproducible Document Workflow](https://github.com/glohalo/Databricks-Terraform/releases/tag/v0.1.0) includes the wheel, source distribution, full project ZIP, example embedding, license and checksums.
