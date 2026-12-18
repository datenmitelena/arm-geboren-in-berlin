# Version 3 (4 Angebote inkl. öffentliche Grünanlagen): Angebote im Umkreis von R Metern um jeden Planungsraum, geteilt durch die Kinder im selben Umkreis
import sys, os, pandas as pd, geopandas as gpd
work, out, R = sys.argv[1], sys.argv[2], int(sys.argv[3])
os.makedirs(out, exist_ok=True)
df = gpd.read_file(f"{work}/out2/luecken_index_plr.geojson").to_crs("EPSG:25833")
keep = ["plr_id","plr_name","bezirk","bez_id","ew","kom","s4","d4","kinder_u6","kinder_6_15","jugend_15_18","kinder_u15","arme_kinder_schaetzung",
        "spielplaetze","spielflaeche_m2","jfe","jfe_plaetze","kitas","kita_plaetze","meter_zum_naechsten_spielplatz","geometry"]
df = df[keep].copy()
spiel = gpd.read_file(f"{work}/raw/spiel.geojson").to_crs(25833); spiel["nettospfl"] = pd.to_numeric(spiel.nettospfl, errors="coerce")
jfe = gpd.read_file(f"{work}/raw/jfe.geojson").to_crs(25833); jfe["e_platz"] = pd.to_numeric(jfe.e_platz, errors="coerce")
kita = gpd.read_file(f"{work}/raw/kita.geojson").to_crs(25833); kita["e_platz"] = pd.to_numeric(kita.e_platz, errors="coerce")
jfe["geometry"] = jfe.geometry.representative_point(); kita["geometry"] = kita.geometry.representative_point()
buf = df[["plr_id","geometry"]].copy(); buf["geometry"] = df.buffer(R)
def supply(pts, col, name):
    j = gpd.sjoin(pts[[col,"geometry"]], buf, predicate="intersects")
    df[name] = df.plr_id.map(j.groupby("plr_id")[col].sum()).fillna(0)
supply(spiel, "nettospfl", "spiel_m2_umkreis")
supply(jfe, "e_platz", "jfe_plaetze_umkreis")
supply(kita, "e_platz", "kita_plaetze_umkreis")
# Öffentliche Grünanlagen: nur die Fläche, die tatsächlich im Umkreis liegt
gruen = gpd.read_file(f"{work}/raw/gruen.geojson").to_crs(25833)
gruen["geometry"] = gruen.buffer(0)
gi = gpd.overlay(buf, gruen[["geometry"]], how="intersection", keep_geom_type=True)
df["gruen_m2_umkreis"] = df.plr_id.map(gi.area.groupby(gi.plr_id).sum()).fillna(0).round()
# Kinder im Umkreis: flächenanteilig aus allen überlappenden Planungsräumen
src = df[["plr_id","geometry","kinder_u6","kinder_6_15","jugend_15_18","kinder_u15"]].rename(columns={"plr_id":"src"})
src["flaeche"] = src.area
ov = gpd.overlay(buf, src, how="intersection", keep_geom_type=True)
ov["w"] = ov.area / ov.flaeche
for c in ["kinder_u6","kinder_6_15","jugend_15_18","kinder_u15"]:
    df[f"{c}_umkreis"] = df.plr_id.map((ov[c]*ov.w).groupby(ov.plr_id).sum())
df["m2_spiel_pro_kind"] = (df.spiel_m2_umkreis / df.kinder_u15_umkreis).round(2)
df["jfe_plaetze_pro_100_kinder_6_18"] = (df.jfe_plaetze_umkreis / (df.kinder_6_15_umkreis+df.jugend_15_18_umkreis) * 100).round(1)
df["kita_plaetze_pro_kind_u6"] = (df.kita_plaetze_umkreis / df.kinder_u6_umkreis).round(2)
df["gruen_m2_pro_kind"] = (df.gruen_m2_umkreis / df.kinder_u15_umkreis).round(1)
ok = df.s4.notna() & (df.kom == "gültig") & (df.kinder_u15 >= 200)
r = lambda col: df.loc[ok, col].rank(pct=True)
df.loc[ok, "mangel_spiel"] = 1 - r("m2_spiel_pro_kind")
df.loc[ok, "mangel_jfe"] = 1 - r("jfe_plaetze_pro_100_kinder_6_18")
df.loc[ok, "mangel_kita"] = 1 - r("kita_plaetze_pro_kind_u6")
df.loc[ok, "mangel_gruen"] = 1 - r("gruen_m2_pro_kind")
df.loc[ok, "angebots_mangel"] = df.loc[ok, ["mangel_spiel","mangel_jfe","mangel_kita","mangel_gruen"]].mean(axis=1)
df.loc[ok, "rang_armut"] = r("s4")
df["luecke_index"] = (100 * (df.rang_armut + df.angebots_mangel.rank(pct=True)) / 2).round(0)
df.loc[ok, "luecken_rang"] = df.loc[ok, "luecke_index"].rank(ascending=False, method="min")
q75 = df.loc[ok,"angebots_mangel"].quantile(0.75)
def kat(row):
    if not ok[row.name]: return "keine Bewertung"
    a, m = row.rang_armut >= 0.75, row.angebots_mangel >= q75
    return "hohe Armut + wenig Angebot" if a and m else "hohe Armut, Angebot ok" if a else "wenig Angebot, geringe Armut" if m else "unauffällig"
df["kategorie"] = df.apply(kat, axis=1)
print(df.kategorie.value_counts().to_dict())
cols = ["plr_id","plr_name","bezirk","kinder_u15","s4","arme_kinder_schaetzung","spielplaetze","m2_spiel_pro_kind","meter_zum_naechsten_spielplatz",
        "jfe","jfe_plaetze_pro_100_kinder_6_18","kitas","kita_plaetze_pro_kind_u6","gruen_m2_pro_kind","angebots_mangel","luecke_index","luecken_rang","kategorie"]
t = df[cols].sort_values("luecke_index", ascending=False)
red = t[t.kategorie=="hohe Armut + wenig Angebot"]
print(red.head(15)[["plr_name","bezirk","kinder_u15","s4","m2_spiel_pro_kind","jfe_plaetze_pro_100_kinder_6_18","kita_plaetze_pro_kind_u6","gruen_m2_pro_kind"]].to_string(index=False))
for n in ["Zillesiedlung","Jungfernheide/Plötzensee","Paul-Hertz-Siedlung","Klixstraße"]: print(n, t[t.plr_name==n][["gruen_m2_pro_kind","luecken_rang","kategorie"]].to_dict("records"))
print("Zillesiedlung:", t[t.plr_name=="Zillesiedlung"][["m2_spiel_pro_kind","luecken_rang","kategorie"]].to_dict("records"))
print("Rot Bezirke:", red.bezirk.value_counts().to_dict(), "Kinder:", int(red.kinder_u15.sum()), "arm:", int(red.arme_kinder_schaetzung.sum()))
with pd.ExcelWriter(f"{out}/luecken_index_plr.xlsx") as w:
    t.to_excel(w, sheet_name="Index", index=False); df.drop(columns="geometry").to_excel(w, sheet_name="alle_Spalten", index=False)
t.to_csv(f"{out}/datawrapper_daten.csv", index=False)
g = df[["plr_id","plr_name","geometry"]].copy(); g["geometry"] = g.geometry.simplify(15)
g.to_crs(4326).to_file(f"{out}/datawrapper_karte_plr.geojson", driver="GeoJSON", COORDINATE_PRECISION=5)
df.to_crs(4326).to_file(f"{out}/luecken_index_plr.geojson", driver="GeoJSON")
