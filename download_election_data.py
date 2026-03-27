import requests
import xml.etree.ElementTree as ET
import polars as pl
import json

def download_election_data():
    base_url = "https://www.dst.dk/valg/Valg2546527/xml/fintal.xml"
    print(f"Fetching main election file: {base_url}")

    response = requests.get(base_url)
    response.raise_for_status()
    # The XML might have a BOM or encoding issues, requests usually handles it but ET might need bytes or string
    root = ET.fromstring(response.content)

    opstillingskredse = root.findall(".//Opstillingskreds")
    print(f"Found {len(opstillingskredse)} Opstillingskredse.")

    data_rows = []
    party_map = {}

    for kreds in opstillingskredse:
        kreds_name = kreds.text
        kreds_url = kreds.get("filnavn")

        print(f"Processing {kreds_name}...")
        k_resp = requests.get(kreds_url)
        if k_resp.status_code != 200:
            print(f"Failed to fetch data for {kreds_name} from {kreds_url}")
            continue

        k_root = ET.fromstring(k_resp.content)

        row = {"valgkreds": kreds_name}

        # Stemmer section
        stemmer_elem = k_root.find("Stemmer")
        if stemmer_elem is not None:
            for parti in stemmer_elem.findall("Parti"):
                bogstav = parti.get("Bogstav")
                navn = parti.get("Navn")
                stemmer_antal = int(parti.get("StemmerAntal", 0))

                # Use Bogstav if available, else Navn
                col_name = bogstav if bogstav else navn
                row[col_name] = stemmer_antal

                if col_name not in party_map:
                    party_map[col_name] = navn

            # Other vote types
            for tag in ["BlankeStemmer", "AndreUgyldigeStemmer", "IAltUgyldigeStemmer", "IAltGyldigeStemmer", "IAltAfgivneStemmer"]:
                elem = stemmer_elem.find(tag)
                if elem is not None and elem.text:
                    row[tag] = int(elem.text)
                else:
                    # Some files might have these as attributes? No, seen as elements in my investigation
                    pass

        data_rows.append(row)

    # Create Polars Dataframe
    df = pl.DataFrame(data_rows)
    # Fill nulls with 0 for party columns (assuming they should be numeric)
    # Get all columns except 'valgkreds'
    party_cols = [c for c in df.columns if c != "valgkreds"]
    df = df.with_columns([pl.col(c).fill_null(0) for c in party_cols])

    # Save to parquet
    df.write_parquet("votes.parquet")
    print("Saved dataframe to votes.parquet")

    # Save party map
    with open("party_map.json", "w", encoding="utf-8") as f:
        json.dump(party_map, f, ensure_ascii=False, indent=4)
    print("Saved party mapping to party_map.json")

    return df, party_map

if __name__ == "__main__":
    df, p_map = download_election_data()
    print("\nDataframe Preview:")
    print(df.head())
    print("\nColumns:", df.columns)
