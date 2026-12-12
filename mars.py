import os
import math
import json
from datetime import datetime, timezone, timedelta

# ==============================================================================
# 石氏火星曆（エアリー0標準・重日食紀元暦）計算エンジン
# ==============================================================================

# 天文学的起算点（上元: BC 243-05-09 15:26:30.000 UTC = JD 1632800.143891 TT）
EPOCH_JD = 1632800.143891
SOL_IN_SECONDS = 88775.244  # 1 Sol = 88,775.244 SI秒

# 干支（60）、七曜（7）、二十八宿（28）
GANZHI_NAMES = [
    "甲子", "乙丑", "丙寅", "丁卯", "戊辰", "己巳", "庚午", "辛未", "壬申", "癸酉",
    "甲戌", "乙亥", "丙子", "丁丑", "戊寅", "己卯", "庚辰", "辛巳", "壬午", "癸未",
    "甲申", "乙酉", "丙戌", "丁亥", "戊子", "己丑", "庚寅", "辛巳", "壬午", "癸未",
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
    """第K紀（93火星年＝2,163月）の各月の日数配列（大紀減日含む）"""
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
            
    # パターンA大紀減日: K % 5 in (0, 1, 3) の紀の92年・最終大の月から1日減日
    if K % 5 in (0, 1, 3):
        m_start_y92, m_count_y92, _ = year_month_ranges[92]
        for offset in range(m_count_y92 - 1, -1, -1):
            idx = (m_start_y92 - m_global_start) + offset
            if month_lengths[idx] == 29:
                month_lengths[idx] = 28
                break
                
    return year_month_ranges, month_lengths

def get_si_hour_leap_status(si_hour_idx: int, lon_deg: float = 0.0):
    """
    太陽時角の境界通過（中時）に基づく厳密な無中時置閏判定（Leap-AMT）
    マジックナンバーを一切排除し、太陽時角の通過判定のみで閏時を決定
    """
    t_start = si_hour_idx * 3600.0
    t_end = (si_hour_idx + 1) * 3600.0
    
    sh_start = (t_start / SOL_IN_SECONDS * 24.0 + lon_deg / 15.0) % 24.0
    sh_end = (t_end / SOL_IN_SECONDS * 24.0 + lon_deg / 15.0) % 24.0
    
    floor_start = int(math.floor(sh_start))
    floor_end = int(math.floor(sh_end))
    
    # 3600秒間の中で太陽時角の整数境界（0..23）を跨ぐか？
    if floor_start != floor_end or sh_end < sh_start:
        hour_num = floor_end
        is_leap = False
        label = f"{hour_num:02d}時"
    else:
        hour_num = floor_start
        is_leap = True
        label = f"閏{hour_num:02d}時"
        
    return {
        "hour_num": hour_num,
        "is_leap": is_leap,
        "label": label,
        "sh_start": sh_start,
        "sh_end": sh_end
    }

def calculate_martian_calendar(timestamp_utc=None, lon_deg=0.0):
    """
    火星太陰太陽暦 完全推算関数
    """
    if timestamp_utc is None:
        dt = datetime.now(timezone.utc)
    elif isinstance(timestamp_utc, (int, float)):
        dt = datetime.fromtimestamp(timestamp_utc, tz=timezone.utc)
    elif isinstance(timestamp_utc, str):
        try:
            dt = datetime.fromisoformat(timestamp_utc.replace('Z', '+00:00'))
        except Exception:
            dt = datetime.now(timezone.utc)
    else:
        dt = timestamp_utc

    jd = 2440587.5 + (dt.timestamp() / 86400.0)
    delta_seconds = (jd - EPOCH_JD) * 86400.0
    
    total_sols_float = delta_seconds / SOL_IN_SECONDS
    total_sols = int(math.floor(total_sols_float))
    sol_fraction = total_sols_float - total_sols

    # 明石時間 (JST)
    jst_dt = dt.astimezone(timezone(timedelta(hours=9)))
    sec_val = jst_dt.second + jst_dt.microsecond / 1e6
    jst_str = f"{jst_dt.strftime('%Y-%m-%d %H:%M')}:{sec_val:06.3f} JST"

    # 1. 石式 AMT (定気法 Leap-AMT / 分・秒は地球原子時 JST/UTC と 1:1 完全同期)
    si_hour_idx = int(math.floor(delta_seconds / 3600.0))
    leap_status = get_si_hour_leap_status(si_hour_idx, lon_deg)
    
    min_val = jst_dt.minute
    amt_str = f"{leap_status['label']} {min_val:02d}分 {sec_val:06.3f}秒 AMT"

    # 2. NASA時間 (MTC / 間延び火星秒)
    mtc_total_sec = sol_fraction * 86400.0
    mtc_h = int(mtc_total_sec // 3600)
    mtc_m = int((mtc_total_sec % 3600) // 60)
    mtc_s = mtc_total_sec % 60
    mtc_str = f"{mtc_h:02d}:{mtc_m:02d}:{mtc_s:06.3f} MTC"

    # 3. 日の干支曜宿
    d_gz = GANZHI_NAMES[total_sols % 60]
    d_wk_short = WEEKDAY_SHORT[total_sols % 7]
    d_ms_short = MANSION_SHORT[total_sols % 28]
    d_combo = f"{d_gz}{d_wk_short}{d_ms_short}"

    # 4. 紀・年・月・日 カウント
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

                sols_elapsed_in_era = total_sols - (sol_count - sum(m_lengths[:m_idx_in_era]))
                sols_left_in_era = era_sols - sols_elapsed_in_era

                y_meta = f"（{y_type_str}、第{next_era}紀まであと{years_left_in_era}年 / {sols_left_in_era}日）"

                # 24節気推算 (回帰火星年 668.5991 Sol)
                sol_in_year = total_sols - (sol_count - sum(m_lengths[m_idx_in_era - m_off : m_idx_in_era]))
                ls_deg = (sol_in_year / 668.5991 * 360.0) % 360.0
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
                    "utc_iso": dt.isoformat(),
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
                    "is_leap_hour": leap_status["is_leap"],
                    "leap_hour_label": leap_status["label"]
                }
                break
            sol_count += l
            m_idx_in_era += 1
        if found_info:
            break

    return found_info

def find_next_leap_hour_time(from_dt=None, lon_deg=0.0):
    """
    指定された日時から『次の閏時（無中時）』が発生する最初のSI時間のUTC日時を検索
    """
    if from_dt is None:
        from_dt = datetime.now(timezone.utc)
    jd = 2440587.5 + (from_dt.timestamp() / 86400.0)
    delta_seconds = (jd - EPOCH_JD) * 86400.0
    start_si_idx = int(math.floor(delta_seconds / 3600.0))
    
    for i in range(1, 200):  # 通常約37時間以内に必ず発生
        si_idx = start_si_idx + i
        st = get_si_hour_leap_status(si_idx, lon_deg)
        if st["is_leap"]:
            leap_sec_start = si_idx * 3600.0
            leap_jd = EPOCH_JD + (leap_sec_start / 86400.0)
            leap_timestamp = (leap_jd - 2440587.5) * 86400.0
            target_dt = datetime.fromtimestamp(leap_timestamp, tz=timezone.utc)
            return target_dt, st["label"]
            
    return from_dt, ""

# ==============================================================================
# HTML テンプレート (インタラクティブ Web 画面)
# ==============================================================================

HTML_V3_TEMPLATE = """<!DOCTYPE html>
<html lang="ja">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>【石氏火星曆】</title>
    <style>
        :root {
            --bg-color: #0b0d12;
            --card-bg: #141824;
            --border-color: #2a324b;
            --mars-red: #ff5232;
            --mars-gold: #ffb830;
            --mars-cyan: #00e5ff;
            --text-main: #e2e8f0;
            --text-sub: #94a3b8;
        }

        * { box-sizing: border-box; }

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
        }

        .calendar-card {
            background: var(--card-bg);
            border: 1px solid var(--border-color);
            border-radius: 20px;
            padding: 28px;
            width: 100%;
            max-width: 680px;
            box-shadow: 0 16px 48px rgba(0,0,0,0.7), 0 0 24px rgba(255, 82, 50, 0.15);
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
        }

        .control-panel {
            background: rgba(255, 255, 255, 0.03);
            border: 1px solid var(--border-color);
            border-radius: 12px;
            padding: 14px 18px;
            margin-bottom: 20px;
            display: flex;
            flex-direction: column;
            gap: 12px;
        }

        .control-row {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 12px;
            flex-wrap: wrap;
        }

        .control-group {
            display: flex;
            align-items: center;
            gap: 8px;
        }

        label {
            font-size: 0.85rem;
            color: var(--text-sub);
            font-weight: 600;
        }

        select, input[type="datetime-local"] {
            background: #0d111a;
            border: 1px solid var(--border-color);
            color: var(--text-main);
            padding: 6px 12px;
            border-radius: 6px;
            font-size: 0.85rem;
            outline: none;
        }

        button {
            background: rgba(255, 82, 50, 0.15);
            border: 1px solid var(--mars-red);
            color: #ffffff;
            padding: 6px 14px;
            border-radius: 6px;
            font-size: 0.85rem;
            font-weight: 600;
            cursor: pointer;
            transition: all 0.2s ease;
        }

        button:hover {
            background: var(--mars-red);
            box-shadow: 0 0 10px rgba(255, 82, 50, 0.5);
        }

        button.btn-leap {
            background: rgba(0, 229, 255, 0.15);
            border-color: var(--mars-cyan);
            color: var(--mars-cyan);
        }

        button.btn-leap:hover {
            background: var(--mars-cyan);
            color: #000000;
            box-shadow: 0 0 12px rgba(0, 229, 255, 0.6);
        }

        .status-badge {
            font-size: 0.75rem;
            padding: 2px 8px;
            border-radius: 10px;
            font-weight: 700;
            text-transform: uppercase;
        }

        .status-live { background: rgba(34, 197, 94, 0.2); color: #4ade80; border: 1px solid #22c55e; }
        .status-sim { background: rgba(234, 179, 8, 0.2); color: #facc15; border: 1px solid #eab308; }

        .main-clock {
            text-align: center;
            background: rgba(255, 82, 50, 0.04);
            border: 1px solid rgba(255, 82, 50, 0.25);
            border-radius: 14px;
            padding: 20px 16px;
            margin-bottom: 20px;
            position: relative;
        }

        .leap-indicator {
            position: absolute;
            top: 12px;
            right: 16px;
            background: rgba(0, 229, 255, 0.2);
            color: var(--mars-cyan);
            border: 1px solid var(--mars-cyan);
            padding: 2px 8px;
            border-radius: 6px;
            font-size: 0.75rem;
            font-weight: 700;
            display: none;
        }

        .main-clock-text {
            font-size: 2.1rem;
            font-weight: 800;
            color: #ffffff;
            font-family: 'Courier New', monospace;
            text-shadow: 0 0 14px rgba(255, 82, 50, 0.35);
            word-break: break-all;
        }

        .sub-clocks {
            text-align: center;
            font-size: 0.95rem;
            color: var(--text-sub);
            margin-bottom: 24px;
            line-height: 1.7;
            font-family: 'Courier New', monospace;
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
            align-items: baseline;
            justify-content: space-between;
            flex-wrap: wrap;
            gap: 8px;
        }

        .detail-combo {
            font-size: 1.2rem;
            font-weight: 700;
            color: var(--mars-gold);
            margin: 0 6px;
            font-family: 'Courier New', monospace;
        }

        .detail-meta {
            font-size: 0.9rem;
            color: var(--text-sub);
        }

        .footer-note {
            margin-top: 20px;
            text-align: center;
            font-size: 0.78rem;
            color: #64748b;
        }
    </style>
</head>
<body>
    <div class="calendar-card">
        <div class="header-title">【石氏火星曆】</div>

        <!-- 制御パネル（地点選択 ＆ タイムマシン ＆ 閏時ジャンプ） -->
        <div class="control-panel">
            <div class="control-row">
                <div class="control-group">
                    <label for="siteSelect">📍 観測火点:</label>
                    <select id="siteSelect" onchange="onSiteChange()">
                        <option value="0.0">エアリー0 (0.0° 本初子午線)</option>
                        <option value="-133.8">オリンポス山 (133.8°W)</option>
                        <option value="77.5">ジェゼロ・クレーター (77.5°E)</option>
                        <option value="-48.0">バイキング1号 (48.0°W)</option>
                        <option value="-19.1">カール・セーガン基地 (19.1°W)</option>
                    </select>
                </div>
                <div class="control-group">
                    <span id="modeBadge" class="status-badge status-live">LIVE リアルタイム</span>
                    <button id="btnResetLive" onclick="resetToLive()" style="display:none;">現在時に復帰</button>
                </div>
            </div>

            <div class="control-row">
                <div class="control-group">
                    <label for="timePicker">⏳ タイムマシン:</label>
                    <input type="datetime-local" id="timePicker" step="1">
                    <button onclick="applySimTime()">移動</button>
                </div>
                <button class="btn-leap" onclick="jumpToNextLeapHour()">⚡ 次の閏時（無中時）へジャンプ</button>
            </div>
        </div>

        <!-- メイン表示時計 -->
        <div class="main-clock">
            <div id="leapIndicator" class="leap-indicator">⚡ 閏時 (Leap Hour)</div>
            <div class="main-clock-text" id="mainClock">第--紀 --年 --月 --日 --時 --分 --.---秒 AMT</div>
        </div>

        <!-- サブ時計 (MTC ＆ JST) -->
        <div class="sub-clocks">
            <div id="mtcClock">（NASA時間・間延び秒）-- MTC</div>
            <div id="jstClock">（明石時間）-- JST</div>
        </div>

        <!-- 詳細情報 (年・月・日) -->
        <div class="detail-row">
            <div class="detail-item">
                <div>
                    <span id="yLabel">第--年</span>
                    <span class="detail-combo" id="yCombo">----</span>
                </div>
                <span class="detail-meta" id="yMeta">（平年）</span>
            </div>

            <div class="detail-item">
                <div>
                    <span id="mLabel">第--月</span>
                    <span class="detail-combo" id="mCombo">----</span>
                </div>
                <span class="detail-meta" id="mMeta">（仲月小）</span>
            </div>

            <div class="detail-item">
                <div>
                    <span id="dLabel">第--日</span>
                    <span class="detail-combo" id="dCombo">----</span>
                </div>
                <span class="detail-meta" id="dMeta">（節気まで -- 日）</span>
            </div>
        </div>

        <div class="footer-note">Airy-0 Standard Lunisolar Calendar • Leap-AMT Synchronized Engine</div>
    </div>

    <script>
        let isLiveMode = true;
        let targetSimTimestamp = null;
        let timerId = null;

        function getSelectedLon() {
            return parseFloat(document.getElementById('siteSelect').value) || 0.0;
        }

        function onSiteChange() {
            updateClock();
        }

        function applySimTime() {
            const pickerVal = document.getElementById('timePicker').value;
            if (!pickerVal) return;
            const dt = new Date(pickerVal);
            targetSimTimestamp = dt.getTime();
            isLiveMode = false;
            updateModeUI();
            updateClock();
        }

        function resetToLive() {
            isLiveMode = true;
            targetSimTimestamp = null;
            updateModeUI();
            updateClock();
        }

        function updateModeUI() {
            const badge = document.getElementById('modeBadge');
            const btnReset = document.getElementById('btnResetLive');
            if (isLiveMode) {
                badge.className = "status-badge status-live";
                badge.innerText = "LIVE リアルタイム";
                btnReset.style.display = "none";
            } else {
                badge.className = "status-badge status-sim";
                badge.innerText = "SIM シミュレーション";
                btnReset.style.display = "inline-block";
            }
        }

        async function jumpToNextLeapHour() {
            const lon = getSelectedLon();
            const currentTs = isLiveMode ? Date.now() : targetSimTimestamp;
            const res = await fetch(`/api/next_leap?ts=${currentTs/1000}&lon=${lon}`);
            const data = await res.json();
            if (data.leap_ts) {
                targetSimTimestamp = data.leap_ts * 1000;
                isLiveMode = false;
                updateModeUI();
                
                // ピッカーの値を更新
                const d = new Date(targetSimTimestamp);
                const isoStr = new Date(d.getTime() - (d.getTimezoneOffset() * 60000)).toISOString().slice(0, 19);
                document.getElementById('timePicker').value = isoStr;
                
                updateClock();
            }
        }

        async function updateClock() {
            try {
                const lon = getSelectedLon();
                let url = `/api/now?lon=${lon}`;
                if (!isLiveMode && targetSimTimestamp) {
                    url += `&ts=${targetSimTimestamp / 1000}`;
                }

                const res = await fetch(url);
                const data = await res.json();

                document.getElementById('mainClock').innerText = `第${data.era}紀 ${data.year_in_era}年 ${data.month_name} ${data.day_in_month}日 ${data.amt_time}`;
                document.getElementById('mtcClock').innerText = `（NASA時間・間延び秒）${data.mtc_time}`;
                document.getElementById('jstClock').innerText = `（明石時間）${data.jst_time}`;

                document.getElementById('yLabel').innerText = `第${data.total_year}年`;
                document.getElementById('yCombo').innerText = data.y_combo;
                document.getElementById('yMeta').innerText = data.y_meta;

                document.getElementById('mLabel').innerText = `第${data.total_month}月`;
                document.getElementById('mCombo').innerText = data.m_combo;
                document.getElementById('mMeta').innerText = data.m_meta;

                document.getElementById('dLabel').innerText = `第${data.total_day}日`;
                document.getElementById('dCombo').innerText = data.d_combo;
                document.getElementById('dMeta').innerText = data.d_meta;

                const leapBadge = document.getElementById('leapIndicator');
                if (data.is_leap_hour) {
                    leapBadge.style.display = 'block';
                    leapBadge.innerText = `⚡ ${data.leap_hour_label}`;
                } else {
                    leapBadge.style.display = 'none';
                }
            } catch (err) {
                console.error("Fetch error:", err);
            }
        }

        setInterval(() => {
            if (isLiveMode) {
                updateClock();
            }
        }, 100);

        // 初期ロード時にピッカーへ現在時刻を挿入
        const nowD = new Date();
        const localIso = new Date(nowD.getTime() - (nowD.getTimezoneOffset() * 60000)).toISOString().slice(0, 19);
        document.getElementById('timePicker').value = localIso;

        updateClock();
    </script>
</body>
</html>
"""

# 過去バージョン互換用エイリアス (server.py が失墜しないように保護)
HTML_TEMPLATE = HTML_V3_TEMPLATE

# ==============================================================================
# Web サーバー設定 (Render対応 WSGI & Flask API)
# ==============================================================================

try:
    from flask import Flask, jsonify, request, render_template_string
    HAS_FLASK = True
except ImportError:
    HAS_FLASK = False

if HAS_FLASK:
    app = Flask(__name__)

    @app.route("/")
    def index():
        return render_template_string(HTML_V3_TEMPLATE)

    @app.route("/api/now")
    def api_now():
        ts_arg = request.args.get("ts", None)
        lon_arg = request.args.get("lon", 0.0)
        ts = float(ts_arg) if ts_arg else None
        lon = float(lon_arg)
        return jsonify(calculate_martian_calendar(ts, lon))

    @app.route("/api/next_leap")
    def api_next_leap():
        ts_arg = request.args.get("ts", None)
        lon_arg = request.args.get("lon", 0.0)
        dt = datetime.fromtimestamp(float(ts_arg), tz=timezone.utc) if ts_arg else datetime.now(timezone.utc)
        lon = float(lon_arg)
        next_dt, label = find_next_leap_hour_time(dt, lon)
        return jsonify({
            "leap_ts": next_dt.timestamp(),
            "leap_utc": next_dt.isoformat(),
            "label": label
        })

else:
    from wsgiref.simple_server import make_server
    from urllib.parse import parse_qs

    def application(environ, start_response):
        path = environ.get('PATH_INFO', '/')
        query_string = environ.get('QUERY_STRING', '')
        params = parse_qs(query_string)

        lon = float(params.get('lon', ['0.0'])[0])
        ts_val = params.get('ts', [None])[0]
        ts = float(ts_val) if ts_val else None

        if path == '/api/now':
            res_data = calculate_martian_calendar(ts, lon)
            data = json.dumps(res_data).encode('utf-8')
            start_response('200 OK', [('Content-Type', 'application/json'), ('Content-Length', str(len(data)))])
            return [data]
        elif path == '/api/next_leap':
            dt = datetime.fromtimestamp(ts, tz=timezone.utc) if ts else datetime.now(timezone.utc)
            next_dt, label = find_next_leap_hour_time(dt, lon)
            res_data = {
                "leap_ts": next_dt.timestamp(),
                "leap_utc": next_dt.isoformat(),
                "label": label
            }
            data = json.dumps(res_data).encode('utf-8')
            start_response('200 OK', [('Content-Type', 'application/json'), ('Content-Length', str(len(data)))])
            return [data]
        else:
            html = HTML_V3_TEMPLATE.encode('utf-8')
            start_response('200 OK', [('Content-Type', 'text/html; charset=utf-8'), ('Content-Length', str(len(html)))])
            return [html]

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print(f"Starting Integrated Martian Calendar Server on port {port}...")
    if HAS_FLASK:
        app.run(host="0.0.0.0", port=port)
    else:
        httpd = make_server("0.0.0.0", port, application)
        httpd.serve_forever()
