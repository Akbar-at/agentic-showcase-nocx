"""Generate the synthetic STEVIA telecom dataset (Jakarta).

Everything produced here is SYNTHETIC: site positions are near real Jakarta
neighbourhoods so the map looks credible, but every traffic, subscriber,
revenue, topology and alarm value is invented for the lab.

Run from the project root:

    python scripts/generate_telco_dataset.py

Outputs (overwritten on every run, deterministic thanks to a fixed seed):

    data/telco/sites.json          ~80 cell sites with business attributes
    data/telco/depots.json         field-team depots
    data/telco/teams.json          field teams with capabilities
    data/telco/fault_catalog.json  alarm types -> domain, repair time, impact
    data/telco/assumptions.json    business assumptions (IDR) and defaults
    data/telco/incidents/*.json    incident scenarios with alarms + injections
"""

from __future__ import annotations

import json
import math
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "telco"
SEED = 20261211

# ---------------------------------------------------------------------------
# Traffic profiles: relative traffic for each hour of the day (0..23).
# ---------------------------------------------------------------------------
PROFILES: dict[str, list[float]] = {
    "business":    [2, 1, 1, 1, 1, 2, 4, 7, 10, 10, 10, 9, 9, 10, 10, 9, 8, 7, 5, 4, 4, 3, 3, 2],
    "residential": [4, 3, 2, 2, 2, 3, 5, 6, 5, 4, 4, 4, 5, 5, 5, 5, 6, 7, 9, 10, 10, 9, 7, 5],
    "mall":        [1, 1, 1, 1, 1, 1, 1, 2, 3, 5, 7, 8, 9, 9, 9, 9, 9, 9, 10, 10, 8, 5, 2, 1],
    "transport":   [2, 1, 1, 1, 2, 5, 9, 10, 8, 6, 5, 5, 5, 5, 6, 7, 9, 10, 8, 6, 5, 4, 3, 2],
    "industrial":  [2, 2, 2, 2, 2, 3, 6, 9, 10, 10, 10, 9, 9, 10, 10, 9, 7, 5, 3, 3, 2, 2, 2, 2],
    "campus":      [1, 1, 1, 1, 1, 1, 3, 7, 10, 10, 10, 9, 9, 10, 9, 8, 6, 4, 3, 3, 2, 2, 1, 1],
    "government":  [1, 1, 1, 1, 1, 1, 3, 8, 10, 10, 10, 9, 9, 10, 9, 8, 5, 3, 2, 2, 2, 1, 1, 1],
    "hospital":    [5, 4, 4, 4, 4, 5, 6, 8, 9, 10, 10, 9, 9, 9, 9, 9, 8, 8, 8, 8, 7, 7, 6, 5],
    "airport":     [3, 2, 2, 3, 5, 8, 9, 10, 10, 9, 9, 9, 9, 9, 9, 9, 10, 10, 10, 9, 8, 7, 5, 4],
    "port":        [3, 3, 3, 3, 3, 4, 7, 9, 10, 10, 10, 9, 9, 10, 10, 9, 8, 6, 5, 4, 4, 3, 3, 3],
    "stadium":     [1, 1, 1, 1, 1, 1, 2, 3, 4, 4, 4, 4, 4, 4, 4, 5, 6, 8, 10, 10, 8, 4, 2, 1],
}

# Daily traffic range (GB/day) per profile.
DAILY_GB = {
    "business": (2600, 3800), "residential": (1500, 2600), "mall": (2200, 3400),
    "transport": (2400, 3600), "industrial": (900, 1600), "campus": (1500, 2300),
    "government": (1300, 2000), "hospital": (1100, 1700), "airport": (3500, 5000),
    "port": (1100, 1800), "stadium": (800, 1400),
}

# Subscriber value segments per profile (share of subscribers):
# HVC = high-value (postpaid / corporate), MVC = mid-value, LVC = low-value prepaid.
SEGMENT_MIX = {
    "business": {"HVC": 0.35, "MVC": 0.45, "LVC": 0.20}, "residential": {"HVC": 0.12, "MVC": 0.38, "LVC": 0.50},
    "mall": {"HVC": 0.25, "MVC": 0.45, "LVC": 0.30}, "transport": {"HVC": 0.15, "MVC": 0.40, "LVC": 0.45},
    "industrial": {"HVC": 0.20, "MVC": 0.45, "LVC": 0.35}, "campus": {"HVC": 0.08, "MVC": 0.32, "LVC": 0.60},
    "government": {"HVC": 0.40, "MVC": 0.40, "LVC": 0.20}, "hospital": {"HVC": 0.18, "MVC": 0.42, "LVC": 0.40},
    "airport": {"HVC": 0.45, "MVC": 0.40, "LVC": 0.15}, "port": {"HVC": 0.25, "MVC": 0.45, "LVC": 0.30},
    "stadium": {"HVC": 0.15, "MVC": 0.40, "LVC": 0.45},
}

# Enterprise (B2B, SLA-bound) customers per profile.
ENTERPRISE = {
    "business": (12, 30), "residential": (0, 3), "mall": (4, 10), "transport": (2, 6),
    "industrial": (8, 20), "campus": (1, 4), "government": (6, 14), "hospital": (3, 6),
    "airport": (10, 22), "port": (10, 24), "stadium": (1, 3),
}

