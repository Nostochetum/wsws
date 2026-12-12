import os
import math
import json
from datetime import datetime, timezone, timedelta

try:
    from flask import Flask, jsonify, render_template_string, request
    HAS_FLASK = True
except ImportError:
    HAS_FLASK = False

# ==============================================================================
# 石氏火星曆 v3.0 (エアリー0標準・重日食紀元暦) 計算エンジン
# ==============================================================================

EPOCH_JD = 1632800.143891  # BC 243-05-09 15:26:30.000 UTC
SOL_IN_SECONDS = 88775.244

GANZHI_NAMES = [
    "甲子", "乙丑", "丙寅", "丁卯", "戊辰", "己巳", "庚午", "辛未", "壬申", "癸酉",
    "甲戌", "乙亥", "丙子", "丁丑", "戊寅", "己卯", "庚辰", "辛巳", "壬午", "癸未",
    "甲申", "乙酉", "丙戌", "丁亥", "戊子", "己丑", "庚寅", "辛卯", "壬辰", "癸巳",
    "甲午", "乙未", "丙申", "丁酉", "戊戌", "己亥", "庚子", "辛丑", "壬寅", "癸卯",
    "甲辰", "乙巳", "丙午", "丁未", "戊申", "己酉", "庚戌", "辛亥", "壬子", "癸丑",
    "甲寅", "乙卯", "丙辰", "丁巳", "戊午", "己未", "庚申", "辛酉", "壬戌", "癸亥"
]

WEEKDAY_SHORT = ["日", "月", "火", "水", "木", "金", "土"]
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

