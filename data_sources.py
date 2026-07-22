"""
Получение котировок в реальном времени с нескольких бирж и источников.
Все запросы идут к публичным API, ключи не требуются.
"""

import requests
import pandas as pd
from datetime import datetime, timedelta

TIMEOUT = 8
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) FinanceApp/1.0"}

CRYPTO_EXCHANGES = ["Binance", "Bybit", "OKX", "KuCoin", "CoinGecko"]
STOCK_EXCHANGES = ["MOEX (Россия)", "Yahoo Finance (США/Европа)"]

# Таймфреймы для графиков, доступные пользователю
CHART_TIMEFRAMES = ["5 минут", "15 минут", "30 минут", "Час", "12 часов", "День", "Неделя"]
_TIMEFRAME_MINUTES = {
    "5 минут": 5, "15 минут": 15, "30 минут": 30, "Час": 60,
    "12 часов": 720, "День": 1440, "Неделя": 10080,
}

# ============ СПИСКИ ТИКЕРОВ ДЛЯ ВЫПАДАЮЩИХ СПИСКОВ (с поиском) ============

CRYPTO_TICKERS = [
    "BTC", "ETH", "SOL", "BNB", "XRP", "ADA", "DOGE", "TON", "TRX", "DOT",
    "AVAX", "LTC", "MATIC", "LINK", "ATOM", "NEAR", "APT", "ARB", "OP", "SUI",
    "SHIB", "UNI", "XLM", "ETC", "FIL", "ICP", "HBAR", "VET", "AAVE", "ALGO",
    "PEPE", "INJ", "RUNE", "SAND", "MANA", "APE", "GRT", "FTM", "EGLD", "XTZ",
]

STOCK_TICKERS = {
    "MOEX (Россия)": [
        ("SBER", "Сбербанк"), ("SBERP", "Сбербанк (прив.)"), ("GAZP", "Газпром"),
        ("LKOH", "Лукойл"), ("GMKN", "Норникель"), ("YDEX", "Яндекс"),
        ("ALFA", "Альфа-Банк"), ("ROSN", "Роснефть"), ("NVTK", "Новатэк"),
        ("MTSS", "МТС"), ("MGNT", "Магнит"), ("TATN", "Татнефть"),
        ("CHMF", "Северсталь"), ("PLZL", "Полюс"), ("AFLT", "Аэрофлот"),
        ("VTBR", "ВТБ"), ("MOEX", "Московская биржа"), ("PHOR", "ФосАгро"),
        ("RUAL", "Русал"), ("OZON", "Ozon"),
    ],
    "Yahoo Finance (США/Европа)": [
        ("AAPL", "Apple"), ("MSFT", "Microsoft"), ("GOOGL", "Alphabet"),
        ("AMZN", "Amazon"), ("TSLA", "Tesla"), ("NVDA", "NVIDIA"),
        ("META", "Meta"), ("NFLX", "Netflix"), ("SAP.DE", "SAP (Германия)"),
        ("SIE.DE", "Siemens (Германия)"), ("VOW3.DE", "Volkswagen (Германия)"),
        ("BMW.DE", "BMW (Германия)"), ("AIR.PA", "Airbus (Франция)"),
        ("MC.PA", "LVMH (Франция)"), ("OR.PA", "L'Oreal (Франция)"),
        ("ASML.AS", "ASML (Нидерланды)"), ("NESN.SW", "Nestle (Швейцария)"),
        ("SHEL.L", "Shell (Лондон)"), ("HSBA.L", "HSBC (Лондон)"),
        ("UNA.AS", "Unilever (Нидерланды)"),
    ],
}


# ============ КРИПТОВАЛЮТА ============

