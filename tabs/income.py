import streamlit as st
import pandas as pd
import plotly.express as px
from datetime import datetime, date
import db
import data_sources as ds
import suggestions
from utils import fmt_money, fig_to_png_bytes

CURRENCIES = ["RUB", "USD", "EUR"]


def render():
    st.header("💰 Доходы")

    base_ccy = st.session_state.get("base_currency", "RUB")

    # --- Готовые разделы дохода (шаблоны для быстрого старта) ---
    existing_sec_names = {s["name"] for s in db.get_income_sections()}
    with st.expander("💡 Готовые разделы дохода — добавить в один клик", expanded=not existing_sec_names):
        st.caption("Нажмите, чтобы сразу создать раздел. Уже добавленные отмечены ✓.")
        cols = st.columns(4)
        for i, (icon, name) in enumerate(suggestions.SUGGESTED_INCOME_SECTIONS):
            already = name in existing_sec_names
            label = f"{icon} {name} ✓" if already else f"{icon} {name}"
            if cols[i % 4].button(label, key=f"sugg_inc_sec_{name}", disabled=already, use_container_width=True):
                db.add_income_section(name)
                new_sec_obj = next(s for s in db.get_income_sections() if s["name"] == name)
                # Сразу создаём подпункт с тем же именем, чтобы разделом можно было
                # воспользоваться сразу, без обязательного отдельного шага
                if not db.get_income_subsections(new_sec_obj["id"]):
                    db.add_income_subsection(new_sec_obj["id"], name)
                st.success(f"Раздел «{name}» создан и готов к использованию")
                st.rerun()

    # --- Управление разделами доходов ---
    with st.expander("➕ Создать свой раздел дохода (например «Работа», «Инвестиции»)"):
        col1, col2 = st.columns([3, 1])
        with col1:
            new_sec = st.text_input("Название раздела", key="new_income_sec")
        with col2:
            st.write("")
            st.write("")
            if st.button("Создать раздел") and new_sec.strip():
                db.add_income_section(new_sec.strip())
                st.success(f"Раздел «{new_sec}» создан")
                st.rerun()

        sections_all = db.get_income_sections()
        if sections_all:
            del_choice = st.selectbox(
                "Удалить раздел", ["—"] + [s["name"] for s in sections_all], key="del_income_sec"
            )
            if del_choice != "—" and st.button("Удалить выбранный раздел"):
                sec_id = next(s["id"] for s in sections_all if s["name"] == del_choice)
                db.delete_income_section(sec_id)
                st.warning(f"Раздел «{del_choice}» удалён")
                st.rerun()

    sections = db.get_income_sections()
    if not sections:
        st.info("Сначала создайте раздел дохода выше 👆 (например «Работа»)")
        return

    st.divider()

    # --- Управление подпунктами внутри выбранного раздела ---
    st.subheader("Подпункты раздела")
    sec_name = st.selectbox("Раздел", [s["name"] for s in sections])
    section = next(s for s in sections if s["name"] == sec_name)

    with st.expander(f"➕ Добавить подпункт в «{sec_name}» (например «Работа 1», «Работа 2»...)"):
        c1, c2 = st.columns([3, 1])
        with c1:
            new_sub = st.text_input("Название подпункта", key="new_sub_name")
        with c2:
            st.write("")
            st.write("")
            if st.button("Добавить подпункт") and new_sub.strip():
                db.add_income_subsection(section["id"], new_sub.strip())
                st.success(f"Подпункт «{new_sub}» добавлен в «{sec_name}»")
                st.rerun()

    subs = db.get_income_subsections(section["id"])
    if not subs:
        st.info(f"В разделе «{sec_name}» пока нет подпунктов — добавьте хотя бы один выше 👆")
        return

    if st.checkbox("🗑️ Удалить подпункт"):
        del_sub = st.selectbox("Выберите подпункт для удаления", [s["name"] for s in subs])
        if st.button("Подтвердить удаление подпункта"):
            sub_id = next(s["id"] for s in subs if s["name"] == del_sub)
            db.delete_income_subsection(sub_id)
            st.warning("Подпункт удалён")
            st.rerun()

    st.divider()

    # --- Добавление дохода ---
    st.subheader("Добавить доход")
    accounts = db.get_accounts()
    account_options = ["Без счёта"] + [a["name"] for a in accounts]
    with st.form("add_income_form", clear_on_submit=True):
        c1, c2, c3 = st.columns(3)
        with c1:
            sub_name = st.selectbox("Подпункт", [s["name"] for s in subs])
        with c2:
            amount = st.number_input("Сумма", min_value=0.0, step=100.0)
        with c3:
            currency = st.selectbox("Валюта", CURRENCIES)

        c4, c5 = st.columns(2)
        with c4:
            d = st.date_input("Дата", value=date.today())
        with c5:
            t = st.time_input("Время", value=datetime.now().time().replace(microsecond=0))

        acc_choice = st.selectbox("Зачислить на счёт", account_options)
        comment = st.text_input("Комментарий (необязательно)")
        submitted = st.form_submit_button("Добавить доход", use_container_width=True)

        if submitted:
            if amount <= 0:
                st.error("Сумма должна быть больше нуля")
            else:
                sub_id = next(s["id"] for s in subs if s["name"] == sub_name)
                dt_str = datetime.combine(d, t).strftime("%Y-%m-%d %H:%M:%S")
                acc_id = next((a["id"] for a in accounts if a["name"] == acc_choice), None)
                db.add_income_entry(sub_id, amount, currency, dt_str, comment, account_id=acc_id)
                st.success("Доход добавлен ✅")
                st.rerun()

    st.divider()

    # --- Повторяющийся доход (с выбором валюты и счёта) ---
    with st.expander("🔁 Настроить регулярный доход (например зарплата)"):
        with st.form("recurring_income_form", clear_on_submit=True):
            rc1, rc2, rc3 = st.columns(3)
            with rc1:
                r_sub = st.selectbox("Подпункт", [s["name"] for s in subs], key="rec_income_sub")
            with rc2:
                r_amount = st.number_input("Сумма", min_value=0.0, step=100.0, key="rec_income_amount")
            with rc3:
                r_currency = st.selectbox("Валюта", CURRENCIES, key="rec_income_currency")
            rc4, rc5 = st.columns(2)
            with rc4:
                r_freq = st.selectbox("Периодичность", ["daily", "weekly", "monthly"],
                                       format_func=lambda x: {"daily": "Каждый день", "weekly": "Каждую неделю", "monthly": "Каждый месяц"}[x],
                                       key="rec_income_freq")
            with rc5:
                r_acc_choice = st.selectbox("Зачислять на счёт", account_options, key="rec_income_account")
            r_start = st.date_input("Дата первой выплаты", value=date.today(), key="rec_income_start")
            r_comment = st.text_input("Комментарий", key="rec_income_comment")
            if st.form_submit_button("Создать регулярный доход"):
                sub_id = next(s["id"] for s in subs if s["name"] == r_sub)
                r_acc_id = next((a["id"] for a in accounts if a["name"] == r_acc_choice), None)
                db.add_recurring("income", sub_id, r_comment, r_amount, r_currency, r_freq,
                                  r_start.strftime("%Y-%m-%d"), account_id=r_acc_id)
                applied = db.apply_due_recurring()
                st.success("Регулярный доход создан" + (f", применено сразу: {applied}" if applied else ""))
                st.rerun()

    st.divider()

    # --- История доходов: фильтр по разделу и по подпунктам (без поиска по подпунктам), сортировка ---
    st.subheader("История доходов")
    all_subs = db.get_income_subsections()  # все подпункты всех разделов, с section_name

    fc1, fc2, fc3, fc4 = st.columns(4)
    with fc1:
        filter_sec = st.selectbox("Фильтр по разделу", ["Все"] + [s["name"] for s in sections], key="filter_income_sec")

    sec_id_filter = None
    if filter_sec != "Все":
        sec_id_filter = next(s["id"] for s in sections if s["name"] == filter_sec)

    subs_for_filter = [s for s in all_subs if not sec_id_filter or s["section_id"] == sec_id_filter]
    with fc2:
        filter_sub_label = st.selectbox(
            "Фильтр по подпункту", ["Все"] + [f"{s['name']} ({s['section_name']})" for s in subs_for_filter],
            key="filter_income_sub"
        )
    with fc3:
        search = st.text_input("Поиск по комментарию", key="income_search")
    with fc4:
        sort_by = st.selectbox("Сортировка", ["Дата (новые → старые)", "Дата (старые → новые)",
                                                "Сумма (больше → меньше)", "Сумма (меньше → больше)",
                                                "По подпунктам"], key="income_sort")

    sub_id_filter = None
    if filter_sub_label != "Все":
        idx = [f"{s['name']} ({s['section_name']})" for s in subs_for_filter].index(filter_sub_label)
        sub_id_filter = subs_for_filter[idx]["id"]

    rows = db.get_income_entries(section_id=sec_id_filter, subsection_id=sub_id_filter, search=search or None)
    if not rows:
        st.info("Пока нет доходов по заданным условиям")
        return

    df = pd.DataFrame([dict(r) for r in rows])
    df["amount_base"] = df.apply(lambda r: ds.convert(r["amount"], r["currency"], base_ccy), axis=1)

    if sort_by == "Дата (новые → старые)":
        df = df.sort_values("date", ascending=False)
    elif sort_by == "Дата (старые → новые)":
        df = df.sort_values("date", ascending=True)
    elif sort_by == "Сумма (больше → меньше)":
        df = df.sort_values("amount_base", ascending=False)
    elif sort_by == "Сумма (меньше → больше)":
        df = df.sort_values("amount_base", ascending=True)
    elif sort_by == "По подпунктам":
        df = df.sort_values("subsection_name")

    df_display = df[["date", "section_name", "subsection_name", "amount", "currency", "account_name", "comment"]].rename(
        columns={"date": "Дата", "section_name": "Раздел", "subsection_name": "Подпункт",
                 "amount": "Сумма", "currency": "Валюта", "account_name": "Счёт", "comment": "Комментарий"}
    )
    df_display["Счёт"] = df_display["Счёт"].fillna("—")
    st.dataframe(df_display, use_container_width=True, hide_index=True)

    total_base = df["amount_base"].sum()
    st.metric(f"Всего по списку ({base_ccy})", fmt_money(total_base, base_ccy))
    st.caption("Суммы в разных валютах автоматически переводятся в основную валюту (см. Настройки) по текущему курсу.")

    # --- Графики: круговая диаграмма по разделам + столбчатая по подпунктам ---
    st.subheader("📈 Графики доходов")
    fig_pie, fig_bar = None, None
    gc1, gc2 = st.columns(2)
    with gc1:
        sec_sum = df.groupby("section_name")["amount_base"].sum().reset_index()
        fig_pie = px.pie(sec_sum, names="section_name", values="amount_base", hole=0.4,
                          title="По разделам")
        st.plotly_chart(fig_pie, use_container_width=True)
    with gc2:
        sub_sum = df.groupby("subsection_name")["amount_base"].sum().reset_index().sort_values(
            "amount_base", ascending=False)
        fig_bar = px.bar(sub_sum, x="subsection_name", y="amount_base", title="По подпунктам",
                          labels={"subsection_name": "Подпункт", "amount_base": f"Сумма ({base_ccy})"})
        st.plotly_chart(fig_bar, use_container_width=True)

    # --- Экспорт ---
    st.divider()
    ec1, ec2 = st.columns(2)
    with ec1:
        csv = df_display.to_csv(index=False).encode("utf-8-sig")
        st.download_button("⬇️ Экспорт в CSV", csv, "income.csv", "text/csv")
    with ec2:
        if st.button("⬇️ Сформировать Excel с графиками", key="inc_excel_btn"):
            import io
            from openpyxl.drawing.image import Image as XLImage

            with st.spinner("Формируем файл (обычно несколько секунд)..."):
                buf = io.BytesIO()
                with pd.ExcelWriter(buf, engine="openpyxl") as writer:
                    df_display.to_excel(writer, sheet_name="Доходы", index=False)
                    ws = writer.book.create_sheet("Графики")
                    row_cursor = 1
                    for fig, title in ((fig_pie, "По разделам"), (fig_bar, "По подпунктам")):
                        png, err = fig_to_png_bytes(fig) if fig is not None else (None, "график не построен")
                        if png:
                            img_buf = io.BytesIO(png)
                            img = XLImage(img_buf)
                            ws.add_image(img, f"A{row_cursor}")
                            row_cursor += 24
                        else:
                            ws.cell(row=row_cursor, column=1, value=f"[{title}] Картинка не вставлена: {err}")
                            row_cursor += 2
            st.session_state["_inc_excel_bytes"] = buf.getvalue()

        if st.session_state.get("_inc_excel_bytes"):
            st.download_button("Скачать Excel-файл", st.session_state["_inc_excel_bytes"],
                                "income_with_charts.xlsx",
                                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    with st.expander("🗑️ Удалить запись дохода"):
        options = {f"#{r['id']} — {r['date']} — {r['subsection_name']} — {r['amount']} {r['currency']}": r["id"] for r in rows}
        to_delete = st.selectbox("Выберите запись", ["—"] + list(options.keys()), key="income_del_select")
        if to_delete != "—" and st.button("Удалить запись", key="income_del_btn"):
            db.delete_income_entry(options[to_delete])
            st.success("Удалено")
            st.rerun()
