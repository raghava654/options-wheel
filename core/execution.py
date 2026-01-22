import logging
import datetime
import numpy as np
from alpaca.trading.enums import AssetClass, PositionSide
from .strategy import filter_underlying, filter_options, score_options, select_options
from .utils import get_ny_timestamp, get_today
from .db import TradeDB
from models.contract import Contract
from config.params import PROFIT_TAKE_RATIO, ROLL_WHEN_DTE_LESS_THAN, ROLL_WHEN_ITM

logger = logging.getLogger(f"strategy.{__name__}")

# Init DB once
tradedb = TradeDB()

def liquidate_all_with_logging(client, strat_logger=None):
    """
    Closes all positions and logs the result to both the strategy logger and TradeDB.
    """
    positions = client.get_positions()
    if not positions:
        logger.info("No positions to liquidate.")
        return

    logger.info(f"Liquidating {len(positions)} positions for fresh start...")
    for p in positions:
        symbol = p.symbol
        qty = abs(float(p.qty))
        side = "SELL_CLOSE" if p.side == PositionSide.LONG else "BUY_CLOSE"
        
        # Calculate PnL
        entry_price = float(p.avg_entry_price)
        current_price = float(p.current_price)
        
        # Realized PnL logic
        # For long positions: (current - entry) * qty
        # For short positions: (entry - current) * qty
        multiplier = 100 if p.asset_class == AssetClass.US_OPTION else 1
        
        if p.side == PositionSide.LONG:
            pnl = (current_price - entry_price) * qty * multiplier
        else:
            pnl = (entry_price - current_price) * qty * multiplier
            
        logger.info(f"Liquidating {symbol} ({p.side}) at ${current_price:.2f}. PnL: ${pnl:.2f}")
        
        # Execute closure via client
        client.trade_client.close_position(symbol)
        
        # Log to local DB for Dashboard
        tradedb.log_trade(symbol, side, int(qty), current_price, pnl=pnl, notes="Fresh Start Liquidation")

from config.params import (
    DELTA_MIN, DELTA_MAX, YIELD_MIN, YIELD_MAX, 
    OPEN_INTEREST_MIN, SMA_WINDOW, USE_SMA_FILTER,
    PROFIT_TAKE_RATIO, ROLL_WHEN_DTE_LESS_THAN, ROLL_WHEN_ITM
)

def sell_puts(client, allowed_symbols, buying_power, strat_logger = None):
    """
    Scan allowed symbols and sell short puts up to the buying power limit.
    """
    if strat_logger:
        strat_logger.set_strategy_params({
            "MAX_RISK": buying_power,
            "DELTA_RANGE": f"{DELTA_MIN}-{DELTA_MAX}",
            "YIELD_RANGE": f"{YIELD_MIN:%}-{YIELD_MAX:%}",
            "OI_MIN": OPEN_INTEREST_MIN,
            "USE_SMA": USE_SMA_FILTER,
            "SMA_WINDOW": SMA_WINDOW
        })

    if not allowed_symbols or buying_power <= 0:
        if strat_logger and buying_power <= 0:
            for s in allowed_symbols:
                strat_logger.log_scan_result(s, "SKIP", "Insufficient buying power (0)")
        return

    logger.info("Searching for put options...")
    filtered_symbols = filter_underlying(client, allowed_symbols, buying_power, strat_logger=strat_logger)
    strat_logger.set_filtered_symbols(filtered_symbols)
    
    if len(filtered_symbols) == 0:
        logger.info("No symbols passed the underlying filters.")
        return

    option_contracts = client.get_options_contracts(filtered_symbols, 'put')
    if not option_contracts:
        logger.info("No active put contracts found for filtered symbols.")
        for s in filtered_symbols:
            strat_logger.log_scan_result(s, "SKIP", "No active options contracts in range")
        return

    snapshots = client.get_option_snapshot([c.symbol for c in option_contracts])
    
    # Filter and score
    all_candidates = [Contract.from_contract_snapshot(contract, snapshots.get(contract.symbol, None)) 
                      for contract in option_contracts if snapshots.get(contract.symbol, None)]
    
    # NEW: Pass strat_logger for per-contract rejection logging
    put_options = filter_options(all_candidates, strat_logger=strat_logger)
    
    if not put_options:
        logger.info("No put options met the delta/yield/OI requirements.")
        return
    
    logger.info(f"Scoring {len(put_options)} put options...")
    scores = score_options(put_options)
    
    # Attach scores to contracts for audit
    for p, s in zip(put_options, scores):
        p.score = s
        
    # Log populated contracts including SCORES
    if strat_logger:
        strat_logger.log_put_options([p.to_dict() for p in put_options])

    selected = select_options(put_options, scores)
    for p in selected:
        cost = 100 * p.strike 
        if buying_power < cost:
            continue
            
        buying_power -= cost
        logger.info(f"Selling put: {p.symbol}")
        client.market_sell(p.symbol)
        
        tradedb.log_trade(p.symbol, "SELL_PUT", 1, p.bid_price, pnl=0.0, notes="Entry")

        if strat_logger:
            strat_logger.log_sold_puts(p.to_dict())

