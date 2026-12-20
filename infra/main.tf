terraform {
  required_version = ">= 1.5"
  required_providers {
    databricks = {
      source  = "databricks/databricks"
      version = "~> 1.90"
    }
  }
}

variable "profile" {
  type        = string
  description = "Named Databricks CLI workspace profile"
}

variable "catalog" {
  type        = string
  description = "Existing Unity Catalog catalog"
}

provider "databricks" {
  profile = var.profile
}

data "databricks_current_user" "me" {}

resource "databricks_schema" "demo" {
  catalog_name = var.catalog
  name         = "embedding_demo"
  comment      = "Databricks & Terraform | One Spanish article, one embedding"
}

resource "databricks_volume" "layer" {
  for_each     = toset(["raw", "processed"])
  name         = each.key
  catalog_name = var.catalog
  schema_name  = databricks_schema.demo.name
  volume_type  = "MANAGED"
}

locals {
  article = abspath("${path.module}/../raw/profesores.txt")
}

resource "databricks_file" "article" {
  source = local.article
  path   = "${databricks_volume.layer["raw"].volume_path}/profesores.txt"
}

resource "databricks_notebook" "embed" {
  source = abspath("${path.module}/../embed.py")
  path   = "${data.databricks_current_user.me.home}/databricks-terraform-embed"
}

resource "databricks_job" "demo" {
  name                = "Databricks & Terraform"
  max_concurrent_runs = 1
  timeout_seconds     = 900

  task {
    task_key = "probe_and_embed"
    notebook_task {
      notebook_path = databricks_notebook.embed.path
      base_parameters = {
        source_path = databricks_file.article.path
        source_hash = filesha256(local.article)
        output_dir  = databricks_volume.layer["processed"].volume_path
        endpoint    = "databricks-qwen3-embedding-0-6b"
        probe_only  = "false"
      }
    }
  }
}

output "job_id" {
  value = databricks_job.demo.id
}

output "raw_file" {
  value = databricks_file.article.path
}

output "result_file" {
  value = "${databricks_volume.layer["processed"].volume_path}/profesores.json"
}