# ---------------------------------------------------------------------------
# Clusters: (code, area name, district, lat, lon, profile, n_sites, flags)
# Coordinates are approximate neighbourhood centres in Jakarta.
# ---------------------------------------------------------------------------
CLUSTERS = [
    ("SCB", "SCBD Sudirman", "Jakarta Selatan", -6.2253, 106.8090, "business", 3, {"hub": True}),
    ("KNG", "Kuningan", "Jakarta Selatan", -6.2297, 106.8296, "business", 3, {"hub": True}),
    ("THM", "Thamrin", "Jakarta Pusat", -6.1935, 106.8230, "business", 2, {}),
    ("SNY", "Senayan GBK", "Jakarta Pusat", -6.2186, 106.8019, "stadium", 2, {}),
    ("BLM", "Blok M", "Jakarta Selatan", -6.2440, 106.8000, "mall", 2, {}),
    ("KBY", "Kebayoran Baru", "Jakarta Selatan", -6.2380, 106.7930, "residential", 2, {"hub": True}),
    ("KMG", "Kemang", "Jakarta Selatan", -6.2600, 106.8130, "residential", 2, {}),
    ("PDI", "Pondok Indah", "Jakarta Selatan", -6.2655, 106.7840, "mall", 2, {}),
    ("RSP", "RS Pondok Indah", "Jakarta Selatan", -6.2830, 106.7820, "hospital", 1, {"critical": "Hospital (RS Pondok Indah)"}),
    ("TBT", "Tebet", "Jakarta Selatan", -6.2260, 106.8530, "residential", 2, {}),
    ("STB", "Setiabudi", "Jakarta Selatan", -6.2150, 106.8300, "residential", 2, {}),
    ("CWG", "Cawang", "Jakarta Timur", -6.2440, 106.8700, "transport", 2, {}),
    ("PSM", "Pasar Minggu", "Jakarta Selatan", -6.2840, 106.8440, "residential", 2, {}),
    ("CLD", "Cilandak", "Jakarta Selatan", -6.2900, 106.8000, "residential", 2, {"hub": True}),
    ("TBS", "TB Simatupang", "Jakarta Selatan", -6.2920, 106.8200, "business", 2, {}),
    ("LBB", "Lebak Bulus", "Jakarta Selatan", -6.2890, 106.7740, "transport", 1, {}),
    ("BTR", "Bintaro", "Jakarta Selatan", -6.2700, 106.7420, "residential", 1, {}),
    ("MTG", "Menteng", "Jakarta Pusat", -6.1960, 106.8320, "government", 2, {"vip": True}),
    ("GMB", "Gambir Monas", "Jakarta Pusat", -6.1754, 106.8272, "government", 2, {"vip": True, "critical": "Government district (Medan Merdeka)"}),
    ("SLM", "Salemba RSCM", "Jakarta Pusat", -6.1960, 106.8480, "hospital", 1, {"critical": "Hospital (RSCM)"}),
    ("CPT", "Cempaka Putih", "Jakarta Pusat", -6.1800, 106.8700, "residential", 1, {}),
    ("RWM", "Rawamangun", "Jakarta Timur", -6.1950, 106.8880, "campus", 1, {}),
    ("JTN", "Jatinegara", "Jakarta Timur", -6.2150, 106.8700, "transport", 1, {}),
    ("HLM", "Halim", "Jakarta Timur", -6.2660, 106.8910, "airport", 1, {"critical": "Airport (Halim Perdanakusuma)"}),
    ("CBB", "Cibubur", "Jakarta Timur", -6.3700, 106.8900, "residential", 1, {}),
    ("PLG", "Pulogadung", "Jakarta Timur", -6.1900, 106.9100, "industrial", 1, {}),
    ("CKG", "Cakung", "Jakarta Timur", -6.1830, 106.9480, "industrial", 1, {}),
    ("KLG", "Kelapa Gading", "Jakarta Utara", -6.1580, 106.9050, "mall", 3, {"hub": True}),
    ("SNT", "Sunter", "Jakarta Utara", -6.1440, 106.8690, "industrial", 2, {}),
    ("TPK", "Tanjung Priok", "Jakarta Utara", -6.1050, 106.8810, "port", 2, {"vip": True}),
    ("PLU", "Pluit", "Jakarta Utara", -6.1170, 106.7900, "residential", 2, {}),
    ("PIK", "Pantai Indah Kapuk", "Jakarta Utara", -6.1100, 106.7400, "residential", 2, {"vip": True}),
    ("KTA", "Kota Tua", "Jakarta Barat", -6.1350, 106.8130, "transport", 1, {}),
    ("GLD", "Glodok", "Jakarta Barat", -6.1440, 106.8150, "mall", 1, {}),
    ("GRG", "Grogol", "Jakarta Barat", -6.1670, 106.7900, "campus", 1, {}),
    ("KBJ", "Kebon Jeruk", "Jakarta Barat", -6.1930, 106.7690, "residential", 1, {}),
    ("PRI", "Puri Indah", "Jakarta Barat", -6.1880, 106.7340, "mall", 1, {}),
    ("CKR", "Cengkareng", "Jakarta Barat", -6.1480, 106.7350, "residential", 1, {}),
    ("CGK", "Soekarno-Hatta Airport", "Tangerang", -6.1256, 106.6559, "airport", 2, {"critical": "Airport (Soekarno-Hatta)", "vip": True}),
]

