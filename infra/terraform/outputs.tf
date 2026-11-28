output "storage_account_blob_endpoint" {
  description = "Primary Blob Storage endpoint for knowledge document ingestion"
  value       = azurerm_storage_account.docs.primary_blob_endpoint
}

output "search_service_endpoint" {
  description = "Azure AI Search (Foundry IQ) endpoint URL"
  value       = "https://${azurerm_search_service.rag_search.name}.search.windows.net"
}
