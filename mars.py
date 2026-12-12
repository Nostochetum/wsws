# ==============================================================================
# 石氏火星曆（エアリー0標準・重日食紀元暦） 完全決定版 Web / API サーバー
# Specification: 0-indexed, 93-year Era, 5-Era Grand Cycle Drop (K % 5 in {0,1,3}),
# Leap-AMT (Dynamic No-Chuki Insertion), Mars24 Eccentricity Equation of Time
# ==============================================================================

import os
import math
import json
from datetime import datetime, timezone, timedelta

try:
    from flask import Flask, jsonify, render_template_string
    HAS_FLASK = True
except ImportError:
    HAS_FLASK = False

# ------------------------------------------------------------------------------
# 天文学・暦学基礎定数
# ------------------------------------------------------------------------------
# 上元エポック: BC 243-05-09 15:26:30.000 UTC (JD 1632800.143891 TT)
EPOCH_JD = 1632800.143891
SOL_IN_SECONDS = 88775.244  # 1 Sol = 88,775.244 SI秒

# 60干支 (0-indexed: 0=甲子, 1=乙丑, ..., 59=癸亥)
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

# 28宿（0-indexed: 0=箕宿 起点）
MANSION_NAMES = [
    "箕宿", "斗宿", "牛宿", "女宿", "虚宿", "危宿", "室宿", "壁宿",
    "奎宿", "婁宿", "胃宿", "昴宿", "畢宿", "觜宿", "参宿", "井宿",
    "鬼宿", "柳宿", "星宿", "張宿", "翼宿", "軫宿", "角宿", "亢宿",
    "氐宿", "房宿", "心宿", "尾宿"
]
MANSION_SHORT = [m[0] for m in MANSION_NAMES]

# 定気法 24節気（太陽黄経 Ls 0°〜345°）
SOLAR_TERMS = [
    ("春分", 0.0), ("清明", 15.0), ("穀雨", 30.0), ("立夏", 45.0), ("小満", 60.0), ("芒種", 75.0),
    ("夏至", 90.0), ("小暑", 105.0), ("大暑", 120.0), ("立秋", 135.0), ("処暑", 150.0), ("白露", 165.0),
    ("秋分", 180.0), ("寒露", 195.0), ("霜降", 210.0), ("立冬", 225.0), ("小雪", 240.0), ("大雪", 255.0),
    ("冬至", 270.0), ("小寒", 285.0), ("大寒", 300.0), ("立春", 315.0), ("雨水", 330.0), ("啓蟄", 345.0)
]

# 31火星年周期の8閏（0-indexed: 3, 7, 11, 15, 19, 23, 27, 30年目）
LEAP_YEARS_IN_31 = {3, 7, 11, 15, 19, 23, 27, 30}

def is_leap_year(Y_in_K: int) -> bool:
    """31年周期内の閏年（24ヶ月）判定"""
    return (Y_in_K % 31) in LEAP_YEARS_IN_31

def build_era_month_lengths(K: int):
    """第K紀（93火星年＝2,163月）の全各月の日数配列を生成（大紀減日含む）"""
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
            
    # パターンA大紀減日ルール (K % 5 ∈ {0, 1, 3} の紀の92年の最終大の月から1日減日)
    if K % 5 in (0, 1, 3):
        m_start_y92, m_count_y92, _ = year_month_ranges[92]
        for offset in range(m_count_y92 - 1, -1, -1):
            idx = (m_start_y92 - m_global_start) + offset
            if month_lengths[idx] == 29:
                month_lengths[idx] = 28  # 閏日（28日目）をカット
                break
                
    return year_month_ranges, month_lengths

