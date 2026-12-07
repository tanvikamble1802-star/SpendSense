
import sqlite3
from pathlib import Path
from datetime import date, timedelta

import pandas as pd
import plotly.express as px
import streamlit as st

# -------------------- PAGE SETUP --------------------

st.set_page_config(
    page_title="SpendSense | Student Expense Tracker",
    page_icon="💸",
    layout="wide"
)

DB_PATH = Path(__file__).resolve().parent / "spendsense.db"


# -------------------- DATABASE SETUP --------------------

def get_connection():
    return sqlite3.connect(DB_PATH)


def initialize_database():
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                amount REAL NOT NULL,
                category TEXT NOT NULL,
                description TEXT,
                expense_date TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                id INTEGER PRIMARY KEY,
                daily_budget REAL NOT NULL
            )
        """)

        conn.execute("""
            INSERT OR IGNORE INTO settings (id, daily_budget)
            VALUES (1, 200)
        """)

        conn.commit()


def load_expenses():
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT id, amount, category, description, expense_date
            FROM expenses
            ORDER BY expense_date DESC, id DESC
        """).fetchall()

    return [
        {
            "ID": row[0],
            "Amount": float(row[1]),
            "Category": row[2],
            "Description": row[3] or "",
            "Date": row[4]
        }
        for row in rows
    ]


def get_daily_budget():
    with get_connection() as conn:
        row = conn.execute(
            "SELECT daily_budget FROM settings WHERE id = 1"
        ).fetchone()

    return float(row[0]) if row else 200.0


def save_daily_budget(value):
    with get_connection() as conn:
        conn.execute(
            "UPDATE settings SET daily_budget = ? WHERE id = 1",
            (float(value),)
        )
        conn.commit()


def refresh_expenses():
    st.session_state.expenses = load_expenses()


def money(value):
    return f"₹{value:,.2f}"


# Initialize database before reading tables
initialize_database()


# -------------------- SESSION STATE --------------------

if "expenses" not in st.session_state:
    st.session_state.expenses = load_expenses()

if "daily_budget" not in st.session_state:
    st.session_state.daily_budget = get_daily_budget()


today = date.today()
today_text = today.isoformat()
expenses = st.session_state.expenses


# -------------------- SIDEBAR --------------------

st.sidebar.title("💸 SpendSense")
st.sidebar.caption("Small steps. Smarter spending.")
st.sidebar.divider()

st.sidebar.subheader("Daily spending limit")

new_budget = st.sidebar.number_input(
    "Your daily budget (₹)",
    min_value=1.0,
    max_value=100000.0,
    value=float(st.session_state.daily_budget),
    step=50.0,
    key="budget_input"
)

if st.sidebar.button("Save budget", use_container_width=True):
    save_daily_budget(new_budget)
    st.session_state.daily_budget = float(new_budget)
    st.sidebar.success("Daily budget saved!")

st.sidebar.caption(
    "Your budget stays saved even after you close the app."
)


# -------------------- HEADER --------------------

st.title("SpendSense")

st.write(
    "A simple spending companion to help students stay within budget."
)

st.divider()


# -------------------- DAILY SUMMARY --------------------

daily_expenses = [
    e for e in expenses
    if e["Date"] == today_text
]

today_total = sum(e["Amount"] for e in daily_expenses)

budget = float(st.session_state.daily_budget)

remaining = budget - today_total

budget_used = (
    today_total / budget * 100
    if budget > 0 else 0
)

c1, c2, c3, c4 = st.columns(4)

c1.metric("Today's spending", money(today_total))
c2.metric("Daily budget", money(budget))
c3.metric("Remaining today", money(remaining))
c4.metric("Budget used", f"{budget_used:.0f}%")

if today_total >= budget:
    st.error("You've reached or exceeded your daily spending limit.")

elif budget_used >= 80:
    st.warning("Heads up! You've used at least 80% of today's budget.")

else:
    st.success("You're within your daily spending limit.")

st.progress(min(max(budget_used / 100, 0.0), 1.0))


# -------------------- ADD EXPENSE --------------------

st.subheader("Add an expense")