# North Sumatra: Medan metro plus inter-city sites. Distances are far larger
# than in Jakarta, so the distance-aware routing matters more. Hubs list the
# clusters they feed explicitly ("feeds"): backhaul follows the road corridors.
SUMATRA_CLUSTERS = [
    ("MKP", "Medan Kota Merdeka", "Kota Medan", 3.5897, 98.6739, "business", 3, {"hub": True, "feeds": ["MPL", "MDN", "MKS"]}),
    ("MPL", "Medan Polonia Sun Plaza", "Kota Medan", 3.5833, 98.6720, "mall", 2, {}),
    ("MDN", "Medan Petisah", "Kota Medan", 3.5940, 98.6620, "business", 2, {}),
    ("MKS", "Kantor Gubernur Sumut", "Kota Medan", 3.5786, 98.6640, "government", 1, {"vip": True, "critical": "Government (Governor's office)"}),
    ("MSU", "USU Padang Bulan", "Kota Medan", 3.5650, 98.6560, "campus", 1, {}),
    ("RSA", "RSUP H. Adam Malik", "Kota Medan", 3.5197, 98.6094, "hospital", 1, {"critical": "Hospital (RSUP H. Adam Malik)"}),
    ("MHL", "Medan Helvetia", "Kota Medan", 3.6100, 98.6300, "residential", 2, {}),
    ("MTB", "Medan Tembung", "Kota Medan", 3.6040, 98.7180, "residential", 2, {}),
    ("MJH", "Medan Johor", "Kota Medan", 3.5350, 98.6800, "residential", 1, {}),
    ("MAM", "Terminal Amplas", "Kota Medan", 3.5390, 98.7130, "transport", 1, {}),
    ("KIM", "KIM Mabar Industrial", "Kota Medan", 3.6900, 98.6800, "industrial", 1, {}),
    ("BLW", "Belawan Port", "Kota Medan", 3.7830, 98.6900, "port", 1, {"vip": True}),
    ("SGL", "Sunggal", "Deli Serdang", 3.5800, 98.6100, "residential", 1, {}),
    ("PTM", "Percut Sei Tuan", "Deli Serdang", 3.6250, 98.7600, "residential", 1, {}),
    ("BNJ", "Binjai", "Kota Binjai", 3.6000, 98.4850, "residential", 2, {"hub": True, "feeds": ["SGL"]}),
    ("LBP", "Lubuk Pakam", "Deli Serdang", 3.5530, 98.8700, "residential", 1, {}),
    ("KNO", "Kualanamu Airport", "Deli Serdang", 3.6422, 98.8853, "airport", 2, {"vip": True, "critical": "Airport (Kualanamu International)"}),
    ("PCB", "Pancur Batu", "Deli Serdang", 3.4800, 98.6000, "residential", 1, {"hub": True, "feeds": ["SBL", "BRS", "KBJ"]}),
    ("SBL", "Sibolangit", "Deli Serdang", 3.3500, 98.5700, "transport", 1, {}),
    ("BRS", "Berastagi", "Karo", 3.1900, 98.5080, "residential", 1, {"vip": True}),
    ("KBJ", "Kabanjahe", "Karo", 3.1000, 98.4900, "residential", 1, {}),
    ("TBG", "Tebing Tinggi", "Kota Tebing Tinggi", 3.3280, 99.1620, "residential", 2, {"hub": True, "feeds": []}),
    ("PMS", "Pematangsiantar", "Kota Pematangsiantar", 2.9600, 99.0600, "residential", 2, {"hub": True, "feeds": ["PRP"]}),
    ("PRP", "Parapat Lake Toba", "Simalungun", 2.6650, 98.9350, "mall", 1, {"vip": True}),
]

REGIONS = {
    "JKT": {"name": "Jakarta", "avg_speed_kmh": 22.0, "road_factor": 1.62, "center": [-6.215, 106.83], "zoom": 12,
            "traffic_scale": 1.0},
    "SUM": {"name": "North Sumatra", "avg_speed_kmh": 38.0, "road_factor": 1.48, "center": [3.35, 98.8], "zoom": 9,
            "traffic_scale": 0.55},
}

DEPOTS = [
    {"depot_id": "DEP-SEL", "region": "JKT", "name": "FME Office South (Cilandak)", "lat": -6.2930, "lon": 106.8060},
    {"depot_id": "DEP-PST", "region": "JKT", "name": "FME Office Central (Cempaka Putih)", "lat": -6.1780, "lon": 106.8660},
    {"depot_id": "DEP-UTR", "region": "JKT", "name": "FME Office North (Kelapa Gading)", "lat": -6.1530, "lon": 106.9000},
    {"depot_id": "DEP-BRT", "region": "JKT", "name": "FME Office West (Kebon Jeruk)", "lat": -6.1910, "lon": 106.7660},
    {"depot_id": "DEP-MDN", "region": "SUM", "name": "FME Office Medan (Medan Baru)", "lat": 3.5800, "lon": 98.6600},
    {"depot_id": "DEP-DLS", "region": "SUM", "name": "FME Office Deli Serdang (Lubuk Pakam)", "lat": 3.5600, "lon": 98.8650},
    {"depot_id": "DEP-PMS", "region": "SUM", "name": "FME Office Siantar (Pematangsiantar)", "lat": 2.9650, "lon": 99.0550},
]

