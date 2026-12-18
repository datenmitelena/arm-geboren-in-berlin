import sys, pandas as pd, geopandas as gpd
work = sys.argv[1]
o = gpd.read_file(f"{work}/osm/export.geojson").to_crs(25833)
o = o[~o.get("access", pd.Series(index=o.index, dtype=str)).isin(["customers","no","permit"])].copy()
s = gpd.read_file(f"{work}/raw/spiel.geojson").to_crs(25833)
print("official geom:", s.geom_type.value_counts().to_dict(), "OSM kept:", len(o))
# OSM-Spielplatz gilt als "in den offiziellen Daten", wenn ein offizieller Spielplatz höchstens 30 m entfernt ist
nn = gpd.sjoin_nearest(o[["geometry"]], s[["geometry"]], how="left", distance_col="d")
o["in_offiziell"] = nn.groupby(level=0).d.min() <= 30
o["privat"] = o.get("access").isin(["private","residents"])
print("OSM matched to official:", int(o.in_offiziell.sum()), "not matched:", int((~o.in_offiziell).sum()), "of which access=private:", int((~o.in_offiziell & o.privat).sum()))
df = gpd.read_file(f"{work}/out4/luecken_index_plr.geojson").to_crs(25833)
j = gpd.sjoin(o, df[["plr_id","geometry"]], predicate="within")
agg = j.groupby("plr_id").agg(osm_spielplaetze=("plr_id","size"), osm_nicht_offiziell=("in_offiziell", lambda x: int((~x).sum()))).reset_index()
df = df.merge(agg, on="plr_id", how="left"); df[["osm_spielplaetze","osm_nicht_offiziell"]] = df[["osm_spielplaetze","osm_nicht_offiziell"]].fillna(0)
ok = df.kategorie!="keine Bewertung"
q = pd.qcut(df.loc[ok,"s4"],4,labels=["Q1 geringste Armut","Q2","Q3","Q4 höchste Armut"])
g = df[ok].groupby(q, observed=True)
res = pd.DataFrame({"kinder":g.kinder_u15.sum(), "offiziell":g.spielplaetze.sum(), "osm":g.osm_spielplaetze.sum(), "fehlen_in_offiziell":g.osm_nicht_offiziell.sum()})
res["offiziell_pro_1000_kinder"]=(res.offiziell/res.kinder*1000).round(1)
res["osm_pro_1000_kinder"]=(res.osm/res.kinder*1000).round(1)
res["anteil_fehlend_%"]=(res.fehlen_in_offiziell/res.osm*100).round(0)
print(res.to_string())
r = df[df.kategorie=="hohe Armut + wenig Angebot"]
print("ROT: offiziell", int(r.spielplaetze.sum()), "osm", int(r.osm_spielplaetze.sum()), "fehlend", int(r.osm_nicht_offiziell.sum()))
print(r.sort_values("luecke_index",ascending=False)[["plr_name","kinder_u15","spielplaetze","osm_spielplaetze","osm_nicht_offiziell"]].to_string(index=False))
for n in ["Zillesiedlung","Paul-Hertz-Siedlung","Jungfernheide/Plötzensee"]:
    print(n, df.loc[df.plr_name==n,["spielplaetze","osm_spielplaetze","osm_nicht_offiziell"]].to_dict("records"))
tot_ok = df[ok]; print("Berlin gesamt bewertet: offiziell", int(tot_ok.spielplaetze.sum()), "osm", int(tot_ok.osm_spielplaetze.sum()), "fehlend", int(tot_ok.osm_nicht_offiziell.sum()))
print("Spearman s4 vs Anteil fehlend:", round(df[ok&(df.osm_spielplaetze>0)].assign(a=lambda x:x.osm_nicht_offiziell/x.osm_spielplaetze)[["s4","a"]].corr("spearman").iloc[0,1],3))
df.drop(columns="geometry").to_csv(f"{work}/osm/plr_osm_vergleich.csv", index=False)
o.to_crs(4326)[["geometry","in_offiziell","privat"]].to_file(f"{work}/osm/osm_spielplaetze_markiert.geojson", driver="GeoJSON")