def sell_calls(client, symbol, purchase_price, stock_qty, strat_logger = None):
    """
    Select and sell covered calls.
    """
    if strat_logger:
        strat_logger.set_strategy_params({
            "PROFIT_TAKE": f"{PROFIT_TAKE_RATIO*100}%",
            "ROLL_DTE": ROLL_WHEN_DTE_LESS_THAN,
            "ROLL_ITM_ONLY": ROLL_WHEN_ITM
        })

    if stock_qty < 100:
        msg = f"Not enough shares of {symbol} to cover short calls!  Only {stock_qty} shares are held and at least 100 are needed!"
        logger.error(msg)
        raise ValueError(msg)

    logger.info(f"Searching for call options on {symbol}...")
    # Pass strat_logger and min_strike (purchase_price)
    call_options = filter_options([Contract.from_contract(option, client) for option in client.get_options_contracts([symbol], 'call')], min_strike=purchase_price, strat_logger=strat_logger)
    
    if strat_logger:
        strat_logger.log_call_options([c.to_dict() for c in call_options])

    if call_options:
        scores = score_options(call_options)
        contract = call_options[np.argmax(scores)]
        logger.info(f"Selling call option: {contract.symbol}")
        client.market_sell(contract.symbol)
        if strat_logger:
            strat_logger.log_sold_calls(contract.to_dict())
    else:
        logger.info(f"No viable call options found for {symbol}")

# Manage Positions logic