TEAMS = [
    {"team_id": "T-ALPHA", "name": "Team Alpha", "depot_id": "DEP-SEL", "capabilities": ["power", "ran"], "color": "#b03a2e"},
    {"team_id": "T-BRAVO", "name": "Team Bravo", "depot_id": "DEP-SEL", "capabilities": ["transmission", "ran"], "color": "#2e7d4f"},
    {"team_id": "T-CHARLIE", "name": "Team Charlie", "depot_id": "DEP-PST", "capabilities": ["power", "ran", "transmission"], "color": "#2f5d8a"},
    {"team_id": "T-DELTA", "name": "Team Delta", "depot_id": "DEP-UTR", "capabilities": ["power", "transmission"], "color": "#b8691b"},
    {"team_id": "T-ECHO", "name": "Team Echo", "depot_id": "DEP-BRT", "capabilities": ["power", "ran"], "color": "#6b4c9a"},
    {"team_id": "T-KESAWAN", "name": "Team Kesawan", "depot_id": "DEP-MDN", "capabilities": ["power", "ran"], "color": "#b03a2e"},
    {"team_id": "T-DELI", "name": "Team Deli", "depot_id": "DEP-MDN", "capabilities": ["transmission", "ran", "power"], "color": "#2e7d4f"},
    {"team_id": "T-KUALA", "name": "Team Kuala", "depot_id": "DEP-DLS", "capabilities": ["power", "ran"], "color": "#2f5d8a"},
    {"team_id": "T-TOBA", "name": "Team Toba", "depot_id": "DEP-PMS", "capabilities": ["power", "transmission"], "color": "#b8691b"},
]
for _t in TEAMS:
    _t["region"] = "SUM" if _t["depot_id"] in ("DEP-MDN", "DEP-DLS", "DEP-PMS") else "JKT"

FAULT_CATALOG = {
    "FIBER_CUT": {
        "baseline_mttr_h": {"JKT": 10.0, "SUM": 14.0},
        "domain": "transmission", "repair_h": 3.0, "impact": 1.0, "remote_fixable": False,
        "label": "Fiber cut (transport link LOS)", "sop": "SOP-TX-002",
        "note": "If the site is a transmission hub, every downstream site is isolated until the fiber is spliced.",
    },
    "MW_LINK_DOWN": {
        "baseline_mttr_h": {"JKT": 7.0, "SUM": 10.0},
        "domain": "transmission", "repair_h": 1.5, "impact": 1.0, "remote_fixable": False,
        "label": "Microwave link down", "sop": "SOP-TX-003",
        "note": "Usually antenna misalignment or ODU failure after wind/rain.",
    },
    "MAINS_FAILURE": {
        "baseline_mttr_h": {"JKT": 4.0, "SUM": 5.5},
        "domain": "power", "repair_h": 0.75, "impact": 1.0, "remote_fixable": False,
        "label": "Mains (PLN) power failure - running on battery", "sop": "SOP-PWR-001",
        "note": "Site stays up on battery; it goes down when the battery is depleted. A genset that arrives before depletion prevents the outage.",
        "battery_backed": True,
    },
    "POWER_SITE_DOWN": {
        "baseline_mttr_h": {"JKT": 6.5, "SUM": 9.0},
        "domain": "power", "repair_h": 1.0, "impact": 1.0, "remote_fixable": False,
        "label": "Site down - battery depleted", "sop": "SOP-PWR-001",
        "note": "Mobile genset deployment required.",
    },
    "RRU_FAULT": {
        "baseline_mttr_h": {"JKT": 8.0, "SUM": 11.0},
        "domain": "ran", "repair_h": 1.5, "impact": 0.33, "remote_fixable": False,
        "label": "RRU hardware fault (one sector down)", "sop": "SOP-RAN-004",
        "note": "One of three sectors is off air; neighbours partly cover.",
    },
    "BBU_HANG": {
        "baseline_mttr_h": {"JKT": 4.0, "SUM": 5.0},
        "domain": "ran", "repair_h": 1.0, "impact": 1.0, "remote_fixable": True, "remote_h": 0.25,
        "label": "BBU software hang", "sop": "SOP-RAN-005",
        "note": "Try a remote reset from the NOC first; dispatch only if the reset fails.",
    },
    "VSWR_DEGRADED": {
        "baseline_mttr_h": {"JKT": 9.0, "SUM": 12.0},
        "domain": "ran", "repair_h": 1.25, "impact": 0.4, "remote_fixable": False,
        "label": "High VSWR - degraded cell", "sop": "SOP-RAN-004",
        "note": "Feeder/connector water ingress; capacity degraded, not fully down.",
    },
    "SITE_ISOLATED": {
        "baseline_mttr_h": {"JKT": 10.0, "SUM": 14.0},
        "domain": "symptom", "repair_h": 0.0, "impact": 1.0, "remote_fixable": False,
        "label": "Site isolated (S1/backhaul down) - symptom", "sop": "SOP-TX-002",
        "note": "Symptom alarm. Root cause is upstream (hub transmission). Fixing the hub restores this site.",
    },
}

