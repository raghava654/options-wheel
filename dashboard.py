import streamlit as st
import pandas as pd
import altair as alt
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

# Main Content - Tabs
tab1, tab2, tab3 = st.tabs(["Overview", "Trade Log", "Decision Audit 🧠"])

with tab1:
    if df.empty:
        st.info("No trades logged yet. Run the strategy to generate data!")
    else:
        # Charts
        st.subheader("Performance Over Time")
        
        # Cumulative P&L
        df_sorted = df.sort_values("timestamp")
        df_sorted['cumulative_pnl'] = df_sorted['pnl'].cumsum()
        
        st.line_chart(df_sorted, x="timestamp", y="cumulative_pnl")

        # Key Metrics Grid?
        # Maybe show active positions here if we had them in DB, 
        # but for now rely on top level metrics.

with tab2:
    st.subheader("Trade Log")
    if not df.empty:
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

with tab3:
    st.subheader("Decision Audit Trail")
    st.markdown("Review the options considered by the bot and *why* it picked specific contracts.")
    import json
    from pathlib import Path
    
    log_path = Path("logs/strategy_log.json")
    if log_path.exists():
        try:
            with open(log_path, "r") as f:
                logs = json.load(f)
            
            if not isinstance(logs, list):
               logs = [logs] if logs else []

            # We likely have multiple runs. Let user select run time.
            # Reverse order to show newest first
            logs.reverse()
            
            run_options = [f"{entry.get('datetime', 'Unknown')} ({len(entry.get('put_options', []))} candidates)" for entry in logs]
            selected_run_idx = st.selectbox("Select Strategy Run", range(len(run_options)), format_func=lambda x: run_options[x])
            
            selected_log = logs[selected_run_idx]
            
            st.markdown(f"**Run Time:** {selected_log.get('datetime')}")
            st.markdown(f"**Buying Power:** ${selected_log.get('buying_power', 0):,.2f}")
            
            # Put Options Analysis
            puts_data = selected_log.get("put_options", [])
            sold_puts = selected_log.get("sold_puts", [])
            sold_symbols = [p['symbol'] for p in sold_puts] if sold_puts else []

            if puts_data:
                st.write(f"Found {len(puts_data)} potential put contracts.")
                audit_df = pd.DataFrame(puts_data)
                
                # Highlight winners
                def highlight_winners(row):
                    if row['symbol'] in sold_symbols:
                        return ['background-color: #d4edda'] * len(row)
                    return [''] * len(row)

                # Columns to show
                cols = ['symbol', 'strike', 'dte', 'delta', 'underlying_price', 'score']
                # Filter to existing cols
                cols = [c for c in cols if c in audit_df.columns]
                
                # Sort by score
                if 'score' in audit_df.columns:
                    audit_df = audit_df.sort_values('score', ascending=False)
                
                st.dataframe(
                    audit_df[cols].style.apply(highlight_winners, axis=1),
                    use_container_width=True
                )
            else:
                st.info("No put options scanned in this run.")
                
        except Exception as e:
            st.error(f"Error parse log: {e}")
    else:
        st.warning("No strategy logs found yet.")


# Auto-refresh logic (optional, for now manual refresh)
if st.button('Refresh Data'):
    st.rerun()