def manage_positions(client, positions, strat_logger=None):
    """
    Check short positions for active management:
    1. Profit Taking: Close if profit > TARGET.
    2. Rolling: Roll out if DTE < LIMIT and ITM.
    """ 

    # Helper to parse symbol (e.g., RIVN230120P00015000)
    # This is a bit hacky, normally you'd use a library or regex, 
    # but Alpaca symbols are standard OCC.
    # We will trust the API data mostly.
    
    for p in positions:
        # We only care about Short Options
        if p.asset_class != AssetClass.US_OPTION or p.side != PositionSide.SHORT:
            continue

        symbol = p.symbol
        entry_price = float(p.avg_entry_price)
        current_price = float(p.current_price)
        qty_to_close = abs(int(float(p.qty)))
        
        # Guard against zero division
        if entry_price == 0:
            continue
            
        # --- 1. PROFT TAKING CHECK ---
        profit_pct = (entry_price - current_price) / entry_price

        if profit_pct >= PROFIT_TAKE_RATIO:
            msg = f"💰 Profit Target Reached for {symbol}! Entry: ${entry_price:.2f}, Current: ${current_price:.2f} ({profit_pct:.1%}). Closing position."
            logger.info(msg)
            client.market_buy(symbol, qty=qty_to_close)
            
            # DB LOGGING
            pnl_per_share = entry_price - current_price
            total_realized_pnl = pnl_per_share * 100 * qty_to_close
            tradedb.log_trade(symbol, "BUY_CLOSE", qty_to_close, current_price, pnl=total_realized_pnl, notes="Profit Take")
            
            continue # Position closed, move to next

        # --- 2. ROLLING CHECK ---
        # Only roll Puts (defensive move to avoid assignment of shares)
        # Calls (covered calls) we generally let expire or get assigned (shares called away is usually profit taking).
        # We can detect Put vs Call by looking at the symbol letter (simplistic) or API data.
        # Unfortunately API 'p' object here might not have 'type' easily accessible unless we fetch contract data.
        # But we can infer from symbol 'P' or 'C' in OCC format.
        # Format: RIVN 26 01 30 P 00015500
        # Right before the price (last 8 chars) is 'P' or 'C'.
        
        is_put = "P" in symbol[-9:] # Simple heuristic for OCC
        
        if not is_put: 
            continue

        # Check DTE (Days to Expiration)
        # We need to parse expiry from symbol or fetch it. Fetching is safer.
        # Efficiency note: Doing a network call inside a loop is slow, 
        # but for a retail bot with < 10 positions, it's fine.
        
        # Actually, let's try to parse from symbol to save time.
        # RIVN 26 01 30 P... -> 2026-01-30
        try:
            # Find the P/C identifier
            type_idx = -9
            date_part = symbol[type_idx-6:type_idx] # "260130"
            expiry_date = datetime.date(int("20" + date_part[0:2]), int(date_part[2:4]), int(date_part[4:6]))
            today = get_today()
            dte = (expiry_date - today).days
        except Exception as e:
            logger.warning(f"Could not parse expiry for {symbol}, skipping roll check. Error: {e}")
            continue

        # Check Triggers
        if dte <= ROLL_WHEN_DTE_LESS_THAN:
            # Check ITM (In The Money)
            # For Puts, ITM if Stock Price < Strike.
            # We need underlying price.
            # We can get Strike from symbol.
            try:
                strike_part = symbol[-8:] # "00015500"
                strike_price = float(strike_part) / 1000.0
            except:
                continue

            # Need underlying price. 
            # p.current_price is the option price.
            # We need to fetch underlying trade.
            # Underlying symbol is... well, stripped from option symbol.
            # e.g., RIVN...
            # This is complex to parse perfectly for all tickers (e.g. BRK.B), 
            # but for our list it's the prefix text.
            underlying_sym = symbol[:type_idx-6]
            
            should_roll = True
            if ROLL_WHEN_ITM:
                latest_trade = client.get_stock_latest_trade(underlying_sym)
                stock_price = latest_trade[underlying_sym].price
                
                if stock_price >= strike_price:
                    should_roll = False # OTM (Safe), no need to roll
            
            if should_roll:
                msg = f"🔄 Rolling Threatened Put {symbol}! DTE: {dte}, Stock: ${stock_price}, Strike: ${strike_price}. Rolling out."
                logger.info(msg)
                
                # 1. Close Current
                client.market_buy(symbol, qty=qty_to_close)
                
                # DB LOGGING
                # Rolling usually means realizing a loss on the current leg
                pnl_per_share = entry_price - stock_price # Approx logic if using stock, but we need option price.
                # Actually p.current_price IS option price.
                pnl_per_share = entry_price - current_price
                total_realized_pnl = pnl_per_share * 100 * qty_to_close
                tradedb.log_trade(symbol, "ROLL_CLOSE", qty_to_close, current_price, pnl=total_realized_pnl, notes=f"Defensive Roll (Stock ${stock_price})")

                # 2. Open New
                # New Expiry: Current + 14 days (approx)
                # Strike: Same
                # In a real sophisticated bot, we'd search for the best credit.
                # Here we will rely on the `sell_puts` function to pick it up NEXT TIME it runs.
                # Why? Because if we close now, we have cash. 
                # The next `sell_puts` scan will find the cash and find the best NEW option based on the *current* scoring logic
                # which is robust (delta, yield). 
                # This is safer than hardcoding a "blind" roll to a specific date/strike.
                # It effectively "Rolls" by closing the loser and letting the strategy pick the best new winner.
                
                logger.info("Position closed for roll. New position will be selected by strategy scan.")