ASSUMPTIONS = {
    "currency": "IDR",
    "revenue_per_gb_idr": 6500,
    "arpu_month_idr": 55000,
    "segment_arpu_month_idr": {"HVC": 150000, "MVC": 55000, "LVC": 22000},
    "customer_lifetime_months": 12,
    "subscribers_per_daily_gb": 5.0,
    "churn_prob_per_outage_hour_base": 0.0001,
    "churn_prob_per_outage_hour_per_repeat": 0.00015,
    "sla_penalty_per_enterprise_per_hour_idr": 100000,
    "potential_impact_horizon_h": 4,
    "road_factor": 1.4,
    "avg_speed_kmh": 22.0,
    "regions": REGIONS,
    "dispatch_prep_h": 0.25,
    "plan_delay_min": 15,
    "default_weights": {"revenue": 1.0, "churn": 1.0, "sla": 1.0, "critical_penalty_idr_h": 15000000},
    "priority_bands": {"P1": 60, "P2": 35, "P3": 15},
    "priority_mix": {"impact": 0.6, "efficiency": 0.4},
    "baseline_access_per_km": 0.004,
    "telemetry_cells_per_site": 3,
    "notes": [
        "All numbers are synthetic lab assumptions, not operator data.",
        "Revenue at risk = hourly traffic (GB) x revenue per GB x impact x (1 - neighbour coverage).",
        "Churn exposure per outage hour = affected subscribers per segment (HVC/MVC/LVC) x churn probability x segment ARPU (IDR 150k / 55k / 22k per month) x lifetime months.",
        "SLA exposure per outage hour = enterprise customers x penalty per enterprise per hour.",
        "Business impact per hour = revenue at risk + churn exposure + SLA exposure.",
        "Potential impact = business impact accumulated over the next potential_impact_horizon_h hours (default 4) if nothing is fixed, following each site's hourly traffic profile; sites on battery only count from their depletion time.",
        "Critical sites (hospital, airport, government) add a policy penalty per outage hour so they are never starved; it steers the plan but is not counted as money lost.",
        "Priority score = 60% business impact score + 40% field efficiency score (impact per hour of travel + repair), discounted for sites still running on battery.",
        "Travel time = road distance / average regional speed (Jakarta 22 km/h, North Sumatra 38 km/h mixing Medan city and inter-city roads). Road distance is the real driving route (GraphHopper on OpenStreetMap, data/telco/road_matrix.json) where fetched, otherwise straight-line distance x road factor (Jakarta 1.62, North Sumatra 1.48: median real/straight ratio of 132 GraphHopper legs, scripts/telco_route_geohash.py).",
        "North Sumatra traffic per site is scaled to 55% of Jakarta levels.",
        "Baseline MTTR = the site's average time to restore over the last 3 months under today's manual process (FIFO triage, phone dispatch); synthetic: by fault type and region, +0.4% per km from the nearest FME office. Counted from outage start; for mains failures, from battery depletion.",
        "Revenue saved per site = (baseline MTTR - STEVIA MTTR) x revenue at risk per hour at outage start.",
    ],
}


def _haversine_km(a_lat, a_lon, b_lat, b_lon):
    r = 6371.0
    p1, p2 = math.radians(a_lat), math.radians(b_lat)
    dp, dl = p2 - p1, math.radians(b_lon - a_lon)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def _make_site(rng, region, prefix, code, area, district, lat, lon, profile, i, flags, jitter_deg, scale):
    jitter = 0.0 if i == 1 else jitter_deg
    s_lat = round(lat + rng.uniform(-jitter, jitter), 5)
    s_lon = round(lon + rng.uniform(-jitter, jitter), 5)
    lo, hi = DAILY_GB[profile]
    daily_gb = int(rng.randint(lo, hi) * scale)
    e_lo, e_hi = ENTERPRISE[profile]
    outages = rng.choices([0, 0, 0, 1, 1, 2, 3], k=1)[0]
    return {
        "site_id": f"{prefix}-{code}-{i:03d}",
        "region": region,
        "name": f"{area} {i}",
        "area": area,
        "district": district,
        "lat": s_lat,
        "lon": s_lon,
        "profile": profile,
        "technology": rng.choice(["4G", "4G/5G", "4G/5G"]) if profile in ("business", "mall", "airport") else rng.choice(["4G", "4G", "4G/5G"]),
        "daily_traffic_gb": daily_gb,
        "subscribers": int(daily_gb * ASSUMPTIONS["subscribers_per_daily_gb"]),
        "enterprise_customers": max(0, int(round(rng.randint(e_lo, e_hi) * (1.0 if scale >= 1 else 0.7)))),
        "neighbor_coverage": round(rng.uniform(0.15, 0.45) * (1.0 if scale >= 1 else 0.6), 2),
        "battery_backup_h": round(rng.choice([2.0, 3.0, 4.0, 4.0, 6.0]), 1),
        "outages_30d": outages,
        "segments": dict(SEGMENT_MIX[profile]),
        "vip": bool(flags.get("vip")),
        "critical": (flags.get("critical") if i == 1 else None),
        "is_hub": bool(flags.get("hub")) and i == 1,
        "hub_id": None,
    }


