import os
import sys
import json
import time
import requests

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))
CREDENTIALS_FILE = os.path.join(PROJECT_ROOT, "client_private", "digikey_credentials.json")
TOKEN_CACHE_FILE = os.path.join(PROJECT_ROOT, "client_private", "digikey_token.json")

def load_credentials():
    """Loads credentials from a JSON file. If missing, prompts the user and saves them."""
    if os.path.exists(CREDENTIALS_FILE):
        with open(CREDENTIALS_FILE, 'r') as f:
            return json.load(f)
    else:
        print("--- DigiKey API Setup ---")
        print("If you do not have DigiKey API credentials (e.g. subcontractors), press Enter to use Offline/Mock Mode.")
        client_id = input("Enter your DigiKey Client ID [or press Enter for Offline Mode]: ").strip()
        if not client_id:
            creds = {
                "client_id": "OFFLINE",
                "client_secret": "OFFLINE",
                "sandbox": True,
                "offline": True
            }
            print("Configured in Offline/Mock Mode. Part searches will use cached/mock data.")
        else:
            client_secret = input("Enter your DigiKey Client Secret: ").strip()
            use_sandbox = input("Use Sandbox Environment? (y/N): ").strip().lower() == 'y'
            creds = {
                "client_id": client_id,
                "client_secret": client_secret,
                "sandbox": use_sandbox,
                "offline": False
            }
        
        # Ensure the output directory exists
        os.makedirs(os.path.dirname(CREDENTIALS_FILE), exist_ok=True)
        with open(CREDENTIALS_FILE, 'w') as f:
            json.dump(creds, f, indent=4)
        print(f"Credentials saved to {CREDENTIALS_FILE} (This file is in the git-ignored client_private folder).")
        return creds

def get_access_token(creds):
    """Retrieves a cached token or requests a new one if expired."""
    if creds.get("offline", False):
        return "offline_token"
        
    client_id = creds["client_id"]
    client_secret = creds["client_secret"]
    is_sandbox = creds.get("sandbox", False)
    
    # Load cached token
    if os.path.exists(TOKEN_CACHE_FILE):
        with open(TOKEN_CACHE_FILE, 'r') as f:
            token_data = json.load(f)
            # Check if token is still valid (expire time minus 60s buffer)
            if token_data.get("expires_at", 0) > time.time() + 60:
                return token_data["access_token"]
                
    # Request a new token
    print("Fetching new DigiKey Access Token...")
    token_url = "https://sandbox-api.digikey.com/v1/oauth2/token" if is_sandbox else "https://api.digikey.com/v1/oauth2/token"
    
    payload = {
        "client_id": client_id,
        "client_secret": client_secret,
        "grant_type": "client_credentials"
    }
    
    headers = {
        "Content-Type": "application/x-www-form-urlencoded"
    }
    
    response = requests.post(token_url, data=payload, headers=headers)
    if response.status_code != 200:
        raise Exception(f"Failed to obtain token: {response.status_code} - {response.text}")
        
    res_json = response.json()
    access_token = res_json["access_token"]
    expires_in = int(res_json["expires_in"])
    
    # Cache the token
    token_data = {
        "access_token": access_token,
        "expires_at": time.time() + expires_in
    }
    with open(TOKEN_CACHE_FILE, 'w') as f:
        json.dump(token_data, f, indent=4)
        
    return access_token

def get_offline_results(keyword):
    """Simulates or fetches offline results for a keyword search using debug_response.json or dynamic generation."""
    # First, try to load local debug_response.json
    debug_file = os.path.join(SCRIPT_DIR, "debug_response.json")
    if os.path.exists(debug_file):
        try:
            with open(debug_file, 'r') as f:
                data = json.load(f)
            # Filter the products list in debug_response.json
            matched_products = []
            for product in data.get("Products", []):
                mpn = product.get("ManufacturerProductNumber", "").lower()
                desc = product.get("Description", {}).get("ProductDescription", "").lower()
                kw = keyword.lower()
                if kw in mpn or kw in desc:
                    matched_products.append(product)
            if matched_products:
                print(f"[Offline Mode] Found {len(matched_products)} match(es) for '{keyword}' in cache.")
                return {"Products": matched_products}
        except Exception as e:
            print(f"[Offline Mode] Error loading cache: {e}")
            
    # Fallback: dynamically generate a mock product matching the keyword
    print(f"[Offline Mode] No cache match for '{keyword}'. Generating dynamic mock product...")
    mock_product = {
        "Description": {
            "ProductDescription": f"MOCK DESCRIPTION FOR {keyword.upper()}",
            "DetailedDescription": f"Mock Detailed Description for part {keyword.upper()} (Generated in Offline Mode)"
        },
        "Manufacturer": {
            "Id": 0,
            "Name": "Mock Manufacturer"
        },
        "ManufacturerProductNumber": keyword.upper(),
        "UnitPrice": 0.25,
        "ProductUrl": "https://www.digikey.com",
        "DatasheetUrl": "https://www.digikey.com",
        "PhotoUrl": "",
        "ProductVariations": [
            {
                "DigiKeyProductNumber": f"{keyword.upper()}-MOCK-ND",
                "PackageType": {
                    "Id": 1,
                    "Name": "Tape & Reel (TR)"
                },
                "StandardPricing": [
                    {
                        "BreakQuantity": 1,
                        "UnitPrice": 0.25,
                        "TotalPrice": 0.25
                    },
                    {
                        "BreakQuantity": 10,
                        "UnitPrice": 0.20,
                        "TotalPrice": 2.0
                    },
                    {
                        "BreakQuantity": 100,
                        "UnitPrice": 0.15,
                        "TotalPrice": 15.0
                    }
                ],
                "MyPricing": [],
                "MarketPlace": False,
                "TariffActive": False,
                "Supplier": {
                    "Id": 0,
                    "Name": "DigiKey Mock"
                },
                "QuantityAvailableforPackageType": 9999
            }
        ],
        "Parameters": [
            {
                "ParameterText": "Package / Case",
                "ValueText": "Mock_Footprint"
            }
        ]
    }
    return {"Products": [mock_product]}

