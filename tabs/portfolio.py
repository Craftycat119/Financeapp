import streamlit as st
import pandas as pd
import plotly.express as px
import io
from datetime import date
import db
import data_sources as ds
from utils import fmt_money, fig_to_png_bytes
from tabs import accounts as accounts_tab

try:
    from streamlit_autorefresh import st_autorefresh
    _HAS_AUTOREFRESH = True
except ImportError:
    _HAS_AUTOREFRESH = False


def render():
    st.header("💼 Портфель")

    sub_tab = st.radio("Раздел", ["Котировки", "Мой портфель", "Курсы валют", "Ценные металлы", "Счета"], horizontal=True)

    if sub_tab == "Котировки":
        _render_quotes()
    elif sub_tab == "Мой портфель":
        _render_my_portfolio()
    elif sub_tab == "Курсы валют":
        _render_currency_rates()
    elif sub_tab == "Ценные металлы":
        _render_metals()
    else:
        accounts_tab.render()


def _ticker_selector(kind, exchange, key_prefix):
    """Выпадающий список тикеров со встроенным поиском (клик + начать печатать) + ручной ввод."""
    if kind == "metal":
        options = ds.METALS_BY_SOURCE.get(exchange, ds.METALS)
        return st.selectbox("Металл", options, key=f"{key_prefix}_select")

    if kind == "currency":
        names = {"USD": "Доллар США", "EUR": "Евро", "CNY": "Юань"}
        options = ds.WATCHED_CURRENCIES
        return st.selectbox("Валюта", options, format_func=lambda c: f"{c} — {names.get(c, c)}",
                             key=f"{key_prefix}_select")

    if kind == "crypto":
        options = ds.CRYPTO_TICKERS
        labels = {t: t for t in options}
    else:
        pairs = ds.STOCK_TICKERS.get(exchange, [])
        options = [t for t, _ in pairs]
        labels = {t: f"{t} — {name}" for t, name in pairs}

    manual = st.checkbox("Ввести тикер вручную", key=f"{key_prefix}_manual")
    if manual or not options:
        return st.text_input("Тикер", value=(options[0] if options else ""), key=f"{key_prefix}_manual_input").upper().strip()

    choice = st.selectbox(
        "Тикер (нажмите и начните печатать для поиска)",
        options, format_func=lambda t: labels.get(t, t), key=f"{key_prefix}_select"
    )
    return choice


def _timeframe_buttons(key_prefix, default="День"):
    """Кнопки выбора периода графика вместо ползунка."""
    state_key = f"{key_prefix}_timeframe_value"
    if state_key not in st.session_state:
        st.session_state[state_key] = default

    cols = st.columns(len(ds.CHART_TIMEFRAMES))
    for i, tf in enumerate(ds.CHART_TIMEFRAMES):
        is_active = st.session_state[state_key] == tf
        if cols[i].button(tf, key=f"{key_prefix}_tf_{tf}", use_container_width=True,
                           type="primary" if is_active else "secondary"):
            st.session_state[state_key] = tf

    return st.session_state[state_key]