def build_sites(rng: random.Random) -> list[dict]:
    # --- Jakarta (dense urban) ---------------------------------------------
    sites: list[dict] = []
    for code, area, district, lat, lon, profile, n, flags in CLUSTERS:
        for i in range(1, n + 1):
            sites.append(_make_site(rng, "JKT", "JKT", code, area, district, lat, lon, profile, i, flags,
                                    0.006, REGIONS["JKT"]["traffic_scale"]))

    # Topology: every hub feeds its 2-4 nearest non-hub sites within 4 km
    # (microwave chain behind a fiber point of presence).
    hubs = [s for s in sites if s["is_hub"]]
    for hub in hubs:
        cands = sorted(
            (s for s in sites if not s["is_hub"] and s["hub_id"] is None and s["site_id"] != hub["site_id"]),
            key=lambda s: _haversine_km(hub["lat"], hub["lon"], s["lat"], s["lon"]),
        )
        n_children = rng.randint(2, 4)
        for child in cands[:n_children]:
            if _haversine_km(hub["lat"], hub["lon"], child["lat"], child["lon"]) <= 4.0:
                child["hub_id"] = hub["site_id"]

    # --- North Sumatra (Medan metro + inter-city) ---------------------------
    sum_sites: list[dict] = []
    for code, area, district, lat, lon, profile, n, flags in SUMATRA_CLUSTERS:
        for i in range(1, n + 1):
            sum_sites.append(_make_site(rng, "SUM", "SUM", code, area, district, lat, lon, profile, i, flags,
                                        0.01, REGIONS["SUM"]["traffic_scale"]))
    by_code: dict[str, list[dict]] = {}
    for st in sum_sites:
        by_code.setdefault(st["site_id"].split("-")[1], []).append(st)
    for code, *_rest, flags in SUMATRA_CLUSTERS:
        if not flags.get("hub"):
            continue
        hub = by_code[code][0]
        for child in by_code[code][1:]:
            child["hub_id"] = hub["site_id"]
        for fed in flags.get("feeds", []):
            for child in by_code[fed]:
                if not child["is_hub"]:
                    child["hub_id"] = hub["site_id"]
    sites.extend(sum_sites)

    for hub in (s for s in sites if s["is_hub"]):
        hub["downstream"] = [s["site_id"] for s in sites if s["hub_id"] == hub["site_id"]]
    return sites