def search_part(keyword, creds, token):
    """Performs keyword search on DigiKey V4 Product Information API (or offline fallback)."""
    if creds.get("offline", False):
        return get_offline_results(keyword)
        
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
        "Keywords": keyword,
        "RecordCount": 10
    }
    
    print(f"Searching for '{keyword}' on DigiKey (Environment: {'Sandbox' if is_sandbox else 'Production'})...")
    response = requests.post(search_url, json=payload, headers=headers)
    
    if response.status_code != 200:
        print(f"API Error: {response.status_code} - {response.text}")
        return None
        
    return response.json()

def print_results(results):
    if not results or "Products" not in results or not results["Products"]:
        print("No products found.")
        return
        
    print("\n" + "="*115)
    print(f"{'MPN':<22} | {'DigiKey PN':<18} | {'Stock':<10} | {'Price (Qty 1)':<12} | {'Source':<12} | {'Packaging':<15} | {'Footprint'}")
    print("="*115)
    
    for product in results["Products"]:
        mpn = product.get("ManufacturerProductNumber", "N/A")
        
        # Get Package / Case from parameters
        package_case = "N/A"
        for param in product.get("Parameters", []):
            if param.get("ParameterText") in ["Package / Case", "Supplier Device Package", "Package"]:
                package_case = param.get("ValueText", "N/A")
                break
                
        # Iterate over product variations to show specific packaging options
        variations = product.get("ProductVariations", [])
        if not variations:
            # Fallback if no variations listed
            stock = product.get("QuantityAvailable", 0)
            price = product.get("UnitPrice", "N/A")
            price_str = f"${price:.4f}" if isinstance(price, (int, float)) else str(price)
            print(f"{mpn[:22]:<22} | {'N/A':<18} | {stock:<10} | {price_str:<12} | {'DigiKey':<12} | {'N/A':<15} | {package_case}")
        else:
            for var in variations:
                dk_pn = var.get("DigiKeyProductNumber", "N/A")
                var_stock = var.get("QuantityAvailableforPackageType", 0)
                pack_type = var.get("PackageType", {}).get("Name", "N/A")
                
                # Check source
                is_marketplace = var.get("MarketPlace", False)
                source_str = "Marketplace" if is_marketplace else "DigiKey"
                
                # Get pricing for this variation
                price_str = "N/A"
                pricing = var.get("StandardPricing", [])
                if pricing:
                    pricing_sorted = sorted(pricing, key=lambda x: x.get("BreakQuantity", 999999))
                    unit_price = pricing_sorted[0].get("UnitPrice")
                    if unit_price is not None:
                        price_str = f"${unit_price:.4f}"
                else:
                    # Fallback to base product unit price
                    base_price = product.get("UnitPrice")
                    if base_price is not None:
                        price_str = f"${base_price:.4f}"
                
                print(f"{mpn[:22]:<22} | {dk_pn[:18]:<18} | {var_stock:<10} | {price_str:<12} | {source_str:<12} | {pack_type[:15]:<15} | {package_case}")
    print("="*115 + "\n")

def main():
    try:
        creds = load_credentials()
        token = get_access_token(creds)
        
        # Support CLI argument search
        if len(sys.argv) > 1:
            keyword = " ".join(sys.argv[1:])
            results = search_part(keyword, creds, token)
            print_results(results)
            return
            
        while True:
            keyword = input("Enter part number or keyword to search (or 'q' to quit): ").strip()
            if not keyword or keyword.lower() == 'q':
                break
            results = search_part(keyword, creds, token)
            print_results(results)
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    main()