def _render_quotes():
    st.subheader("Котировки в реальном времени")

    if _HAS_AUTOREFRESH:
        st_autorefresh(interval=15_000, key="quotes_autorefresh")
    else:
        st.caption("⏱️ Автообновление недоступно — установите пакет `streamlit-autorefresh` "
                   "(добавлен в requirements.txt) для обновления цен каждые 15 секунд.")

    asset_kind = st.radio("Тип актива", ["Крипто", "Акции"], horizontal=True, key="quotes_kind")

    if asset_kind == "Крипто":
        exchange = st.selectbox("Биржа", ds.CRYPTO_EXCHANGES)
        ticker = _ticker_selector("crypto", exchange, "quotes_crypto")

        if ticker:
            with st.spinner("Получаем цену..."):
                price = ds.get_crypto_price(exchange, ticker)
            if price is not None:
                st.metric(f"{ticker}/USDT на {exchange}", f"${price:,.2f}")
            else:
                st.error("Не удалось получить цену. Проверьте тикер или попробуйте другую биржу.")

            st.markdown("**Период графика:**")
            timeframe = _timeframe_buttons("crypto", default="День")
            hist = ds.get_crypto_history(exchange, ticker, timeframe_label=timeframe)
            if not hist.empty:
                fig = px.line(hist, x="date", y="price", title=f"{ticker}/USDT — {exchange} ({timeframe})")
                st.plotly_chart(fig, use_container_width=True)
            else:
                st.info("График недоступен для этой пары/биржи/периода")

    else:
        exchange = st.selectbox("Биржа / источник", ds.STOCK_EXCHANGES)
        ticker = _ticker_selector("stock", exchange, "quotes_stock")

        if ticker:
            with st.spinner("Получаем цену..."):
                price = ds.get_stock_price(exchange, ticker)
            if price is not None:
                ccy = "₽" if exchange.startswith("MOEX") else "$"
                st.metric(f"{ticker} на {exchange}", f"{price:,.2f} {ccy}")
            else:
                st.error("Не удалось получить цену. Проверьте тикер (для Yahoo Finance — c суффиксом биржи, например SAP.DE; для MOEX — точный тикер, например SBER).")

            st.markdown("**Период графика:**")
            timeframe = _timeframe_buttons("stock", default="Неделя")
            hist = ds.get_stock_history(exchange, ticker, timeframe_label=timeframe)
            if not hist.empty:
                fig = px.line(hist, x="date", y="price", title=f"{ticker} — {exchange} ({timeframe})")
                st.plotly_chart(fig, use_container_width=True)
            else:
                st.info("График недоступен для этого тикера/периода (вне торговой сессии данные могут отсутствовать)")


def _render_currency_rates():
    st.subheader("💱 Курсы валют")
    st.caption("Курс доллара, евро и юаня к рублю из выбранного источника.")

    source = st.selectbox("Источник курсов", ds.CURRENCY_RATE_SOURCES)

    if _HAS_AUTOREFRESH:
        st_autorefresh(interval=15_000, key="rates_autorefresh")

    if st.button("🔄 Обновить курсы") or True:
        with st.spinner("Получаем курсы..."):
            rates = ds.get_rates_from_source(source)

    if not rates:
        st.error("Не удалось получить курсы из выбранного источника. Попробуйте другой источник.")
        return

    cols = st.columns(len(ds.WATCHED_CURRENCIES))
    names = {"USD": "Доллар США", "EUR": "Евро", "CNY": "Юань"}
    for i, code in enumerate(ds.WATCHED_CURRENCIES):
        with cols[i]:
            if code in rates:
                st.metric(f"{names[code]} ({code}/RUB)", f"{rates[code]:,.2f} ₽")
            else:
                st.metric(f"{names[code]} ({code}/RUB)", "н/д")

    st.caption(f"Источник: {source}. Обновляется автоматически каждые 15 секунд." if _HAS_AUTOREFRESH else f"Источник: {source}")


def _render_metals():
    st.subheader("🥇 Ценные металлы")
    st.caption(
        "Золото, серебро, платина, алюминий и медь. Источник «MOEX» — рынок драгоценных "
        "металлов Московской биржи, секция CETS (цена за грамм в рублях; золото, серебро, "
        "платина). Алюминий и медь на этом рынке не торгуются — на MOEX они есть только в "
        "виде квартальных фьючерсов на срочном рынке FORTS, а определять актуальный "
        "\"ближний\" контракт без риска взять устаревший тикер приложение не берётся, "
        "поэтому для них используется мировой ориентир ниже. Источник «Мировой рынок» — "
        "эталонные фьючерсы COMEX/NYMEX (в долларах): честно уточним, что настоящие "
        "котировки Лондонской биржи металлов (LME) платные и не отдаются бесплатными "
        "публичными API."
    )

    if _HAS_AUTOREFRESH:
        st_autorefresh(interval=15_000, key="metals_autorefresh")

    source = st.selectbox("Источник", ds.METAL_SOURCES, key="metal_source")

    available_metals = ds.METALS_BY_SOURCE.get(source, ds.METALS)
    if source == "MOEX (Россия)":
        st.caption("На MOEX доступны только: " + ", ".join(available_metals) + " (алюминий и медь на MOEX не торгуются).")

    metal = st.selectbox("Металл", available_metals, key="metal_choice")

    with st.spinner("Получаем цену..."):
        price = ds.get_metal_price(source, metal)

    unit = ds.METAL_UNITS.get(source, "")
    if price is not None:
        st.metric(f"{metal} — {source}", f"{price:,.2f}")
        st.caption(f"Единица измерения: {unit}")
    else:
        st.error("Не удалось получить цену. Попробуйте другой источник или повторите чуть позже.")

    st.markdown("**Период графика:**")
    timeframe = _timeframe_buttons("metal", default="День")
    hist = ds.get_metal_history(source, metal, timeframe_label=timeframe)
    if not hist.empty:
        fig = px.line(hist, x="date", y="price", title=f"{metal} — {source} ({timeframe})")
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("График недоступен для этого металла/источника/периода")

    # Сводная таблица по всем металлам источника — для быстрого сравнения
    st.divider()
    st.subheader("Сводка по всем металлам")
    summary_rows = []
    with st.spinner("Собираем сводку..."):
        for m in available_metals:
            p = ds.get_metal_price(source, m)
            summary_rows.append({"Металл": m, "Цена": f"{p:,.2f}" if p is not None else "н/д", "Единица": unit})
    st.dataframe(pd.DataFrame(summary_rows), use_container_width=True, hide_index=True)


