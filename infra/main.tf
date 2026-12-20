terraform {
  required_version = ">= 1.7"
  backend "local" {}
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

resource "databricks_schema" "demo" {
  catalog_name = var.catalog
  name         = "embedding_demo"
  comment      = "Databricks & Terraform | One Spanish article, one embedding"

  lifecycle {
    prevent_destroy = true
  }
}

resource "databricks_volume" "layer" {
  for_each     = toset(["raw", "processed"])
  name         = each.key
  catalog_name = var.catalog
  schema_name  = databricks_schema.demo.name
  volume_type  = "MANAGED"

  lifecycle {
    prevent_destroy = true
  }
}

locals {
  article = abspath("${path.module}/../raw/profesores.txt")
}

resource "databricks_file" "article" {
  source = local.article
  path   = "${databricks_volume.layer["raw"].volume_path}/profesores.txt"
}

# Retire Terraform ownership without deleting the notebook or the existing job.
removed {
  from = databricks_job.demo
  lifecycle {
    destroy = false
  }
}

removed {
  from = databricks_notebook.embed
  lifecycle {
    destroy = false
  }
}

# The owner already has access. A separate runner is opt-in.
variable "runner_principal" {
  type        = string
  default     = ""
  description = "Optional dedicated runner with USE_CATALOG already granted"
}

resource "databricks_grant" "schema" {
  count      = var.runner_principal == "" ? 0 : 1
  schema     = databricks_schema.demo.id
  principal  = var.runner_principal
  privileges = ["USE_SCHEMA"]
}

resource "databricks_grant" "volume" {
  for_each   = var.runner_principal == "" ? toset([]) : toset(["raw", "processed"])
  volume     = databricks_volume.layer[each.key].id
  principal  = var.runner_principal
  privileges = each.key == "raw" ? ["READ_VOLUME"] : ["READ_VOLUME", "WRITE_VOLUME"]
  depends_on = [databricks_grant.schema]
}

output "raw_file" {
  value = databricks_file.article.path
}

output "source_hash" {
  value = filesha256(local.article)
}

output "output_dir" {
  value = databricks_volume.layer["processed"].volume_path
}

output "result_file" {
  value = "${databricks_volume.layer["processed"].volume_path}/profesores.json"
}
