import os
import json
import requests
from digikey_search import load_credentials, get_access_token

def main():
    creds = load_credentials()
    if creds.get("offline", False):
        print("[Offline Mode] Cannot fetch live API responses in offline/mock mode. debug_response.json remains unchanged.")
        return
        
    token = get_access_token(creds)
    
    is_sandbox = creds.get("sandbox", False)
    base_url = "https://sandbox-api.digikey.com" if is_sandbox else "https://api.digikey.com"
    search_url = f"{base_url}/products/v4/search/keyword"
    
    headers = {
        "Authorization": f"Bearer {token}",
        "X-DIGIKEY-Client-Id": creds["client_id"],
        "X-DIGIKEY-Locale-Site": "US",
        "X-DIGIKEY-Locale-Language": "en",
        "X-DIGIKEY-Locale-Currency": "USD",
        "Content-Type": "application/json"
    }
    
    payload = {
        "Keywords": "BLM18PG121SN1D",
        "RecordCount": 1
    }
    
    response = requests.post(search_url, json=payload, headers=headers)
    
    if response.status_code != 200:
        print(f"API Error: {response.status_code} - {response.text}")
        return
        
    # Save the response relative to this script's directory
    script_dir = os.path.dirname(os.path.abspath(__file__))
    output_path = os.path.join(script_dir, "debug_response.json")
    with open(output_path, "w") as f:
        json.dump(response.json(), f, indent=4)
    print(f"Saved response to {output_path}")

if __name__ == "__main__":
    main()
