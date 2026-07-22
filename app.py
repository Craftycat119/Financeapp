import streamlit as st
import os
import traceback
import logging
from datetime import datetime

import db
import auth
from tabs import expenses, income, statistics, portfolio, settings

st.set_page_config(
    page_title="Личный финансовый помощник",
    page_icon="💰",
    layout="wide",
)

APP_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_PATH = os.path.join(APP_DIR, "app_errors.log")

logging.basicConfig(
    filename=LOG_PATH,
    level=logging.ERROR,
    format="%(asctime)s %(levelname)s: %(message)s",
)

auth.init_accounts_db()

# ---------------------------------------------------------------------------
# Тёмная тема — задаём CSS-переменные, которые использует сам Streamlit,
# плюс точечные правки для выпадающих списков и полей ввода.
# Блоки st.error/st.warning/st.success/st.info НЕ трогаем — у них уже
# достаточный контраст текст/фон в любой теме.
# ---------------------------------------------------------------------------

def apply_theme(theme):
    if theme != "dark":
        return
    st.markdown(
        """
        <style>
        :root {
            --background-color: #0E1117;
            --secondary-background-color: #1E222B;
            --text-color: #FAFAFA;
        }
        [data-testid="stAppViewContainer"], [data-testid="stHeader"], .stApp {
            background-color: #0E1117 !important;
        }
        [data-testid="stSidebar"] {
            background-color: #161A23 !important;
        }
        /* Обычный текст, заголовки, подписи полей */
        [data-testid="stMarkdownContainer"] p,
        [data-testid="stMarkdownContainer"] li,
        [data-testid="stMarkdownContainer"] span,
        [data-testid="stCaptionContainer"],
        label, .stMarkdown, h1, h2, h3, h4, h5, h6,
        [data-testid="stMetricLabel"], [data-testid="stMetricValue"],
        [data-testid="stMetricDelta"] {
            color: #FAFAFA !important;
        }
        /* Поля ввода */
        div[data-baseweb="select"] > div,
        div[data-baseweb="input"] input,
        div[data-baseweb="input"],
        textarea,
        .stNumberInput input, .stDateInput input, .stTimeInput input,
        .stTextInput input {
            background-color: #1E222B !important;
            color: #FAFAFA !important;
        }
        /* Выпадающие списки (портал в body, отдельная стилизация) */
        ul[data-baseweb="menu"], div[data-baseweb="popover"] > div {
            background-color: #1E222B !important;
        }
        ul[data-baseweb="menu"] li, ul[data-baseweb="menu"] li span, ul[data-baseweb="menu"] li div {
            color: #FAFAFA !important;
        }
        /* Раскрывающиеся блоки (expander) */
        [data-testid="stExpander"] {
            background-color: #161A23 !important;
            border-color: #2A2F3A !important;
        }
        [data-testid="stExpander"] summary, [data-testid="stExpander"] summary p,
        [data-testid="stExpander"] summary span {
            color: #FAFAFA !important;
        }
        /* Вкладки */
        [data-testid="stTabs"] button p, [data-testid="stTabs"] button span {
            color: #FAFAFA !important;
        }
        /* Кнопки — таргетим и сам button, и вложенные p/div/span, где Streamlit
           реально рисует текст (иначе цвет текста может остаться от светлой темы) */
        .stButton button, .stDownloadButton button, .stFormSubmitButton button {
            background-color: #262B36 !important;
            color: #FAFAFA !important;
            border-color: #3A3F4B !important;
        }
        .stButton button p, .stButton button div, .stButton button span,
        .stDownloadButton button p, .stFormSubmitButton button p {
            color: #FAFAFA !important;
        }
        /* Отключённые кнопки (например уже добавленные "готовые категории") —
           обычный !important на цвет не помогает, если браузер дополнительно
           снижает контраст через :disabled, поэтому стилизуем отдельно и
           фиксируем непрозрачность */
        .stButton button:disabled, .stButton button:disabled p,
        .stButton button:disabled div, .stButton button:disabled span {
            color: #B8BEC9 !important;
            background-color: #1B1F27 !important;
            opacity: 1 !important;
            -webkit-text-fill-color: #B8BEC9 !important;
        }
        /* Таблицы */
        [data-testid="stDataFrame"] { background-color: #1E222B !important; }
        /* Радио / чекбоксы — подписи */
        [data-testid="stRadio"] label, [data-testid="stCheckbox"] label {
            color: #FAFAFA !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Экран входа / регистрации
# ---------------------------------------------------------------------------

def render_login_screen():
    apply_theme(st.session_state.get("theme", "light"))
    st.title("💰 Личный финансовый помощник")
    st.caption(
        "Войдите или зарегистрируйтесь, чтобы ваши данные сохранялись под вашим аккаунтом. "
        "Данные хранятся локально на этом компьютере (см. пояснение ниже)."
    )

    tab_login, tab_register = st.tabs(["Вход", "Регистрация"])

    with tab_login:
        with st.form("login_form"):
            email = st.text_input("Email")
            password = st.text_input("Пароль", type="password")
            submitted = st.form_submit_button("Войти", use_container_width=True)
            if submitted:
                ok, result = auth.verify_user(email, password)
                if ok:
                    db.set_db_path(result)
                    db.init_db()
                    st.session_state["user_email"] = email.strip().lower()
                    st.session_state["base_currency"] = db.get_setting("base_currency", "RUB")
                    st.session_state["theme"] = db.get_setting("theme", "light")
                    st.rerun()
                else:
                    st.error(result)

    with tab_register:
        with st.form("register_form"):
            r_email = st.text_input("Email", key="reg_email")
            r_password = st.text_input("Пароль (минимум 4 символа)", type="password", key="reg_password")
            r_folder = st.text_input(
                "Папка для хранения данных (необязательно)",
                placeholder="Например: C:\\Users\\Имя\\Dropbox\\finance_data",
                key="reg_folder",
            )
            st.caption(
                "☁️ Если указать папку, синхронизируемую облачным клиентом (Dropbox, Google Drive, "
                "Яндекс.Диск, OneDrive и т.п.), ваши данные будут автоматически синхронизироваться "
                "между устройствами через этот сервис. Если оставить поле пустым, данные будут "
                "храниться в папке приложения на этом компьютере."
            )
            r_submitted = st.form_submit_button("Зарегистрироваться", use_container_width=True)
            if r_submitted:
                ok, result = auth.register_user(r_email, r_password, r_folder or None)
                if ok:
                    db.set_db_path(result)
                    db.init_db()
                    st.session_state["user_email"] = r_email.strip().lower()
                    st.session_state["base_currency"] = "RUB"
                    st.session_state["theme"] = "light"
                    st.success("Аккаунт создан!")
                    st.rerun()
                else:
                    st.error(result)


# ---------------------------------------------------------------------------
# Основное приложение
# ---------------------------------------------------------------------------

def render_main_app():
    apply_theme(st.session_state.get("theme", "light"))

    if "recurring_applied" not in st.session_state:
        applied = db.apply_due_recurring()
        st.session_state["recurring_applied"] = True
        if applied:
            st.toast(f"Добавлено {applied} повторяющихся операций", icon="🔁")

    st.title("💰 Личный финансовый помощник")
    st.caption(f"👤 {st.session_state.get('user_email', '')}")

    tab_labels = ["💸 Расходы", "💰 Доходы", "📊 Статистика", "💼 Портфель", "⚙️ Настройки"]
    tabs = st.tabs(tab_labels)
    modules = [expenses, income, statistics, portfolio, settings]

    for tab, module, label in zip(tabs, modules, tab_labels):
        with tab:
            try:
                module.render()
            except Exception:
                # Пользователь (локально или по сети) видит только общее сообщение.
                # Полный текст ошибки — только в локальном файле app_errors.log.
                logging.error(f"Ошибка во вкладке «{label}»:\n{traceback.format_exc()}")
                st.error(
                    "⚠️ Что-то пошло не так при отображении этого раздела. "
                    "Подробности сохранены в файл app_errors.log рядом с приложением "
                    "(доступен только на этом компьютере)."
                )

    # --- Калькулятор доходности — плавающая кнопка в правом нижнем углу ---
    if "calc_open" not in st.session_state:
        st.session_state["calc_open"] = False

    st.markdown(
        """
        <style>
        div[data-testid="stButton"] button[kind="secondary"]#calc_toggle_btn {
            position: fixed;
            bottom: 24px;
            right: 24px;
            z-index: 9999;
            border-radius: 50%;
            width: 56px;
            height: 56px;
            font-size: 22px;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    calc_placeholder = st.container()
    with calc_placeholder:
        fab_col = st.columns([10, 1])[1]
        with fab_col:
            if st.button("🧮", key="calc_toggle_btn", help="Калькулятор доходности"):
                st.session_state["calc_open"] = not st.session_state["calc_open"]

    if st.session_state["calc_open"]:
        with st.sidebar:
            st.markdown("## 🧮 Калькулятор доходности")
            st.caption("Рассчитайте прибыль от продукта, актива или сделки")

            buy_price = st.number_input("Цена покупки (за единицу)", min_value=0.0, step=0.01, key="calc_buy")
            sell_price = st.number_input("Цена продажи / текущая цена (за единицу)", min_value=0.0, step=0.01, key="calc_sell")
            quantity = st.number_input("Количество", min_value=0.0, value=1.0, step=0.1, key="calc_qty")
            fees_pct = st.number_input("Комиссия, % от суммы сделки", min_value=0.0, value=0.0, step=0.1, key="calc_fees")

            if buy_price > 0 and quantity > 0:
                gross_profit = (sell_price - buy_price) * quantity
                fees_amount = (buy_price + sell_price) * quantity * (fees_pct / 100)
                net_profit = gross_profit - fees_amount
                roi_pct = (net_profit / (buy_price * quantity)) * 100 if buy_price * quantity else 0

                st.divider()
                st.metric("Прибыль (без комиссии)", f"{gross_profit:+,.2f}")
                st.metric("Комиссии", f"{fees_amount:,.2f}")
                st.metric("Чистая прибыль", f"{net_profit:+,.2f}")
                st.metric("Доходность (ROI)", f"{roi_pct:+.2f}%")
            else:
                st.info("Введите цену покупки и количество больше нуля")

            if st.button("Закрыть калькулятор"):
                st.session_state["calc_open"] = False
                st.rerun()


# ---------------------------------------------------------------------------

if "user_email" not in st.session_state:
    render_login_screen()
else:
    render_main_app()