# ------------------------------------------------------------------------------
# NASA Mars24 天体力学エンジン（離心率 e ≈ 0.0934 均時差・太陽黄経 Ls 厳密推算）
# ------------------------------------------------------------------------------
def compute_mars_astronomy(dt_utc: datetime, lon_deg: float = 0.0):
    """
    NASA Mars24公式アルゴリズムに基づく火星軌道要素・均時差・太陽黄経の厳密推算
    """
    jd_utc = 2440587.5 + (dt_utc.timestamp() / 86400.0)
    jd_tt = jd_utc + (69.184 / 86400.0)  # TAI-UTC (37s) + TT-TAI (32.184s)
    delta_t = jd_tt - 2451545.0          # J2000.0からの経過日数

    # 1. 平均近点角 M および 仮想平均太陽黄経 alpha_FMS (度)
    M = (19.3871 + 0.52402073 * delta_t) % 360.0
    alpha_FMS = (270.3871 + 0.524038496 * delta_t) % 360.0

    # 2. 摂動項 PBS (7項)
    pbs_terms = [
        (0.0071, 2.2353, 49.409),
        (0.0057, 2.7543, 168.173),
        (0.0039, 1.1177, 191.837),
        (0.0037, 15.7866, 21.736),
        (0.0021, 2.1354, 15.704),
        (0.0020, 2.4694, 95.528),
        (0.0018, 32.8493, 49.095)
    ]
    pbs = 0.0
    for A, tau, phi in pbs_terms:
        pbs += A * math.cos(math.radians((0.985626 * delta_t) / tau + phi))

    # 3. 中心差 nu - M (離心率 e ≈ 0.0934)
    M_rad = math.radians(M)
    eq_center = (
        (10.691 + 3.0e-7 * delta_t) * math.sin(M_rad) +
        0.623 * math.sin(2 * M_rad) +
        0.050 * math.sin(3 * M_rad) +
        0.005 * math.sin(4 * M_rad) +
        0.0005 * math.sin(5 * M_rad) +
        pbs
    )

    # 4. 太陽黄経 Ls (度)
    Ls = (alpha_FMS + eq_center) % 360.0

    # 5. 均時差 EOT (時間)
    Ls_rad = math.radians(Ls)
    eot_deg = (
        2.861 * math.sin(2 * Ls_rad) -
        0.071 * math.sin(4 * Ls_rad) +
        0.002 * math.sin(6 * Ls_rad) -
        eq_center
    )
    eot_hours = eot_deg / 15.0

    # 6. MSD, AMT, LAST
    msd = (jd_tt - 2405522.0028779) / 1.0274912517
    amt_hours = ((24.0 * msd) % 24.0 + 24.0) % 24.0
    last_hours = ((amt_hours + eot_hours + (lon_deg / 15.0)) % 24.0 + 24.0) % 24.0

    # 7. 連続視太陽時間数 H_solar
    sol_apparent = math.floor(msd)
    raw_last = amt_hours + eot_hours + (lon_deg / 15.0)
    if raw_last < 0:
        sol_apparent -= 1
    elif raw_last >= 24:
        sol_apparent += 1
    continuous_solar_hours = sol_apparent * 24.0 + last_hours

    return {
        "jd_utc": jd_utc,
        "jd_tt": jd_tt,
        "msd": msd,
        "Ls": Ls,
        "eot_hours": eot_hours,
        "amt_hours": amt_hours,
        "last_hours": last_hours,
        "continuous_solar_hours": continuous_solar_hours
    }

def get_si_hour_leap_status(timestamp_sec: float, lon_deg: float = 0.0):
    """
    3,600 SI秒（1原子時間）の枠において、太陽時角の整数境界（中時）を跨ぐか判定する動的無中時置閏ロジック
    """
    si_hour_idx = math.floor(timestamp_sec / 3600.0)
    t_start = datetime.fromtimestamp(si_hour_idx * 3600.0, tz=timezone.utc)
    t_end = datetime.fromtimestamp((si_hour_idx + 1) * 3600.0, tz=timezone.utc)

    astro_start = compute_mars_astronomy(t_start, lon_deg)
    astro_end = compute_mars_astronomy(t_end, lon_deg)

    floor_start = math.floor(astro_start["continuous_solar_hours"])
    floor_end = math.floor(astro_end["continuous_solar_hours"])

    # 整数境界（中時）を通過したか判定
    is_leap = (floor_start == floor_end)
    solar_idx = floor_start if is_leap else floor_end
    hour_num = int(solar_idx % 24)

    return is_leap, hour_num, astro_start

