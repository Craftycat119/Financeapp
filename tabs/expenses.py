import streamlit as st
import pandas as pd
import plotly.express as px
from datetime import datetime, date
import db
import data_sources as ds
import suggestions
from utils import fmt_money, parse_dates, fig_to_png_bytes

CURRENCIES = ["RUB", "USD", "EUR"]


def render():
    st.header("💸 Расходы")

    base_ccy = st.session_state.get("base_currency", "RUB")

    # --- Готовые категории (как шаблоны в популярных приложениях учёта финансов) ---
    existing_names = {c["name"] for c in db.get_expense_categories()}
    with st.expander("💡 Готовые категории — добавить в один клик", expanded=not existing_names):
        st.caption("Нажмите на категорию, чтобы сразу добавить её себе. Уже добавленные отмечены ✓.")
        cols = st.columns(4)
        for i, (icon, name) in enumerate(suggestions.SUGGESTED_EXPENSE_CATEGORIES):
            already = name in existing_names
            label = f"{icon} {name} ✓" if already else f"{icon} {name}"
            if cols[i % 4].button(label, key=f"sugg_exp_cat_{name}", disabled=already, use_container_width=True):
                db.add_expense_category(name)
                st.success(f"Категория «{name}» добавлена")
                st.rerun()

    # --- Управление категориями ---
    with st.expander("➕ Добавить свою категорию / удалить категорию"):
        col1, col2 = st.columns([3, 1])
        with col1:
            new_cat = st.text_input("Название новой категории", key="new_expense_cat")
        with col2:
            st.write("")
            st.write("")
            if st.button("Добавить категорию", key="add_cat_btn") and new_cat.strip():
                db.add_expense_category(new_cat.strip())
                st.success(f"Категория «{new_cat}» добавлена")
                st.rerun()

        cats = db.get_expense_categories()
        if cats:
            del_choice = st.selectbox(
                "Удалить категорию", ["—"] + [c["name"] for c in cats], key="del_cat_choice"
            )
            if del_choice != "—" and st.button("Удалить выбранную категорию"):
                cat_id = next(c["id"] for c in cats if c["name"] == del_choice)
                db.delete_expense_category(cat_id)
                st.warning(f"Категория «{del_choice}» удалена вместе с тратами внутри")
                st.rerun()

    cats = db.get_expense_categories()
    if not cats:
        st.info("Сначала добавьте хотя бы одну категорию расходов выше 👆")
        return

    # --- Лимиты по категориям (выбор категории + своя валюта лимита) ---
    with st.expander("🎯 Лимит по категории (в месяц)"):
        limit_cat_name = st.selectbox("Категория", [c["name"] for c in cats], key="limit_cat_select")
        limit_cat = next(c for c in cats if c["name"] == limit_cat_name)
        lc1, lc2 = st.columns(2)
        with lc1:
            new_limit = st.number_input(
                f"Лимит для «{limit_cat_name}»", min_value=0.0,
                value=float(limit_cat["month_limit"] or 0), step=100.0, key=f"limit_{limit_cat['id']}"
            )
        with lc2:
            current_limit_ccy = limit_cat["limit_currency"] if "limit_currency" in limit_cat.keys() else "RUB"
            new_limit_ccy = st.selectbox("Валюта лимита", CURRENCIES,
                                          index=CURRENCIES.index(current_limit_ccy) if current_limit_ccy in CURRENCIES else 0,
                                          key=f"limit_ccy_{limit_cat['id']}")
        if st.button("Сохранить лимит"):
            db.set_category_limit(limit_cat["id"], new_limit, new_limit_ccy)
            st.success("Лимит сохранён")
            st.rerun()

    st.divider()

    # --- Быстрые подсказки мест по категории (аналог "быстрых шаблонов" в приложениях учёта) ---
    cats_with_suggestions = [c["name"] for c in cats if c["name"] in suggestions.SUGGESTED_PLACES]
    if cats_with_suggestions:
        with st.expander("⚡ Быстрые места по категории — заполнить поле «Место» в один клик"):
            quick_cat = st.selectbox("Категория", cats_with_suggestions, key="quick_place_cat")
            places = suggestions.SUGGESTED_PLACES.get(quick_cat, [])
            pc_cols = st.columns(4)
            for i, place_name in enumerate(places):
                if pc_cols[i % 4].button(place_name, key=f"quick_place_{quick_cat}_{place_name}", use_container_width=True):
                    st.session_state["expense_cat_select"] = quick_cat
                    st.session_state["expense_place_input"] = place_name
                    st.success(f"Подставлено: «{place_name}» ({quick_cat}) — проверьте форму ниже")
                    st.rerun()

    # --- Добавление траты ---
    st.subheader("Добавить трату")
    accounts = db.get_accounts()
    account_options = ["Без счёта"] + [a["name"] for a in accounts]
    with st.form("add_expense_form", clear_on_submit=True):
        c1, c2, c3 = st.columns(3)
        with c1:
            cat_name = st.selectbox("Категория", [c["name"] for c in cats], key="expense_cat_select")
        with c2:
            place = st.text_input("Место (где потрачено)", placeholder="Например: Пятёрочка", key="expense_place_input")
        with c3:
            amount = st.number_input("Сумма", min_value=0.0, step=10.0)

        c4, c5, c6 = st.columns(3)
        with c4:
            currency = st.selectbox("Валюта", CURRENCIES)
        with c5:
            d = st.date_input("Дата", value=date.today())
        with c6:
            t = st.time_input("Время", value=datetime.now().time().replace(microsecond=0))

        acc_choice = st.selectbox("Списать со счёта", account_options)
        comment = st.text_input("Комментарий (необязательно)")
        submitted = st.form_submit_button("Добавить трату", use_container_width=True)

        if submitted:
            if amount <= 0:
                st.error("Сумма должна быть больше нуля")
            else:
                cat_id = next(c["id"] for c in cats if c["name"] == cat_name)
                dt_str = datetime.combine(d, t).strftime("%Y-%m-%d %H:%M:%S")
                acc_id = next((a["id"] for a in accounts if a["name"] == acc_choice), None)
                db.add_expense(cat_id, place, amount, currency, dt_str, comment, account_id=acc_id)
                st.success("Трата добавлена ✅")
                st.rerun()

    st.divider()

    # --- Повторяющийся платёж (с выбором валюты и счёта) ---
    with st.expander("🔁 Настроить повторяющуюся трату (например аренда, подписка)"):
        with st.form("recurring_expense_form", clear_on_submit=True):
            rc1, rc2, rc3 = st.columns(3)
            with rc1:
                r_cat = st.selectbox("Категория", [c["name"] for c in cats], key="rec_cat")
            with rc2:
                r_amount = st.number_input("Сумма", min_value=0.0, step=10.0, key="rec_amount")
            with rc3:
                r_currency = st.selectbox("Валюта", CURRENCIES, key="rec_currency")
            rc4, rc5 = st.columns(2)
            with rc4:
                r_freq = st.selectbox("Периодичность", ["daily", "weekly", "monthly"],
                                       format_func=lambda x: {"daily": "Каждый день", "weekly": "Каждую неделю", "monthly": "Каждый месяц"}[x])
            with rc5:
                r_acc_choice = st.selectbox("Списывать со счёта", account_options, key="rec_account")
            r_label = st.text_input("Место / название платежа", key="rec_label")
            r_start = st.date_input("Дата первого платежа", value=date.today(), key="rec_start")
            if st.form_submit_button("Создать повторяющийся платёж"):
                cat_id = next(c["id"] for c in cats if c["name"] == r_cat)
                r_acc_id = next((a["id"] for a in accounts if a["name"] == r_acc_choice), None)
                db.add_recurring("expense", cat_id, r_label, r_amount, r_currency, r_freq,
                                  r_start.strftime("%Y-%m-%d"), account_id=r_acc_id)
                applied = db.apply_due_recurring()
                st.success("Повторяющийся платёж создан" + (f", применено сразу: {applied}" if applied else ""))
                st.rerun()

    st.divider()

    # --- Список трат: поиск, фильтр, сортировка ---
    st.subheader("История трат")
    fc1, fc2, fc3 = st.columns(3)
    with fc1:
        filter_cat = st.selectbox("Фильтр по категории", ["Все"] + [c["name"] for c in cats])
    with fc2:
        search = st.text_input("Поиск по месту / комментарию")
    with fc3:
        sort_by = st.selectbox("Сортировка", ["Дата (новые → старые)", "Дата (старые → новые)",
                                                "Сумма (больше → меньше)", "Сумма (меньше → больше)",
                                                "По категории"])

    cat_id_filter = None
    if filter_cat != "Все":
        cat_id_filter = next(c["id"] for c in cats if c["name"] == filter_cat)

    rows = db.get_expenses(category_id=cat_id_filter, search=search or None)
    if not rows:
        st.info("Пока нет трат по заданным условиям")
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
    elif sort_by == "По категории":
        df = df.sort_values("category_name")

    df_display = df[["date", "category_name", "place", "amount", "currency", "account_name", "comment"]].rename(
        columns={"date": "Дата", "category_name": "Категория", "place": "Место",
                 "amount": "Сумма", "currency": "Валюта", "account_name": "Счёт", "comment": "Комментарий"}
    )
    df_display["Счёт"] = df_display["Счёт"].fillna("—")
    st.dataframe(df_display, use_container_width=True, hide_index=True)

    total_base = df["amount_base"].sum()
    st.metric(f"Всего по списку ({base_ccy})", fmt_money(total_base, base_ccy))
    st.caption("Суммы в разных валютах автоматически переводятся в основную валюту (см. Настройки) по текущему курсу.")

    # --- Графики ---
    st.subheader("📈 Графики расходов")
    fig_pie, fig_bar = None, None
    gc1, gc2 = st.columns(2)
    with gc1:
        cat_sum = df.groupby("category_name")["amount_base"].sum().reset_index()
        fig_pie = px.pie(cat_sum, names="category_name", values="amount_base", hole=0.4,
                          title="По категориям")
        st.plotly_chart(fig_pie, use_container_width=True)
    with gc2:
        df_time = df.copy()
        df_time["date_only"] = parse_dates(df_time["date"]).dt.date
        by_day = df_time.groupby("date_only")["amount_base"].sum().reset_index()
        fig_bar = px.bar(by_day, x="date_only", y="amount_base", title="По дням",
                          labels={"date_only": "Дата", "amount_base": f"Сумма ({base_ccy})"})
        st.plotly_chart(fig_bar, use_container_width=True)

    # Прогресс по лимитам текущего месяца (лимит сравнивается в его собственной валюте)
    st.subheader("Прогресс по лимитам (текущий месяц)")
    month_start = date.today().replace(day=1).strftime("%Y-%m-%d")
    any_limits = False
    for c in cats:
        if not c["month_limit"]:
            continue
        any_limits = True
        limit_ccy = c["limit_currency"] if "limit_currency" in c.keys() else "RUB"
        month_rows = db.get_expenses(date_from=month_start, category_id=c["id"])
        spent = sum(ds.convert(r["amount"], r["currency"], limit_ccy) for r in month_rows)
        pct = min(spent / c["month_limit"], 1.0) if c["month_limit"] else 0
        st.write(f"**{c['name']}**: {fmt_money(spent, limit_ccy)} из {fmt_money(c['month_limit'], limit_ccy)}")
        st.progress(pct)
        if spent > c["month_limit"]:
            st.error(f"⚠️ Лимит по категории «{c['name']}» превышен!")
    if not any_limits:
        st.caption("Лимиты не заданы. Задать можно в разделе «🎯 Лимит по категории» выше.")

    # --- Экспорт ---
    st.divider()
    ec1, ec2 = st.columns(2)
    with ec1:
        csv = df_display.to_csv(index=False).encode("utf-8-sig")
        st.download_button("⬇️ Экспорт в CSV", csv, "expenses.csv", "text/csv")
    with ec2:
        if st.button("⬇️ Сформировать Excel с графиками", key="exp_excel_btn"):
            import io
            from openpyxl.drawing.image import Image as XLImage

            with st.spinner("Формируем файл (обычно несколько секунд)..."):
                buf = io.BytesIO()
                with pd.ExcelWriter(buf, engine="openpyxl") as writer:
                    df_display.to_excel(writer, sheet_name="Расходы", index=False)
                    ws = writer.book.create_sheet("Графики")
                    row_cursor = 1
                    for fig, title in ((fig_pie, "По категориям"), (fig_bar, "По дням")):
                        png, err = fig_to_png_bytes(fig) if fig is not None else (None, "график не построен")
                        if png:
                            img_buf = io.BytesIO(png)
                            img = XLImage(img_buf)
                            ws.add_image(img, f"A{row_cursor}")
                            row_cursor += 24
                        else:
                            ws.cell(row=row_cursor, column=1, value=f"[{title}] Картинка не вставлена: {err}")
                            row_cursor += 2
            st.session_state["_exp_excel_bytes"] = buf.getvalue()

        if st.session_state.get("_exp_excel_bytes"):
            st.download_button("Скачать Excel-файл", st.session_state["_exp_excel_bytes"],
                                "expenses_with_charts.xlsx",
                                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    # Удаление записи
    with st.expander("🗑️ Удалить трату"):
        options = {f"#{r['id']} — {r['date']} — {r['place']} — {r['amount']} {r['currency']}": r["id"] for r in rows}
        to_delete = st.selectbox("Выберите запись", ["—"] + list(options.keys()))
        if to_delete != "—" and st.button("Удалить запись"):
            db.delete_expense(options[to_delete])
            st.success("Удалено")
            st.rerun()
