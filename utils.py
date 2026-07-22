from datetime import datetime, timedelta

PERIOD_OPTIONS = ["Час", "12 часов", "День", "Неделя", "Месяц", "Год", "Свой период..."]


def period_to_range(period_label, custom_from=None, custom_to=None):
    """Возвращает (from_str, to_str) в формате 'YYYY-MM-DD HH:MM:SS' для фильтрации."""
    now = datetime.now()

    if period_label == "Час":
        start = now - timedelta(hours=1)
    elif period_label == "12 часов":
        start = now - timedelta(hours=12)
    elif period_label == "День":
        start = now - timedelta(days=1)
    elif period_label == "Неделя":
        start = now - timedelta(weeks=1)
    elif period_label == "Месяц":
        start = now - timedelta(days=30)
    elif period_label == "Год":
        start = now - timedelta(days=365)
    elif period_label == "Свой период..." and custom_from and custom_to:
        return (
            datetime.combine(custom_from, datetime.min.time()).strftime("%Y-%m-%d %H:%M:%S"),
            datetime.combine(custom_to, datetime.max.time()).strftime("%Y-%m-%d %H:%M:%S"),
        )
    else:
        start = now - timedelta(days=30)

    return start.strftime("%Y-%m-%d %H:%M:%S"), now.strftime("%Y-%m-%d %H:%M:%S")


def bucket_freq_for_period(period_label):
    """Частота группировки для графика статистики (актуальные, не устаревшие алиасы pandas)."""
    if period_label in ("Час", "12 часов"):
        return "min"   # по минутам
    elif period_label == "День":
        return "h"     # по часам
    elif period_label in ("Неделя", "Месяц"):
        return "D"     # по дням
    else:
        return "M"     # по месяцам


def parse_dates(series):
    """Безопасный разбор колонки дат: не падает, даже если в старой базе
    вперемешку встречаются форматы 'YYYY-MM-DD' и 'YYYY-MM-DD HH:MM:SS'."""
    import pandas as pd
    return pd.to_datetime(series, format="mixed", errors="coerce")


def fig_to_png_bytes(fig, width=640, height=360, timeout=8):
    """Рендерит Plotly-график в PNG для вставки в Excel (требует пакет kaleido).

    Возвращает кортеж (bytes, None) при успехе или (None, причина_строкой) при
    ошибке/таймауте. Рендер жёстко ограничен по времени: если kaleido завис или
    не может запуститься (частая причина — отсутствует/заблокирован Chrome на
    Windows), мы не блокируем весь экспорт на неопределённый срок, а сразу
    сообщаем причину и продолжаем формировать остальной файл."""
    import threading
    import queue

    result_queue = queue.Queue()

    def _render():
        try:
            img = fig.to_image(format="png", width=width, height=height, scale=1)
            result_queue.put(("ok", img))
        except Exception as e:
            result_queue.put(("error", str(e)))

    thread = threading.Thread(target=_render, daemon=True)
    thread.start()
    thread.join(timeout=timeout)

    if thread.is_alive():
        return None, (
            f"Рендер графика занял больше {timeout} секунд и был пропущен. "
            "Обычно это значит, что пакет kaleido не может запустить свой движок "
            "рендеринга (переустановите: pip install -U kaleido)."
        )
    try:
        status, payload = result_queue.get_nowait()
    except queue.Empty:
        return None, "Не удалось получить результат рендера графика."

    if status == "ok":
        return payload, None
    return None, payload


def fmt_money(value, currency="RUB"):
    symbols = {"RUB": "₽", "USD": "$", "EUR": "€"}
    sym = symbols.get(currency, currency + " ")
    try:
        return f"{value:,.2f} {sym}".replace(",", " ")
    except Exception:
        return f"{value} {sym}"