# ------------------------------------------------------------------------------
# メイン暦計算関数 calculate_martian_calendar
# ------------------------------------------------------------------------------
def calculate_martian_calendar(timestamp_utc=None, lon_deg: float = 0.0):
    if timestamp_utc is None:
        dt = datetime.now(timezone.utc)
    elif isinstance(timestamp_utc, (int, float)):
        dt = datetime.fromtimestamp(timestamp_utc, tz=timezone.utc)
    else:
        dt = timestamp_utc

    jd = 2440587.5 + (dt.timestamp() / 86400.0)
    delta_seconds = (jd - EPOCH_JD) * 86400.0

    total_sols_float = delta_seconds / SOL_IN_SECONDS
    total_sols = math.floor(total_sols_float)
    sol_fraction = total_sols_float - total_sols

    # 地球 JST 時刻
    jst_dt = dt.astimezone(timezone(timedelta(hours=9)))
    jst_sec_str = f"{jst_dt.second:02d}.{int(jst_dt.microsecond / 1000):03d}"
    jst_str = f"{jst_dt.strftime('%Y-%m-%d %H:%M')}:{jst_sec_str} JST"

    # 日干支・曜・宿（通算 Sol からの純粋合同式）
    d_gz = GANZHI_NAMES[total_sols % 60]
    d_wk_short = WEEKDAY_SHORT[total_sols % 7]
    d_ms_short = MANSION_SHORT[total_sols % 28]
    d_combo = f"{d_gz}{d_wk_short}{d_ms_short}"

    # 1. 石式 Leap-AMT 時刻計算（分・秒は地球 JST/UTC と 1:1 完全同期）
    is_leap_h, h_num, astro = get_si_hour_leap_status(dt.timestamp(), lon_deg)
    h_str = f"閏{h_num:02d}" if is_leap_h else f"{h_num:02d}"
    amt_str = f"{h_str}時 {jst_dt.minute:02d}分 {jst_sec_str}秒 AMT"

    # 2. NASA時間 (MTC / 火星秒・間延び時計)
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
                next_era = K + 1

                sols_elapsed_in_era = total_sols - sol_count + sum(m_lengths[m_idx_in_era - m_off:m_idx_in_era]) + (total_sols - sol_count)
                # 正確な紀末までの残りSol数
                sols_left_in_era = era_sols - (total_sols - (sol_count - sum(m_lengths[:m_idx_in_era])))
                y_meta = f"（{y_type_str}、第{next_era}紀まで{years_left_in_era}年 / {sols_left_in_era} 日）"

                # 二十四節気の推算（NASA Mars24 の Ls 離心率補正を使用）
                Ls_deg = astro["Ls"]
                next_term_name = ""
                min_diff = 999.0
                for term_name, term_deg in SOLAR_TERMS:
                    diff = (term_deg - Ls_deg + 360.0) % 360.0
                    if diff > 0 and diff < min_diff:
                        min_diff = diff
                        next_term_name = term_name
                # Ls 1° ≒ 1.8572 Sol (668.5991 / 360.0)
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
                    "total_day": total_sols,
                    "is_leap_hour": is_leap_h,
                    "leap_hour_label": f"閏{h_num:02d}時" if is_leap_h else f"{h_num:02d}時"
                }
                break
            sol_count += l
            m_idx_in_era += 1
        if found_info:
            break

    return found_info

def find_next_leap_hour(start_sec: float = None, lon_deg: float = 0.0):
    """次の無中時（閏時）が発生する時刻をミリ秒精度で高速検索"""
    if start_sec is None:
        start_sec = datetime.now(timezone.utc).timestamp()

    current_si_hour = math.floor(start_sec / 3600.0)
    for delta in range(1, 200):
        test_sec = (current_si_hour + delta) * 3600.0 + 10.0
        is_leap, h_num, astro = get_si_hour_leap_status(test_sec, lon_deg)
        if is_leap:
            dt_leap = datetime.fromtimestamp((current_si_hour + delta) * 3600.0, tz=timezone.utc)
            res = calculate_martian_calendar(dt_leap, lon_deg)
            return {
                "next_leap_utc": dt_leap.isoformat(),
                "leap_info": res
            }
    return None

