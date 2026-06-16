import streamlit as st
import geopandas as gpd
import folium
from streamlit_folium import st_folium
import json
import os
import pandas as pd

st.set_page_config(layout="wide", page_title="Dashboard de Rutas Alternativas CBN")

st.title("🗺️ Dashboard de Rutas Alternativas y Bloqueos")
st.markdown("Herramienta de logística para evaluación de rutas alternas frente a bloqueos en vías.")

@st.cache_data
def load_data():
    rutas_file = "rutas_alternativas.geojson"
    bloqueos_file = "puntos_de_bloqueo.geojson"
    
    if not os.path.exists(rutas_file):
        raise FileNotFoundError(f"No se encontró el archivo {rutas_file}")
    if not os.path.exists(bloqueos_file):
        raise FileNotFoundError(f"No se encontró el archivo {bloqueos_file}")
        
    rutas_gdf = gpd.read_file(rutas_file)
    bloqueos_gdf = gpd.read_file(bloqueos_file)
    
    if "latitude" in bloqueos_gdf.columns and "longitude" in bloqueos_gdf.columns:
        bloqueos_gdf = bloqueos_gdf[(bloqueos_gdf["latitude"] != 0) & (bloqueos_gdf["longitude"] != 0)]
    return rutas_gdf, bloqueos_gdf

try:
    rutas_gdf, bloqueos_gdf = load_data()
except Exception as e:
    st.error(f"Error cargando los datos. Asegúrate de ejecutar primero `find_path.py` para generar las rutas. Detalle: {e}")
    st.stop()

# --- SIDEBAR ---
st.sidebar.header("Filtros y Visualización")

# 1. Filtro de Bloqueos
if 'cantidad_bloqueos' not in rutas_gdf.columns:
    rutas_gdf['cantidad_bloqueos'] = 0

max_bloqueos = int(rutas_gdf['cantidad_bloqueos'].max())
if max_bloqueos > 0:
    st.sidebar.markdown("**Filtrar por Bloqueos Cruzados**")
    filtro_bloqueos = st.sidebar.slider("Min. Bloqueos que cruza la ruta", 0, max_bloqueos, 0)
    rutas_filtradas = rutas_gdf[rutas_gdf['cantidad_bloqueos'] >= filtro_bloqueos]
else:
    rutas_filtradas = rutas_gdf
    st.sidebar.success("✅ Excelente: Ninguna ruta calculada cruza puntos de bloqueo.")

# 2. Selector Múltiple de Rutas
ruta_opciones = [f"Ruta {row['id_ruta']} (Dist: {row.get('distancia_real_m', 0)/1000:.1f} km)" for _, row in rutas_filtradas.iterrows()]

rutas_seleccionadas_nombres = st.sidebar.multiselect(
    "Seleccione la(s) Ruta(s) a mostrar", 
    options=ruta_opciones, 
    default=ruta_opciones if len(ruta_opciones) <= 3 else ruta_opciones[:1]
)

# Extraer IDs seleccionados
rutas_seleccionadas_ids = [int(nombre.split(" ")[1]) for nombre in rutas_seleccionadas_nombres]
rutas_seleccionadas_gdf = rutas_filtradas[rutas_filtradas['id_ruta'].isin(rutas_seleccionadas_ids)]

basemap_opciones = {
    "Mapa Estándar (OSM)": "OpenStreetMap",
    "Satélite (Esri)": "Esri.WorldImagery",
    "CartoDB Positron": "CartoDB.Positron"
}
basemap_seleccionado = st.sidebar.selectbox("Capa Base del Mapa", list(basemap_opciones.keys()))
opacidad_rutas = st.sidebar.slider("Opacidad de las rutas", 0.1, 1.0, 0.8)

colors = ['blue', 'green', 'purple', 'orange', 'darkred', 'cadetblue', 'pink', 'lightgreen', 'black', 'gray']

# --- KPIS ---
st.subheader("📊 Métricas de Rutas Seleccionadas")

if len(rutas_seleccionadas_gdf) == 0:
    st.warning("Seleccione al menos una ruta en el panel izquierdo.")
