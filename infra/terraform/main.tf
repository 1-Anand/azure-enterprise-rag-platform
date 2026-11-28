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


# 3. Responsible AI & Multi-Modal Services (Free F0 Tier + Zero-Key Local Auth Disabled)
resource "azurerm_cognitive_account" "content_safety" {
  name                  = "cs-rag-anand-01"
  location              = azurerm_resource_group.rg.location
  resource_group_name   = azurerm_resource_group.rg.name
  kind                  = "ContentSafety"
  sku_name              = "F0"
  custom_subdomain_name = "cs-rag-anand-01"
  local_auth_enabled    = false
}

resource "azurerm_cognitive_account" "language" {
  name                  = "lang-rag-anand-01"
  location              = azurerm_resource_group.rg.location
  resource_group_name   = azurerm_resource_group.rg.name
  kind                  = "TextAnalytics"
  sku_name              = "F0"
  custom_subdomain_name = "lang-rag-anand-01"
  local_auth_enabled    = false
}

resource "azurerm_cognitive_account" "speech" {
  name                  = "spch-rag-anand-01"
  location              = azurerm_resource_group.rg.location
  resource_group_name   = azurerm_resource_group.rg.name
  kind                  = "SpeechServices"
  sku_name              = "F0"
  custom_subdomain_name = "spch-rag-anand-01"
}