# ==============================================================================
# HTML テンプレート (100ms リアルタイム動的更新 UI & API 連携)
# ==============================================================================
HTML_V3_TEMPLATE = """<!DOCTYPE html>
<html lang="ja">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>【石氏火星曆】 v3.0 完全決定版</title>
    <style>
        :root {
            --bg-color: #0b0d12;
            --card-bg: #141824;
            --border-color: #2a324b;
            --mars-red: #ff5232;
            --mars-gold: #ffb830;
            --text-main: #e2e8f0;
            --text-sub: #94a3b8;
        }

        body {
            font-family: 'Helvetica Neue', Arial, 'Hiragino Kaku Gothic ProN', 'Meiryo', sans-serif;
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
            padding: 32px;
            width: 100%;
            max-width: 680px;
            box-shadow: 0 12px 40px rgba(0, 0, 0, 0.6), 0 0 20px rgba(255, 82, 50, 0.15);
        }

        .header-title {
            color: var(--mars-gold);
            font-size: 1.6rem;
            font-weight: 700;
            letter-spacing: 4px;
            margin-bottom: 20px;
            text-align: center;
            border-bottom: 1px solid var(--border-color);
            padding-bottom: 12px;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }

        .version-badge {
            font-size: 0.8rem;
            background: rgba(255, 184, 48, 0.15);
            color: var(--mars-gold);
            border: 1px solid var(--mars-gold);
            padding: 2px 8px;
            border-radius: 12px;
        }

        .controls-panel {
            display: flex;
            gap: 10px;
            margin-bottom: 20px;
            flex-wrap: wrap;
        }

        .control-group {
            flex: 1;
            min-width: 140px;
        }

        label {
            font-size: 0.8rem;
            color: var(--text-sub);
            display: block;
            margin-bottom: 4px;
        }

        select, input, button {
            width: 100%;
            background: #0f121d;
            border: 1px solid var(--border-color);
            color: var(--text-main);
            padding: 8px 12px;
            border-radius: 6px;
            font-size: 0.9rem;
            box-sizing: border-box;
        }

        button {
            background: var(--mars-red);
            border: none;
            color: white;
            font-weight: bold;
            cursor: pointer;
            transition: opacity 0.2s;
        }

        button:hover {
            opacity: 0.85;
        }

        .jump-btn {
            background: #2563eb;
        }

        .main-clock {
            text-align: center;
            background: rgba(255, 82, 50, 0.05);
            border: 1px solid rgba(255, 82, 50, 0.3);
            border-radius: 12px;
            padding: 20px 16px;
            margin-bottom: 16px;
            position: relative;
        }

        .leap-status-tag {
            position: absolute;
            top: 12px;
            right: 12px;
            font-size: 0.8rem;
            background: rgba(255, 82, 50, 0.2);
            color: var(--mars-red);
            padding: 2px 8px;
            border-radius: 4px;
            border: 1px solid var(--mars-red);
        }

        .main-clock-date {
            font-size: 2.1rem;
            font-weight: 800;
            color: #ffffff;
            margin-bottom: 8px;
            letter-spacing: 1px;
        }

        .main-clock-time {
            font-size: 2.5rem;
            font-weight: 900;
            color: var(--mars-red);
            font-family: 'Courier New', Courier, monospace;
            text-shadow: 0 0 12px rgba(255, 82, 50, 0.4);
        }

        .sub-clocks {
            text-align: center;
            font-size: 0.95rem;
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
            gap: 8px;
        }

        .detail-label {
            font-size: 1.15rem;
            font-weight: 700;
            color: #ffffff;
        }

        .detail-combo {
            font-size: 1.25rem;
            font-weight: 800;
            color: var(--mars-gold);
            margin: 0 8px;
            font-family: 'Courier New', Courier, monospace;
        }

        .detail-meta {
            font-size: 0.95rem;
            color: var(--text-sub);
        }

        .footer-note {
            margin-top: 24px;
            text-align: center;
            font-size: 0.8rem;
            color: #64748b;
        }
    </style>
</head>
<body>
    <div class="calendar-card">
        <div class="header-title">
            <span>【石氏火星曆】</span>
            <span class="version-badge">v3.0 決定版</span>
        </div>

        <div class="controls-panel">
            <div class="control-group">
                <label>📍 観測火点</label>
                <select id="locationSelect" onchange="onLocationChange()">
                    <option value="0.0">エアリー0 (本初子午線)</option>
                    <option value="-133.8">オリンポス山 (133.8°W)</option>
                    <option value="77.5">ジェゼロ・クレーター (77.5°E)</option>
                    <option value="-48.0">バイキング1号基地 (48.0°W)</option>
                </select>
            </div>
            <div class="control-group">
                <label>⚡ 特殊ジャンプ</label>
                <button class="jump-btn" onclick="jumpToNextLeap()">無中時 (閏時) へ移動</button>
            </div>
            <div class="control-group">
                <label>⏳ モード切替</label>
                <button id="modeToggleBtn" onclick="resetToLive()">現在時に復帰</button>
            </div>
        </div>

        <div class="main-clock">
            <div id="leapTag" class="leap-status-tag" style="display:none;">閏時挿入中</div>
            <div class="main-clock-date" id="mainDate">第--紀 --年 --月 --日</div>
            <div class="main-clock-time" id="mainTime">--時 --分 --秒 AMT</div>
        </div>

        <div class="sub-clocks">
            <div id="mtcClock">（NASA時間・間延び秒）--:--:-- MTC</div>
            <div id="jstClock">（明石時間）------ --:--:-- JST</div>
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

        <div class="footer-note">Airy-0 Standard Lunisolar Calendar • Synchronized Engine</div>
    </div>

    <script>
        let isLiveMode = true;
        let fixedTimestampSec = null;

        async function updateClock() {
            try {
                let lon = document.getElementById('locationSelect').value;
                let url = `/api/now?lon=${lon}`;
                if (!isLiveMode && fixedTimestampSec !== null) {
                    url += `&ts=${fixedTimestampSec}`;
                }

                const res = await fetch(url);
                const data = await res.json();

                document.getElementById('mainDate').innerText = `第${data.era}紀 ${data.year_in_era}年 ${data.month_name} ${data.day_in_month}日`;
                document.getElementById('mainTime').innerText = data.amt_time;

                const leapTag = document.getElementById('leapTag');
                if (data.is_leap_hour) {
                    leapTag.style.display = 'block';
                    leapTag.innerText = `⚡ ${data.leap_hour_label}`;
                } else {
                    leapTag.style.display = 'none';
                }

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

        async function jumpToNextLeap() {
            try {
                let lon = document.getElementById('locationSelect').value;
                const res = await fetch(`/api/next_leap?lon=${lon}`);
                const data = await res.json();
                if (data && data.next_leap_utc) {
                    isLiveMode = false;
                    fixedTimestampSec = new Date(data.next_leap_utc).getTime() / 1000.0;
                    document.getElementById('modeToggleBtn').style.background = '#e11d48';
                    document.getElementById('modeToggleBtn').innerText = '⏳ タイムトラベル中 (復帰)';
                    updateClock();
                }
            } catch (err) {
                console.error("Jump error:", err);
            }
        }

        function resetToLive() {
            isLiveMode = true;
            fixedTimestampSec = null;
            document.getElementById('modeToggleBtn').style.background = '#0f121d';
            document.getElementById('modeToggleBtn').innerText = '現在時に復帰';
            updateClock();
        }

        function onLocationChange() {
            updateClock();
        }

        // 100ms間隔でリアルタイム更新
        setInterval(() => {
            if (isLiveMode) {
                updateClock();
            }
        }, 100);
        updateClock();
    </script>
</body>
</html>
"""