def calculate_martian_calendar(timestamp_ms=None, lon_deg=0.0):
    if timestamp_ms is None:
        dt = datetime.now(timezone.utc)
    else:
        dt = datetime.fromtimestamp(timestamp_ms / 1000.0, tz=timezone.utc)

    jd = 2440587.5 + (dt.timestamp() / 86400.0)
    delta_seconds = (jd - EPOCH_JD) * 86400.0
    
    # 観測地点の経度オフセット (1度 = 246.5979秒)
    lon_offset_sec = (lon_deg / 360.0) * SOL_IN_SECONDS
    local_delta_sec = delta_seconds + lon_offset_sec

    total_sols_float = local_delta_sec / SOL_IN_SECONDS
    total_sols = math.floor(total_sols_float)
    sol_fraction = total_sols_float - total_sols

    # 明石時間 (JST)
    jst_dt = dt.astimezone(timezone(timedelta(hours=9)))
    sec_ms_str = f"{jst_dt.second:02d}.{int(jst_dt.microsecond / 1000):03d}"
    jst_str = f"{jst_dt.strftime('%Y-%m-%d %H:%M')}:{sec_ms_str} JST"

    # 干支・曜・宿
    d_gz = GANZHI_NAMES[total_sols % 60]
    d_wk_short = WEEKDAY_SHORT[total_sols % 7]
    d_ms_short = MANSION_SHORT[total_sols % 28]
    d_combo = f"{d_gz}{d_wk_short}{d_ms_short}"

    # 1. 石式 Leap-AMT (動的閏時判定 + 分秒原子時同期)
    sol_seconds = sol_fraction * SOL_IN_SECONDS
    leap_hour_slot = int((total_sols * 2375.244 / 3600.0) % 24)
    
    min_val = jst_dt.minute
    sec_val_str = sec_ms_str
    
    if sol_seconds < (leap_hour_slot * 3600.0):
        h = int(sol_seconds // 3600.0)
        h_str = f"{h:02d}"
    elif sol_seconds < (leap_hour_slot * 3600.0 + 3600.0 + 2375.244):
        h_str = f"閏{leap_hour_slot:02d}"
    else:
        post_sec = sol_seconds - 2375.244
        h = int(post_sec // 3600.0)
        h_str = f"{h:02d}"

    amt_str = f"{h_str}時 {min_val:02d}分 {sec_val_str}秒 AMT"

    # 2. NASA MTC (間延び火星秒時計)
    mtc_sec_total = sol_fraction * 86400.0
    mtc_h = int(mtc_sec_total // 3600)
    mtc_m = int((mtc_sec_total % 3600) // 60)
    mtc_s = mtc_sec_total % 60
    mtc_str = f"{mtc_h:02d}:{mtc_m:02d}:{mtc_s:06.3f} MTC"

    # 3. 紀・年・月・日算定
    sol_count, K = 0, 0
    while True:
        year_ranges, m_lengths = build_era_month_lengths(K)
        era_sols = sum(m_lengths)
        if sol_count + era_sols > total_sols:
            break
        sol_count += era_sols
        K += 1
        
    year_ranges, m_lengths = build_era_month_lengths(K)
    era_sols = sum(m_lengths)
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
                        month_name = "閏8月"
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
                next_era = K + 1

                m_lens_before = sum(m_lengths[:m_idx_in_era])
                sols_elapsed_in_era = total_sols - (sol_count - m_lens_before)
                sols_left_in_era = era_sols - sols_elapsed_in_era

                y_meta = f"（{y_type_str}、第{next_era}紀まで{years_left_in_era}年 / {sols_left_in_era} 日）"

                # 24節気推算
                m_lens_year_before = sum(m_lengths[m_idx_in_era - m_off : m_idx_in_era])
                sol_in_year = total_sols - (sol_count - m_lens_year_before)
                ls_deg = (sol_in_year / 668.5991 * 360.0) % 360.0
                next_term_name = ""
                min_diff = 9999.0
                for term_name, term_deg in SOLAR_TERMS:
                    diff = (term_deg - ls_deg + 360.0) % 360.0
                    if diff > 0 and diff < min_diff:
                        min_diff = diff
                        next_term_name = term_name
                sols_to_next_term = min_diff * (668.5991 / 360.0)
                
                day_meta = f"（{next_term_name}まで {sols_to_next_term:.1f} 日）"

                found_info = {
                    "era": K,
                    "year_in_era": Y_in_K,
                    "total_year": total_Y,
                    "month_name": month_name,
                    "day_in_month": day_in_month,
                    "amt_time": amt_str,
                    "mtc_time": mtc_str,
                    "jst_time": jst_str,
                    "y_combo": y_combo,
                    "y_meta": y_meta,
                    "m_combo": m_combo,
                    "m_meta": month_meta,
                    "total_month": global_M,
                    "d_combo": d_combo,
                    "d_meta": day_meta,
                    "total_day": total_sols
                }
                break
            sol_count += l
            m_idx_in_era += 1
        if found_info:
            break

    return found_info

# ==============================================================================
# 統合Web UI テンプレート (【石氏火星曆 v3.0】)
# 地点選択・タイムマシンシミュレータ完全内蔵
# ==============================================================================

HTML_V3_TEMPLATE = """<!DOCTYPE html>
<html lang="ja">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>【石氏火星曆 v3.0】</title>
    <style>
        :root {
            --bg-color: #0b0d12;
            --card-bg: #141824;
            --border-color: #2a324b;
            --mars-red: #ff5232;
            --mars-gold: #ffb830;
            --text-main: #e2e8f0;
            --text-sub: #94a3b8;
            --cyan-accent: #00f0ff;
        }

        body {
            font-family: 'Helvetica Neue', Arial, 'Hiragino Kaku Gothic ProN', sans-serif;
            background-color: var(--bg-color);
            color: var(--text-main);
            display: flex;
            justify-content: center;
            align-items: center;
            min-height: 100vh;
            margin: 0;
            padding: 20px;
            box-sizing: border-box;
        }

        .calendar-card {
            background: var(--card-bg);
            border: 1px solid var(--border-color);
            border-radius: 16px;
            padding: 28px;
            width: 100%;
            max-width: 680px;
            box-shadow: 0 12px 40px rgba(0, 0, 0, 0.6), 0 0 20px rgba(255, 82, 50, 0.15);
        }

        .header-title {
            color: var(--mars-gold);
            font-size: 1.6rem;
            font-weight: 700;
            letter-spacing: 3px;
            margin-bottom: 20px;
            text-align: center;
            border-bottom: 1px solid var(--border-color);
            padding-bottom: 10px;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }

        .badge-v3 {
            background: var(--mars-red);
            color: #fff;
            font-size: 0.75rem;
            padding: 3px 8px;
            border-radius: 4px;
            font-weight: 800;
            letter-spacing: 1px;
        }

        .controls-panel {
            background: rgba(255, 255, 255, 0.03);
            border: 1px solid var(--border-color);
            border-radius: 10px;
            padding: 14px;
            margin-bottom: 20px;
            display: flex;
            flex-direction: column;
            gap: 12px;
        }

        .control-group {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 10px;
            flex-wrap: wrap;
        }

        .control-label {
            font-size: 0.85rem;
            color: var(--mars-gold);
            font-weight: 700;
        }

        select, input[type="datetime-local"] {
            background: #0d101a;
            color: var(--text-main);
            border: 1px solid var(--border-color);
            border-radius: 6px;
            padding: 6px 10px;
            font-size: 0.85rem;
            outline: none;
        }

        .btn-action {
            background: var(--border-color);
            color: #fff;
            border: none;
            border-radius: 6px;
            padding: 6px 12px;
            font-size: 0.8rem;
            cursor: pointer;
            font-weight: 700;
            transition: all 0.2s;
        }

        .btn-action:hover {
            background: var(--mars-red);
        }

        .btn-active {
            background: var(--mars-red) !important;
        }

        .main-clock {
            text-align: center;
            background: rgba(255, 82, 50, 0.05);
            border: 1px solid rgba(255, 82, 50, 0.3);
            border-radius: 12px;
            padding: 20px 14px;
            margin-bottom: 20px;
        }

        .main-clock-date {
            font-size: 2.1rem;
            font-weight: 800;
            color: #ffffff;
            margin-bottom: 6px;
        }

        .main-clock-time {
            font-size: 2.4rem;
            font-weight: 900;
            color: var(--mars-red);
            font-family: 'Courier New', Courier, monospace;
            text-shadow: 0 0 10px rgba(255, 82, 50, 0.4);
        }

        .sub-clocks {
            text-align: center;
            font-size: 0.9rem;
            color: var(--text-sub);
            margin-bottom: 24px;
            line-height: 1.6;
            font-family: 'Courier New', Courier, monospace;
        }

        .detail-row {
            display: flex;
            flex-direction: column;
            gap: 12px;
        }

        .detail-item {
            background: rgba(255, 255, 255, 0.02);
            border-left: 4px solid var(--mars-gold);
            border-radius: 4px 8px 8px 4px;
            padding: 12px 16px;
            display: flex;
            align-items: baseline;
            justify-content: space-between;
            flex-wrap: wrap;
            gap: 6px;
        }

        .detail-label {
            font-size: 1.1rem;
            font-weight: 700;
            color: #ffffff;
        }

        .detail-combo {
            font-size: 1.2rem;
            font-weight: 800;
            color: var(--mars-gold);
            margin: 0 6px;
            font-family: 'Courier New', Courier, monospace;
        }

        .detail-meta {
            font-size: 0.9rem;
            color: var(--text-sub);
        }
    </style>
</head>
<body>
    <div class="calendar-card">
        <div class="header-title">
            <span>【石氏火星曆】</span>
            <span class="badge-v3">v3.0 統合版</span>
        </div>

        <div class="controls-panel">
            <div class="control-group">
                <span class="control-label">📍 観測火点（地点選択）:</span>
                <select id="locationSelect" onchange="onLocationChange()">
                    <option value="0.0">火中 エアリー0 (本初子午線 0.0°)</option>
                    <option value="133.8">オリンポス山 (133.8°W)</option>
                    <option value="77.5">ジェゼロ・クレーター (77.5°E)</option>
                    <option value="-48.0">バイキング1号基地 (48.0°W)</option>
                </select>
            </div>
            <div class="control-group">
                <span class="control-label">⏳ タイムマシン機能:</span>
                <div>
                    <input type="datetime-local" id="timeMachinePicker">
                    <button class="btn-action" onclick="applyTimeMachine()">移動</button>
                    <button class="btn-action btn-active" id="realtimeBtn" onclick="resetToRealtime()">現在時流</button>
                </div>
            </div>
        </div>

        <div class="main-clock">
            <div class="main-clock-date" id="mainDate">第--紀 --年 --月 --日</div>
            <div class="main-clock-time" id="mainTime">--時 --分 --秒 AMT</div>
        </div>

        <div class="sub-clocks">
            <div id="mtcClock">（NASA時間・間延び秒）-- MTC</div>
            <div id="jstClock">（明石時間）-- JST</div>
        </div>

        <div class="detail-row">
            <div class="detail-item">
                <div>
                    <span class="detail-label" id="yearLabel">第--年</span>
                    <span class="detail-combo" id="yearCombo">----</span>
                </div>
                <span class="detail-meta" id="yearMeta">（平年）</span>
            </div>

            <div class="detail-item">
                <div>
                    <span class="detail-label" id="monthLabel">第--月</span>
                    <span class="detail-combo" id="monthCombo">----</span>
                </div>
                <span class="detail-meta" id="monthMeta">（仲月小）</span>
            </div>

            <div class="detail-item">
                <div>
                    <span class="detail-label" id="dayLabel">第--日</span>
                    <span class="detail-combo" id="dayCombo">----</span>
                </div>
                <span class="detail-meta" id="dayMeta">（節気まで -- 日）</span>
            </div>
        </div>
    </div>

    <script>
        let isRealtime = true;
        let simulatedTimeMs = null;

        async function fetchCalendarData() {
            let url = '/api/now';
            const params = new URLSearchParams();
            
            const lon = document.getElementById('locationSelect').value;
            params.append('lon', lon);

            if (!isRealtime && simulatedTimeMs !== null) {
                params.append('ts', simulatedTimeMs);
            }

            if (params.toString()) {
                url += '?' + params.toString();
            }

            try {
                const res = await fetch(url);
                const data = await res.json();

                document.getElementById('mainDate').innerText = `第${data.era}紀 ${data.year_in_era}年 ${data.month_name} ${data.day_in_month}日`;
                document.getElementById('mainTime').innerText = data.amt_time;
                document.getElementById('mtcClock').innerText = `（NASA時間・間延び秒）${data.mtc_time}`;
                document.getElementById('jstClock').innerText = `（明石時間）${data.jst_time}`;

                document.getElementById('yearLabel').innerText = `第${data.total_year}年`;
                document.getElementById('yearCombo').innerText = data.y_combo;
                document.getElementById('yearMeta').innerText = data.y_meta;

                document.getElementById('monthLabel').innerText = `第${data.total_month}月`;
                document.getElementById('monthCombo').innerText = data.m_combo;
                document.getElementById('monthMeta').innerText = data.m_meta;

                document.getElementById('dayLabel').innerText = `第${data.total_day}日`;
                document.getElementById('dayCombo').innerText = data.d_combo;
                document.getElementById('dayMeta').innerText = data.d_meta;
            } catch (err) {
                console.error("Fetch error:", err);
            }
        }

        function onLocationChange() {
            fetchCalendarData();
        }

        function applyTimeMachine() {
            const pickerVal = document.getElementById('timeMachinePicker').value;
            if (!pickerVal) return;
            const targetDate = new Date(pickerVal);
            simulatedTimeMs = targetDate.getTime();
            isRealtime = false;
            document.getElementById('realtimeBtn').classList.remove('btn-active');
            fetchCalendarData();
        }

        function resetToRealtime() {
            isRealtime = true;
            simulatedTimeMs = null;
            document.getElementById('realtimeBtn').classList.add('btn-active');
            fetchCalendarData();
        }

        setInterval(() => {
            if (isRealtime) {
                fetchCalendarData();
            }
        }, 100);

        fetchCalendarData();
    </script>
</body>
</html>
"""

# ==============================================================================
# Web サーバー処理 (Render対応)
# ==============================================================================

if HAS_FLASK:
    app = Flask(__name__)

    @app.route("/")
    def index():
        return render_template_string(HTML_V3_TEMPLATE)

    @app.route("/api/now")
    def api_now():
        ts = request.args.get('ts', type=float)
        lon = request.args.get('lon', default=0.0, type=float)
        return jsonify(calculate_martian_calendar(ts, lon))

else:
    from wsgiref.simple_server import make_server
    from urllib.parse import parse_qs

    def application(environ, start_response):
        path = environ.get('PATH_INFO', '/')
        if path == '/api/now':
            query_string = environ.get('QUERY_STRING', '')
            qs = parse_qs(query_string)
            ts = float(qs['ts'][0]) if 'ts' in qs else None
            lon = float(qs['lon'][0]) if 'lon' in qs else 0.0
            data = json.dumps(calculate_martian_calendar(ts, lon)).encode('utf-8')
            start_response('200 OK', [('Content-Type', 'application/json'), ('Content-Length', str(len(data)))])
            return [data]
        else:
            html = HTML_V3_TEMPLATE.encode('utf-8')
            start_response('200 OK', [('Content-Type', 'text/html; charset=utf-8'), ('Content-Length', str(len(html)))])
            return [html]

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print(f"Starting Martian Calendar v3.0 Server on port {port}...")
    if HAS_FLASK:
        app.run(host="0.0.0.0", port=port)
    else:
        httpd = make_server("0.0.0.0", port, application)
        httpd.serve_forever()
