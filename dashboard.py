import streamlit as st
import pandas as pd
import Altair as alt
from core.db import TradeDB

# Page Config
st.set_page_config(
    page_title="Alpaca Wheel Dashboard",
    page_icon="💸",
    layout="wide",
)

# Initialize DB
db = TradeDB()

# Title
st.title("💸 Options Wheel Command Center")
st.markdown("---")

# Sidebar
st.sidebar.header("Filter settings")
symbol_filter = st.sidebar.text_input("Symbol (e.g. RIVN)", "").upper()

# Fetch Data
df = db.get_trades()

# Apply Filters
if symbol_filter and not df.empty:
    df = df[df['symbol'] == symbol_filter].copy()

# Summary Metrics
summary = db.get_summary()

# If filtered, recalculate summary for filter
if symbol_filter and not df.empty:
    filtered_pnl = df['pnl'].sum()
    st.metric(label=f"Total P&L ({symbol_filter})", value=f"${filtered_pnl:,.2f}")
else:
    # Top Level Columns
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric(label="Total Realized P&L", value=f"${summary['total_pnl']:,.2f}")
    with col2:
        st.metric(label="Total Trades", value=summary['trades_count'])
    with col3:
        st.metric(label="Win Rate", value=f"{summary['win_rate']:.1f}%")
    with col4:
        st.metric(label="Active Strategies", value="Wheel")

st.markdown("---")

# Main Content
if df.empty:
    st.info("No trades logged yet. Run the strategy to generate data!")
else:
    # Charts
    st.subheader("Performance Over Time")
    
    # Cumulative P&L
    df_sorted = df.sort_values("timestamp")
    df_sorted['cumulative_pnl'] = df_sorted['pnl'].cumsum()
    
    st.line_chart(df_sorted, x="timestamp", y="cumulative_pnl")

    # Recent Trades Data Grid
    st.subheader("Trade Log")
    
    # formatting
    display_df = df.copy()
    display_df['pnl'] = display_df['pnl'].map('${:,.2f}'.format)
    display_df['price'] = display_df['price'].map('${:,.2f}'.format)
    
    st.dataframe(
        display_df,
        use_container_width=True,
        column_config={
            "timestamp": "Date",
            "symbol": "Ticker",
            "action": "Action",
            "pnl": "Realized P&L",
            "strategy_type": "Strategy",
            "notes": "Notes"
        }
    )

    # Export
    csv = df.to_csv(index=False).encode('utf-8')
    st.download_button(
        label="Download Trade Log (CSV)",
        data=csv,
        file_name='wheel_trades.csv',
        mime='text/csv',
    )


# Auto-refresh logic (optional, for now manual refresh)
if st.button('Refresh Data'):
    st.rerun()
