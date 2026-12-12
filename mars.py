import os
import math
import json
from datetime import datetime, timezone, timedelta

try:
    from flask import Flask, jsonify, render_template_string, request
    HAS_FLASK = True
except ImportError:
    HAS_FLASK = False

EPOCH_JD = 1632800.143891
SOL_IN_SECONDS = 88775.244

GANZHI_NAMES = [
    "甲子", "乙丑", "丙寅", "丁卯", "戊辰", "己巳", "庚午", "辛未", "壬申", "癸酉",
    "甲戌", "乙亥", "丙子", "丁丑", "戊寅", "己卯", "庚辰", "辛巳", "壬申", "癸酉",
    "甲申", "乙酉", "丙戌", "丁亥", "戊子", "己丑", "庚寅", "辛卯", "壬辰", "癸巳",
    "甲午", "乙未", "丙申", "丁酉", "戊戌", "己亥", "庚子", "辛丑", "壬寅", "癸卯",
    "甲辰", "乙巳", "丙午", "丁未", "戊申", "己酉", "庚戌", "辛亥", "壬子", "癸丑",
    "甲寅", "乙卯", "丙辰", "丁巳", "戊午", "己未", "庚申", "辛酉", "壬戌", "癸亥"
]

WEEKDAY_SHORT = ["日", "月", "火", "水", "木", "金", "土"]
WEEKDAY_FULL = ["日曜", "月曜", "火曜", "水曜", "木曜", "金曜", "土曜"]

MANSION_NAMES = [
    "虚宿", "危宿", "室宿", "壁宿", "奎宿", "婁宿", "胃宿",
    "昴宿", "畢宿", "觜宿", "参宿", "井宿", "鬼宿", "柳宿",
    "星宿", "張宿", "翼宿", "軫宿", "角宿", "亢宿", "氐宿",
    "房宿", "心宿", "尾宿", "箕宿", "斗宿", "牛宿", "女宿"
]

MANSION_SHORT = [m[0] for m in MANSION_NAMES]

SOLAR_TERMS = [
    ("春分", 0.0), ("清明", 15.0), ("穀雨", 30.0), ("立夏", 45.0), ("小満", 60.0), ("芒種", 75.0),
    ("夏至", 90.0), ("小暑", 105.0), ("大暑", 120.0), ("立秋", 135.0), ("処暑", 150.0), ("白露", 165.0),
    ("秋分", 180.0), ("寒露", 195.0), ("霜降", 210.0), ("立冬", 225.0), ("小雪", 240.0), ("大雪", 255.0),
    ("冬至", 270.0), ("小寒", 285.0), ("大寒", 300.0), ("立春", 315.0), ("雨水", 330.0), ("啓蟄", 345.0)
]

LEAP_YEARS_IN_31 = {3, 7, 11, 15, 19, 23, 27, 30}

def is_leap_year(Y_in_K: int) -> bool:
    return (Y_in_K % 31) in LEAP_YEARS_IN_31

def build_era_month_lengths(K: int):
    month_lengths = []
    m_global_start = K * 2163
    year_month_ranges = []
    current_m = m_global_start
    
    for Y_in_K in range(93):
        m_count = 24 if is_leap_year(Y_in_K) else 23
        year_month_ranges.append((current_m, m_count, Y_in_K))
        for _ in range(m_count):
            if current_m % 303 == 302:
                length = 28
            elif current_m % 4 in (0, 1, 2):
                length = 29
            else:
                length = 28
            month_lengths.append(length)
            current_m += 1
            
    if K % 5 in (0, 1, 3):
        m_start_y92, m_count_y92, _ = year_month_ranges[92]
        for offset in range(m_count_y92 - 1, -1, -1):
            idx = (m_start_y92 - m_global_start) + offset
            if month_lengths[idx] == 29:
                month_lengths[idx] = 28
                break
                
    return year_month_ranges, month_lengths