def build_incidents(sites: list[dict]) -> list[dict]:
    by_id = {s["site_id"]: s for s in sites}

    def children(hub_id):
        return by_id[hub_id].get("downstream", [])

    # --- INC-JKT-001: South/Central Jakarta, weekday morning peak ---------
    inc1_alarms = [
        ("JKT-KNG-001", "FIBER_CUT", 0, {"note": "Third-party roadworks on Jl. HR Rasuna Said"}),
        ("JKT-KBY-002", "MAINS_FAILURE", 2, {"battery_remaining_h": 0.5}),
        ("JKT-BLM-001", "MAINS_FAILURE", 2, {"battery_remaining_h": 1.5}),
        ("JKT-SNY-001", "MAINS_FAILURE", 3, {"battery_remaining_h": 3.5}),
        ("JKT-BLM-002", "POWER_SITE_DOWN", 4, {}),
        ("JKT-KMG-001", "POWER_SITE_DOWN", 5, {}),
        ("JKT-RSP-001", "RRU_FAULT", 6, {}),
        ("JKT-TBT-001", "BBU_HANG", 7, {}),
        ("JKT-CLD-002", "MW_LINK_DOWN", 8, {}),
        ("JKT-PSM-001", "VSWR_DEGRADED", 9, {}),
        ("JKT-SCB-002", "RRU_FAULT", 10, {}),
        ("JKT-TBS-001", "POWER_SITE_DOWN", 11, {}),
        ("JKT-PDI-001", "MAINS_FAILURE", 12, {"battery_remaining_h": 2.0}),
        ("JKT-CWG-001", "MW_LINK_DOWN", 13, {}),
    ]
    alarms1 = []
    n = 1
    for site_id, fault, minute, extra in inc1_alarms:
        alarms1.append({"alarm_id": f"ALM-001-{n:03d}", "site_id": site_id, "fault": fault,
                        "raised_min": minute, **extra})
        n += 1
        if fault == "FIBER_CUT":
            for child in children(site_id):
                alarms1.append({"alarm_id": f"ALM-001-{n:03d}", "site_id": child, "fault": "SITE_ISOLATED",
                                "raised_min": minute + 1})
                n += 1

    inc1 = {
        "incident_id": "INC-JKT-001",
        "title": "South Jakarta PLN power outage + fiber cut at Kuningan hub",
        "description": (
            "Weekday morning peak. A PLN grid disturbance hits Kebayoran/Blok M/Senayan/Pondok Indah, "
            "roadworks cut the fiber feeding the Kuningan transmission hub, and several unrelated RAN "
            "faults are open at the same time."
        ),
        "detected_at": "2026-12-11T08:40:00+07:00",
        "region": "Jakarta Selatan / Pusat",
        "available_teams": ["T-ALPHA", "T-BRAVO", "T-CHARLIE", "T-ECHO"],
        "news_queries": ["pemadaman listrik PLN Jakarta Selatan", "gangguan sinyal Jakarta", "banjir Jakarta Selatan"],
        "blocked_sites": [],
        "alarms": alarms1,
        "injections": [
            {
                "injection_id": "INJ-001-A",
                "at_min": 60,
                "title": "RSCM hospital site loses mains power (35 min battery left)",
                "alarms": [{"alarm_id": "ALM-001-900", "site_id": "JKT-SLM-001", "fault": "MAINS_FAILURE",
                            "raised_min": 60, "battery_remaining_h": 0.6}],
            },
            {
                "injection_id": "INJ-001-B",
                "at_min": 90,
                "title": "Gambir government district microwave link down",
                "alarms": [{"alarm_id": "ALM-001-901", "site_id": "JKT-GMB-001", "fault": "MW_LINK_DOWN",
                            "raised_min": 90}],
            },
        ],
    }

    # --- INC-JKT-002: North Jakarta flood, evening peak --------------------
    inc2_alarms = [
        ("JKT-KLG-001", "FIBER_CUT", 0, {"note": "Flooded manhole, fiber joint closure submerged"}),
        ("JKT-SNT-001", "POWER_SITE_DOWN", 1, {}),
        ("JKT-SNT-002", "MAINS_FAILURE", 2, {"battery_remaining_h": 1.0}),
        ("JKT-TPK-001", "MAINS_FAILURE", 2, {"battery_remaining_h": 2.5}),
        ("JKT-TPK-002", "POWER_SITE_DOWN", 3, {}),
        ("JKT-PLU-001", "POWER_SITE_DOWN", 4, {}),
        ("JKT-PLU-002", "MAINS_FAILURE", 4, {"battery_remaining_h": 0.75}),
        ("JKT-KTA-001", "MW_LINK_DOWN", 6, {}),
        ("JKT-PIK-001", "BBU_HANG", 7, {}),
        ("JKT-GLD-001", "VSWR_DEGRADED", 8, {}),
        ("JKT-CPT-001", "RRU_FAULT", 9, {}),
        ("JKT-PIK-002", "MAINS_FAILURE", 10, {"battery_remaining_h": 3.0}),
    ]
    alarms2 = []
    n = 1
    for site_id, fault, minute, extra in inc2_alarms:
        alarms2.append({"alarm_id": f"ALM-002-{n:03d}", "site_id": site_id, "fault": fault,
                        "raised_min": minute, **extra})
        n += 1
        if fault == "FIBER_CUT":
            for child in children(site_id):
                alarms2.append({"alarm_id": f"ALM-002-{n:03d}", "site_id": child, "fault": "SITE_ISOLATED",
                                "raised_min": minute + 1})
                n += 1

    inc2 = {
        "incident_id": "INC-JKT-002",
        "title": "North Jakarta flash flood - power and transport failures",
        "description": (
            "Evening peak, heavy rain. Flooding in Kelapa Gading, Sunter, Pluit and Tanjung Priok "
            "causes PLN cuts and a submerged fiber joint at the Kelapa Gading hub. Pluit 1 is "
            "inaccessible (road flooded > 50 cm)."
        ),
        "detected_at": "2026-12-11T17:30:00+07:00",
        "region": "Jakarta Utara",
        "available_teams": ["T-CHARLIE", "T-DELTA", "T-ECHO"],
        "news_queries": ["banjir Jakarta Utara", "pemadaman listrik PLN Jakarta Utara", "genangan Kelapa Gading"],
        "blocked_sites": [{"site_id": "JKT-PLU-001", "reason": "Access road flooded > 50 cm (field safety rule)"}],
        "alarms": alarms2,
        "injections": [
            {
                "injection_id": "INJ-002-A",
                "at_min": 45,
                "title": "Soekarno-Hatta airport site mains failure (40 min battery left)",
                "alarms": [{"alarm_id": "ALM-002-900", "site_id": "JKT-CGK-001", "fault": "MAINS_FAILURE",
                            "raised_min": 45, "battery_remaining_h": 0.67}],
            },
        ],
    }
    # --- INC-SUM-001: North Sumatra, evening peak, heavy rain ---------------
    inc3_alarms = [
        ("SUM-PCB-001", "FIBER_CUT", 0, {"note": "Landslide on Jl. Jamin Ginting (Medan-Berastagi) cut the fiber route"}),
        ("SUM-MKP-002", "MAINS_FAILURE", 2, {"battery_remaining_h": 0.5}),
        ("SUM-MPL-001", "MAINS_FAILURE", 2, {"battery_remaining_h": 1.5}),
        ("SUM-MHL-001", "POWER_SITE_DOWN", 3, {}),
        ("SUM-MTB-001", "MAINS_FAILURE", 3, {"battery_remaining_h": 2.5}),
        ("SUM-RSA-001", "MAINS_FAILURE", 4, {"battery_remaining_h": 0.8}),
        ("SUM-KNO-001", "RRU_FAULT", 5, {}),
        ("SUM-BLW-001", "MW_LINK_DOWN", 6, {}),
        ("SUM-BNJ-002", "BBU_HANG", 7, {}),
        ("SUM-TBG-001", "POWER_SITE_DOWN", 8, {}),
        ("SUM-PMS-002", "VSWR_DEGRADED", 9, {}),
        ("SUM-PRP-001", "POWER_SITE_DOWN", 10, {}),
        ("SUM-SBL-001", "POWER_SITE_DOWN", 11, {"note": "Landslide area"}),
    ]
    alarms3 = []
    n = 1
    for site_id, fault, minute, extra in inc3_alarms:
        alarms3.append({"alarm_id": f"ALM-S01-{n:03d}", "site_id": site_id, "fault": fault,
                        "raised_min": minute, **extra})
        n += 1
        if fault == "FIBER_CUT":
            for child in children(site_id):
                alarms3.append({"alarm_id": f"ALM-S01-{n:03d}", "site_id": child, "fault": "SITE_ISOLATED",
                                "raised_min": minute + 1})
                n += 1
    inc3 = {
        "incident_id": "INC-SUM-001",
        "region_code": "SUM",
        "title": "North Sumatra storm - Medan PLN outage + landslide fiber cut to Karo highlands",
        "description": (
            "Evening peak, heavy rain across Medan and Deli Serdang. A PLN feeder trip takes down power in "
            "central Medan (incl. RSUP H. Adam Malik), a landslide on the Medan-Berastagi road cuts the fiber "
            "into the Pancur Batu hub isolating Sibolangit, Berastagi and Kabanjahe, and faults are open as far "
            "as Tebing Tinggi and Parapat (Lake Toba), 50-170 km from Medan. Sibolangit is inside the landslide "
            "zone and cannot be reached."
        ),
        "detected_at": "2026-12-11T19:10:00+07:00",
        "region": "North Sumatra (Medan, Deli Serdang, Karo, Simalungun)",
        "available_teams": ["T-KESAWAN", "T-DELI", "T-KUALA", "T-TOBA"],
        "news_queries": ["longsor Jalan Jamin Ginting Berastagi", "pemadaman listrik PLN Medan", "banjir Medan Deli Serdang"],
        "blocked_sites": [{"site_id": "SUM-SBL-001", "reason": "Landslide on Jl. Jamin Ginting - road closed by BPBD (field safety rule)"}],
        "alarms": alarms3,
        "injections": [
            {
                "injection_id": "INJ-S01-A",
                "at_min": 50,
                "title": "Kualanamu airport site 2 loses mains power (40 min battery left)",
                "alarms": [{"alarm_id": "ALM-S01-900", "site_id": "SUM-KNO-002", "fault": "MAINS_FAILURE",
                            "raised_min": 50, "battery_remaining_h": 0.67}],
            },
            {
                "injection_id": "INJ-S01-B",
                "at_min": 80,
                "title": "Governor's office (Kantor Gubernur Sumut) site microwave link down",
                "alarms": [{"alarm_id": "ALM-S01-901", "site_id": "SUM-MKS-001", "fault": "MW_LINK_DOWN",
                            "raised_min": 80}],
            },
        ],
    }
    inc1["region_code"] = "JKT"
    inc2["region_code"] = "JKT"
    return [inc1, inc2, inc3]


