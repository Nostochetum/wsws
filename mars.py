import os
import math
import json
from datetime import datetime, timezone, timedelta

# Try importing Flask, fallback to wsgiref/http.server
try:
    from flask import Flask, jsonify, render_template_string, request
    HAS_FLASK = True
except ImportError:
    HAS_FLASK = False

# ==============================================================================
# 石氏火星曆（エアリー0標準・重日食紀元暦） 天体計算エンジン v3.5 決定版
# ==============================================================================

EPOCH_JD = 1632800.143891  # BC 243-05-09 15:26:30.000 UTC
SOL_IN_SECONDS = 88775.244  # 1 Sol = 88,775.244 SI秒

# 干支（60）、七曜（7）、二十八宿（28）
GANZHI_NAMES = [
    "甲子", "乙丑", "丙寅", "丁卯", "戊辰", "己巳", "庚午", "辛未", "壬申", "癸酉",
    "甲戌", "乙亥", "丙子", "丁丑", "戊寅", "己卯", "庚辰", "辛巳", "壬午", "癸未",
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

# 二十四節気（火星太陽黄経 Ls 定気法）
SOLAR_TERMS = [
    ("春分", 0.0), ("清明", 15.0), ("穀雨", 30.0), ("立夏", 45.0), ("小満", 60.0), ("芒種", 75.0),
    ("夏至", 90.0), ("小暑", 105.0), ("大暑", 120.0), ("立秋", 135.0), ("処暑", 150.0), ("白露", 165.0),
    ("秋分", 180.0), ("寒露", 195.0), ("霜降", 210.0), ("立冬", 225.0), ("小雪", 240.0), ("大雪", 255.0),
    ("冬至", 270.0), ("小寒", 285.0), ("大寒", 300.0), ("立春", 315.0), ("雨水", 330.0), ("啓蟄", 345.0)
]

# 31年周期内の閏年位置（8回）
LEAP_YEARS_IN_31 = {3, 7, 11, 15, 19, 23, 27, 30}

def is_leap_year(Y_in_K: int) -> bool:
    return (Y_in_K % 31) in LEAP_YEARS_IN_31

def build_era_month_lengths(K: int):
    """第K紀（93火星年＝2163月）の各月日数（大紀減日込み）"""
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
            
    # 大紀減日ルール (K % 5 ∈ {0, 1, 3} の第92年最終大の月を-1 Sol)
    if K % 5 in (0, 1, 3):
        m_start_y92, m_count_y92, _ = year_month_ranges[92]
        for offset in range(m_count_y92 - 1, -1, -1):
            idx = (m_start_y92 - m_global_start) + offset
            if month_lengths[idx] == 29:
                month_lengths[idx] = 28
                break
                
    return year_month_ranges, month_lengths

def compute_mars_astronomy(dt_utc, lon_deg=0.0):
    """火星の天文学的パラメータ（軌道離心率 e=0.093412 補正項付き Ls, 視太陽時, 均時差）"""
    jd = 2440587.5 + (dt_utc.timestamp() / 86400.0)
    delta_sec = (jd - EPOCH_JD) * 86400.0
    
    # 通算 Sol
    total_sols_float = delta_sec / SOL_IN_SECONDS
    total_sols = math.floor(total_sols_float)
    sol_fraction = total_sols_float - total_sols

    # 太陽黄経 Ls (離心率 e=0.093412 補正)
    # J2000からの日数 d
    d = jd - 2451545.0
    # 平均近点角 M (度)
    M_deg = (19.3730 + 0.52402075 * d) % 360.0
    M_rad = math.radians(M_deg)
    
    # 中心差 (Equation of Center E)
    E_deg = (10.691 + 3.0e-7 * d) * math.sin(M_rad) + 0.623 * math.sin(2 * M_rad) + 0.050 * math.sin(3 * M_rad) + 0.005 * math.sin(4 * M_rad)
    # 真近点角 nu
    # 太陽黄経 Ls (春分起点)
    ls_deg = (M_deg + E_deg + 248.0281) % 360.0

    # 連続視太陽時間数 (Continuous Solar Hours from epoch)
    # 経度 lon_deg 補正
    continuous_solar_hours = total_sols_float * 24.0 + (lon_deg / 15.0)
    
    return jd, delta_sec, total_sols_float, total_sols, sol_fraction, ls_deg, continuous_solar_hours

def get_si_hour_leap_status(dt_utc, lon_deg=0.0):
    """
    定気法 Leap-AMT (無中気置閏時法) の時間枠判定。
    1 SI時間 (3,600秒) の間に、視太陽時間の整数境界 (0..23時) を跨ぐかどうか。
    - 整数境界を跨ぐ場合: 通常時間 (例: 17時)
    - 整数境界を跨がない場合: 閏時間 (例: 閏17時)
    """
    jd = 2440587.5 + (dt_utc.timestamp() / 86400.0)
    si_sec_from_epoch = (jd - EPOCH_JD) * 86400.0
    si_hour_idx = math.floor(si_sec_from_epoch / 3600.0)
    
    # この SI 時間枠の開始(t1) と 終了(t2)
    t1_sec = si_hour_idx * 3600.0
    t2_sec = (si_hour_idx + 1) * 3600.0
    
    jd1 = EPOCH_JD + (t1_sec / 86400.0)
    jd2 = EPOCH_JD + (t2_sec / 86400.0)
    
    dt1 = datetime.fromtimestamp((jd1 - 2440587.5) * 86400.0, tz=timezone.utc)
    dt2 = datetime.fromtimestamp((jd2 - 2440587.5) * 86400.0, tz=timezone.utc)
    
    _, _, _, _, _, _, sh1 = compute_mars_astronomy(dt1, lon_deg)
    _, _, _, _, _, _, sh2 = compute_mars_astronomy(dt2, lon_deg)
    
    b1 = math.floor(sh1)
    b2 = math.floor(sh2)
    
    # 整数境界を跨ぐか判定
    if b1 != b2:
        # 通常時間 (境界 b2 の時刻)
        hour_num = int(b2 % 24)
        is_leap = False
        label = f"{hour_num:02d}時"
    else:
        # 閏時間 (無中気)
        hour_num = int(b1 % 24)
        is_leap = True
        label = f"閏{hour_num:02d}時"
        
    return is_leap, label, si_hour_idx, dt1

def find_next_leap_hour(start_dt_utc=None, lon_deg=0.0):
    """直近未来に発生する次の「閏時（無中時）」の開始時刻を検索"""
    if start_dt_utc is None:
        start_dt_utc = datetime.now(timezone.utc)
        
    jd = 2440587.5 + (start_dt_utc.timestamp() / 86400.0)
    si_sec_from_epoch = (jd - EPOCH_JD) * 86400.0
    cur_si_hour = math.floor(si_sec_from_epoch / 3600.0)
    
    # 今から最大100 SI時間内を検索 (通常約24〜25時間に1回発生)
    for h_off in range(1, 120):
        test_h_idx = cur_si_hour + h_off
        t1_sec = test_h_idx * 3600.0
        jd1 = EPOCH_JD + (t1_sec / 86400.0)
        dt1 = datetime.fromtimestamp((jd1 - 2440587.5) * 86400.0, tz=timezone.utc)
        
        is_leap, label, _, _ = get_si_hour_leap_status(dt1, lon_deg)
        if is_leap:
            calc_data = calculate_martian_calendar(dt1, lon_deg)
            return {
                "next_leap_utc": dt1.isoformat(),
                "leap_label": label,
                "leap_info": calc_data
            }
            
    return None

def calculate_martian_calendar(timestamp_utc=None, lon_deg=0.0):
    if timestamp_utc is None:
        dt = datetime.now(timezone.utc)
    elif isinstance(timestamp_utc, (int, float)):
        dt = datetime.fromtimestamp(timestamp_utc, tz=timezone.utc)
    elif isinstance(timestamp_utc, str):
        try:
            dt = datetime.fromisoformat(timestamp_utc.replace("Z", "+00:00"))
        except ValueError:
            dt = datetime.now(timezone.utc)
    else:
        dt = timestamp_utc

    jd, delta_sec, total_sols_float, total_sols, sol_fraction, ls_deg, continuous_sh = compute_mars_astronomy(dt, lon_deg)

    # 地球 JST 時刻
    jst_dt = dt.astimezone(timezone(timedelta(hours=9)))
    jst_sec_val = jst_dt.second + jst_dt.microsecond / 1e6
    jst_sec_str = f"{jst_sec_val:06.3f}"
    jst_str = jst_dt.strftime("%Y-%m-%d %H:%M:") + jst_sec_str + " JST"

    # 日干支曜宿 (通算 Sol からの純粋合同式)
    d_gz = GANZHI_NAMES[total_sols % 60]
    d_wk_short = WEEKDAY_SHORT[total_sols % 7]
    d_ms_short = MANSION_SHORT[total_sols % 28]
    d_combo = f"{d_gz}{d_wk_short}{d_ms_short}"

    # 1. 石式 Leap-AMT 時刻 (分・秒は地球原子時 JST と 100% 完全同期)
    is_leap_hour, hour_label, _, _ = get_si_hour_leap_status(dt, lon_deg)
    min_val = jst_dt.minute
    amt_time_str = f"{hour_label} {min_val:02d}分 {jst_sec_str}秒 AMT"

    # 2. NASA時間 (MTC / 1火星秒 ≒ 1.02749地球秒 間延び時計)
    mtc_total_sec = sol_fraction * 86400.0
    mtc_h = int(mtc_total_sec // 3600)
    mtc_m = int((mtc_total_sec % 3600) // 60)
    mtc_s = mtc_total_sec % 60
    mtc_str = f"{mtc_h:02d}:{mtc_m:02d}:{mtc_s:06.3f} MTC"

    # 3. 紀・年・月・日 カウント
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
    
    # K紀開始時点での累積 Sol
    sol_start_of_era = sol_count
    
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
                next_era_num = K + 1

                # 紀の残日数 (厳密計算)
                sols_elapsed_in_era = total_sols - sol_start_of_era
                sols_left_in_era = era_sols - sols_elapsed_in_era

                y_meta = f"（{y_type_str}、第{next_era_num}紀まであと{years_left_in_era}年 / 紀末まで {sols_left_in_era:,} 日）"

                # 24節気推算 (定気法 Ls)
                next_term_name = ""
                min_diff = 9999.0
                for term_name, term_deg in SOLAR_TERMS:
                    diff = (term_deg - ls_deg) % 360.0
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
                    "amt_time": amt_time_str,
                    "mtc_time": mtc_str,
                    "jst_time": jst_str,
                    "y_combo": y_combo,
                    "y_meta": y_meta,
                    "m_combo": m_combo,
                    "m_meta": month_meta,
                    "total_month": global_M,
                    "d_combo": d_combo,
                    "d_meta": day_meta,
                    "total_day": total_sols,
                    "is_leap_hour": is_leap_hour,
                    "leap_hour_label": hour_label,
                    "ls_deg": round(ls_deg, 2)
                }
                break
            sol_count += l
            m_idx_in_era += 1
        if found_info:
            break

    return found_info

# ==============================================================================
# HTML テンプレート (100ms 更新・地点選択・タイムマシン・閏時ジャンプ付き UI)
# ==============================================================================

HTML_V3_TEMPLATE = """<!DOCTYPE html>
<html lang="ja">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>石氏火星曆 v3.5 (Martian Calendar)</title>
    <style>
        :root {
            --bg-color: #0b0d12;
            --card-bg: #141824;
            --border-color: #2a324b;
            --mars-red: #ff5232;
            --mars-gold: #ffb830;
            --mars-green: #10b981;
            --text-main: #e2e8f0;
            --text-sub: #94a3b8;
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
            max-width: 660px;
            box-shadow: 0 12px 40px rgba(0, 0, 0, 0.6), 0 0 24px rgba(255, 82, 50, 0.12);
        }

        .header-title {
            color: var(--mars-gold);
            font-size: 1.5rem;
            font-weight: 800;
            letter-spacing: 3px;
            margin-bottom: 20px;
            text-align: center;
            border-bottom: 1px solid var(--border-color);
            padding-bottom: 12px;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }

        .leap-badge {
            background: rgba(239, 68, 68, 0.2);
            color: #ef4444;
            border: 1px solid #ef4444;
            font-size: 0.85rem;
            padding: 2px 10px;
            border-radius: 12px;
            display: none;
        }
        .leap-badge.active {
            display: inline-block;
            animation: pulse 1.5s infinite;
        }
        @keyframes pulse {
            0% { opacity: 0.6; }
            50% { opacity: 1.0; }
            100% { opacity: 0.6; }
        }

        .control-panel {
            display: flex;
            flex-wrap: wrap;
            gap: 10px;
            margin-bottom: 20px;
            background: rgba(0, 0, 0, 0.2);
            padding: 12px;
            border-radius: 10px;
            border: 1px solid rgba(255, 255, 255, 0.05);
        }

        .control-group {
            display: flex;
            align-items: center;
            gap: 6px;
            flex: 1;
            min-width: 200px;
        }

        label {
            font-size: 0.85rem;
            color: var(--text-sub);
            white-space: nowrap;
        }

        select, input, button {
            background: #1e2436;
            color: var(--text-main);
            border: 1px solid var(--border-color);
            padding: 6px 10px;
            border-radius: 6px;
            font-size: 0.85rem;
            outline: none;
        }

        button {
            cursor: pointer;
            background: rgba(255, 82, 50, 0.15);
            border-color: var(--mars-red);
            color: #ffffff;
            transition: all 0.2s;
        }
        button:hover {
            background: var(--mars-red);
        }

        .btn-gold {
            background: rgba(255, 184, 48, 0.15);
            border-color: var(--mars-gold);
            color: var(--mars-gold);
        }
        .btn-gold:hover {
            background: var(--mars-gold);
            color: #000;
        }

        .main-clock {
            text-align: center;
            background: rgba(255, 82, 50, 0.04);
            border: 1px solid rgba(255, 82, 50, 0.25);
            border-radius: 12px;
            padding: 20px 14px;
            margin-bottom: 20px;
        }

        .main-clock-date {
            font-size: 1.8rem;
            font-weight: 800;
            color: #ffffff;
            margin-bottom: 6px;
        }

        .main-clock-time {
            font-size: 2.3rem;
            font-weight: 900;
            color: var(--mars-red);
            font-family: 'Courier New', Courier, monospace;
            text-shadow: 0 0 10px rgba(255, 82, 50, 0.3);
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
            font-size: 1.05rem;
            display: flex;
            justify-content: space-between;
            align-items: baseline;
            flex-wrap: wrap;
        }

        .detail-combo {
            font-size: 1.15rem;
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
            <span>【石氏火星曆 v3.5】</span>
            <span class="leap-badge" id="leapBadge">⚡ 無中時 (閏時)</span>
        </div>

        <div class="control-panel">
            <div class="control-group">
                <label>📍 火点:</label>
                <select id="lonSelect" onchange="onLocationChange()">
                    <option value="0.0">エアリー0 (0.0°)</option>
                    <option value="-133.8">オリンポス山 (133.8°W)</option>
                    <option value="77.5">ジェゼロ・クレーター (77.5°E)</option>
                    <option value="-48.0">バイキング1号 (48.0°W)</option>
                </select>
            </div>
            <div class="control-group">
                <label>⏳ タイムマシン:</label>
                <input type="datetime-local" id="tmInput">
                <button onclick="setSimulatedTime()">移動</button>
                <button onclick="resetToRealtime()">現在時</button>
            </div>
            <div style="width: 100%; text-align: right; margin-top: 4px;">
                <button class="btn-gold" onclick="jumpToNextLeap()">⚡ 次の閏時（無中時）へジャンプ</button>
            </div>
        </div>

        <div class="main-clock">
            <div class="main-clock-date" id="mainDate">第--紀 --年 --月 --日</div>
            <div class="main-clock-time" id="mainTime">--時 --分 --秒 AMT</div>
        </div>

        <div class="sub-clocks">
            <div id="mtcClock">（NASA時間・間延び秒）--:--:-- MTC</div>
            <div id="jstClock">（明石時間）----年--月--日 --:--:-- JST</div>
        </div>

        <div class="detail-row">
            <div class="detail-item">
                <div>
                    <span id="yearLabel">第--年</span>
                    <span class="detail-combo" id="yearCombo">----</span>
                </div>
                <span class="detail-meta" id="yearMeta">（平年）</span>
            </div>

            <div class="detail-item">
                <div>
                    <span id="monthLabel">第--月</span>
                    <span class="detail-combo" id="monthCombo">----</span>
                </div>
                <span class="detail-meta" id="monthMeta">（仲月小）</span>
            </div>

            <div class="detail-item">
                <div>
                    <span id="dayLabel">第--日</span>
                    <span class="detail-combo" id="dayCombo">----</span>
                </div>
                <span class="detail-meta" id="dayMeta">（節気まで -- 日）</span>
            </div>
        </div>
    </div>

    <script>
        let simulatedUtcTs = null;

        function onLocationChange() {
            updateClock();
        }

        function setSimulatedTime() {
            const val = document.getElementById('tmInput').value;
            if (val) {
                simulatedUtcTs = new Date(val).getTime() / 1000.0;
                updateClock();
            }
        }

        function resetToRealtime() {
            simulatedUtcTs = null;
            document.getElementById('tmInput').value = '';
            updateClock();
        }

        async function jumpToNextLeap() {
            const lon = document.getElementById('lonSelect').value;
            try {
                const res = await fetch(`/api/next_leap?lon=${lon}`);
                const data = await res.json();
                if (data && data.next_leap_utc) {
                    simulatedUtcTs = new Date(data.next_leap_utc).getTime() / 1000.0;
                    document.getElementById('tmInput').value = data.next_leap_utc.substring(0, 16);
                    renderData(data.leap_info);
                }
            } catch (e) {
                console.error("Jump leap error:", e);
            }
        }

        function renderData(data) {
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

            const badge = document.getElementById('leapBadge');
            if (data.is_leap_hour) {
                badge.innerText = `⚡ ${data.leap_hour_label} (無中時)`;
                badge.classList.add('active');
            } else {
                badge.classList.remove('active');
            }
        }

        async function updateClock() {
            const lon = document.getElementById('lonSelect').value;
            let url = `/api/now?lon=${lon}`;
            if (simulatedUtcTs !== null) {
                url += `&ts=${simulatedUtcTs}`;
            }

            try {
                const res = await fetch(url);
                const data = await res.json();
                renderData(data);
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

# エイリアス保護 (server.py が HTML_TEMPLATE を参照しても動くように)
HTML_TEMPLATE = HTML_V3_TEMPLATE

# ==============================================================================
# Web サーバー設定 (Render / WSGI & Flask 統一対応)
# ==============================================================================

if HAS_FLASK:
    app = Flask(__name__)

    @app.route("/")
    @app.route("/mars")
    @app.route("/mars.html")
    def index():
        return render_template_string(HTML_V3_TEMPLATE)

    @app.route("/api/now")
    def api_now():
        lon = float(request.args.get("lon", 0.0))
        ts_arg = request.args.get("ts")
        ts = float(ts_arg) if ts_arg else None
        return jsonify(calculate_martian_calendar(ts, lon_deg=lon))

    @app.route("/api/next_leap")
    def api_next_leap():
        lon = float(request.args.get("lon", 0.0))
        return jsonify(find_next_leap_hour(lon_deg=lon))

else:
    from wsgiref.simple_server import make_server
    from urllib.parse import parse_qs, urlparse

    def application(environ, start_response):
        parsed = urlparse(environ.get('PATH_INFO', '/'))
        path = parsed.path
        query = parse_qs(environ.get('QUERY_STRING', ''))

        lon = float(query.get('lon', ['0.0'])[0])
        ts_val = query.get('ts', [None])[0]
        ts = float(ts_val) if ts_val else None

        if path == '/api/now':
            data = json.dumps(calculate_martian_calendar(ts, lon_deg=lon)).encode('utf-8')
            start_response('200 OK', [('Content-Type', 'application/json'), ('Content-Length', str(len(data)))])
            return [data]
        elif path == '/api/next_leap':
            data = json.dumps(find_next_leap_hour(lon_deg=lon)).encode('utf-8')
            start_response('200 OK', [('Content-Type', 'application/json'), ('Content-Length', str(len(data)))])
            return [data]
        else:
            html = HTML_V3_TEMPLATE.encode('utf-8')
            start_response('200 OK', [('Content-Type', 'text/html; charset=utf-8'), ('Content-Length', str(len(html)))])
            return [html]

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print(f"Starting Martian Calendar v3.5 Server on port {port}...")
    if HAS_FLASK:
        app.run(host="0.0.0.0", port=port)
    else:
        httpd = make_server("0.0.0.0", port, application)
        httpd.serve_forever()
