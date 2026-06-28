#!/usr/bin/env python3
"""
═══════════════════════════════════════════════════════════════
    Smart Money Forex Signal Bot - Production Ready
═══════════════════════════════════════════════════════════════

الاستراتيجيات: CISD | Order Blocks | FVG | Liquidity Sweep
التايم فريم: 1 ساعة
التشغيل: Scheduled Task (كل ساعة) على PythonAnywhere

═══════════════════════════════════════════════════════════════
"""

import os
import sys
import json
import time
import logging
import requests
from datetime import datetime, timedelta, timezone

# ═══════════════════════════════════════════════════════════════
# المسار المطلق للملف الحالي (لتجنب أخطاء المسار في Scheduled Tasks)
# ═══════════════════════════════════════════════════════════════
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# ═══════════════════════════════════════════════════════════════
# الإعدادات - تُقرأ من متغيرات البيئة أولاً، ثم القيم الافتراضية
# ═══════════════════════════════════════════════════════════════
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "8927481938:AAFT4qBzwf8mWJuKz_Oe6Cpyua2fRfdou6Y")
CHAT_ID = int(os.environ.get("TELEGRAM_CHAT_ID", "6273166026"))

# أزواج الفوركس ذات السيولة العالية
FOREX_PAIRS = [
    "EURUSD=X", "GBPUSD=X", "USDJPY=X", "AUDUSD=X",
    "USDCHF=X", "EURGBP=X", "NZDUSD=X", "USDCAD=X"
]

# تأخير بين طلبات API (بالثواني) لتجنب Rate Limiting
API_DELAY = float(os.environ.get("API_DELAY", "2"))

# الحد الأدنى لمستوى الثقة لإرسال الإشارة
MIN_CONFIDENCE = int(os.environ.get("MIN_CONFIDENCE", "75"))

# ملفات البيانات (مسارات مطلقة)
SIGNALS_FILE = os.path.join(BASE_DIR, "sent_signals.json")
LOG_FILE = os.path.join(BASE_DIR, "forex_bot.log")