# 旧参照互換用保護エイリアス
HTML_TEMPLATE = HTML_V3_TEMPLATE

# ==============================================================================
# Web サーバー設定 (Render対応 / WSGI & Flask)
# ==============================================================================
if HAS_FLASK:
    app = Flask(__name__)

    @app.route("/")
    def index():
        return render_template_string(HTML_V3_TEMPLATE)

    @app.route("/mars")
    def mars_page():
        return render_template_string(HTML_V3_TEMPLATE)

    @app.route("/api/now")
    def api_now():
        from flask import request
        ts = request.args.get("ts", type=float)
        lon = request.args.get("lon", default=0.0, type=float)
        return jsonify(calculate_martian_calendar(ts, lon))

    @app.route("/api/next_leap")
    def api_next_leap():
        from flask import request
        lon = request.args.get("lon", default=0.0, type=float)
        return jsonify(find_next_leap_hour(lon_deg=lon))

else:
    from wsgiref.simple_server import make_server

    def application(environ, start_response):
        path = environ.get('PATH_INFO', '/')
        if path == '/api/now':
            data = json.dumps(calculate_martian_calendar()).encode('utf-8')
            start_response('200 OK', [('Content-Type', 'application/json'), ('Content-Length', str(len(data)))])
            return [data]
        elif path == '/api/next_leap':
            data = json.dumps(find_next_leap_hour()).encode('utf-8')
            start_response('200 OK', [('Content-Type', 'application/json'), ('Content-Length', str(len(data)))])
            return [data]
        else:
            html = HTML_V3_TEMPLATE.encode('utf-8')
            start_response('200 OK', [('Content-Type', 'text/html; charset=utf-8'), ('Content-Length', str(len(html)))])
            return [html]

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print(f"Starting Martian Calendar Server v3.0 on port {port}...")
    if HAS_FLASK:
        app.run(host="0.0.0.0", port=port)
    else:
        httpd = make_server("0.0.0.0", port, application)
        httpd.serve_forever()
