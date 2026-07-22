import streamlit as st
import pandas as pd
import plotly.express as px
from datetime import date, timedelta
import io
import db
import data_sources as ds
from utils import period_to_range, bucket_freq_for_period, fmt_money, parse_dates, fig_to_png_bytes


def render():
    st.header("📊 Статистика")

    base_ccy = st.session_state.get("base_currency", "RUB")

    # --- Выбор периода: быстрые кнопки + "три точки" для своего диапазона ---
    st.write("**Период:**")
    quick_periods = ["Час", "12 часов", "День", "Неделя", "Месяц", "Год"]

    if "stats_period" not in st.session_state:
        st.session_state["stats_period"] = "Месяц"

    cols = st.columns(len(quick_periods) + 1)
    for i, p in enumerate(quick_periods):
        if cols[i].button(p, use_container_width=True,
                           type="primary" if st.session_state["stats_period"] == p else "secondary"):
            st.session_state["stats_period"] = p

    with cols[-1]:
        with st.popover("⋮"):
            st.write("Выбрать свой период")
            custom_from = st.date_input("С", value=date.today() - timedelta(days=30), key="custom_from")
            custom_to = st.date_input("По", value=date.today(), key="custom_to")
            if st.button("Применить свой период"):
                st.session_state["stats_period"] = "Свой период..."
                st.session_state["custom_from_val"] = custom_from
                st.session_state["custom_to_val"] = custom_to
                st.rerun()

    period = st.session_state["stats_period"]
    st.caption(f"Выбранный период: **{period}**" + (
        f" ({st.session_state.get('custom_from_val')} — {st.session_state.get('custom_to_val')})"
        if period == "Свой период..." else ""
    ))

    date_from, date_to = period_to_range(
        period,
        st.session_state.get("custom_from_val"),
        st.session_state.get("custom_to_val"),
    )

    st.divider()

    expenses = db.get_expenses(date_from=date_from, date_to=date_to)
    incomes = db.get_income_entries(date_from=date_from, date_to=date_to)

    exp_df = pd.DataFrame([dict(r) for r in expenses])
    inc_df = pd.DataFrame([dict(r) for r in incomes])

    if not exp_df.empty:
        exp_df["amount_base"] = exp_df.apply(lambda r: ds.convert(r["amount"], r["currency"], base_ccy), axis=1)
    if not inc_df.empty:
        inc_df["amount_base"] = inc_df.apply(lambda r: ds.convert(r["amount"], r["currency"], base_ccy), axis=1)

    total_expenses = exp_df["amount_base"].sum() if not exp_df.empty else 0.0
    total_incomes = inc_df["amount_base"].sum() if not inc_df.empty else 0.0
    balance = total_incomes - total_expenses

    c1, c2, c3 = st.columns(3)
    c1.metric("Доходы", fmt_money(total_incomes, base_ccy))
    c2.metric("Расходы", fmt_money(total_expenses, base_ccy))
    c3.metric("Баланс", fmt_money(balance, base_ccy), delta=fmt_money(balance, base_ccy))

    if exp_df.empty and inc_df.empty:
        st.info("Нет данных за выбранный период")
        return

    st.divider()

    # --- Динамика по времени ---
    st.subheader("Динамика доходов и расходов")
    fig_line = None
    frames = []
    if not exp_df.empty:
        e = exp_df.copy()
        e["date"] = parse_dates(e["date"])
        e["type"] = "Расходы"
        frames.append(e[["date", "amount_base", "type"]])
    if not inc_df.empty:
        i = inc_df.copy()
        i["date"] = parse_dates(i["date"])
        i["type"] = "Доходы"
        frames.append(i[["date", "amount_base", "type"]])

    combined = pd.concat(frames) if frames else pd.DataFrame(columns=["date", "amount_base", "type"])
    if not combined.empty:
        freq = bucket_freq_for_period(period)
        combined["bucket"] = combined["date"].dt.to_period(freq).dt.to_timestamp()
        grouped = combined.groupby(["bucket", "type"])["amount_base"].sum().reset_index()
        fig_line = px.line(grouped, x="bucket", y="amount_base", color="type", markers=True,
                            labels={"bucket": "Дата", "amount_base": f"Сумма ({base_ccy})", "type": ""})
        st.plotly_chart(fig_line, use_container_width=True)

    # --- Расходы по категориям ---
    fig_exp_pie = None
    if not exp_df.empty:
        st.subheader("Расходы по категориям")
        cat_sum = exp_df.groupby("category_name")["amount_base"].sum().reset_index()
        fig_exp_pie = px.pie(cat_sum, names="category_name", values="amount_base", hole=0.4)
        st.plotly_chart(fig_exp_pie, use_container_width=True)

    # --- Доходы по разделам ---
    fig_inc_pie = None
    if not inc_df.empty:
        st.subheader("Доходы по разделам")
        sec_sum = inc_df.groupby("section_name")["amount_base"].sum().reset_index()
        fig_inc_pie = px.pie(sec_sum, names="section_name", values="amount_base", hole=0.4)
        st.plotly_chart(fig_inc_pie, use_container_width=True)

    # --- Экспорт общей статистики в Excel (данные + графики) ---
    st.divider()
    st.subheader("⬇️ Экспорт общей статистики")
    if st.button("Сформировать Excel-отчёт (доходы, расходы, итоги, графики)"):
        from openpyxl.drawing.image import Image as XLImage

        with st.spinner("Формируем файл (обычно несколько секунд)..."):
            buf = io.BytesIO()
            with pd.ExcelWriter(buf, engine="openpyxl") as writer:
                summary = pd.DataFrame({
                    "Показатель": ["Период", "Доходы", "Расходы", "Баланс", "Валюта"],
                    "Значение": [period, round(total_incomes, 2), round(total_expenses, 2),
                                 round(balance, 2), base_ccy],
                })
                summary.to_excel(writer, sheet_name="Итоги", index=False)

                if not exp_df.empty:
                    exp_out = exp_df[["date", "category_name", "place", "amount", "currency", "amount_base", "comment"]].rename(
                        columns={"date": "Дата", "category_name": "Категория", "place": "Место",
                                 "amount": "Сумма", "currency": "Валюта",
                                 "amount_base": f"Сумма ({base_ccy})", "comment": "Комментарий"})
                    exp_out.to_excel(writer, sheet_name="Расходы", index=False)

                if not inc_df.empty:
                    inc_out = inc_df[["date", "section_name", "subsection_name", "amount", "currency", "amount_base", "comment"]].rename(
                        columns={"date": "Дата", "section_name": "Раздел", "subsection_name": "Подпункт",
                                 "amount": "Сумма", "currency": "Валюта",
                                 "amount_base": f"Сумма ({base_ccy})", "comment": "Комментарий"})
                    inc_out.to_excel(writer, sheet_name="Доходы", index=False)

                ws = writer.book.create_sheet("Графики")
                row_cursor = 1
                for fig, title in ((fig_line, "Динамика"), (fig_exp_pie, "Расходы по категориям"),
                                    (fig_inc_pie, "Доходы по разделам")):
                    if fig is None:
                        continue
                    png, err = fig_to_png_bytes(fig)
                    if png:
                        img_buf = io.BytesIO(png)
                        img = XLImage(img_buf)
                        ws.add_image(img, f"A{row_cursor}")
                        row_cursor += 24
                    else:
                        ws.cell(row=row_cursor, column=1, value=f"[{title}] Картинка не вставлена: {err}")
                        row_cursor += 2

        st.session_state["_stats_excel_bytes"] = buf.getvalue()

    if st.session_state.get("_stats_excel_bytes"):
        st.download_button(
            "Скачать отчёт Excel", st.session_state["_stats_excel_bytes"],
            file_name=f"finance_report_{date.today().strftime('%Y%m%d')}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
