# Databricks & Terraform

Can the job read the right document and write to storage before it calls a model?

This small Databricks job turns Gloria Carrascal’s Spanish article *El rol de los profesores en la era digital* (12 April 2025) into one document embedding. The vector represents the whole article. There is no chunking, vector index or chatbot.

```text
Terraform  →  schema + volumes + article + notebook + serverless job
                                   │
                     raw/profesores.txt
                                   ↓
                     Check SHA-256 and UTF-8
                     Test processed write/read/delete
                                   ↓
                     One multilingual model request
                                   ↓
                     processed/profesores.json
```

The [input](raw/profesores.txt) preserves the Spanish text. Duplicate attribution, repeated pull quotes and extra whitespace were removed. The [notebook](embed.py) checks the exact file hash supplied by [Terraform](infra/main.tf). A failed check stops the job before the model call.

## Verified example

In a personal Databricks workspace, the probe passed and the job converted the complete 6,519-character article into [one 1,024-dimensional vector](examples/profesores.json). I downloaded both volume files, compared the input byte for byte with the original demo file and verified every value in the output. A second Terraform plan found no changes.

## Run locally

Python 3.10+ and the standard library are enough for the unit tests. The tests check the saved example and use a fake model and temporary storage for the job logic. They never call Databricks.

```powershell
python -m unittest discover -s tests -v
```

## Run in Databricks

Use a workspace with serverless jobs and access to the [Qwen3 embedding endpoint](https://docs.databricks.com/aws/en/machine-learning/foundation-model-apis/supported-models). You need permission to create a schema in an existing catalog, write a notebook in your home folder and run a job. A run uses serverless compute and model inference. Nothing is scheduled.

Install Terraform 1.5+ and the Databricks CLI. From the repository root in PowerShell, choose a workspace profile and catalog. Use a fresh checkout for a different workspace so it has separate local Terraform state.

```powershell
$env:TF_VAR_profile = "personal"
$env:TF_VAR_catalog = "workspace"
databricks auth login --profile $env:TF_VAR_profile
databricks current-user me --profile $env:TF_VAR_profile
terraform -chdir=infra init
terraform -chdir=infra plan "-out=demo.tfplan"
```

Review the plan. A new deployment creates six resources in the existing workspace. The schema name is `embedding_demo`. Check that it and the home notebook `databricks-terraform-embed` are free before applying. Keep state, plans and credentials private.

```powershell
terraform -chdir=infra apply demo.tfplan
$job = terraform -chdir=infra output -raw job_id
databricks jobs run-now $job --profile $env:TF_VAR_profile
terraform -chdir=infra output -raw result_file
```

To test just the volume connection, use **Run now with different parameters** on the job and set `probe_only` to `true`. This still uses compute. The probe checks the file and storage access. Endpoint access is tested only during inference.

## Inspect the result

Open **Catalog → workspace → embedding_demo → processed → profesores.json** (replace `workspace` if needed). The file contains the source filename, SHA-256, character count, endpoint, dimension count and a single numeric array. The job output shows the metadata only. Each successful full run writes the same output path and verifies it by reading it back. A repeat run requests inference again.

The volumes belong to this demo. Keep unrelated data outside them. Review a destroy plan before removing any resources, since deleting the managed volumes can remove their contents.