def calculate_martian_calendar(timestamp_utc=None):
    if timestamp_utc is None:
        dt = datetime.now(timezone.utc)
    elif isinstance(timestamp_utc, (int, float)):
        dt = datetime.fromtimestamp(timestamp_utc, tz=timezone.utc)
    else:
        dt = timestamp_utc

    ts = dt.timestamp()
    jd = 2440587.5 + (ts / 86400.0)
    delta_seconds = (jd - EPOCH_JD) * 86400.0
    
    total_sols_float = delta_seconds / SOL_IN_SECONDS
    total_sols = math.floor(total_sols_float)
    sol_fraction = total_sols_float - total_sols

    jst_dt = dt.astimezone(timezone(timedelta(hours=9)))
    millis = int((ts * 1000) % 1000)
    
    utc_str = dt.strftime("%Y-%m-%d %H:%M:%S") + f".{millis:03d} UTC"
    jst_str = jst_dt.strftime("%Y-%m-%d %H:%M:%S") + f".{millis:03d} JST"

    d_gz = GANZHI_NAMES[total_sols % 60]
    d_wk_short = WEEKDAY_SHORT[total_sols % 7]
    d_ms_short = MANSION_SHORT[total_sols % 28]
    d_combo = f"{d_gz}{d_wk_short}{d_ms_short}"

    sol_seconds = sol_fraction * SOL_IN_SECONDS
    if sol_seconds < 17 * 3600:
        h = int(sol_seconds // 3600)
        m = int((sol_seconds % 3600) // 60)
        s_float = sol_seconds % 60
        s = int(s_float)
        ms = int((s_float - s) * 1000)
        amt_str = f"{h:02d}時 {m:02d}分 {s:02d}.{ms:03d}秒 AMT"
    elif sol_seconds < 17 * 3600 + 2375.244:
        leap_sec = sol_seconds - (17 * 3600)
        m = int(leap_sec // 60)
        s_float = leap_sec % 60
        s = int(s_float)
        ms = int((s_float - s) * 1000)
        amt_str = f"17L時 {m:02d}分 {s:02d}.{ms:03d}秒 AMT"
    else:
        post_sec = sol_seconds - 2375.244
        h = int(post_sec // 3600)
        m = int((post_sec % 3600) // 60)
        s_float = post_sec % 60
        s = int(s_float)
        ms = int((s_float - s) * 1000)
        amt_str = f"{h:02d}時 {m:02d}分 {s:02d}.{ms:03d}秒 AMT"

    sol_count, K = 0, 0
    while True:
        year_ranges, m_lengths = build_era_month_lengths(K)
        era_sols = sum(m_lengths)
        if sol_count + era_sols > total_sols:
            break
        sol_count += era_sols
        K += 1
        
    year_ranges, m_lengths = build_era_month_lengths(K)
    m_idx_in_era = 0
    
    found_info = None
    for m_start_global, m_count, Y_in_K in year_ranges:
        for m_off in range(m_count):
            l = m_lengths[m_idx_in_era]
            if sol_count + l > total_sols:
                day_in_month = total_sols - sol_count
                global_M = m_start_global + m_off
                total_Y = K * 93 + Y_in_K
                
                is_leap_y = is_leap_year(Y_in_K)
                if not is_leap_y:
                    month_name = f"{m_off}月"
                else:
                    if m_off < 8:
                        month_name = f"{m_off}月"
                    elif m_off == 8:
                        month_name = f"閏8月"
                    else:
                        month_name = f"{m_off-1}月"

                m_type = ["孟月", "仲月", "季月"][global_M % 3]
                l_type = "大" if l == 29 else "小"
                month_meta = f"（{m_type}{l_type}）"

                m_gz = GANZHI_NAMES[global_M % 60]
                m_wk_short = WEEKDAY_SHORT[global_M % 7]
                m_ms_short = MANSION_SHORT[global_M % 28]
                m_combo = f"{m_gz}{m_wk_short}{m_ms_short}"

                y_gz = GANZHI_NAMES[total_Y % 60]
                y_wk_short = WEEKDAY_SHORT[total_Y % 7]
                y_ms_short = MANSION_SHORT[total_Y % 28]
                y_combo = f"{y_gz}{y_wk_short}{y_ms_short}"

                y_type_str = "閏年" if is_leap_y else "平年"
                years_left_in_era = 92 - Y_in_K
                
                era_sols_total = sum(m_lengths)
                sols_left_in_era = (sol_count + era_sols_total) - total_sols
                
                y_meta = f"（{y_type_str}、次の紀まで{years_left_in_era}年 / あと{sols_left_in_era} Sol）"

                sol_in_year = (total_sols_float - sol_count)
                ls_deg = (sol_in_year / 668.5991 * 360.0) % 360.0
                
                next_term_name = ""
                min_diff = 360.0
                for term_name, term_deg in SOLAR_TERMS:
                    diff = (term_deg - ls_deg) % 360.0
                    if diff > 0 and diff < min_diff:
                        min_diff = diff
                        next_term_name = term_name
                
                sols_to_next_term = min_diff * (668.5991 / 360.0)
                day_meta = f"（次の24節気「{next_term_name}」まで あと {sols_to_next_term:.1f} Sol）"

                months_to_next_meng = (3 - (global_M % 3)) % 3
                if months_to_next_meng == 0:
                    meng_info = "今月は重朔月（二重新月）です"
                else:
                    meng_info = f"次の重朔月まで あと {months_to_next_meng} ヶ月"

                found_info = {
                    "era": K,
                    "year_in_era": Y_in_K,
                    "total_year": total_Y,
                    "month_name": month_name,
                    "day_in_month": day_in_month,
                    "amt_time": amt_str,
                    "jst_time": jst_str,
                    "utc_time": utc_str,
                    "y_combo": y_combo,
                    "y_meta": y_meta,
                    "m_combo": m_combo,
                    "m_meta": month_meta,
                    "total_month": global_M,
                    "d_combo": d_combo,
                    "d_meta": day_meta,
                    "total_day": total_sols,
                    "julian_day": f"{jd:.6f}",
                    "ls_deg": f"{ls_deg:.3f}°",
                    "meng_info": meng_info,
                    "sols_to_next_term": f"{sols_to_next_term:.2f}",
                    "next_term_name": next_term_name
                }
                break
            sol_count += l
            m_idx_in_era += 1
        if found_info:
            break

    return found_info

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="ja">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>【石氏火星曆】 Airy-0 Standard Lunisolar Observatory Clock</title>
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Orbitron:wght@500;700;900&family=Share+Tech+Mono&family=Noto+Sans+JP:wght@400;500;700;900&display=swap" rel="stylesheet">
    <style>
        :root {
            --bg-color: #06080d;
            --card-bg: rgba(18, 22, 34, 0.85);
            --border-color: rgba(255, 82, 50, 0.25);
            --mars-red: #ff4520;
            --mars-orange: #ff7733;
            --mars-gold: #ffbe33;
            --cyan-accent: #00e5ff;
            --text-main: #f1f5f9;
            --text-sub: #94a3b8;
            --text-dim: #64748b;
        }
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body {
            font-family: "Noto Sans JP", sans-serif;
            background-color: var(--bg-color);
            background-image: 
                radial-gradient(circle at 50% 0%, rgba(255, 69, 32, 0.15) 0%, transparent 60%),
                radial-gradient(circle at 85% 85%, rgba(0, 229, 255, 0.05) 0%, transparent 40%);
            color: var(--text-main);
            min-height: 100vh;
            display: flex;
            justify-content: center;
            align-items: center;
            padding: 24px 16px;
        }
        .calendar-container {
            width: 100%;
            max-width: 820px;
            background: var(--card-bg);
            backdrop-filter: blur(16px);
            border: 1px solid var(--border-color);
            border-radius: 24px;
            padding: 36px 32px;
            box-shadow: 0 20px 50px rgba(0, 0, 0, 0.8), 0 0 30px rgba(255, 69, 32, 0.12);
        }
        .header { text-align: center; margin-bottom: 28px; }
        .header-title {
            font-size: 2.2rem;
            font-weight: 900;
            letter-spacing: 6px;
            background: linear-gradient(135deg, #ffffff 0%, var(--mars-gold) 50%, var(--mars-red) 100%);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            margin-bottom: 6px;
        }
        .header-subtitle {
            font-family: "Share Tech Mono", monospace;
            font-size: 0.85rem;
            color: var(--cyan-accent);
            letter-spacing: 2px;
            text-transform: uppercase;
        }
        .hero-clock {
            background: linear-gradient(180deg, rgba(255, 69, 32, 0.08) 0%, rgba(10, 14, 23, 0.6) 100%);
            border: 1.5px solid rgba(255, 69, 32, 0.4);
            border-radius: 20px;
            padding: 28px 20px;
            text-align: center;
            margin-bottom: 24px;
            box-shadow: inset 0 0 20px rgba(255, 69, 32, 0.1);
        }
        .hero-date {
            font-size: 2.3rem;
            font-weight: 900;
            color: #ffffff;
            letter-spacing: 2px;
            margin-bottom: 10px;
            text-shadow: 0 2px 10px rgba(0,0,0,0.5);
        }
        .hero-time {
            font-family: "Orbitron", "Share Tech Mono", monospace;
            font-size: 2.8rem;
            font-weight: 900;
            color: var(--mars-red);
            letter-spacing: 2px;
            text-shadow: 0 0 16px rgba(255, 69, 32, 0.5);
        }
        .earth-times {
            display: flex;
            justify-content: center;
            gap: 20px;
            font-family: "Share Tech Mono", monospace;
            font-size: 0.95rem;
            color: var(--text-sub);
            margin-top: 14px;
            padding-top: 12px;
            border-top: 1px dashed rgba(255, 255, 255, 0.1);
            flex-wrap: wrap;
        }
        .earth-time-item span { color: var(--mars-gold); font-weight: 700; }
        .info-grid { display: flex; flex-direction: column; gap: 14px; margin-bottom: 28px; }
        .info-card {
            background: rgba(255, 255, 255, 0.025);
            border: 1px solid rgba(255, 255, 255, 0.08);
            border-left: 5px solid var(--mars-gold);
            border-radius: 8px 14px 14px 8px;
            padding: 16px 20px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 12px;
        }
        .info-left { display: flex; align-items: baseline; gap: 12px; }
        .info-label { font-size: 1.25rem; font-weight: 800; color: #ffffff; }
        .info-combo {
            font-family: "Orbitron", "Share Tech Mono", monospace;
            font-size: 1.45rem;
            font-weight: 900;
            color: var(--mars-gold);
            letter-spacing: 1px;
            background: rgba(255, 190, 51, 0.1);
            padding: 2px 10px;
            border-radius: 6px;
            border: 1px solid rgba(255, 190, 51, 0.25);
        }
        .info-meta { font-size: 0.95rem; color: var(--text-sub); font-weight: 500; }
        .metrics-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
            gap: 12px;
            margin-bottom: 24px;
        }
        .metric-box {
            background: rgba(0, 0, 0, 0.3);
            border: 1px solid rgba(255, 255, 255, 0.06);
            border-radius: 12px;
            padding: 14px 16px;
            text-align: center;
        }
        .metric-title { font-size: 0.75rem; color: var(--text-dim); text-transform: uppercase; letter-spacing: 1px; margin-bottom: 6px; }
        .metric-value { font-family: "Share Tech Mono", monospace; font-size: 1.15rem; font-weight: 700; color: var(--cyan-accent); }
        .footer-bar {
            text-align: center;
            font-size: 0.8rem;
            color: var(--text-dim);
            border-top: 1px solid rgba(255, 255, 255, 0.08);
            padding-top: 16px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 8px;
        }
        .status-dot {
            display: inline-block;
            width: 8px;
            height: 8px;
            background-color: #10b981;
            border-radius: 50%;
            margin-right: 6px;
            box-shadow: 0 0 8px #10b981;
        }
        @media (max-width: 600px) {
            .calendar-container { padding: 24px 16px; }
            .hero-date { font-size: 1.7rem; }
            .hero-time { font-size: 2.0rem; }
            .info-card { flex-direction: column; align-items: flex-start; }
        }
    </style>
</head>
<body>
    <div class="calendar-container">
        <div class="header">
            <div class="header-title">【石氏火星曆】</div>
            <div class="header-subtitle">Airy-0 Standard Lunisolar Observatory Clock</div>
        </div>

        <div class="hero-clock">
            <div class="hero-date" id="heroDate">第--紀 --年 --月 --日</div>
            <div class="hero-time" id="heroTime">--時 --分 --.--秒 AMT</div>
            
            <div class="earth-times">
                <div class="earth-time-item">（明石時間）<span id="jstTime">----:--:-- --:--:--.-- JST</span></div>
                <div class="earth-time-item">（UTC時間）<span id="utcTime">----:--:-- --:--:--.-- UTC</span></div>
            </div>
        </div>

        <div class="info-grid">
            <div class="info-card">
                <div class="info-left">
                    <span class="info-label" id="yearLabel">第----年</span>
                    <span class="info-combo" id="yearCombo">----</span>
                </div>
                <span class="info-meta" id="yearMeta">（平年、次の紀まで--年）</span>
            </div>

            <div class="info-card">
                <div class="info-left">
                    <span class="info-label" id="monthLabel">第-----月</span>
                    <span class="info-combo" id="monthCombo">----</span>
                </div>
                <span class="info-meta" id="monthMeta">（孟月小）</span>
            </div>

            <div class="info-card">
                <div class="info-left">
                    <span class="info-label" id="dayLabel">第------日</span>
                    <span class="info-combo" id="dayCombo">----</span>
                </div>
                <span class="info-meta" id="dayMeta">（次の24節気まで -- Sol）</span>
            </div>
        </div>

        <div class="metrics-grid">
            <div class="metric-box">
                <div class="metric-title">ユリウス日 (JD)</div>
                <div class="metric-value" id="jdVal">------.------</div>
            </div>
            <div class="metric-box">
                <div class="metric-title">火星太陽黄経 (Ls)</div>
                <div class="metric-value" id="lsVal">---.---°</div>
            </div>
            <div class="metric-box">
                <div class="metric-title">会合・重朔フェーズ</div>
                <div class="metric-value" id="mengVal">------</div>
            </div>
            <div class="metric-box">
                <div class="metric-title">通算 Sol カウント</div>
                <div class="metric-value" id="solsVal">------- Sol</div>
            </div>
        </div>

        <div class="footer-bar">
            <div><span class="status-dot"></span>Leap-AMT 100ms Synchronized</div>
            <div>Airy-0 (0.0°E, 5.1°S) Base Station</div>
        </div>
    </div>

    <script>
        async function updateClock() {
            try {
                const res = await fetch("/api/now");
                const data = await res.json();

                document.getElementById("heroDate").innerText = `第${data.era}紀 ${data.year_in_era}年 ${data.month_name} ${data.day_in_month}日`;
                document.getElementById("heroTime").innerText = data.amt_time;
                document.getElementById("jstTime").innerText = data.jst_time;
                document.getElementById("utcTime").innerText = data.utc_time;

                document.getElementById("yearLabel").innerText = `第${data.total_year}年`;
                document.getElementById("yearCombo").innerText = data.y_combo;
                document.getElementById("yearMeta").innerText = data.y_meta;

                document.getElementById("monthLabel").innerText = `第${data.total_month}月`;
                document.getElementById("monthCombo").innerText = data.m_combo;
                document.getElementById("monthMeta").innerText = data.m_meta;

                document.getElementById("dayLabel").innerText = `第${data.total_day}日`;
                document.getElementById("dayCombo").innerText = data.d_combo;
                document.getElementById("dayMeta").innerText = data.d_meta;

                document.getElementById("jdVal").innerText = data.julian_day;
                document.getElementById("lsVal").innerText = data.ls_deg;
                document.getElementById("mengVal").innerText = data.meng_info;
                document.getElementById("solsVal").innerText = `${data.total_day.toLocaleString()} Sol`;
            } catch (err) {
                console.error("Fetch error:", err);
            }
        }

        setInterval(updateClock, 100);
        updateClock();
    </script>
</body>
</html>
"""

if HAS_FLASK:
    app = Flask(__name__)

    @app.route("/")
    def index():
        return render_template_string(HTML_TEMPLATE)

    @app.route("/api/now")
    def api_now():
        ts_param = request.args.get("timestamp")
        ts = float(ts_param) if ts_param else None
        return jsonify(calculate_martian_calendar(ts))

else:
    from wsgiref.simple_server import make_server

    def application(environ, start_response):
        path = environ.get("PATH_INFO", "/")
        if path == "/api/now":
            data = json.dumps(calculate_martian_calendar()).encode("utf-8")
            start_response("200 OK", [("Content-Type", "application/json"), ("Content-Length", str(len(data)))])
            return [data]
        else:
            html = HTML_TEMPLATE.encode("utf-8")
            start_response("200 OK", [("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(html)))])
            return [html]

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print(f"Starting Martian Calendar Observatory Clock Server on port {port}...")
    if HAS_FLASK:
        app.run(host="0.0.0.0", port=port)
    else:
        httpd = make_server("0.0.0.0", port, application)
        httpd.serve_forever()