def get_crypto_price(exchange, symbol):
    """
    symbol в формате БАЗА (например 'BTC', 'ETH'). Котируется к USDT/USD.
    Возвращает float цену или None при ошибке.
    """
    symbol = symbol.upper().strip()
    try:
        if exchange == "Binance":
            r = requests.get(
                "https://api.binance.com/api/v3/ticker/price",
                params={"symbol": f"{symbol}USDT"}, timeout=TIMEOUT, headers=HEADERS,
            )
            return float(r.json()["price"])

        elif exchange == "Bybit":
            r = requests.get(
                "https://api.bybit.com/v5/market/tickers",
                params={"category": "spot", "symbol": f"{symbol}USDT"}, timeout=TIMEOUT, headers=HEADERS,
            )
            data = r.json()["result"]["list"][0]
            return float(data["lastPrice"])

        elif exchange == "OKX":
            r = requests.get(
                "https://www.okx.com/api/v5/market/ticker",
                params={"instId": f"{symbol}-USDT"}, timeout=TIMEOUT, headers=HEADERS,
            )
            return float(r.json()["data"][0]["last"])

        elif exchange == "KuCoin":
            r = requests.get(
                "https://api.kucoin.com/api/v1/market/orderbook/level1",
                params={"symbol": f"{symbol}-USDT"}, timeout=TIMEOUT, headers=HEADERS,
            )
            return float(r.json()["data"]["price"])

        elif exchange == "CoinGecko":
            cg_id = _coingecko_id(symbol)
            r = requests.get(
                "https://api.coingecko.com/api/v3/simple/price",
                params={"ids": cg_id, "vs_currencies": "usd"}, timeout=TIMEOUT, headers=HEADERS,
            )
            return float(r.json()[cg_id]["usd"])

    except Exception:
        return None
    return None


def _coingecko_id(symbol):
    mapping = {
        "BTC": "bitcoin", "ETH": "ethereum", "SOL": "solana", "BNB": "binancecoin",
        "XRP": "ripple", "ADA": "cardano", "DOGE": "dogecoin", "TON": "the-open-network",
        "TRX": "tron", "DOT": "polkadot", "AVAX": "avalanche-2", "LTC": "litecoin",
    }
    return mapping.get(symbol.upper(), symbol.lower())


def _binance_interval_for(minutes):
    if minutes <= 60:
        return "1m", 60
    elif minutes <= 720:
        return "15m", 96
    elif minutes <= 1440:
        return "1h", 48
    else:
        return "4h", 60


