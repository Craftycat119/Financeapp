import streamlit as st
import pandas as pd
from datetime import datetime, date
import db
import data_sources as ds
from utils import fmt_money

CURRENCIES = ["RUB", "USD", "EUR", "CNY"]


def render():
    """Вкладка «Счета» внутри раздела «Портфель»."""
    st.subheader("🏦 Счета")
    st.caption(
        "Создайте счета (карты, наличные, вклады и т.п.), укажите начальную сумму — "
        "дальше баланс будет автоматически меняться по расходам и доходам, привязанным "
        "к этому счёту, а также по переводам между счетами."
    )
    base_ccy = st.session_state.get("base_currency", "RUB")

    with st.expander("➕ Создать счёт"):
        with st.form("add_account_form", clear_on_submit=True):
            c1, c2 = st.columns(2)
            with c1:
                name = st.text_input("Название счёта", placeholder="Например: Основная карта")
            with c2:
                number = st.text_input("Номер счёта / карты (необязательно)", placeholder="**** 1234")
            c3, c4 = st.columns(2)
            with c3:
                currency = st.selectbox("Валюта счёта", CURRENCIES)
            with c4:
                initial_balance = st.number_input("Начальная сумма на счёте", step=100.0, value=0.0)
            if st.form_submit_button("Создать счёт", use_container_width=True):
                if name.strip():
                    db.add_account(name.strip(), number.strip(), currency, initial_balance)
                    st.success(f"Счёт «{name}» создан")
                    st.rerun()
                else:
                    st.error("Укажите название счёта")

    accounts = db.get_accounts()
    if not accounts:
        st.info("Пока нет ни одного счёта — создайте первый выше 👆")
        return

    # --- Карточки счетов с текущим балансом ---
    st.divider()
    st.subheader("Ваши счета")

    total_in_base = 0.0
    cols = st.columns(min(3, len(accounts))) if len(accounts) > 1 else [st.container()]
    for idx, acc in enumerate(accounts):
        balance = db.get_account_balance(acc["id"], ds.convert)
        total_in_base += ds.convert(balance, acc["currency"], base_ccy)
        col = cols[idx % len(cols)]
        with col:
            st.metric(
                f"{acc['name']}" + (f" ({acc['number']})" if acc["number"] else ""),
                fmt_money(balance, acc["currency"]),
            )
            st.caption(f"Валюта: {acc['currency']} · начальная сумма: {fmt_money(acc['initial_balance'], acc['currency'])}")

    st.divider()
    st.metric(f"Всего по всем счетам ({base_ccy})", fmt_money(total_in_base, base_ccy))

    # --- Перевод между счетами ---
    st.divider()
    st.subheader("↔️ Перевод между счетами")
    if len(accounts) < 2:
        st.info("Для перевода нужно как минимум два счёта")
    else:
        with st.form("transfer_form", clear_on_submit=True):
            acc_names = [a["name"] for a in accounts]
            tc1, tc2 = st.columns(2)
            with tc1:
                from_name = st.selectbox("Со счёта", acc_names, key="transfer_from")
            with tc2:
                to_options = [n for n in acc_names if n != from_name]
                to_name = st.selectbox("На счёт", to_options if to_options else acc_names, key="transfer_to")

            from_acc = next(a for a in accounts if a["name"] == from_name)
            tc3, tc4 = st.columns(2)
            with tc3:
                amount = st.number_input("Сумма перевода", min_value=0.0, step=100.0)
            with tc4:
                transfer_currency = st.selectbox(
                    "Валюта суммы перевода", CURRENCIES,
                    index=CURRENCIES.index(from_acc["currency"]) if from_acc["currency"] in CURRENCIES else 0,
                    key="transfer_currency",
                )
            st.caption(
                "По умолчанию выбрана валюта счёта-отправителя, но можно указать и другую — "
                "например, если по факту передавались наличные в другой валюте. Суммы на "
                "счетах в другой валюте пересчитываются по текущему курсу автоматически."
            )
            tc5, tc6 = st.columns(2)
            with tc5:
                d = st.date_input("Дата", value=date.today(), key="transfer_date")
            with tc6:
                t = st.time_input("Время", value=datetime.now().time().replace(microsecond=0), key="transfer_time")
            comment = st.text_input("Комментарий (необязательно)", key="transfer_comment")

            if st.form_submit_button("Выполнить перевод", use_container_width=True):
                if from_name == to_name:
                    st.error("Счёт отправителя и получателя должны отличаться")
                elif amount <= 0:
                    st.error("Сумма должна быть больше нуля")
                else:
                    to_acc = next(a for a in accounts if a["name"] == to_name)
                    dt_str = datetime.combine(d, t).strftime("%Y-%m-%d %H:%M:%S")
                    db.add_transfer(from_acc["id"], to_acc["id"], amount, transfer_currency, dt_str, comment)
                    st.success(f"Переведено {fmt_money(amount, transfer_currency)} с «{from_name}» на «{to_name}»")
                    st.rerun()

    # --- История переводов ---
    transfers = db.get_transfers()
    if transfers:
        st.subheader("История переводов")
        tdf = pd.DataFrame([dict(t) for t in transfers])
        tdf_display = tdf[["date", "from_account_name", "to_account_name", "amount", "currency", "comment"]].rename(
            columns={"date": "Дата", "from_account_name": "Со счёта", "to_account_name": "На счёт",
                     "amount": "Сумма", "currency": "Валюта", "comment": "Комментарий"}
        )
        st.dataframe(tdf_display, use_container_width=True, hide_index=True)

        with st.expander("🗑️ Удалить перевод"):
            options = {f"#{t['id']} — {t['date']} — {t['from_account_name']} → {t['to_account_name']} — {t['amount']} {t['currency']}": t["id"] for t in transfers}
            to_delete = st.selectbox("Выберите перевод", ["—"] + list(options.keys()), key="del_transfer_select")
            if to_delete != "—" and st.button("Удалить перевод"):
                db.delete_transfer(options[to_delete])
                st.success("Перевод удалён (баланс пересчитается автоматически)")
                st.rerun()

    # --- Редактирование / удаление счёта ---
    st.divider()
    with st.expander("✏️ Редактировать / удалить счёт"):
        acc_names2 = [a["name"] for a in accounts]
        sel_name = st.selectbox("Счёт", acc_names2, key="edit_account_select")
        acc_obj = next(a for a in accounts if a["name"] == sel_name)

        ec1, ec2 = st.columns(2)
        with ec1:
            new_name = st.text_input("Название", value=acc_obj["name"], key="edit_acc_name")
        with ec2:
            new_number = st.text_input("Номер счёта", value=acc_obj["number"] or "", key="edit_acc_number")
        ec3, ec4 = st.columns(2)
        with ec3:
            new_currency = st.selectbox("Валюта", CURRENCIES,
                                         index=CURRENCIES.index(acc_obj["currency"]) if acc_obj["currency"] in CURRENCIES else 0,
                                         key="edit_acc_currency")
        with ec4:
            new_initial = st.number_input("Начальная сумма", value=float(acc_obj["initial_balance"]), step=100.0, key="edit_acc_initial")

        col_a, col_b = st.columns(2)
        if col_a.button("Сохранить изменения", key="save_account_btn"):
            db.update_account(acc_obj["id"], new_name.strip(), new_number.strip(), new_currency, new_initial)
            st.success("Счёт обновлён")
            st.rerun()
        if col_b.button("Удалить счёт", type="secondary", key="delete_account_btn"):
            db.delete_account(acc_obj["id"])
            st.warning("Счёт удалён. Связанные траты/доходы сохранены, но потеряли привязку к счёту.")
            st.rerun()

    # --- История операций по выбранному счёту (или по всем сразу) ---
    st.divider()
    with st.expander("📜 История операций по счёту"):
        sel_hist_name = st.selectbox("Счёт", ["Все счета"] + acc_names2, key="hist_account_select")

        target_accounts = accounts if sel_hist_name == "Все счета" else [next(a for a in accounts if a["name"] == sel_hist_name)]

        combined = []
        for acc in target_accounts:
            movements = db.get_account_movements(acc["id"])
            for e in movements["expenses"]:
                combined.append({"Дата": e["date"], "Счёт": acc["name"], "Тип": "Расход",
                                  "Описание": e["label"] or e["category_name"],
                                  "Сумма": -e["amount"], "Валюта": e["currency"]})
            for i in movements["incomes"]:
                combined.append({"Дата": i["date"], "Счёт": acc["name"], "Тип": "Доход",
                                  "Описание": i["label"],
                                  "Сумма": i["amount"], "Валюта": i["currency"]})
            for t in movements["transfers_out"]:
                combined.append({"Дата": t["date"], "Счёт": acc["name"], "Тип": "Перевод (исходящий)",
                                  "Описание": "", "Сумма": -t["amount"], "Валюта": t["currency"]})
            for t in movements["transfers_in"]:
                combined.append({"Дата": t["date"], "Счёт": acc["name"], "Тип": "Перевод (входящий)",
                                  "Описание": "", "Сумма": t["amount"], "Валюта": t["currency"]})

        if combined:
            hist_df = pd.DataFrame(combined).sort_values("Дата", ascending=False)
            if sel_hist_name != "Все счета":
                hist_df = hist_df.drop(columns=["Счёт"])
            st.dataframe(hist_df, use_container_width=True, hide_index=True)
        else:
            st.info("По этому счёту пока нет операций")
