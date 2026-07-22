import streamlit as st
import os
from datetime import datetime
import db
import auth


def render():
    st.header("⚙️ Настройки")

    # --- Аккаунт ---
    st.subheader("👤 Аккаунт")
    email = st.session_state.get("user_email")
    if email:
        st.write(f"Вы вошли как **{email}**")
        st.caption(f"Файл данных: `{db.DB_PATH}`")
        if st.button("Выйти из аккаунта"):
            for k in ("user_email", "recurring_applied"):
                st.session_state.pop(k, None)
            st.rerun()

        with st.expander("☁️ Переместить данные в другую папку (например облачную)"):
            st.caption(
                "Укажите папку, синхронизируемую облачным клиентом на этом компьютере "
                "(Dropbox, Google Drive, Яндекс.Диск, OneDrive и т.п.) — так файл данных "
                "будет автоматически синхронизироваться между вашими устройствами."
            )
            new_folder = st.text_input("Путь к папке", key="cloud_folder_input")
            if st.button("Переместить данные") and new_folder.strip():
                ok, result = auth.update_storage_folder(email, new_folder.strip())
                if ok:
                    db.set_db_path(result)
                    st.success(f"Данные перемещены в: {result}")
                    st.rerun()
                else:
                    st.error(result)
    else:
        st.caption("Вход не выполнен")

    st.divider()

    # --- Базовая валюта ---
    st.subheader("Основная валюта")
    current = st.session_state.get("base_currency", "RUB")
    new_ccy = st.selectbox("Валюта для статистики и портфеля", ["RUB", "USD", "EUR"],
                            index=["RUB", "USD", "EUR"].index(current))
    if new_ccy != current:
        st.session_state["base_currency"] = new_ccy
        db.set_setting("base_currency", new_ccy)
        st.success(f"Основная валюта изменена на {new_ccy}")
        st.rerun()

    st.divider()

    # --- Тема оформления ---
    st.subheader("🎨 Оформление")
    current_theme = st.session_state.get("theme", db.get_setting("theme", "light"))
    theme_choice = st.radio("Тема", ["light", "dark"], index=0 if current_theme == "light" else 1,
                             format_func=lambda x: "Светлая ☀️" if x == "light" else "Тёмная 🌙",
                             horizontal=True)
    if theme_choice != current_theme:
        st.session_state["theme"] = theme_choice
        db.set_setting("theme", theme_choice)
        st.rerun()

    st.divider()

    # --- Повторяющиеся операции ---
    st.subheader("🔁 Активные повторяющиеся операции")
    recs = db.get_recurring()
    if not recs:
        st.info("Нет активных повторяющихся операций. Добавить их можно во вкладках «Расходы» и «Доходы».")
    else:
        for r in recs:
            cols = st.columns([5, 1])
            kind = "Расход" if r["op_type"] == "expense" else "Доход"
            freq_map = {"daily": "каждый день", "weekly": "каждую неделю", "monthly": "каждый месяц"}
            acc_id = r["account_id"] if "account_id" in r.keys() else None
            acc_obj = db.get_account(acc_id) if acc_id else None
            acc_label = f", счёт: {acc_obj['name']}" if acc_obj else ""
            cols[0].write(
                f"**{kind}** — {r['label'] or '(без названия)'} — {r['amount']} {r['currency']}, "
                f"{freq_map.get(r['frequency'], r['frequency'])}, следующая дата: {r['next_date']}{acc_label}"
            )
            if cols[1].button("Остановить", key=f"stop_rec_{r['id']}"):
                db.deactivate_recurring(r["id"])
                st.rerun()

    if st.button("🔄 Применить все просроченные повторяющиеся операции сейчас"):
        n = db.apply_due_recurring()
        st.success(f"Применено операций: {n}")
        st.rerun()

    st.divider()

    # --- Резервное копирование ---
    st.subheader("💾 Резервное копирование")
    st.caption("Вся ваша база данных (расходы, доходы, портфель) хранится в одном файле")

    col1, col2 = st.columns(2)
    with col1:
        if os.path.exists(db.DB_PATH):
            with open(db.DB_PATH, "rb") as f:
                st.download_button(
                    "⬇️ Скачать резервную копию базы",
                    f.read(),
                    file_name=f"finance_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db",
                    mime="application/octet-stream",
                )
    with col2:
        uploaded = st.file_uploader("Восстановить из резервной копии (.db)", type=["db"])
        if uploaded is not None:
            if st.button("⚠️ Заменить текущую базу загруженным файлом"):
                with open(db.DB_PATH, "wb") as f:
                    f.write(uploaded.getbuffer())
                st.success("База восстановлена. Перезапустите приложение.")

    st.divider()
    st.caption(
        "Совет: папку с файлом данных можно также вручную скопировать в облачное хранилище "
        "для дополнительной сохранности, или указать её выше в разделе «Переместить данные»."
    )