with st.form("add_expense_form", clear_on_submit=True):

    col1, col2 = st.columns(2)

    with col1:
        amount = st.number_input(
            "Amount (₹)",
            min_value=1.0,
            value=None,
            placeholder="Enter amount",
            step=1.0
        )

        category = st.selectbox(
            "Category",
            [
                "Food",
                "Travel",
                "Shopping",
                "Education",
                "Entertainment",
                "Other"
            ],
            index=None,
            placeholder="Choose a category"
        )

    with col2:
        description = st.text_input(
            "Description",
            placeholder="e.g. Lunch, bus pass, notebook"
        )

        expense_date = st.date_input(
            "Expense date",
            value=today
        )

    add_submitted = st.form_submit_button(
        "Add expense",
        use_container_width=True
    )


if add_submitted:

    if amount is None or category is None:
        st.error("Please enter an amount and choose a category.")

    else:
        with get_connection() as conn:

            conn.execute("""
                INSERT INTO expenses
                (amount, category, description, expense_date)
                VALUES (?, ?, ?, ?)
            """, (
                float(amount),
                category,
                description.strip(),
                expense_date.isoformat()
            ))

            conn.commit()

        refresh_expenses()

        st.success("Expense added successfully.")

        st.rerun()


# -------------------- SPENDING ANALYSIS --------------------

st.divider()
st.subheader("Spending analysis")

df = pd.DataFrame(expenses)

if not df.empty:

    df["Date"] = pd.to_datetime(df["Date"]).dt.date

    df["Amount"] = pd.to_numeric(
        df["Amount"],
        errors="coerce"
    ).fillna(0)

    analysis_col1, analysis_col2 = st.columns(2)

    # Category-wise chart

    with analysis_col1:

        st.markdown("**Spending by category**")

        category_data = (
            df.groupby("Category", as_index=False)["Amount"].sum()
        )

        category_fig = px.pie(
            category_data,
            names="Category",
            values="Amount",
            hole=0.45,
            title="Where your money goes"
        )

        st.plotly_chart(
            category_fig,
            use_container_width=True
        )

    # Weekly spending chart

    with analysis_col2:

        st.markdown("**Last 7 days**")

        week_start = today - timedelta(days=6)

        week_df = df[
            (df["Date"] >= week_start) &
            (df["Date"] <= today)
        ].copy()

        if not week_df.empty:

            daily_data = (
                week_df.groupby("Date", as_index=False)["Amount"]
                .sum()
                .sort_values("Date")
            )

            # Convert dates into readable labels
            daily_data["Date"] = daily_data["Date"].apply(
                lambda day: day.strftime("%d %b")
            )

            daily_fig = px.bar(
                daily_data,
                x="Date",
                y="Amount",
                labels={
                    "Amount": "Spending (₹)",
                    "Date": "Date"
                },
                title="Daily spending trend"
            )

            # Prevent Plotly from treating dates as timestamps
            daily_fig.update_xaxes(type="category")

            daily_fig.update_layout(
                xaxis_tickangle=0,
                margin=dict(
                    l=20,
                    r=20,
                    t=55,
                    b=20
                )
            )

            st.plotly_chart(
                daily_fig,
                use_container_width=True
            )

        else:
            st.info("No expenses recorded in the last 7 days.")

    # Weekly total

    week_total = sum(
        e["Amount"]
        for e in expenses
        if (today - timedelta(days=6)).isoformat()
        <= e["Date"] <= today_text
    )

    st.metric(
        "Total spent in the last 7 days",
        money(week_total)
    )

    # Highest spending category

    highest_category = category_data.sort_values(
        "Amount",
        ascending=False
    ).iloc[0]

    st.info(
        f"Your highest spending category overall is "
        f"**{highest_category['Category']}** at "
        f"**{money(highest_category['Amount'])}**."
    )

else:
    st.info(
        "Add your first expense to see your spending charts and insights."
    )


# -------------------- WHAT-IF SAVINGS CALCULATOR --------------------

st.divider()

st.subheader("What-if savings calculator")

st.write(
    "Estimate how much you could save by reducing your daily spending."
)

calc_col1, calc_col2, calc_col3 = st.columns(3)

with calc_col1:

    planned_reduction = st.number_input(
        "Reduce spending by (₹ per day)",
        min_value=0.0,
        value=20.0,
        step=10.0,
        key="reduction_input"
    )

