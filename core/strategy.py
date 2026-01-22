from config.params import DELTA_MIN, DELTA_MAX, YIELD_MIN, YIELD_MAX, OPEN_INTEREST_MIN, SCORE_MIN, USE_SMA_FILTER, SMA_WINDOW
from alpaca.data.timeframe import TimeFrame
from datetime import datetime, timedelta
import numpy as np

def filter_underlying(client, symbols, buying_power_limit, strat_logger=None):
    """
    Filter underlying symbols based on buying power and optional technical trends (SMA).
    """
    # 1. Price check (Buying Power)
    resp = client.get_stock_latest_trade(symbols)
    
    price_passed = []
    for symbol in symbols:
        if symbol not in resp:
            if strat_logger: strat_logger.log_scan_result(symbol, "SKIP", "No price data")
            continue
            
        price = resp[symbol].price
        if 100 * price <= buying_power_limit:
            price_passed.append(symbol)
        else:
            msg = f"Insufficient Buying Power (${buying_power_limit:.0f} < ${100*price:.0f})"
            print(f"Skipping {symbol}: {msg}")
            if strat_logger: strat_logger.log_scan_result(symbol, "SKIP", msg)

    # 2. Technical Trend Check (Defensive)
    filtered_symbols = []
    if USE_SMA_FILTER and price_passed:
        # We need enough data for the SMA window
        start_date = datetime.now() - timedelta(days=SMA_WINDOW * 2) # Fetch extra buffer for weekends/holidays

        for symbol in price_passed:
            try:
                bars = client.get_stock_bars(symbol, TimeFrame.Day, start_date)
                data = bars[symbol]
                
                if len(data) < SMA_WINDOW:
                    msg = f"Not enough history for SMA{SMA_WINDOW}"
                    print(f"Skipping {symbol}: {msg}")
                    if strat_logger: strat_logger.log_scan_result(symbol, "SKIP", msg)
                    continue
                
                closes = [b.close for b in data]
                recent_closes = closes[-SMA_WINDOW:]
                sma = sum(recent_closes) / len(recent_closes)
                current_price = resp[symbol].price
                
                if current_price > sma:
                    filtered_symbols.append(symbol)
                    if strat_logger: strat_logger.log_scan_result(symbol, "PASS", f"Price ${current_price:.2f} > SMA{SMA_WINDOW} ${sma:.2f}")
                else:
                    msg = f"Price ${current_price:.2f} < SMA{SMA_WINDOW} ${sma:.2f} (Downtrend)"
                    print(f"Skipping {symbol}: {msg}")
                    if strat_logger: strat_logger.log_scan_result(symbol, "SKIP", msg)
            except Exception as e:
                err_msg = f"Error calculating SMA: {e}"
                print(f"Error calculating SMA for {symbol}: {e}")
                if strat_logger: strat_logger.log_scan_result(symbol, "ERROR", err_msg)
                continue
    else:
        filtered_symbols = price_passed
        # If SMA filter is OFF, all price_passed symbols get logged as PASS
        if not USE_SMA_FILTER and strat_logger:
            for s in price_passed:
                 strat_logger.log_scan_result(s, "PASS", "SMA Filter Disabled")

    return filtered_symbols

def filter_options(options, min_strike=0, strat_logger=None):
    """
    Filter put options based on delta, open interest, and annualized yield.
    Records rejection reasons if strat_logger is provided.
    """
    filtered_contracts = []
    
    for contract in options:
        # 1. Delta Check
        delta = abs(contract.delta) if contract.delta else 0
        if not (DELTA_MIN < delta < DELTA_MAX):
            reason = f"Delta {delta:.2f} outside range ({DELTA_MIN}-{DELTA_MAX})"
            if strat_logger: strat_logger.log_option_rejection(contract.symbol, contract.strike, reason, {"delta": delta})
            continue

        # 2. Yield Check
        # Annualized Yield = (Premium / Strike) * (365 / DTE)
        # Note: contract.dte is used here
        days = max(1, contract.dte + 1)
        ann_yield = (contract.bid_price / contract.strike) * (365 / days)
        if not (YIELD_MIN < ann_yield < YIELD_MAX):
            reason = f"Annualized Yield {ann_yield:.1%} outside range ({YIELD_MIN:.1%}-{YIELD_MAX:.1%})"
            if strat_logger: strat_logger.log_option_rejection(contract.symbol, contract.strike, reason, {"yield": ann_yield})
            continue

        # 3. Open Interest Check
        oi = contract.oi if contract.oi else 0
        if oi < OPEN_INTEREST_MIN:
            reason = f"Open Interest {oi} < {OPEN_INTEREST_MIN}"
            if strat_logger: strat_logger.log_option_rejection(contract.symbol, contract.strike, reason, {"oi": oi})
            continue

        # 4. Strike Check (Primarily for Calls/Assignment protection)
        if contract.strike < min_strike:
            reason = f"Strike ${contract.strike} < Min Strike ${min_strike}"
            if strat_logger: strat_logger.log_option_rejection(contract.symbol, contract.strike, reason)
            continue

        # If it reached here, it passed!
        filtered_contracts.append(contract)
    
    return filtered_contracts

def score_options(options):
    """
    Score options based on delta, days to expiration, and bid price.  
    The score is the annualized rate of return on selling the contract, discounted by the probability of assignment.
    """
    scores = [(1 - abs(p.delta)) * (250 / (p.dte + 5)) * (p.bid_price / p.strike) for p in options]
    return scores

def select_options(options, scores, n=None):
    """
    Select the top n options, keeping only the highest-scoring option per underlying symbol.
    """
    # Filter out low scores
    filtered = [(option, score) for option, score in zip(options, scores) if score > SCORE_MIN]

    # Pick the best option per underlying
    best_per_underlying = {}
    for option, score in filtered:
        underlying = option.underlying
        if (underlying not in best_per_underlying) or (score > best_per_underlying[underlying][1]):
            best_per_underlying[underlying] = (option, score)

    # Sort the best options by score
    sorted_best = sorted(best_per_underlying.values(), key=lambda x: x[1], reverse=True)

    # Return top n (or all if n not specified)
    return [option for option, _ in sorted_best[:n]] if n else [option for option, _ in sorted_best]