elif len(rutas_seleccionadas_gdf) == 1:
    ruta_data = rutas_seleccionadas_gdf.iloc[0]
    
    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric("Distancia Real", f"{ruta_data.get('distancia_real_m', 0) / 1000:.2f} km")
    col2.metric("Distancia Ponderada (Costo)", f"{ruta_data.get('costo_penalizado', 0) / 1000:.2f} km")
    
    cruza_bloqueo = ruta_data.get('cruza_bloqueo', False)
    cruza = "Sí" if cruza_bloqueo else "No"
    col3.metric("Cruza Bloqueo", cruza)
    col4.metric("Nº Bloqueos Cruzados", int(ruta_data.get('cantidad_bloqueos', 0)))
    
    composicion_raw = ruta_data.get('composicion_clases', '{}')
    try:
        composicion = json.loads(composicion_raw) if isinstance(composicion_raw, str) else composicion_raw
    except:
        composicion = {}
        
    comp_str = "<br>".join([f"• <b>{k}</b>: {v}%" for k, v in composicion.items()]) if composicion else "N/A"
    col5.markdown(f"**Composición Vías:**<br><span style='font-size:0.85em'>{comp_str}</span>", unsafe_allow_html=True)
else:
    # Mostrar tabla resumen para múltiples rutas
    resumen = []
    legend_html = ""
    for _, row in rutas_seleccionadas_gdf.iterrows():
        c = colors[row['id_ruta'] % len(colors)]
        legend_html += f"<span style='display:inline-block; width:15px; height:15px; background-color:{c}; border-radius:50%; margin-right:5px; vertical-align:middle;'></span> <b>Ruta {row['id_ruta']}</b>&nbsp;&nbsp;&nbsp;&nbsp;"
        resumen.append({
            "Ruta": f"Ruta {row['id_ruta']}",
            "Distancia Real (km)": round(row.get('distancia_real_m', 0) / 1000, 2),
            "Costo Ponderado (km)": round(row.get('costo_penalizado', 0) / 1000, 2),
            "Cruza Bloqueo": "Sí" if row.get('cruza_bloqueo', False) else "No",
            "Nº Bloqueos": int(row.get('cantidad_bloqueos', 0))
        })
    st.markdown(f"<div style='margin-bottom:10px;'>{legend_html}</div>", unsafe_allow_html=True)
    st.table(pd.DataFrame(resumen).set_index("Ruta"))

# --- MAPA ---
bounds = rutas_gdf.total_bounds
center_lat = (bounds[1] + bounds[3]) / 2
center_lon = (bounds[0] + bounds[2]) / 2

m = folium.Map(location=[center_lat, center_lon], zoom_start=7, tiles=basemap_opciones[basemap_seleccionado])

if basemap_opciones[basemap_seleccionado] == "Esri.WorldImagery":
    folium.TileLayer(
        tiles='https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
        attr='Esri',
        name='Esri Satellite',
        overlay=False,
        control=True
    ).add_to(m)

for idx, row in rutas_seleccionadas_gdf.iterrows():
    color = colors[row['id_ruta'] % len(colors)]
    dist = row.get('distancia_real_m', 0)/1000
    tooltip = f"Ruta {row['id_ruta']} | Dist: {dist:.1f} km | Costo: {row.get('costo_penalizado',0)/1000:.1f} km"
    
    # Resaltar más si es la única seleccionada
    weight = 6 if len(rutas_seleccionadas_gdf) == 1 else 4
    
    folium.GeoJson(
        row.geometry,
        style_function=lambda feature, color=color, w=weight: {
            'color': color,
            'weight': w,
            'opacity': opacidad_rutas
        },
        tooltip=tooltip
    ).add_to(m)

# Dibujar Bloqueos
for idx, row in bloqueos_gdf.iterrows():
    if row.geometry:
        geom = row.geometry
        if geom.geom_type == 'Point':
            folium.CircleMarker(
                location=[geom.y, geom.x],
                radius=6,
                color="red",
                fill=True,
                fill_color="red",
                fill_opacity=0.8,
                tooltip="Punto de Bloqueo"
            ).add_to(m)
        else:
            folium.GeoJson(
                geom,
                style_function=lambda feature: {
                    'color': 'red',
                    'weight': 2,
                    'fillColor': 'red',
                    'fillOpacity': 0.5
                },
                tooltip="Zona de Bloqueo"
            ).add_to(m)

st_folium(m, width=1200, height=600, returned_objects=[])
