variable "location" {
  description = "Azure region for RAG platform resources"
  type        = string
  default     = "eastus"
}

variable "resource_group_name" {
  description = "Resource group name"
  type        = string
  default     = "rg-genai-rag-dev"
}

variable "storage_account_name" {
  description = "Globally unique lowercase storage account name"
  type        = string
  default     = "straganand01"
}

variable "search_service_name" {
  description = "Globally unique Azure AI Search service name"
  type        = string
  default     = "srch-rag-anand-01"
}

variable "search_sku" {
  description = "Azure AI Search SKU (free for dev, basic/standard for prod with Managed Identity)"
  type        = string
  default     = "free"
}