# ═══════════════════════════════════════════════════════════════
# إعداد نظام السجلات (Logging)
# ═══════════════════════════════════════════════════════════════
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE, encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════
# إدارة الإشارات المرسلة (لمنع التكرار)
# ═══════════════════════════════════════════════════════════════
def load_sent_signals():
    """تحميل الإشارات المرسلة سابقاً من ملف JSON"""
    try:
        if os.path.exists(SIGNALS_FILE):
            with open(SIGNALS_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
                # الاحتفاظ بآخر 300 إشارة فقط لتوفير المساحة
                return set(data[-300:])
    except (json.JSONDecodeError, IOError, OSError) as e:
        logger.warning(f"Could not load signals file: {e}")
    return set()


def save_sent_signals(signals):
    """حفظ الإشارات المرسلة في ملف JSON"""
    try:
        with open(SIGNALS_FILE, 'w', encoding='utf-8') as f:
            json.dump(list(signals)[-300:], f, ensure_ascii=False)
    except (IOError, OSError) as e:
        logger.error(f"Could not save signals file: {e}")


# ═══════════════════════════════════════════════════════════════
# التواصل مع Telegram API
# ═══════════════════════════════════════════════════════════════
def send_telegram(text, retries=3):
    """
    إرسال رسالة لتيليغرام مع إعادة المحاولة عند الفشل
    """
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {"chat_id": CHAT_ID, "text": text, "parse_mode": "Markdown"}

    for attempt in range(1, retries + 1):
        try:
            response = requests.post(url, json=payload, timeout=15)
            if response.status_code == 200 and response.json().get("ok"):
                return True
            else:
                logger.warning(f"Telegram API error (attempt {attempt}): {response.text}")
        except requests.exceptions.Timeout:
            logger.warning(f"Telegram timeout (attempt {attempt}/{retries})")
        except requests.exceptions.ConnectionError:
            logger.warning(f"Telegram connection error (attempt {attempt}/{retries})")
        except requests.exceptions.RequestException as e:
            logger.warning(f"Telegram request error (attempt {attempt}/{retries}): {e}")

        if attempt < retries:
            time.sleep(3 * attempt)  # Exponential backoff

    logger.error("Failed to send Telegram message after all retries")
    return False


# ═══════════════════════════════════════════════════════════════
# جلب بيانات الأسعار
# ═══════════════════════════════════════════════════════════════
def get_forex_data(symbol, retries=2):
    """
    جلب بيانات الفوركس من Yahoo Finance مع معالجة الأخطاء
    """
    for attempt in range(1, retries + 1):
        try:
            import yfinance as yf
            df = yf.download(
                symbol,
                interval="1h",
                period="5d",
                progress=False,
                timeout=20
            )
            if df is None or df.empty:
                logger.warning(f"No data returned for {symbol}")
                return None

            # معالجة MultiIndex columns
            if hasattr(df.columns, 'levels'):
                df.columns = df.columns.get_level_values(0)

            # التحقق من وجود الأعمدة المطلوبة
            required_cols = ['Open', 'High', 'Low', 'Close']
            for col in required_cols:
                if col not in df.columns:
                    logger.warning(f"Missing column {col} for {symbol}")
                    return None

            return df

        except requests.exceptions.Timeout:
            logger.warning(f"Timeout fetching {symbol} (attempt {attempt}/{retries})")
        except requests.exceptions.ConnectionError:
            logger.warning(f"Connection error for {symbol} (attempt {attempt}/{retries})")
        except Exception as e:
            logger.error(f"Unexpected error fetching {symbol} (attempt {attempt}/{retries}): {e}")

        if attempt < retries:
            time.sleep(API_DELAY * attempt)

    return None


# ═══════════════════════════════════════════════════════════════
# الحسابات الفنية
# ═══════════════════════════════════════════════════════════════
def calculate_atr(df, period=14):
    """حساب Average True Range"""
    try:
        high = df['High'].values
        low = df['Low'].values
        close = df['Close'].values
        tr = []
        for i in range(1, len(df)):
            tr.append(max(
                float(high[i]) - float(low[i]),
                abs(float(high[i]) - float(close[i-1])),
                abs(float(low[i]) - float(close[i-1]))
            ))
        if len(tr) < period:
            return 0.0
        return sum(tr[-period:]) / period
    except (IndexError, ValueError, TypeError):
        return 0.0


def find_swings(df, lookback=5):
    """تحديد القمم والقيعان (Swing Points)"""
    try:
        highs = df['High'].values
        lows = df['Low'].values
        swing_highs = []
        swing_lows = []

        for i in range(lookback, len(df) - lookback):
            window_high = highs[i-lookback:i+lookback+1]
            window_low = lows[i-lookback:i+lookback+1]

            if float(highs[i]) == float(max(window_high)):
                swing_highs.append((i, float(highs[i])))
            if float(lows[i]) == float(min(window_low)):
                swing_lows.append((i, float(lows[i])))

        return swing_highs, swing_lows
    except (IndexError, ValueError, TypeError):
        return [], []


# ═══════════════════════════════════════════════════════════════
# استراتيجيات Smart Money
# ═══════════════════════════════════════════════════════════════
def detect_cisd(df):
    """
    CISD - Change in State of Delivery
    تغيير حالة التوصيل: تحول السوق من اتجاه لآخر
    """
    try:
        if len(df) < 15:
            return None, 0

        closes = df['Close'].values
        opens = df['Open'].values

        recent = df.iloc[-12:]
        bullish = recent[recent['Close'] > recent['Open']]
        bearish = recent[recent['Close'] < recent['Open']]

        last_close = float(closes[-1])
        prev_close = float(closes[-2])

        # Bullish CISD
        if len(bearish) >= 3 and len(bullish) >= 1:
            last_bear_high = float(bearish.iloc[-1]['High'])
            if last_close > last_bear_high and prev_close <= last_bear_high:
                return "BUY", 85

        # Bearish CISD
        if len(bullish) >= 3 and len(bearish) >= 1:
            last_bull_low = float(bullish.iloc[-1]['Low'])
            if last_close < last_bull_low and prev_close >= last_bull_low:
                return "SELL", 85

    except (IndexError, ValueError, TypeError, KeyError):
        pass

    return None, 0


def detect_order_block(df):
    """
    Order Block - بلوك الأوامر
    آخر شمعة معاكسة قبل حركة اندفاعية قوية
    """
    try:
        if len(df) < 20:
            return None, 0

        closes = df['Close'].values
        opens = df['Open'].values
        highs = df['High'].values
        lows = df['Low'].values
        last_close = float(closes[-1])

        # Bullish Order Block
        for i in range(len(df)-3, max(len(df)-20, 2), -1):
            if float(closes[i]) < float(opens[i]):  # شمعة هابطة
                if i+2 < len(df):
                    move = (float(closes[i+2]) - float(closes[i])) / float(closes[i]) * 100
                    if move > 0.05:
                        ob_low = float(lows[i])
                        ob_high = float(highs[i])
                        if ob_low <= last_close <= ob_high:
                            return "BUY", 80
                        break

        # Bearish Order Block
        for i in range(len(df)-3, max(len(df)-20, 2), -1):
            if float(closes[i]) > float(opens[i]):  # شمعة صاعدة
                if i+2 < len(df):
                    move = (float(closes[i]) - float(closes[i+2])) / float(closes[i]) * 100
                    if move > 0.05:
                        ob_low = float(lows[i])
                        ob_high = float(highs[i])
                        if ob_low <= last_close <= ob_high:
                            return "SELL", 80
                        break

    except (IndexError, ValueError, TypeError, KeyError):
        pass

    return None, 0


def detect_fvg(df):
    """
    FVG - Fair Value Gap
    فجوة القيمة العادلة بين شمعتين غير متجاورتين
    """
    try:
        if len(df) < 10:
            return None, 0

        highs = df['High'].values
        lows = df['Low'].values
        closes = df['Close'].values
        last_close = float(closes[-1])

        for i in range(len(df)-2, max(len(df)-8, 1), -1):
            if i+1 < len(df) and i-1 >= 0:
                # Bullish FVG
                low_next = float(lows[i+1])
                high_prev = float(highs[i-1])
                if low_next > high_prev:
                    if high_prev <= last_close <= low_next:
                        return "BUY", 75

                # Bearish FVG
                high_next = float(highs[i+1])
                low_prev = float(lows[i-1])
                if high_next < low_prev:
                    if high_next <= last_close <= low_prev:
                        return "SELL", 75

    except (IndexError, ValueError, TypeError, KeyError):
        pass

    return None, 0


def detect_liquidity_sweep(df, swing_highs, swing_lows):
    """
    Liquidity Sweep - اكتساح السيولة
    كسر قمة/قاع سابق ثم ارتداد قوي
    """
    try:
        if len(swing_highs) < 2 or len(swing_lows) < 2:
            return None, 0

        last_high = float(df.iloc[-1]['High'])
        last_low = float(df.iloc[-1]['Low'])
        last_close = float(df.iloc[-1]['Close'])
        last_open = float(df.iloc[-1]['Open'])

        prev_swing_low = swing_lows[-1][1]
        prev_swing_high = swing_highs[-1][1]

        # Bullish Sweep
        if last_low < prev_swing_low and last_close > prev_swing_low and last_close > last_open:
            return "BUY", 85

        # Bearish Sweep
        if last_high > prev_swing_high and last_close < prev_swing_high and last_close < last_open:
            return "SELL", 85

    except (IndexError, ValueError, TypeError, KeyError):
        pass

    return None, 0


# ═══════════════════════════════════════════════════════════════
# التحليل الرئيسي
# ═══════════════════════════════════════════════════════════════
def analyze_pair(symbol):
    """تحليل زوج فوركس واحد بجميع الاستراتيجيات"""
    df = get_forex_data(symbol)
    if df is None or len(df) < 50:
        return None

    swing_highs, swing_lows = find_swings(df)

    # ترتيب الاستراتيجيات حسب الأولوية
    strategies = [
        ("CISD", lambda: detect_cisd(df)),
        ("Liquidity Sweep", lambda: detect_liquidity_sweep(df, swing_highs, swing_lows)),
        ("Order Block", lambda: detect_order_block(df)),
        ("FVG", lambda: detect_fvg(df)),
    ]

    for strategy_name, strategy_func in strategies:
        try:
            signal, confidence = strategy_func()
            if signal and confidence >= MIN_CONFIDENCE:
                return build_signal(df, symbol, signal, confidence, strategy_name)
        except Exception as e:
            logger.error(f"Error in {strategy_name} for {symbol}: {e}")
            continue

    return None


def build_signal(df, symbol, signal_type, confidence, strategy):
    """بناء رسالة الإشارة بالتنسيق الاحترافي"""
    try:
        current_price = float(df.iloc[-1]['Close'])
        atr = calculate_atr(df)

        if atr <= 0:
            atr = current_price * 0.0005  # Fallback: 0.05% of price

        # حساب المستويات
        if signal_type == "BUY":
            sl = current_price - (1.5 * atr)
            tp1 = current_price + (2 * atr)
            tp2 = current_price + (3.5 * atr)
            tp3 = current_price + (5 * atr)
        else:
            sl = current_price + (1.5 * atr)
            tp1 = current_price - (2 * atr)
            tp2 = current_price - (3.5 * atr)
            tp3 = current_price - (5 * atr)

        risk = abs(current_price - sl)
        reward = abs(tp1 - current_price)
        rr = round(reward / risk, 2) if risk > 0 else 0

        # تنسيق اسم الزوج
        pair_clean = symbol.replace("=X", "")
        pair_name = f"{pair_clean[:3]}/{pair_clean[3:]}"

        emoji = "🟢" if signal_type == "BUY" else "🔴"
        type_ar = "شراء (BUY)" if signal_type == "BUY" else "بيع (SELL)"

        msg = (
            f"{emoji} *إشارة Smart Money* {emoji}\n"
            f"━━━━━━━━━━━━━━━\n\n"
            f"📌 *الزوج:* `{pair_name}`\n"
            f"📊 *التايم فريم:* `1 ساعة`\n"
            f"🔹 *النوع:* {type_ar}\n"
            f"🧠 *الاستراتيجية:* `{strategy}`\n\n"
            f"━━━━━━━━━━━━━━━\n"
            f"💰 *سعر الدخول:* `{round(current_price, 5)}`\n"
            f"🛑 *وقف الخسارة:* `{round(sl, 5)}`\n\n"
            f"🎯 *الهدف 1:* `{round(tp1, 5)}`\n"
            f"🎯 *الهدف 2:* `{round(tp2, 5)}`\n"
            f"🎯 *الهدف 3:* `{round(tp3, 5)}`\n\n"
            f"━━━━━━━━━━━━━━━\n"
            f"⚖️ *المخاطرة/العائد:* `1:{rr}`\n"
            f"⭐ *مستوى الثقة:* `{confidence}%`\n\n"
            f"⚠️ _لا تخاطر بأكثر من 1-2% من حسابك._"
        )

        # مفتاح فريد للإشارة (يمنع التكرار خلال نفس الساعة)
        signal_key = f"{symbol}_{strategy}_{str(df.index[-1])[:13]}"

        return {"message": msg, "key": signal_key}

    except Exception as e:
        logger.error(f"Error building signal for {symbol}: {e}")
        return None


# ═══════════════════════════════════════════════════════════════
# نقطة الدخول الرئيسية
# ═══════════════════════════════════════════════════════════════
def main():
    """
    الدالة الرئيسية - تعمل مرة واحدة عند كل تشغيل
    مصممة لـ PythonAnywhere Scheduled Tasks (كل ساعة)
    """
    start_time = time.time()
    logger.info("=" * 50)
    logger.info(f"🔍 Smart Money Forex Bot - Run at {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
    logger.info("=" * 50)

    # تحميل الإشارات السابقة
    sent_signals = load_sent_signals()
    new_signals = 0
    errors = 0

    for symbol in FOREX_PAIRS:
        try:
            result = analyze_pair(symbol)

            if result and result["key"] not in sent_signals:
                success = send_telegram(result["message"])
                if success:
                    sent_signals.add(result["key"])
                    new_signals += 1
                    logger.info(f"✅ Signal sent: {symbol}")
                else:
                    logger.warning(f"⚠️ Failed to send signal for {symbol}")

            # تأخير بين الطلبات لتجنب Rate Limiting
            time.sleep(API_DELAY)

        except Exception as e:
            errors += 1
            logger.error(f"❌ Error processing {symbol}: {e}")
            time.sleep(API_DELAY)

    # حفظ الإشارات
    save_sent_signals(sent_signals)

    # ملخص التشغيل
    elapsed = round(time.time() - start_time, 1)
    logger.info(f"{'=' * 50}")
    logger.info(f"📊 Summary: {new_signals} signals sent | {errors} errors | {elapsed}s elapsed")
    logger.info(f"{'=' * 50}\n")


if __name__ == "__main__":
    main()