def _render_my_portfolio():
    st.subheader("Мой портфель")
    base_ccy = st.session_state.get("base_currency", "RUB")

    if _HAS_AUTOREFRESH:
        st_autorefresh(interval=15_000, key="portfolio_autorefresh")

    with st.expander("➕ Добавить актив в портфель"):
        a_type = st.radio(
            "Тип", ["crypto", "stock", "metal", "currency"],
            format_func=lambda x: {"crypto": "Крипто", "stock": "Акция",
                                    "metal": "Ценный металл", "currency": "Валюта"}[x],
            horizontal=True, key="add_asset_type",
        )
        if a_type == "crypto":
            exchange = st.selectbox("Биржа", ds.CRYPTO_EXCHANGES, key="asset_crypto_exchange")
        elif a_type == "stock":
            exchange = st.selectbox("Биржа / источник", ds.STOCK_EXCHANGES, key="asset_stock_exchange")
        elif a_type == "metal":
            exchange = st.selectbox("Источник цены", ds.METAL_SOURCES, key="asset_metal_source")
        else:  # currency
            exchange = st.selectbox("Источник курса", ds.CURRENCY_RATE_SOURCES, key="asset_currency_source")

        ticker = _ticker_selector(a_type, exchange, "add_asset")
        if a_type == "currency":
            st.caption("Актив «Валюта» хранит запись вида «столько-то USD/EUR/CNY», а не банковский счёт — "
                       "для учёта реальных счетов используйте вкладку «Счета».")

        with st.form("add_asset_form", clear_on_submit=True):
            c1, c2 = st.columns(2)
            with c1:
                quantity = st.number_input("Количество", min_value=0.0, step=0.0001, format="%.4f")
            with c2:
                buy_price = st.number_input("Цена покупки (за единицу)", min_value=0.0, step=0.01)

            currency = st.selectbox("Валюта покупки", ["USD", "RUB", "EUR"])
            display_name = st.text_input("Название (необязательно)", value=ticker)

            if st.form_submit_button("Добавить в портфель"):
                if ticker and quantity > 0:
                    db.add_asset(a_type, exchange, ticker, display_name or ticker, quantity, buy_price, currency)
                    st.success("Актив добавлен")
                    st.rerun()
                else:
                    st.error("Укажите тикер и количество больше нуля")

    assets = db.get_assets()
    if not assets:
        st.info("В портфеле пока нет активов — добавьте первый выше 👆")
        return

    st.divider()
    st.caption("Цены обновляются автоматически каждые 15 секунд." if _HAS_AUTOREFRESH else "")

    rows = []
    export_rows = []
    total_value_usd = 0.0
    total_cost_usd = 0.0

    with st.spinner("Получаем актуальные цены..."):
        for a in assets:
            if a["asset_type"] == "crypto":
                price = ds.get_crypto_price(a["exchange"], a["ticker"])
                price_ccy = "USD"
            elif a["asset_type"] == "stock":
                price = ds.get_stock_price(a["exchange"], a["ticker"])
                price_ccy = "RUB" if a["exchange"].startswith("MOEX") else "USD"
            elif a["asset_type"] == "metal":
                price = ds.get_metal_price(a["exchange"], a["ticker"])
                price_ccy = "RUB" if a["exchange"].startswith("MOEX") else "USD"
            elif a["asset_type"] == "currency":
                rates = ds.get_rates_from_source(a["exchange"])
                price = rates.get(a["ticker"])
                price_ccy = "RUB"  # источники курсов в этом приложении всегда дают курс к рублю
            else:
                price = None
                price_ccy = "USD"

            if price is None:
                type_labels = {"crypto": "Крипто", "stock": "Акция", "metal": "Металл", "currency": "Валюта"}
                rows.append({
                    "Тип": type_labels.get(a["asset_type"], a["asset_type"]), "Тикер": a["ticker"], "Биржа": a["exchange"],
                    "Кол-во": a["quantity"], "Цена покупки": a["buy_price"], "Текущая цена": "н/д",
                    "Стоимость сейчас": "н/д", "P&L": "н/д", "P&L %": "н/д",
                })
                continue

            current_value = price * a["quantity"]
            buy_price_in_price_ccy = ds.convert(a["buy_price"], a["currency"], price_ccy)
            cost = buy_price_in_price_ccy * a["quantity"]
            pnl = current_value - cost
            pnl_pct = (pnl / cost * 100) if cost else 0

            current_value_usd = ds.convert(current_value, price_ccy, "USD")
            cost_usd = ds.convert(cost, price_ccy, "USD")
            total_value_usd += current_value_usd
            total_cost_usd += cost_usd

            type_labels = {"crypto": "Крипто", "stock": "Акция", "metal": "Металл", "currency": "Валюта"}
            rows.append({
                "Тип": type_labels.get(a["asset_type"], a["asset_type"]),
                "Тикер": a["ticker"], "Биржа": a["exchange"], "Кол-во": a["quantity"],
                "Цена покупки": f"{a['buy_price']:.2f} {a['currency']}",
                "Текущая цена": f"{price:.2f} {price_ccy}",
                "Стоимость сейчас": f"{current_value:.2f} {price_ccy}",
                "P&L": f"{pnl:+.2f} {price_ccy}",
                "P&L %": f"{pnl_pct:+.2f}%",
            })
            export_rows.append({
                "Тип": a["asset_type"], "Тикер": a["ticker"], "Биржа": a["exchange"],
                "Количество": a["quantity"], "Цена покупки": a["buy_price"], "Валюта покупки": a["currency"],
                "Текущая цена": price, "Валюта цены": price_ccy, "Стоимость сейчас": current_value,
                "P&L": pnl, "P&L %": round(pnl_pct, 2),
            })

            for alert in db.get_alerts():
                if alert["asset_id"] == a["id"]:
                    alert_ccy = alert["currency"] if "currency" in alert.keys() else "USD"
                    price_in_alert_ccy = ds.convert(price, price_ccy, alert_ccy)
                    if (alert["direction"] == "above" and price_in_alert_ccy >= alert["target_price"]) or \
                       (alert["direction"] == "below" and price_in_alert_ccy <= alert["target_price"]):
                        st.toast(f"🔔 {a['ticker']}: цена достигла {alert['target_price']} {alert_ccy}!", icon="🔔")
                        db.mark_alert_triggered(alert["id"])

    df = pd.DataFrame(rows)
    st.dataframe(df, use_container_width=True, hide_index=True)

    total_value_base = ds.convert(total_value_usd, "USD", base_ccy)
    total_cost_base = ds.convert(total_cost_usd, "USD", base_ccy)
    total_pnl_base = total_value_base - total_cost_base

    c1, c2, c3 = st.columns(3)
    c1.metric("Стоимость портфеля", fmt_money(total_value_base, base_ccy))
    c2.metric("Вложено", fmt_money(total_cost_base, base_ccy))
    c3.metric("Прибыль/убыток", fmt_money(total_pnl_base, base_ccy),
              delta=f"{(total_pnl_base/total_cost_base*100) if total_cost_base else 0:+.2f}%")

    if total_value_base > 0:
        db.add_snapshot(total_value_base, base_ccy)

    st.subheader("Изменение стоимости портфеля во времени")
    fig_snap = None
    snaps = db.get_snapshots()
    if len(snaps) >= 2:
        snap_df = pd.DataFrame([dict(s) for s in snaps])
        fig_snap = px.line(snap_df, x="ts", y="total_value", title="Стоимость портфеля",
                            labels={"ts": "Время", "total_value": f"Стоимость ({base_ccy})"})
        st.plotly_chart(fig_snap, use_container_width=True)
    else:
        st.info("Откройте портфель ещё раз позже — история появится по мере накопления снимков")

    # --- Ценовые алерты (с выбором валюты) ---
    with st.expander("🔔 Уведомления по целевой цене"):
        asset_options = {f"{a['ticker']} ({a['exchange']})": a["id"] for a in assets}
        sel = st.selectbox("Актив", list(asset_options.keys()), key="alert_asset")
        ac1, ac2, ac3 = st.columns(3)
        with ac1:
            target = st.number_input("Целевая цена", min_value=0.0, step=0.01, key="alert_target")
        with ac2:
            alert_currency = st.selectbox("Валюта цены", ["USD", "RUB", "EUR"], key="alert_currency")
        with ac3:
            direction = st.selectbox("Условие", ["above", "below"],
                                      format_func=lambda x: "Выше или равно" if x == "above" else "Ниже или равно",
                                      key="alert_dir")
        if st.button("Создать уведомление"):
            db.add_alert(asset_options[sel], target, direction, alert_currency)
            st.success("Уведомление создано — оно сработает при следующем открытии портфеля")
            st.rerun()

        active_alerts = db.get_alerts()
        if active_alerts:
            st.write("Активные уведомления:")
            for al in active_alerts:
                cols = st.columns([4, 1])
                al_ccy = al["currency"] if "currency" in al.keys() else "USD"
                cols[0].write(f"{al['ticker']}: {'≥' if al['direction']=='above' else '≤'} {al['target_price']} {al_ccy}")
                if cols[1].button("✕", key=f"del_alert_{al['id']}"):
                    db.delete_alert(al["id"])
                    st.rerun()

    # --- Удаление / редактирование активов ---
    with st.expander("✏️ Редактировать / удалить актив"):
        asset_options2 = {f"{a['ticker']} ({a['exchange']}) — {a['quantity']}": a for a in assets}
        sel2 = st.selectbox("Актив", list(asset_options2.keys()), key="edit_asset")
        asset_obj = asset_options2[sel2]
        ec1, ec2 = st.columns(2)
        with ec1:
            new_qty = st.number_input("Количество", value=float(asset_obj["quantity"]), step=0.0001, format="%.4f", key="edit_qty")
        with ec2:
            new_buy = st.number_input("Цена покупки", value=float(asset_obj["buy_price"]), step=0.01, key="edit_buy")
        col_a, col_b = st.columns(2)
        if col_a.button("Сохранить изменения"):
            db.update_asset(asset_obj["id"], new_qty, new_buy)
            st.success("Обновлено")
            st.rerun()
        if col_b.button("Удалить актив", type="secondary"):
            db.delete_asset(asset_obj["id"])
            st.warning("Актив удалён")
            st.rerun()

    # --- Экспорт портфеля в Excel (с графиком) ---
    st.divider()
    st.subheader("⬇️ Экспорт портфеля")
    if export_rows and st.button("Сформировать Excel-отчёт по портфелю"):
        from openpyxl.drawing.image import Image as XLImage

        with st.spinner("Формируем файл (обычно несколько секунд)..."):
            buf = io.BytesIO()
            with pd.ExcelWriter(buf, engine="openpyxl") as writer:
                pd.DataFrame(export_rows).to_excel(writer, sheet_name="Портфель", index=False)
                summary = pd.DataFrame({
                    "Показатель": ["Стоимость портфеля", "Вложено", "Прибыль/убыток", "Валюта"],
                    "Значение": [round(total_value_base, 2), round(total_cost_base, 2),
                                 round(total_pnl_base, 2), base_ccy],
                })
                summary.to_excel(writer, sheet_name="Итоги", index=False)

                if fig_snap is not None:
                    ws = writer.book.create_sheet("График")
                    png, err = fig_to_png_bytes(fig_snap)
                    if png:
                        img_buf = io.BytesIO(png)
                        ws.add_image(XLImage(img_buf), "A1")
                    else:
                        ws.cell(row=1, column=1, value=f"Картинка не вставлена: {err}")

        st.session_state["_portfolio_excel_bytes"] = buf.getvalue()

    if st.session_state.get("_portfolio_excel_bytes"):
        st.download_button(
            "Скачать отчёт по портфелю", st.session_state["_portfolio_excel_bytes"],
            file_name=f"portfolio_report_{date.today().strftime('%Y%m%d')}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
