import polars as pl
import requests
import json
import altair as alt
import geopandas as gpd

def create_map():
    # 1. Load data
    print("Loading data...")
    df = pl.read_parquet('votes.parquet')
    with open('party_map.json', 'r', encoding='utf-8') as f:
        party_map = json.load(f)
    with open('party_colors.json', 'r', encoding='utf-8') as f:
        party_colors = json.load(f)

    # 2. Fetch GeoJSON from DAWA
    print("Fetching GeoJSON from DAWA...")
    url = "https://api.dataforsyningen.dk/opstillingskredse?format=geojson"
    gdf = gpd.read_file(url)
    gdf = gdf.to_crs(epsg=4326)

    # Simplify the geometry slightly to keep file size reasonable
    gdf['geometry'] = gdf['geometry'].simplify(0.001, preserve_topology=True)

    # 3. Process election data
    print("Processing election results...")
    # Clean 'valgkreds' names in parquet to match GeoJSON 'navn'
    # Parquet names are like '1.Østerbro', GeoJSON names are like 'Østerbro'
    df = df.with_columns([
        pl.col("valgkreds").str.replace(r"^\d+\.", "").alias("kreds_navn")
    ])

    # Identify party columns
    party_letters = [k for k in party_map.keys() if k != "valgkreds" and k != "Uden for partier"]
    if "Uden for partier" in df.columns:
        party_letters.append("Uden for partier")

    # Identify the winning party for each kreds
    df_long = df.select(["kreds_navn"] + party_letters).unpivot(
        index="kreds_navn",
        on=party_letters,
        variable_name="parti_bogstav",
        value_name="stemmer"
    )

    # Sort and take the top per kreds
    df_winners = (
        df_long.sort("stemmer", descending=True)
        .unique(subset="kreds_navn", keep="first")
    )

    # Add full party name
    df_winners = df_winners.with_columns([
        pl.col("parti_bogstav").replace(party_map).alias("parti_navn")
    ])

    # 4. Merge with GeoJSON
    print("Merging data...")
    winners_pd = df_winners.to_pandas()
    # Select only necessary columns from GeoJSON to avoid JSON serialization issues
    gdf_subset = gdf[['navn', 'geometry']]
    merged_gdf = gdf_subset.merge(winners_pd, left_on="navn", right_on="kreds_navn")

    # 5. Create Altair map
    print("Creating map...")

    available_winners = sorted(df_winners["parti_bogstav"].unique().to_list())
    domain = available_winners
    range_ = [party_colors.get(p, "#808080") for p in domain]

    color_scale = alt.Scale(domain=domain, range=range_)

    # Create mapping for legend labels
    legend_mapping = {k: party_map.get(k, k) for k in available_winners}
    label_expr = "{" + ", ".join([f"'{k}': '{v}'" for k, v in legend_mapping.items()]) + "}[datum.label]"

    chart = alt.Chart(merged_gdf).mark_geoshape(stroke='white', strokeWidth=0.2).encode(
        color=alt.Color('parti_bogstav:N',
                        scale=color_scale,
                        title="Vinderparti",
                        legend=alt.Legend(labelExpr=label_expr, titleFontSize=14, labelFontSize=12)),
        tooltip=[
            alt.Tooltip('navn:N', title='Valgkreds'),
            alt.Tooltip('parti_navn:N', title='Vinderparti'),
            alt.Tooltip('stemmer:Q', title='Antal stemmer')
        ]
    ).project(
        type='identity', reflectY=True
    ).properties(
        width=900,
        height=500,
        title='Valgresultat – største parti i hver valgkreds'
    ).configure_title(
        fontSize=20,
        anchor='middle'
    ).configure_legend(
        labelLimit=0  # Disable truncation of legend labels
    )

    # 6. Export
    chart.save('valgkort.html')
    print("Map saved to valgkort.html")

if __name__ == "__main__":
    create_map()
