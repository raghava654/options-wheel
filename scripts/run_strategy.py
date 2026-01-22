from pathlib import Path
from core.broker_client import BrokerClient
from core.execution import sell_puts, sell_calls, manage_positions
from core.state_manager import update_state, calculate_risk
from config.credentials import ALPACA_API_KEY, ALPACA_SECRET_KEY, IS_PAPER
from config.params import MAX_RISK
from app_logging.strategy_logger import StrategyLogger
from app_logging.logger_setup import setup_logger
from core.cli_args import parse_args

def main():
    args = parse_args()
    
    # Initialize two separate loggers
    strat_logger = StrategyLogger(enabled=args.strat_log)  # custom JSON logger used to persist strategy-specific state (e.g. trades, symbols, PnL).
    logger = setup_logger(level=args.log_level, to_file=args.log_to_file) # standard Python logger used for general runtime messages, debugging, and error reporting.

    strat_logger.set_fresh_start(args.fresh_start)

    SYMBOLS_FILE = Path(__file__).parent.parent / "config" / "symbol_list.txt"
    with open(SYMBOLS_FILE, 'r') as file:
        SYMBOLS = [line.strip() for line in file.readlines()]

    client = BrokerClient(api_key=ALPACA_API_KEY, secret_key=ALPACA_SECRET_KEY, paper=IS_PAPER)

    try:
        if args.fresh_start:
            logger.info("Running in fresh start mode — liquidating all positions.")
            from core.execution import liquidate_all_with_logging
            liquidate_all_with_logging(client, strat_logger)
            allowed_symbols = SYMBOLS
            buying_power = MAX_RISK
        else:
            positions = client.get_positions()
            strat_logger.add_current_positions(positions)

            # 1. Manage Existing Positions (Profit Taking / Rolling)
            logger.info("Managing existing positions...")
            manage_positions(client, positions, strat_logger)
            
            # Refresh positions after potential closures to get accurate buying power
            positions = client.get_positions()
            
            current_risk = calculate_risk(positions)
            
            states = update_state(positions)
            strat_logger.add_state_dict(states)

            for symbol, state in states.items():
                if state["type"] == "long_shares":
                    sell_calls(client, symbol, state["price"], state["qty"], strat_logger)

            allowed_symbols = list(set(SYMBOLS).difference(states.keys()))
            buying_power = MAX_RISK - current_risk
        
        strat_logger.set_buying_power(buying_power)
        strat_logger.set_allowed_symbols(allowed_symbols)

        logger.info(f"Current buying power is ${buying_power}")
        sell_puts(client, allowed_symbols, buying_power, strat_logger)

    except Exception as e:
        logger.exception("An unhandled exception occurred during strategy execution.")
        print(f"CRITICAL ERROR: {e}") # Ensure visible in console
    
    finally:
        logger.info("Saving strategy state log...")
        strat_logger.save()    

if __name__ == "__main__":
    main()
