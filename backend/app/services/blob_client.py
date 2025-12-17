import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from dotenv import load_dotenv
from azure.storage.blob import BlobServiceClient, generate_blob_sas, BlobSasPermissions, ContentSettings
from azure.core.exceptions import ResourceExistsError

# Load .env file from backend directory (same pattern as other services)
# Try multiple locations: backend/.env, backend/app/.env, or root .env
BASE_DIR = Path(__file__).resolve().parents[2]  # backend directory
ENV_PATHS = [
    BASE_DIR / ".env",
    BASE_DIR / "app" / ".env",
    BASE_DIR.parent / ".env",  # root directory
]

for env_path in ENV_PATHS:
    if env_path.exists():
        load_dotenv(env_path, override=True)
        break
else:
    # If no .env found, try default load_dotenv() which searches current directory and parents
    load_dotenv(override=True)


def _get_storage_config():
    """Get Azure Storage configuration, raising error if not configured."""
    account_name = os.getenv("AZURE_STORAGE_ACCOUNT")
    account_key = os.getenv("AZURE_STORAGE_ACCOUNT_KEY")
    container_name = os.getenv("AZURE_STORAGE_CONTAINER", "hr-chatbot-data")
    
    # Debug: Check what env vars are available
    import logging
    logger = logging.getLogger(__name__)
    logger.debug(f"[Blob Client] AZURE_STORAGE_ACCOUNT={account_name is not None}, AZURE_STORAGE_ACCOUNT_KEY={account_key is not None}")
    
    if not account_name or not account_key:
        # Try reloading env file
        for env_path in ENV_PATHS:
            if env_path.exists():
                load_dotenv(env_path, override=True)
                account_name = os.getenv("AZURE_STORAGE_ACCOUNT")
                account_key = os.getenv("AZURE_STORAGE_ACCOUNT_KEY")
                if account_name and account_key:
                    break
        
        if not account_name or not account_key:
            raise RuntimeError(
                f"AZURE_STORAGE_ACCOUNT or AZURE_STORAGE_ACCOUNT_KEY not set. "
                f"Please configure these in your .env file. "
                f"Checked paths: {[str(p) for p in ENV_PATHS]}"
            )
    
    return account_name, account_key, container_name


def _get_blob_service_client():
    """Get or create blob service client."""
    account_name, account_key, _ = _get_storage_config()
    account_url = f"https://{account_name}.blob.core.windows.net"
    return BlobServiceClient(account_url=account_url, credential=account_key)


def _get_or_create_container():
    """Get or create container client."""
    _, _, container_name = _get_storage_config()
    blob_service_client = _get_blob_service_client()
    container_client = blob_service_client.get_container_client(container_name)
    try:
        container_client.create_container()
    except ResourceExistsError:
        pass
    return container_client, container_name


def upload_file_from_path(file_path: str, blob_name: str) -> str:
    """Upload file from local path to Azure Blob Storage."""
    account_name, _, container_name = _get_storage_config()
    container_client, _ = _get_or_create_container()
    with open(file_path, "rb") as f:
        container_client.upload_blob(name=blob_name, data=f, overwrite=True)
    account_url = f"https://{account_name}.blob.core.windows.net"
    return f"{account_url}/{container_name}/{blob_name}"


def upload_file_with_sas(file_data: bytes, blob_name: str, content_type: str = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", sas_expiry_hours: int = 24) -> str:
    """
    Upload file to Azure Blob Storage and return URL with SAS token.
    
    Args:
        file_data: File content as bytes
        blob_name: Name for the blob
        content_type: MIME type of the file
        sas_expiry_hours: Hours until SAS token expires (default: 24)
    
    Returns:
        Blob URL with SAS token
    """
    account_name, account_key, container_name = _get_storage_config()
    container_client, _ = _get_or_create_container()
    
    # Upload blob
    blob_client = container_client.get_blob_client(blob_name)
    blob_client.upload_blob(
        file_data,
        overwrite=True,
        content_settings=ContentSettings(content_type=content_type)
    )
    
    # Generate SAS token
    sas_token = generate_blob_sas(
        account_name=account_name,
        container_name=container_name,
        blob_name=blob_name,
        account_key=account_key,
        permission=BlobSasPermissions(read=True),
        expiry=datetime.now(timezone.utc) + timedelta(hours=sas_expiry_hours)
    )
    
    # Return blob URL with SAS token
    account_url = f"https://{account_name}.blob.core.windows.net"
    blob_url = f"{account_url}/{container_name}/{blob_name}?{sas_token}"
    return blob_url