def main() -> None:
    rng = random.Random(SEED)
    sites = build_sites(rng)
    # Make the demo story deterministic regardless of the random draw.
    by_id = {s["site_id"]: s for s in sites}
    by_id["JKT-KMG-001"]["outages_30d"] = 3   # repeat-failure site: churn risk
    by_id["JKT-TBS-001"]["outages_30d"] = 2
    by_id["JKT-PLU-002"]["outages_30d"] = 3
    by_id["JKT-SCB-002"]["enterprise_customers"] = 28

    incidents = build_incidents(sites)
    (OUT / "incidents").mkdir(parents=True, exist_ok=True)
    (OUT / "sites.json").write_text(json.dumps(sites, indent=2), encoding="utf-8")
    (OUT / "depots.json").write_text(json.dumps(DEPOTS, indent=2), encoding="utf-8")
    (OUT / "teams.json").write_text(json.dumps(TEAMS, indent=2), encoding="utf-8")
    (OUT / "fault_catalog.json").write_text(json.dumps(FAULT_CATALOG, indent=2), encoding="utf-8")
    assumptions = dict(ASSUMPTIONS)
    assumptions["traffic_profiles"] = PROFILES
    (OUT / "assumptions.json").write_text(json.dumps(assumptions, indent=2), encoding="utf-8")
    for inc in incidents:
        (OUT / "incidents" / f"{inc['incident_id']}.json").write_text(json.dumps(inc, indent=2), encoding="utf-8")

    hubs = [s for s in sites if s["is_hub"]]
    print(f"sites={len(sites)} hubs={len(hubs)} incidents={len(incidents)}")
    for h in hubs:
        print(f"  hub {h['site_id']} -> {h['downstream']}")
    for inc in incidents:
        print(f"  {inc['incident_id']}: {len(inc['alarms'])} alarms, {len(inc['injections'])} injections")


if __name__ == "__main__":
    main()
