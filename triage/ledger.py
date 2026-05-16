import os
import json
import tempfile
from datetime import datetime
from azure.confidentialledger import ConfidentialLedgerClient
from azure.confidentialledger.certificate import ConfidentialLedgerCertificateClient
from azure.identity import DefaultAzureCredential

LEDGER_URI = "https://supportmesh-ledger.confidential-ledger.azure.com"
IDENTITY_URI = "https://identity.confidential-ledger.core.azure.com"

def get_ledger_client():
    credential = DefaultAzureCredential()
    cert_client = ConfidentialLedgerCertificateClient(IDENTITY_URI)
    network_identity = cert_client.get_ledger_identity(ledger_id="supportmesh-ledger")
    ledger_tls_cert = network_identity["ledgerTlsCertificate"]

    with tempfile.NamedTemporaryFile(mode='w', suffix='.pem', delete=False) as f:
        f.write(ledger_tls_cert)
        cert_path = f.name

    return ConfidentialLedgerClient(
        endpoint=LEDGER_URI,
        credential=credential,
        ledger_certificate_path=cert_path
    )

def write_to_ledger(entry: dict) -> str:
    try:
        client = get_ledger_client()
        entry["timestamp"] = datetime.utcnow().isoformat()
        content = json.dumps(entry)
        poller = client.begin_create_ledger_entry({"contents": content})
        result = poller.result()
        transaction_id = result.get("transactionId", "unknown")
        print(f"Ledger entry written: {transaction_id}")
        return transaction_id
    except Exception as e:
        print(f"Ledger write failed: {e}")
        return None

if __name__ == "__main__":
    test_entry = {
        "action": "test",
        "ticket_id": "TKT-TEST",
        "decision": "approved",
        "agent": "aditya.gohil110@gmail.com"
    }
    txn_id = write_to_ledger(test_entry)
    print(f"Transaction ID: {txn_id}")
