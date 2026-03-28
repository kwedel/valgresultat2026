import geopandas as gpd
import matplotlib.pyplot as plt
import polars as pl

df = pl.read_parquet('votes.parquet')
df = df.with_columns([
    pl.col("valgkreds").str.replace(r"^\d+\.", "").alias("kreds_navn")
])
party_letters = [c for c in df.columns if len(c) == 1 or c == "Uden for partier"]
df_long = df.select(["kreds_navn"] + party_letters).unpivot(index="kreds_navn", on=party_letters)
df_winners = df_long.sort("value", descending=True).unique(subset="kreds_navn", keep="first")

url = "https://api.dataforsyningen.dk/opstillingskredse?format=geojson"
gdf = gpd.read_file(url)
merged = gdf.merge(df_winners.to_pandas(), left_on="navn", right_on="kreds_navn")

fig, ax = plt.subplots(figsize=(10, 10))
merged.plot(column="variable", ax=ax, legend=True)
plt.savefig("/home/jules/verification/static_map.png")
print("Static map saved")