with calc_col2:

    saving_days = st.number_input(
        "Number of days",
        min_value=1,
        max_value=365,
        value=30,
        step=1,
        key="saving_days_input"
    )

with calc_col3:

    estimated_savings = planned_reduction * saving_days

    st.metric(
        "Potential savings",
        money(estimated_savings)
    )


# -------------------- EXPENSE HISTORY + FILTER --------------------

st.divider()

st.subheader("Expense history")

expenses = st.session_state.expenses

if expenses:

    filter_col1, filter_col2 = st.columns([1, 2])

    with filter_col1:

        filter_mode = st.selectbox(
            "Show expenses",
            [
                "All expenses",
                "Choose a date",
                "Last 7 days"
            ],
            key="history_filter_mode"
        )

    with filter_col2:

        if filter_mode == "Choose a date":

            selected_date = st.date_input(
                "Select date",
                value=today,
                key="history_selected_date"
            )

        else:
            selected_date = None

    filtered = expenses

    if filter_mode == "Choose a date" and selected_date:

        filtered = [
            e for e in expenses
            if e["Date"] == selected_date.isoformat()
        ]

    elif filter_mode == "Last 7 days":

        start_date = (today - timedelta(days=6)).isoformat()

        filtered = [
            e for e in expenses
            if start_date <= e["Date"] <= today_text
        ]

    if filtered:

        history_df = pd.DataFrame(filtered)

        st.dataframe(
            history_df[
                ["Date", "Category", "Description", "Amount"]
            ],
            use_container_width=True,
            hide_index=True
        )

        st.caption(f"{len(filtered)} expense(s) shown.")

    else:

        st.info("No expenses found for this filter.")


    # -------------------- EDIT / DELETE EXPENSE --------------------

    st.markdown("**Edit or delete an expense**")

    expense_options = {
        f"#{e['ID']} · {e['Date']} · {e['Category']} · {money(e['Amount'])}": e
        for e in expenses
    }

    selected_label = st.selectbox(
        "Choose an expense",
        list(expense_options.keys()),
        key="manage_expense_choice"
    )

    selected_expense = expense_options[selected_label]

    with st.expander("Edit selected expense"):

        with st.form("edit_expense_form"):

            edit_col1, edit_col2 = st.columns(2)

            with edit_col1:

                edit_amount = st.number_input(
                    "Amount (₹)",
                    min_value=1.0,
                    value=float(selected_expense["Amount"]),
                    step=1.0
                )

                categories = [
                    "Food",
                    "Travel",
                    "Shopping",
                    "Education",
                    "Entertainment",
                    "Other"
                ]

                current_category_index = (
                    categories.index(selected_expense["Category"])
                    if selected_expense["Category"] in categories
                    else 0
                )

                edit_category = st.selectbox(
                    "Category",
                    categories,
                    index=current_category_index
                )

            with edit_col2:

                edit_description = st.text_input(
                    "Description",
                    value=selected_expense["Description"]
                )

                try:
                    current_expense_date = date.fromisoformat(
                        selected_expense["Date"]
                    )

                except ValueError:
                    current_expense_date = today

                edit_date = st.date_input(
                    "Date",
                    value=current_expense_date
                )

            update_submitted = st.form_submit_button(
                "Save changes"
            )

        if update_submitted:

            with get_connection() as conn:

                conn.execute("""
                    UPDATE expenses
                    SET amount = ?, category = ?, description = ?, expense_date = ?
                    WHERE id = ?
                """, (
                    float(edit_amount),
                    edit_category,
                    edit_description.strip(),
                    edit_date.isoformat(),
                    int(selected_expense["ID"])
                ))

                conn.commit()

            refresh_expenses()

            st.success("Expense updated.")

            st.rerun()

    # Delete expense

    if st.button("Delete selected expense", type="secondary"):

        with get_connection() as conn:

            conn.execute(
                "DELETE FROM expenses WHERE id = ?",
                (int(selected_expense["ID"]),)
            )

            conn.commit()

        refresh_expenses()

        st.success("Expense deleted.")

        st.rerun()

else:

    st.info(
        "Your expense history will appear here after you add expenses."
    )


# -------------------- FOOTER --------------------

st.divider()

st.caption("SpendSense · Track mindfully, spend wisely.")
