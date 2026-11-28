resource "azurerm_resource_group" "rg" {
  name     = var.resource_group_name
  location = var.location
}

# 1. Knowledge Base Blob Storage (Key-less Entra ID Data-Plane Access)
resource "azurerm_storage_account" "docs" {
  name                            = var.storage_account_name
  resource_group_name             = azurerm_resource_group.rg.name
  location                        = azurerm_resource_group.rg.location
  account_tier                    = "Standard"
  account_replication_type        = "LRS"
  min_tls_version                 = "TLS1_2"
  allow_nested_items_to_be_public = false
  shared_access_key_enabled       = false
}

resource "azurerm_storage_container" "knowledge_docs" {
  name                  = "knowledge-docs"
  storage_account_id    = azurerm_storage_account.docs.id
  container_access_type = "private"
}

# 2. Azure AI Search (Foundry IQ) - Hybrid BM25 + HNSW Vector Index Host
resource "azurerm_search_service" "rag_search" {
  name                          = var.search_service_name
  resource_group_name           = azurerm_resource_group.rg.name
  location                      = azurerm_resource_group.rg.location
  sku                           = var.search_sku
  local_authentication_enabled  = true
  public_network_access_enabled = true
}
