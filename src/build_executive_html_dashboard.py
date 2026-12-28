"""
Generador de Dashboard Ejecutivo HTML Visual-First (2 Vistas: Mercado TAM/SAM
y Segmentación K=4 + Simulador Bancario SOM Digital vs. MYPE & Look-Alike)
para Indice_VF (ENAHO 2025).

Lee DuckDB (enaho_ivf_dw.duckdb) y CSVs de reports/data/ para producir
reports/dashboard_ejecutivo_ivf_enaho2025.html 100% autocontenido.
"""

from __future__ import annotations

import json
from pathlib import Path
import duckdb
import pandas as pd


CUADRANTE_SHORT = {
    "Cuadrante I: Onboarding Digital Inmediato": "C1: Onboarding Digital",
    "Cuadrante II: Microfinanzas Productivas": "C2: Microfinanzas MYPE",
    "Cuadrante III: Bancarización Asistida por Agentes": "C3: Agentes Asistida",
    "Cuadrante IV: Inclusión Social Prioritaria": "C4: Inclusión Social",
    "Cuadrante IV: Inclusión Social": "C4: Inclusión Social",
}


def build_html_dashboard(project_root: Path) -> Path:
    data_dir = project_root / "reports" / "data"
    db_path = data_dir / "enaho_ivf_dw.duckdb"
    out_html = project_root / "reports" / "dashboard_ejecutivo_ivf_enaho2025.html"
    out_html.parent.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect(str(db_path), read_only=True)
    try:
        df_seg = con.execute("""
            SELECT
                u.DOMINIO_MACRO AS region,
                p.PERFIL_NOMBRE AS perfil,
                f.CUADRANTE_ESTRATEGICO AS cuadrante_full,
                COUNT(*) AS muestra,
                ROUND(SUM(f.FAC500A), 0) AS poblacion,
                ROUND(SUM(f.INGRESO_MENSUAL * f.FAC500A) / NULLIF(SUM(f.FAC500A), 0), 2) AS ingreso_medio,
                ROUND(SUM(f.INGRESO_MENSUAL * 12.0 * f.FAC500A) / 1e6, 2) AS tam_mm,
                ROUND(SUM(f.INDICE_IVF * f.FAC500A) / NULLIF(SUM(f.FAC500A), 0), 1) AS ivf_medio,
                ROUND(SUM(f.PROPENSITY_SCORE * f.FAC500A) / NULLIF(SUM(f.FAC500A), 0) * 100, 1) AS propension_pct,
                ROUND(SUM(CASE WHEN u.TIENE_COLATERAL_PROPIEDAD = 1 THEN f.FAC500A ELSE 0 END), 0) AS pob_colateral
            FROM FACT_IVF_INCLUSION_ENAHO f
            JOIN DIM_HOGAR_UBIGEO u ON f.SK_HOGAR = u.SK_HOGAR
            JOIN DIM_PERFIL_VULNERABILIDAD p ON f.CLUSTER_LCA = p.CLUSTER_LCA
            GROUP BY 1, 2, 3
        """).fetchdf()
    finally:
        con.close()

    df_seg["cuadrante"] = df_seg["cuadrante_full"].map(CUADRANTE_SHORT).fillna(df_seg["cuadrante_full"])
    df_seg["es_c1"] = df_seg["cuadrante"] == "C1: Onboarding Digital"
    df_seg["es_c2"] = df_seg["cuadrante"] == "C2: Microfinanzas MYPE"
    df_seg["es_sam"] = df_seg["es_c1"] | df_seg["es_c2"]

    df_models = pd.read_csv(data_dir / "lookalike_model_comparison.csv", sep=";", encoding="latin-1")
    df_deciles = pd.read_csv(data_dir / "lookalike_decile_lift.csv", sep=";", encoding="latin-1")
    df_shap = pd.read_csv(data_dir / "importancia_variables_shap.csv", sep=";", encoding="latin-1")
    df_perfiles = pd.read_csv(data_dir / "resumen_perfiles_k_star.csv", sep=";", encoding="latin-1")

    champ_row = df_models.iloc[-1]
    d10_row = df_deciles.loc[df_deciles["Decil"] == 10].iloc[0]

    payload = {
        "segments": df_seg.to_dict(orient="records"),
        "models": df_models.to_dict(orient="records"),
        "deciles": df_deciles.to_dict(orient="records"),
        "shap": df_shap.head(10).to_dict(orient="records"),
        "perfilesResumen": df_perfiles.to_dict(orient="records"),
        "champMetrics": {
            "rocAuc": round(float(champ_row["ROC_AUC_OOF"]) * 100.0, 1),
            "gini": round((2.0 * float(champ_row["ROC_AUC_OOF"]) - 1.0) * 100.0, 1),
            "prAuc": round(float(champ_row["PR_AUC_OOF"]) * 100.0, 1),
            "ks": round(float(champ_row["KS_pct"]), 1),
            "ece": round(float(champ_row["ECE_OOF"]), 4),
            "d10Rate": round(float(d10_row["Tasa_Bancarizacion_pct"]), 1),
            "d10Lift": round(float(d10_row["Lift_Decil"]), 2),
        },
        "regions": sorted(df_seg["region"].unique().tolist()),
        "cuadrantes": sorted(df_seg["cuadrante"].unique().tolist()),
        "perfiles": sorted(df_seg["perfil"].unique().tolist()),
    }
    data_json = json.dumps(payload, ensure_ascii=False)

    html = f"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Inclusión Financiera &amp; Expansión Bancaria (ENAHO 2025)</title>
  <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
  <style>
    :root {{
      --navy: #0F172A; --slate: #1E293B; --blue: #0284C7; --teal: #0D9488;
      --amber: #D97706; --red: #DC2626; --bg: #F1F5F9; --card: #FFFFFF;
      --border: #CBD5E1; --text: #0F172A; --muted: #475569;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; font-family: 'Segoe UI', system-ui, -apple-system, sans-serif; }}
    body {{ background: var(--bg); color: var(--text); padding: 16px; }}
    .container {{ max-width: 1440px; margin: 0 auto; }}
    .topbar {{
      background: var(--navy); color: #fff; padding: 14px 20px; border-radius: 10px 10px 0 0;
      display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px;
    }}
    .topbar h1 {{ font-size: 18px; font-weight: 700; }}
    .topbar p {{ font-size: 12px; color: #CBD5E1; margin-top: 2px; }}
    .tabs {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }}
    .tab-btn {{
      background: var(--slate); color: #CBD5E1; border: 1px solid #334155; padding: 8px 14px;
      border-radius: 6px; font-size: 12px; font-weight: 600; cursor: pointer;
    }}
    .tab-btn.active {{ background: var(--blue); color: #fff; border-color: var(--blue); }}
    .reset-btn {{
      background: #334155; color: #fff; border: none; padding: 8px 12px; border-radius: 6px;
      font-size: 12px; font-weight: 600; cursor: pointer;
    }}
    .filter-bar {{
      background: #fff; border: 1px solid var(--border); border-top: none; border-radius: 0 0 10px 10px;
      padding: 12px 20px; display: flex; flex-wrap: wrap; align-items: center; gap: 14px; margin-bottom: 14px;
    }}
    .filter-group {{ display: flex; align-items: center; gap: 8px; }}
    .filter-group label {{ font-size: 12px; font-weight: 700; color: var(--slate); }}
    .filter-group select {{
      background: #E0F2FE; color: #0369A1; font-weight: 700; font-size: 12px;
      border: 2px solid var(--blue); border-radius: 6px; padding: 5px 10px; cursor: pointer;
    }}
    .active-pill {{
      margin-left: auto; background: #F1F5F9; border: 1px solid var(--border); padding: 6px 14px;
      border-radius: 6px; font-size: 12px; font-weight: 700;
    }}
    .kpi-grid-5 {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 12px; margin-bottom: 14px; }}
    .kpi-grid-4 {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 14px; }}
    @media (max-width: 1024px) {{ .kpi-grid-5, .kpi-grid-4 {{ grid-template-columns: repeat(2, 1fr); }} }}
    .kpi-card {{ background: var(--card); border: 1px solid var(--border); border-radius: 8px; overflow: hidden; text-align: center; }}
    .kpi-header {{ color: #fff; font-size: 11px; font-weight: 700; padding: 6px 8px; text-transform: uppercase; }}
    .kpi-val {{ font-size: 22px; font-weight: 800; padding: 12px 8px 6px; }}
    .kpi-sub {{ background: #F8FAFC; color: var(--muted); font-size: 11px; padding: 6px 8px; border-top: 1px solid #E2E8F0; }}

    .charts-grid-2 {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 14px; margin-bottom: 14px; }}
    @media (max-width: 1100px) {{ .charts-grid-2 {{ grid-template-columns: 1fr; }} }}
    .chart-box {{
      background: var(--card); border: 1px solid var(--border); border-radius: 8px; padding: 14px 16px;
      height: 350px; display: flex; flex-direction: column;
    }}
    .chart-box h3 {{ font-size: 13.5px; color: var(--navy); margin-bottom: 2px; font-weight: 700; }}
    .chart-sub {{ font-size: 11px; color: var(--muted); margin-bottom: 10px; }}
    .chart-wrap {{ flex: 1; position: relative; }}

    .sim-box {{
      background: var(--card); border: 1px solid var(--border); border-radius: 8px; padding: 14px 18px;
      margin-bottom: 14px; margin-top: 14px;
    }}
    .sim-title {{ font-size: 13.5px; font-weight: 700; color: var(--navy); margin-bottom: 10px; }}
    .sim-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 18px; }}
    @media (max-width: 1000px) {{ .sim-grid {{ grid-template-columns: 1fr; }} }}
    .sim-col {{ background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 8px; padding: 12px 14px; }}
    .sim-col h4 {{ font-size: 12.5px; color: var(--navy); margin-bottom: 10px; }}
    .slider-item {{ margin-bottom: 10px; }}
    .slider-item:last-child {{ margin-bottom: 0; }}
    .slider-item label {{ display: flex; justify-content: space-between; font-size: 11.5px; font-weight: 700; color: var(--slate); margin-bottom: 4px; }}
    .slider-item input[type=range] {{ width: 100%; accent-color: var(--blue); cursor: pointer; }}
    .hidden {{ display: none; }}
  </style>
</head>
<body>
<div class="container">
  <div class="topbar">
    <div>
      <h1>INCLUSIÓN FINANCIERA &amp; EXPANSIÓN BANCARIA PERÚ — ENAHO 2025</h1>
      <p>8.86M Adultos No Bancarizados · Segmentación Óptima K=4 (StepMix) + Scoring Look-Alike OOF (Sin Variables Protegidas)</p>
    </div>
    <div class="tabs">
      <button class="tab-btn active" onclick="switchTab('p1', this)">📊 Mercado TAM/SAM &amp; 4 Perfiles</button>
      <button class="tab-btn" onclick="switchTab('p2', this)">🏦 Simulador Bancario SOM &amp; Look-Alike</button>
      <button class="reset-btn" onclick="resetAll()">🔄 Resetear</button>
    </div>
  </div>

  <!-- VISTA 1 -->
  <div id="page1">
    <div class="filter-bar">
      <div class="filter-group">
        <label for="fRegion">Macrorregión:</label>
        <select id="fRegion" onchange="renderPage1()"><option value="Todas">Todas</option></select>
      </div>
      <div class="filter-group">
        <label for="fCuad">Cuadrante:</label>
        <select id="fCuad" onchange="renderPage1()"><option value="Todos">Todos</option></select>
      </div>
      <div class="filter-group">
        <label for="fPerfil">Perfil Latente (K=4):</label>
        <select id="fPerfil" onchange="renderPage1()"><option value="Todos">Todos</option></select>
      </div>
      <div class="active-pill" id="activePill">📌 Todas | Todos | Todos</div>
    </div>

    <div class="kpi-grid-5">
      <div class="kpi-card">
        <div class="kpi-header" style="background:#0284C7;">Población No Bancarizada</div>
        <div class="kpi-val" id="kpiPob">-</div>
        <div class="kpi-sub" id="kpiMuestra">-</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-header" style="background:#0D9488;">Ingreso Medio Mensual</div>
        <div class="kpi-val" id="kpiIngreso">-</div>
        <div class="kpi-sub" id="kpiColat">-</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-header" style="background:#475569;">Masa Ingresos TAM (S/ MM)</div>
        <div class="kpi-val" id="kpiTam">-</div>
        <div class="kpi-sub">Ingreso Anual No Bancarizado</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-header" style="background:#D97706;">SAM Priorizado (C1+C2)</div>
        <div class="kpi-val" id="kpiSam">-</div>
        <div class="kpi-sub" id="kpiSamShare">-</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-header" style="background:#DC2626;">IVF Promedio (0–1000)</div>
        <div class="kpi-val" id="kpiIvf">-</div>
        <div class="kpi-sub" id="kpiProp">-</div>
      </div>
    </div>

    <div class="charts-grid-2">
      <div class="chart-box">
        <h3>TAM Anual vs. SAM Bancarizable (C1+C2) por Macrorregión (S/ MM)</h3>
        <div class="chart-sub">Masa anual de ingresos laborales en adultos no bancarizados (ENAHO 2025)</div>
        <div class="chart-wrap"><canvas id="chartTamSam"></canvas></div>
      </div>
      <div class="chart-box">
        <h3>Población Objetivo en los 4 Cuadrantes Estratégicos (Millones)</h3>
        <div class="chart-sub">Separación real desde Onboarding Digital (C1) hasta Inclusión Social (C4)</div>
        <div class="chart-wrap"><canvas id="chartCuad"></canvas></div>
      </div>
      <div class="chart-box">
        <h3>Matriz 2D: Vulnerabilidad (IVF) vs. Propensión Bancaria (%)</h3>
        <div class="chart-sub">Tamaño de burbuja = Población Expandida | Prioriza alta propensión y menor vulnerabilidad</div>
        <div class="chart-wrap"><canvas id="chartBubble"></canvas></div>
      </div>
      <div class="chart-box">
        <h3>Principales Factores de Bancarización (% Impacto SHAP)</h3>
        <div class="chart-sub">Variables de negocio que explican la inclusión financiera (sin atributos protegidos)</div>
        <div class="chart-wrap"><canvas id="chartShap"></canvas></div>
      </div>
    </div>
  </div>

  <!-- VISTA 2 -->
  <div id="page2" class="hidden">
    <div class="sim-box">
      <div class="sim-title">🏦 SIMULADOR BANCARIO SOM REALISTA POR PRODUCTO (CUENTA DIGITAL C1 VS. MICROCRÉDITO MYPE C2)</div>
      <div class="sim-grid">
        <div class="sim-col">
          <h4>📱 Producto 1 — Cuenta Digital / Billetera (Sobre Cuadrante I)</h4>
          <div class="slider-item">
            <label>Cuota de Captura C1 (%) <span id="lblShare1">15%</span></label>
            <input type="range" id="sShare1" min="2" max="40" step="1" value="15" oninput="renderPage2()">
          </div>
          <div class="slider-item">
            <label>Ingreso Bancario Anual Cuenta Digital (S/) <span id="lblRev1">S/ 90</span></label>
            <input type="range" id="sRev1" min="40" max="200" step="10" value="90" oninput="renderPage2()">
          </div>
          <div class="slider-item">
            <label>CAC Onboarding Digital (S/) <span id="lblCac1">S/ 20</span></label>
            <input type="range" id="sCac1" min="5" max="50" step="5" value="20" oninput="renderPage2()">
          </div>
        </div>
        <div class="sim-col">
          <h4>🏪 Producto 2 — Microcrédito Productivo MYPE (Sobre Cuadrante II)</h4>
          <div class="slider-item">
            <label>Cuota de Captura C2 (%) <span id="lblShare2">6%</span></label>
            <input type="range" id="sShare2" min="1" max="25" step="1" value="6" oninput="renderPage2()">
          </div>
          <div class="slider-item">
            <label>Margen Financiero Anual Microcrédito (S/) <span id="lblRev2">S/ 600</span></label>
            <input type="range" id="sRev2" min="250" max="1200" step="50" value="600" oninput="renderPage2()">
          </div>
          <div class="slider-item">
            <label>CAC Oficial en Terreno (S/) <span id="lblCac2">S/ 150</span></label>
            <input type="range" id="sCac2" min="60" max="300" step="10" value="150" oninput="renderPage2()">
          </div>
        </div>
      </div>
    </div>

    <div class="kpi-grid-4">
      <div class="kpi-card">
        <div class="kpi-header" style="background:#0284C7;">Clientes Captados (SOM)</div>
        <div class="kpi-val" id="somClientes">-</div>
        <div class="kpi-sub" id="somSplit">-</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-header" style="background:#0D9488;">Ingreso Bancario Anual (S/ MM)</div>
        <div class="kpi-val" id="somIngreso">-</div>
        <div class="kpi-sub" id="somCacTot">-</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-header" style="background:#D97706;">Margen Neto Comercial (S/ MM)</div>
        <div class="kpi-val" id="somMargen">-</div>
        <div class="kpi-sub" id="somRoi">-</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-header" style="background:#475569;">Acierto Top 10% (Decil 10)</div>
        <div class="kpi-val" id="kpiD10">-</div>
        <div class="kpi-sub" id="kpiD10Sub">-</div>
      </div>
    </div>

    <div class="charts-grid-2">
      <div class="chart-box">
        <h3>Margen Neto Bancario SOM por Macrorregión (Digital vs. MYPE, S/ MM)</h3>
        <div class="chart-sub">Contribución realista por producto y región según sliders</div>
        <div class="chart-wrap"><canvas id="chartSomReg"></canvas></div>
      </div>
      <div class="chart-box">
        <h3>Curva de Deciles Look-Alike OOF (% Bancarización D10 a D1)</h3>
        <div class="chart-sub">Validación sin fuga por conglomerado (CONGLOME) vs. 60.1% tasa base nacional</div>
        <div class="chart-wrap"><canvas id="chartDeciles"></canvas></div>
      </div>
    </div>

    <div class="charts-grid-2">
      <div class="chart-box" style="grid-column: span 2; height: 300px;">
        <h3>Benchmark Look-Alike Out-of-Fold (ROC-AUC %, PR-AUC % y KS %)</h3>
        <div class="chart-sub">CatBoost + Calibración Isotónica frente a Regresión Logística Ponderada y Dummy</div>
        <div class="chart-wrap"><canvas id="chartModels"></canvas></div>
      </div>
    </div>
  </div>
</div>

<script>
const DATA = {data_json};
const fmtInt = n => Math.round(n).toLocaleString('en-US');
const fmtMM = n => 'S/ ' + n.toFixed(1) + ' MM';

let chartTamSam, chartCuad, chartBubble, chartShap, chartSomReg, chartDeciles, chartModels;

const fillSel = (id, vals) => {{
  const s = document.getElementById(id);
  vals.forEach(v => {{ const o = document.createElement('option'); o.value = v; o.textContent = v; s.appendChild(o); }});
}};
fillSel('fRegion', DATA.regions);
fillSel('fCuad', DATA.cuadrantes);
fillSel('fPerfil', DATA.perfiles);

function switchTab(tab, btn) {{
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  document.getElementById('page1').classList.toggle('hidden', tab !== 'p1');
  document.getElementById('page2').classList.toggle('hidden', tab !== 'p2');
}}

function resetAll() {{
  document.getElementById('fRegion').value = 'Todas';
  document.getElementById('fCuad').value = 'Todos';
  document.getElementById('fPerfil').value = 'Todos';
  document.getElementById('sShare1').value = 15;
  document.getElementById('sRev1').value = 90;
  document.getElementById('sCac1').value = 20;
  document.getElementById('sShare2').value = 6;
  document.getElementById('sRev2').value = 600;
  document.getElementById('sCac2').value = 150;
  renderPage1();
  renderPage2();
}}

function renderPage1() {{
  const reg = document.getElementById('fRegion').value;
  const cuad = document.getElementById('fCuad').value;
  const perf = document.getElementById('fPerfil').value;
  document.getElementById('activePill').textContent = `📌 ${{reg}} | ${{cuad}} | ${{perf === 'Todos' ? 'Todos' : perf.slice(0,22) + '...'}}`;

  const rows = DATA.segments.filter(r =>
    (reg === 'Todas' || r.region === reg) &&
    (cuad === 'Todos' || r.cuadrante === cuad) &&
    (perf === 'Todos' || r.perfil === perf)
  );

  const pob = rows.reduce((a, r) => a + r.poblacion, 0);
  const muestra = rows.reduce((a, r) => a + r.muestra, 0);
  const tam = rows.reduce((a, r) => a + r.tam_mm, 0);
  const sam = rows.filter(r => r.es_sam).reduce((a, r) => a + r.tam_mm, 0);
  const colat = rows.reduce((a, r) => a + (r.pob_colateral || 0), 0);
  const ing = pob > 0 ? rows.reduce((a, r) => a + r.ingreso_medio * r.poblacion, 0) / pob : 0;
  const ivf = pob > 0 ? rows.reduce((a, r) => a + r.ivf_medio * r.poblacion, 0) / pob : 0;
  const prop = pob > 0 ? rows.reduce((a, r) => a + r.propension_pct * r.poblacion, 0) / pob : 0;

  document.getElementById('kpiPob').textContent = (pob / 1e6).toFixed(2) + ' M';
  document.getElementById('kpiMuestra').textContent = `Muestra ENAHO: ${{fmtInt(muestra)}} obs.`;
  document.getElementById('kpiIngreso').textContent = 'S/ ' + ing.toFixed(0);
  document.getElementById('kpiColat').textContent = `Con Colateral SUNARP: ${{pob > 0 ? (colat / pob * 100).toFixed(1) : '0.0'}}%`;
  document.getElementById('kpiTam').textContent = fmtMM(tam);
  document.getElementById('kpiSam').textContent = fmtMM(sam);
  document.getElementById('kpiSamShare').textContent = `Share SAM/TAM: ${{tam > 0 ? (sam / tam * 100).toFixed(1) : '0.0'}}%`;
  document.getElementById('kpiIvf').textContent = ivf.toFixed(1);
  document.getElementById('kpiProp').textContent = `Propensión Look-Alike: ${{prop.toFixed(1)}}%`;

  // 1. TAM vs SAM por Región
  const rTam = DATA.regions.map(rg => rows.filter(r => r.region === rg).reduce((a, r) => a + r.tam_mm, 0));
  const rSam = DATA.regions.map(rg => rows.filter(r => r.region === rg && r.es_sam).reduce((a, r) => a + r.tam_mm, 0));
  if (chartTamSam) chartTamSam.destroy();
  chartTamSam = new Chart(document.getElementById('chartTamSam'), {{
    type: 'bar',
    data: {{
      labels: DATA.regions,
      datasets: [
        {{ label: 'TAM Anual (S/ MM)', data: rTam, backgroundColor: '#64748B', borderRadius: 4 }},
        {{ label: 'SAM C1+C2 (S/ MM)', data: rSam, backgroundColor: '#0284C7', borderRadius: 4 }}
      ]
    }},
    options: {{ responsive: true, maintainAspectRatio: false, plugins: {{ legend: {{ position: 'bottom' }} }} }}
  }});

  // 2. Población por los 4 Cuadrantes
  const cPob = DATA.cuadrantes.map(c => rows.filter(r => r.cuadrante === c).reduce((a, r) => a + r.poblacion / 1e6, 0));
  if (chartCuad) chartCuad.destroy();
  chartCuad = new Chart(document.getElementById('chartCuad'), {{
    type: 'bar',
    data: {{
      labels: DATA.cuadrantes,
      datasets: [{{ label: 'Población (Millones)', data: cPob, backgroundColor: ['#0D9488', '#0284C7', '#D97706', '#DC2626'], borderRadius: 4 }}]
    }},
    options: {{ indexAxis: 'y', responsive: true, maintainAspectRatio: false, plugins: {{ legend: {{ display: false }} }} }}
  }});

  // 3. Burbuja IVF vs Propensión
  const bPts = rows.map(r => ({{
    x: r.ivf_medio, y: r.propension_pct, r: Math.max(5, Math.sqrt(r.poblacion / 18000)),
    label: `${{r.region}} | ${{r.cuadrante}}`
  }}));
  if (chartBubble) chartBubble.destroy();
  chartBubble = new Chart(document.getElementById('chartBubble'), {{
    type: 'bubble',
    data: {{ datasets: [{{ label: 'Segmentos', data: bPts, backgroundColor: 'rgba(2,132,199,0.65)', borderColor: '#0369A1' }}] }},
    options: {{
      responsive: true, maintainAspectRatio: false,
      plugins: {{ legend: {{ display: false }}, tooltip: {{ callbacks: {{ label: c => `${{c.raw.label}}: IVF ${{c.raw.x}} | Prop ${{c.raw.y}}%` }} }} }},
      scales: {{ x: {{ title: {{ display: true, text: 'Índice Vulnerabilidad IVF (0-1000)' }} }}, y: {{ title: {{ display: true, text: 'Propensión Bancaria (%)' }} }} }}
    }}
  }});
}}

function renderPage2() {{
  const s1 = parseFloat(document.getElementById('sShare1').value) / 100.0;
  const r1 = parseFloat(document.getElementById('sRev1').value);
  const c1 = parseFloat(document.getElementById('sCac1').value);
  const s2 = parseFloat(document.getElementById('sShare2').value) / 100.0;
  const r2 = parseFloat(document.getElementById('sRev2').value);
  const c2 = parseFloat(document.getElementById('sCac2').value);

  document.getElementById('lblShare1').textContent = Math.round(s1 * 100) + '%';
  document.getElementById('lblRev1').textContent = 'S/ ' + fmtInt(r1);
  document.getElementById('lblCac1').textContent = 'S/ ' + fmtInt(c1);
  document.getElementById('lblShare2').textContent = Math.round(s2 * 100) + '%';
  document.getElementById('lblRev2').textContent = 'S/ ' + fmtInt(r2);
  document.getElementById('lblCac2').textContent = 'S/ ' + fmtInt(c2);

  const c1Pob = DATA.segments.filter(r => r.es_c1).reduce((a, r) => a + r.poblacion, 0);
  const c2Pob = DATA.segments.filter(r => r.es_c2).reduce((a, r) => a + r.poblacion, 0);

  const cli1 = c1Pob * s1;
  const cli2 = c2Pob * s2;
  const totCli = cli1 + cli2;

  const ing1 = (cli1 * r1) / 1e6;
  const ing2 = (cli2 * r2) / 1e6;
  const cac1 = (cli1 * c1) / 1e6;
  const cac2 = (cli2 * c2) / 1e6;

  const totIng = ing1 + ing2;
  const totCac = cac1 + cac2;
  const totNet = totIng - totCac;
  const roi = totCac > 0 ? (totNet / totCac) * 100.0 : 0;

  document.getElementById('somClientes').textContent = fmtInt(totCli);
  document.getElementById('somSplit').textContent = `Digital: ${{fmtInt(cli1)}} | MYPE: ${{fmtInt(cli2)}}`;
  document.getElementById('somIngreso').textContent = fmtMM(totIng);
  document.getElementById('somCacTot').textContent = `Inversión CAC Total: ${{fmtMM(totCac)}}`;
  document.getElementById('somMargen').textContent = fmtMM(totNet);
  document.getElementById('somRoi').textContent = `ROI Comercial: ${{roi.toFixed(0)}}% (Dig. ${{fmtMM(ing1-cac1)}} + MYPE ${{fmtMM(ing2-cac2)}})`;

  const netDigReg = DATA.regions.map(rg => {{
    const p = DATA.segments.filter(r => r.region === rg && r.es_c1).reduce((a, r) => a + r.poblacion, 0);
    return +((p * s1 * (r1 - c1)) / 1e6).toFixed(2);
  }});
  const netMypeReg = DATA.regions.map(rg => {{
    const p = DATA.segments.filter(r => r.region === rg && r.es_c2).reduce((a, r) => a + r.poblacion, 0);
    return +((p * s2 * (r2 - c2)) / 1e6).toFixed(2);
  }});

  if (chartSomReg) chartSomReg.destroy();
  chartSomReg = new Chart(document.getElementById('chartSomReg'), {{
    type: 'bar',
    data: {{
      labels: DATA.regions,
      datasets: [
        {{ label: 'Cuenta Digital C1 (S/ MM)', data: netDigReg, backgroundColor: '#0D9488', borderRadius: 4 }},
        {{ label: 'Microcrédito MYPE C2 (S/ MM)', data: netMypeReg, backgroundColor: '#0284C7', borderRadius: 4 }}
      ]
    }},
    options: {{
      responsive: true, maintainAspectRatio: false,
      plugins: {{ legend: {{ position: 'bottom' }} }},
      scales: {{ x: {{ stacked: true }}, y: {{ stacked: true }} }}
    }}
  }});
}}

function initStatic() {{
  const m = DATA.champMetrics;
  document.getElementById('kpiD10').textContent = m.d10Rate.toFixed(1) + '%';
  document.getElementById('kpiD10Sub').textContent = `vs. 60.1% base · KS ${{m.ks}}% · Gini ${{m.gini}}%`;

  chartShap = new Chart(document.getElementById('chartShap'), {{
    type: 'bar',
    data: {{
      labels: DATA.shap.map(s => s.Variable_Negocio || s.Variable_Original),
      datasets: [{{ label: '% Impacto SHAP', data: DATA.shap.map(s => s.Impacto_Relativo_pct), backgroundColor: '#0D9488', borderRadius: 4 }}]
    }},
    options: {{ indexAxis: 'y', responsive: true, maintainAspectRatio: false, plugins: {{ legend: {{ display: false }} }} }}
  }});

  chartDeciles = new Chart(document.getElementById('chartDeciles'), {{
    type: 'bar',
    data: {{ labels: DATA.deciles.map(d => 'D' + d.Decil), datasets: [{{ label: 'Tasa Bancarización (%)', data: DATA.deciles.map(d => d.Tasa_Bancarizacion_pct), backgroundColor: '#0284C7', borderRadius: 4 }}] }},
    options: {{ responsive: true, maintainAspectRatio: false, plugins: {{ legend: {{ display: false }} }} }}
  }});

  chartModels = new Chart(document.getElementById('chartModels'), {{
    type: 'bar',
    data: {{
      labels: DATA.models.map(x => x.Modelo),
      datasets: [
        {{ label: 'ROC-AUC OOF (%)', data: DATA.models.map(x => +(x.ROC_AUC_OOF * 100).toFixed(1)), backgroundColor: '#0284C7', borderRadius: 4 }},
        {{ label: 'PR-AUC OOF (%)', data: DATA.models.map(x => +(x.PR_AUC_OOF * 100).toFixed(1)), backgroundColor: '#0D9488', borderRadius: 4 }},
        {{ label: 'KS (%)', data: DATA.models.map(x => +(x.KS_pct).toFixed(1)), backgroundColor: '#D97706', borderRadius: 4 }}
      ]
    }},
    options: {{ responsive: true, maintainAspectRatio: false, plugins: {{ legend: {{ position: 'bottom' }} }} }}
  }});
}}

initStatic();
renderPage1();
renderPage2();
</script>
</body>
</html>
"""
    out_html.write_text(html, encoding="utf-8")
    return out_html


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    path = build_html_dashboard(root)
    print(f"Dashboard HTML IVF generado en: {path}")