def get_crypto_history(exchange, symbol, timeframe_label="День"):
    """Возвращает pandas DataFrame [date, price] для построения графика."""
    symbol = symbol.upper().strip()
    minutes = _TIMEFRAME_MINUTES.get(timeframe_label, 1440)
    cutoff = datetime.now() - timedelta(minutes=minutes)

    try:
        if exchange in ("Binance", "Bybit", "OKX", "KuCoin"):
            # Klines берём с Binance (публичный и стабильный источник цен для любой из бирж)
            interval, limit = _binance_interval_for(minutes)
            r = requests.get(
                "https://api.binance.com/api/v3/klines",
                params={"symbol": f"{symbol}USDT", "interval": interval, "limit": limit},
                timeout=TIMEOUT, headers=HEADERS,
            )
            raw = r.json()
            df = pd.DataFrame(raw, columns=[
                "open_time", "open", "high", "low", "close", "volume",
                "close_time", "qav", "trades", "tbbav", "tbqav", "ignore"
            ])
            df["date"] = pd.to_datetime(df["close_time"], unit="ms")
            df["price"] = df["close"].astype(float)
            df = df[df["date"] >= cutoff]
            return df[["date", "price"]]
        else:  # CoinGecko
            cg_id = _coingecko_id(symbol)
            days = max(1, minutes // 1440 + 1)
            r = requests.get(
                f"https://api.coingecko.com/api/v3/coins/{cg_id}/market_chart",
                params={"vs_currency": "usd", "days": days}, timeout=TIMEOUT, headers=HEADERS,
            )
            raw = r.json()["prices"]
            df = pd.DataFrame(raw, columns=["ts", "price"])
            df["date"] = pd.to_datetime(df["ts"], unit="ms")
            df = df[df["date"] >= cutoff]
            return df[["date", "price"]]
    except Exception:
        return pd.DataFrame(columns=["date", "price"])


# ============ АКЦИИ ============

def _moex_ticker_board(ticker):
    """Определяет торговую доску (board) для тикера MOEX. TQBR для основных бумаг."""
    return "TQBR"


def get_stock_price(exchange, ticker):
    ticker = ticker.upper().strip()
    try:
        if exchange.startswith("MOEX"):
            board = _moex_ticker_board(ticker)
            url = (f"https://iss.moex.com/iss/engines/stock/markets/shares/"
                   f"boards/{board}/securities/{ticker}.json")
            r = requests.get(url, params={"iss.meta": "off"}, timeout=TIMEOUT, headers=HEADERS)
            r.raise_for_status()
            data = r.json()
            cols = data["marketdata"]["columns"]
            rows = data["marketdata"]["data"]
            price = None
            if rows:
                row = rows[0]
                for field in ("LAST", "MARKETPRICE", "LCURRENTPRICE"):
                    if field in cols:
                        idx = cols.index(field)
                        if row[idx] is not None:
                            price = row[idx]
                            break
            if price is None:
                # Рынок закрыт / нет сделок сегодня — берём цену закрытия предыдущего дня
                cols2 = data["securities"]["columns"]
                rows2 = data["securities"]["data"]
                if rows2:
                    row2 = rows2[0]
                    for field in ("PREVPRICE", "PREVLEGALCLOSEPRICE"):
                        if field in cols2:
                            idx2 = cols2.index(field)
                            if row2[idx2] is not None:
                                price = row2[idx2]
                                break
            return float(price) if price is not None else None

        else:  # Yahoo Finance
            import yfinance as yf
            t = yf.Ticker(ticker)
            hist = t.history(period="1d")
            if hist.empty:
                hist = t.history(period="5d")
            if hist.empty:
                return None
            return float(hist["Close"].iloc[-1])

    except Exception:
        return None


def _moex_interval_for(minutes):
    # Коды интервалов MOEX ISS: 1, 10, 60 (мин), 24 (день), 7 (неделя), 31 (месяц)
    if minutes <= 30:
        return 1
    elif minutes <= 720:
        return 10
    elif minutes <= 1440:
        return 60
    else:
        return 24


def get_stock_history(exchange, ticker, timeframe_label="День"):
    ticker = ticker.upper().strip()
    minutes = _TIMEFRAME_MINUTES.get(timeframe_label, 1440)
    cutoff = datetime.now() - timedelta(minutes=minutes)

    try:
        if exchange.startswith("MOEX"):
            board = _moex_ticker_board(ticker)
            interval = _moex_interval_for(minutes)
            date_from = (datetime.now() - timedelta(minutes=minutes * 1.5, days=3)).strftime("%Y-%m-%d")
            url = (f"https://iss.moex.com/iss/engines/stock/markets/shares/"
                   f"boards/{board}/securities/{ticker}/candles.json")
            r = requests.get(
                url, params={"from": date_from, "interval": interval, "iss.meta": "off"},
                timeout=TIMEOUT, headers=HEADERS,
            )
            r.raise_for_status()
            data = r.json()["candles"]
            cols = data["columns"]
            rows = data["data"]
            df = pd.DataFrame(rows, columns=cols)
            if df.empty:
                return pd.DataFrame(columns=["date", "price"])
            df["date"] = pd.to_datetime(df["begin"])
            df["price"] = df["close"].astype(float)
            df = df[df["date"] >= cutoff]
            return df[["date", "price"]]
        else:
            import yfinance as yf
            t = yf.Ticker(ticker)
            if minutes <= 60:
                hist = t.history(period="1d", interval="1m")
            elif minutes <= 1440:
                hist = t.history(period="5d", interval="15m")
            elif minutes <= 10080:
                hist = t.history(period="1mo", interval="1d")
            else:
                hist = t.history(period="3mo", interval="1d")
            if hist.empty:
                return pd.DataFrame(columns=["date", "price"])
            df = hist.reset_index()
            date_col = "Datetime" if "Datetime" in df.columns else "Date"
            df = df[[date_col, "Close"]].rename(columns={date_col: "date", "Close": "price"})
            df["date"] = pd.to_datetime(df["date"]).dt.tz_localize(None)
            df = df[df["date"] >= cutoff]
            return df
    except Exception:
        return pd.DataFrame(columns=["date", "price"])


# ============ ВАЛЮТЫ ============

_rate_cache = {}


def get_currency_rate(base, target):
    """Возвращает курс 1 base -> target. Кэшируется в рамках сессии процесса."""
    base, target = base.upper(), target.upper()
    if base == target:
        return 1.0
    cache_key = (base, target)
    if cache_key in _rate_cache:
        return _rate_cache[cache_key]
    try:
        r = requests.get(
            "https://api.exchangerate.host/latest",
            params={"base": base, "symbols": target}, timeout=TIMEOUT, headers=HEADERS,
        )
        rate = r.json()["rates"][target]
        _rate_cache[cache_key] = rate
        return rate
    except Exception:
        try:
            r = requests.get(f"https://open.er-api.com/v6/latest/{base}", timeout=TIMEOUT, headers=HEADERS)
            rate = r.json()["rates"][target]
            _rate_cache[cache_key] = rate
            return rate
        except Exception:
            return None


def convert(amount, from_currency, to_currency):
    if from_currency == to_currency:
        return amount
    rate = get_currency_rate(from_currency, to_currency)
    if rate is None:
        return amount  # если конвертация недоступна, не теряем данные
    return amount * rate


# ============ КУРСЫ ВАЛЮТ (для раздела "Портфель -> Курсы валют") ============

CURRENCY_RATE_SOURCES = ["ЦБ РФ", "MOEX", "Открытый агрегатор"]
WATCHED_CURRENCIES = ["USD", "EUR", "CNY"]

_MOEX_CURRENCY_TICKERS = {
    "USD": "USD000UTSTOM",
    "EUR": "EUR_RUB__TOM",
    "CNY": "CNYRUB_TOM",
}


def get_cbr_rates():
    """Официальный курс ЦБ РФ к рублю. Возвращает dict {'USD': 90.1, 'EUR': ..., 'CNY': ...} или {}."""
    try:
        r = requests.get("https://www.cbr-xml-daily.ru/daily_json.js", timeout=TIMEOUT, headers=HEADERS)
        data = r.json()["Valute"]
        result = {}
        for code in WATCHED_CURRENCIES:
            if code in data:
                result[code] = data[code]["Value"] / data[code]["Nominal"]
        return result
    except Exception:
        return {}


def get_moex_currency_rate(code):
    """Курс валюты к рублю по данным валютного рынка MOEX (последняя сделка, секция CETS)."""
    ticker = _MOEX_CURRENCY_TICKERS.get(code)
    if not ticker:
        return None
    try:
        url = f"https://iss.moex.com/iss/engines/currency/markets/selt/boards/CETS/securities/{ticker}.json"
        r = requests.get(url, params={"iss.meta": "off"}, timeout=TIMEOUT, headers=HEADERS)
        r.raise_for_status()
        data = r.json()
        cols = data["marketdata"]["columns"]
        rows = data["marketdata"]["data"]
        price = None
        if rows:
            row = rows[0]
            for field in ("LAST", "MARKETPRICE", "MARKETPRICE2"):
                if field in cols:
                    idx = cols.index(field)
                    if row[idx] is not None:
                        price = row[idx]
                        break
        if price is None:
            # Рынок закрыт — берём цену предыдущего закрытия
            cols2 = data["securities"]["columns"]
            rows2 = data["securities"]["data"]
            if rows2:
                row2 = rows2[0]
                for field in ("PREVPRICE", "PREVWAPRICE", "PREVLEGALCLOSEPRICE"):
                    if field in cols2:
                        idx2 = cols2.index(field)
                        if row2[idx2] is not None:
                            price = row2[idx2]
                            break
        return float(price) if price is not None else None
    except Exception:
        return None


def get_rates_from_source(source):
    """Возвращает dict {'USD': ..., 'EUR': ..., 'CNY': ...} курсов к рублю из выбранного источника."""
    if source == "ЦБ РФ":
        return get_cbr_rates()
    elif source == "MOEX":
        result = {}
        for code in WATCHED_CURRENCIES:
            rate = get_moex_currency_rate(code)
            if rate is not None:
                result[code] = rate
        return result
    else:  # Открытый агрегатор
        result = {}
        for code in WATCHED_CURRENCIES:
            rate = get_currency_rate(code, "RUB")
            if rate is not None:
                result[code] = rate
        return result


# ============ ЦЕННЫЕ МЕТАЛЛЫ (для раздела "Портфель -> Ценные металлы") ============
#
# Источники:
#  - MOEX (Россия): рынок драгоценных металлов Московской биржи (секция CETS) — золото,
#    серебро, платина торгуются за рубли (тикеры GLDRUB_TOM / SLVRUB_TOM / PLTRUB_TOM),
#    цена указана за 1 грамм. Алюминий и медь НЕ входят в этот рынок: по официальному
#    списку инструментов валютного рынка и рынка драгметаллов MOEX там торгуются только
#    CNY, BYN, KZT, TRY, ZAR, AMD, TJS, KGS, UZS и золото/серебро/платина/палладий.
#    Алюминий и медь на MOEX всё же есть, но в виде квартальных расчётных фьючерсов на
#    срочном рынке FORTS (тикеры вида ANU5/CEU5 и т.п., меняются каждый квартал) — из-за
#    сложности определения текущего "ближнего" контракта без риска взять устаревший
#    тикер, это приложение сознательно не использует срочный рынок и берёт для алюминия
#    и меди мировой ориентир цены (ниже).
#  - Мировой рынок: честное уточнение — настоящие биржевые данные Лондонской биржи
#    металлов (LME), на которой в первую очередь торгуются алюминий и медь, доступны
#    только по платной подписке и не отдаются бесплатными публичными API. Поэтому
#    для мировых цен используются эталонные фьючерсы COMEX/NYMEX (США) через
#    Yahoo Finance — они образуют общемировой ориентир цены и обычно указываются
#    рядом с LME-котировками в финансовых сводках.

METALS = ["Золото", "Серебро", "Платина", "Алюминий", "Медь"]
METAL_SOURCES = ["MOEX (Россия)", "Мировой рынок (COMEX/NYMEX)"]
METALS_BY_SOURCE = {
    "MOEX (Россия)": ["Золото", "Серебро", "Платина"],
    "Мировой рынок (COMEX/NYMEX)": METALS,
}

_MOEX_METAL_TICKERS = {
    "Золото": "GLDRUB_TOM",
    "Серебро": "SLVRUB_TOM",
    "Платина": "PLTRUB_TOM",
}
_WORLD_METAL_TICKERS = {
    "Золото": "GC=F",
    "Серебро": "SI=F",
    "Платина": "PL=F",
    "Алюминий": "ALI=F",
    "Медь": "HG=F",
}
METAL_UNITS = {
    "MOEX (Россия)": "₽ за грамм",
    "Мировой рынок (COMEX/NYMEX)": "USD (за унцию для золота/серебра/платины, за фунт для меди/алюминия — по спецификации контракта)",
}


def get_metal_price(source, metal):
    """Возвращает текущую цену металла или None, если пара источник/металл недоступна."""
    if source == "MOEX (Россия)":
        ticker = _MOEX_METAL_TICKERS.get(metal)
        if not ticker:
            return None
        try:
            url = f"https://iss.moex.com/iss/engines/currency/markets/selt/boards/CETS/securities/{ticker}.json"
            r = requests.get(url, params={"iss.meta": "off"}, timeout=TIMEOUT, headers=HEADERS)
            r.raise_for_status()
            data = r.json()
            cols = data["marketdata"]["columns"]
            rows = data["marketdata"]["data"]
            price = None
            if rows:
                row = rows[0]
                for field in ("LAST", "MARKETPRICE", "MARKETPRICE2"):
                    if field in cols:
                        idx = cols.index(field)
                        if row[idx] is not None:
                            price = row[idx]
                            break
            if price is None:
                cols2 = data["securities"]["columns"]
                rows2 = data["securities"]["data"]
                if rows2:
                    row2 = rows2[0]
                    for field in ("PREVPRICE", "PREVWAPRICE"):
                        if field in cols2:
                            idx2 = cols2.index(field)
                            if row2[idx2] is not None:
                                price = row2[idx2]
                                break
            return float(price) if price is not None else None
        except Exception:
            return None
    else:  # Мировой рынок (COMEX/NYMEX через Yahoo Finance)
        ticker = _WORLD_METAL_TICKERS.get(metal)
        if not ticker:
            return None
        try:
            import yfinance as yf
            t = yf.Ticker(ticker)
            hist = t.history(period="1d")
            if hist.empty:
                hist = t.history(period="5d")
            if hist.empty:
                return None
            return float(hist["Close"].iloc[-1])
        except Exception:
            return None


def get_metal_history(source, metal, timeframe_label="День"):
    """Возвращает pandas DataFrame [date, price] с историей цены металла."""
    minutes = _TIMEFRAME_MINUTES.get(timeframe_label, 1440)
    cutoff = datetime.now() - timedelta(minutes=minutes)

    if source == "MOEX (Россия)":
        ticker = _MOEX_METAL_TICKERS.get(metal)
        if not ticker:
            return pd.DataFrame(columns=["date", "price"])
        try:
            interval = _moex_interval_for(minutes)
            date_from = (datetime.now() - timedelta(minutes=minutes * 1.5, days=3)).strftime("%Y-%m-%d")
            url = f"https://iss.moex.com/iss/engines/currency/markets/selt/boards/CETS/securities/{ticker}/candles.json"
            r = requests.get(
                url, params={"from": date_from, "interval": interval, "iss.meta": "off"},
                timeout=TIMEOUT, headers=HEADERS,
            )
            r.raise_for_status()
            data = r.json()["candles"]
            cols = data["columns"]
            rows = data["data"]
            df = pd.DataFrame(rows, columns=cols)
            if df.empty:
                return pd.DataFrame(columns=["date", "price"])
            df["date"] = pd.to_datetime(df["begin"])
            df["price"] = df["close"].astype(float)
            df = df[df["date"] >= cutoff]
            return df[["date", "price"]]
        except Exception:
            return pd.DataFrame(columns=["date", "price"])
    else:
        ticker = _WORLD_METAL_TICKERS.get(metal)
        if not ticker:
            return pd.DataFrame(columns=["date", "price"])
        try:
            import yfinance as yf
            t = yf.Ticker(ticker)
            if minutes <= 60:
                hist = t.history(period="1d", interval="1m")
            elif minutes <= 1440:
                hist = t.history(period="5d", interval="15m")
            elif minutes <= 10080:
                hist = t.history(period="1mo", interval="1d")
            else:
                hist = t.history(period="3mo", interval="1d")
            if hist.empty:
                return pd.DataFrame(columns=["date", "price"])
            df = hist.reset_index()
            date_col = "Datetime" if "Datetime" in df.columns else "Date"
            df = df[[date_col, "Close"]].rename(columns={date_col: "date", "Close": "price"})
            df["date"] = pd.to_datetime(df["date"]).dt.tz_localize(None)
            df = df[df["date"] >= cutoff]
            return df
        except Exception:
            return pd.DataFrame(columns=["date", "price"])
