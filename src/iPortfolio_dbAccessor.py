import sqlite3
from const import *
from iPortfolio_util import Util
from const_private import *
from datetime import datetime, timedelta
import yfinance as yf
import inspect

TEMP_PRICE_MAP = {}

class DbAccessor:
    @staticmethod
    def get_accumulated_cost(ticker, date):
        """
        Returns the accumulated (total) cost for a given ticker from all records in the transaction table.
        """
        with sqlite3.connect("portfolio.db") as db_conn:
            query = 'SELECT accumulated_cost FROM transactions WHERE ticker = ? AND cost > 0 AND date <= ? ORDER BY date DESC LIMIT 1'
            result = db_conn.execute(query, (ticker, date)).fetchone()
            return result[0] if result and result[0] is not None else 0
        
    @staticmethod
    def get_all_tickers():
        with sqlite3.connect("portfolio.db") as db_conn:
            query = "SELECT DISTINCT ticker FROM stock_data"
            result = db_conn.execute(query).fetchall()
            return [row[0] for row in result]
    
    @staticmethod
    def get_stock_quantity(ticker, date):
        with sqlite3.connect("portfolio.db") as db_conn:
            query = "SELECT total_quantity FROM stock_data WHERE ticker = ? AND date <= ? ORDER BY date DESC LIMIT 1"
            result = db_conn.execute(query, (ticker, date)).fetchone()
            return result[0] if result else 0
        
    @staticmethod
    def get_cost_basis(ticker, date):
        with sqlite3.connect("portfolio.db") as db_conn:
            query = "SELECT cost_basis FROM stock_data WHERE ticker = ? AND date <= ? ORDER BY date DESC LIMIT 1"
            result = db_conn.execute(query, (ticker, date)).fetchone()
            return result[0] if result else 0
    
    @staticmethod
    def get_start_end_date(ticker):
        with sqlite3.connect("portfolio.db") as db_conn:
            date_range = db_conn.execute("""
                SELECT MIN(date), MAX(date) FROM stock_data WHERE ticker = ?
            """, (ticker,)).fetchone()
            first_date = date_range[0] if date_range and date_range[0] else None
            last_date = date_range[1] if date_range and date_range[1] else None

            # first_date = first_date[:10] if first_date else None
            # last_date = last_date[:10] if last_date else None

            return first_date, last_date
    
    @staticmethod
    def _save_price_to_db(db_conn, date, ticker, last_valid_price, last_valid_date):
        """
        If it's crypto, only save price if today > date, otherwise price will fetch on the fly 
        If it's not crypto, check if it's market open.
            if market is close, means this date will NOT have price data, 
                then just save the last open date, price to db
            if market is open, means this date will HAVE price data. So the data must be saved after close.
                The price data on last 7 days will be fetched,
                and the lastest price will be today's price if today is already closed, 
                otherwise the last open date price will be saved.
        """
        print(f"Saving price to db for {ticker} on {date}... price={last_valid_price}")
        try:
            db_conn.execute("INSERT OR REPLACE INTO daily_prices (date, ticker, price) VALUES (?, ?, ?)",
                                    (date, ticker, last_valid_price))
            db_conn.commit()  # Commit to persist the data
            # Verify the insert worked
            verify = db_conn.execute("SELECT price FROM daily_prices WHERE date=? AND ticker=?", (date, ticker)).fetchone()
            print(f"  -> Verified in DB: {verify}")
        except Exception as e:
            print(f"  -> ERROR saving to db: {e}")
        # if ticker in CRYPTO_TICKERS:
        #     # if it's crypto, only save price if today > date, otherwise price will fetch on the fly
        #     today = Util.get_today_est_str()
        #     if today > date:
        #         db_conn.execute("INSERT OR REPLACE INTO daily_prices (date, ticker, price) VALUES (?, ?, ?)",
        #                         (date, ticker, last_valid_price))
        #     else:
        #         # update the TEMP_PRICE_MAP
        #         if date not in TEMP_PRICE_MAP:
        #             TEMP_PRICE_MAP[date] = {}
        #         TEMP_PRICE_MAP[date][ticker] = last_valid_price
        # else:
        #     is_market_open = Util.is_market_open(date)
        #     if is_market_open == False:
        #         # if market is close and ticker is not crypto, this date will NOT have price data,
        #         # We will use the last_valid_price
        #         db_conn.execute("INSERT OR REPLACE INTO daily_prices (date, ticker, price) VALUES (?, ?, ?)",
        #                         (date, ticker, last_valid_price))
        #     else:
        #         # if market is open, save the last valid price to last valid date
        #         if date not in TEMP_PRICE_MAP:
        #             TEMP_PRICE_MAP[date] = {}
        #         TEMP_PRICE_MAP[date][ticker] = last_valid_price
        #         db_conn.execute("INSERT OR REPLACE INTO daily_prices (date, ticker, price) VALUES (?, ?, ?)",
        #                         (last_valid_date, ticker, last_valid_price))

    @staticmethod
    def _fetch_and_store_price_helper(db_conn, ticker, date):
        # if  date is in TEMP_PRICE_MAP, return the price
        # To avoid get on-the-fly price multiple times
        if date in TEMP_PRICE_MAP:
            if ticker in TEMP_PRICE_MAP[date]:
                return TEMP_PRICE_MAP[date][ticker]
        
        query = "SELECT price FROM daily_prices WHERE ticker = ? AND date = ?"
        result = db_conn.execute(query, (ticker, date)).fetchone()
        if result:
            return result[0]
        
        try:
            print(f"Fetching price for {ticker} on {date}...")
            date_obj = datetime.strptime(date, "%Y-%m-%d")
            start_date = (date_obj - timedelta(days=7)).strftime("%Y-%m-%d")
            end_date = (date_obj + timedelta(days=2)).strftime("%Y-%m-%d") # the end date is exclusive, +2 will cover the next day
            # E.g. for 2025-05-21, yfinance will provide today's price as 2025-05-22's close price

            # yf.download [start_date, end_date), start_date is included, end_date is excluded
            # https://ranaroussi.github.io/yfinance/reference/api/yfinance.download.html#yfinance.download
            history = yf.download(ticker, start=start_date, end=end_date, auto_adjust=False)

            # DEBUG PURPOSE: if price has issue, uncomment following lines
            # Util.log_to_file(__file__, inspect.currentframe().f_lineno, "INFO", f"Price data fetched for {ticker} on {date}: \n{history}")
            # exit(0)
            
            if history.empty:
                raise ValueError(f"No price data found for {ticker} on {date}")

            # Get the last valid price and date
            price_series = history['Close']
            last_valid_price = list(round(price_series.iloc[-1], 8))[0]
            last_valid_date = price_series.index[-1].strftime("%Y-%m-%d")

            is_market_open = Util.is_market_open(date)
            today = Util.get_today_est_str()
            if ticker not in CRYPTO_TICKERS and is_market_open == False:
                DbAccessor._save_price_to_db(db_conn, date, ticker, last_valid_price, last_valid_date)
            elif ticker in CRYPTO_TICKERS or (ticker not in CRYPTO_TICKERS and is_market_open == True):
                # if it's crypto, only save price if today > date, otherwise price will fetch on the fly
                # if market is close, means this date will NOT have price data, 
                # then just save the last open date, price to db
                if today > date:
                    DbAccessor._save_price_to_db(db_conn, date, ticker, last_valid_price, last_valid_date)

            TEMP_PRICE_MAP[date] = TEMP_PRICE_MAP.get(date, {})
            TEMP_PRICE_MAP[date][ticker] = last_valid_price
            
            return last_valid_price

        except Exception as e:
            Util.log(f"Error fetching price for {ticker} on {date}: {e}")
            return None

    @staticmethod
    def bulk_fetch_and_store_price(ticker, dates: list):
        with sqlite3.connect("portfolio.db") as db_conn:
            prices = []
            for date in dates:
                price = DbAccessor._fetch_and_store_price_helper(db_conn, ticker, date)
                prices.append(price)
            return prices
        
    @staticmethod
    def fetch_and_store_price(ticker, date: str):
        with sqlite3.connect("portfolio.db") as db_conn:
            price = DbAccessor._fetch_and_store_price_helper(db_conn, ticker, date)
            return price

    @staticmethod
    def _fetch_price_only(ticker, date: str):
        """
        Fetch price from Yahoo Finance without saving to database.
        Used by DbPopulator which has its own connection and will save the price itself.
        This avoids "database is locked" errors from concurrent connections.
        """
        try:
            print(f"Fetching price for {ticker} on {date}...")
            date_obj = datetime.strptime(date, "%Y-%m-%d")
            start_date = (date_obj - timedelta(days=7)).strftime("%Y-%m-%d")
            end_date = (date_obj + timedelta(days=2)).strftime("%Y-%m-%d")
            
            history = yf.download(ticker, start=start_date, end=end_date, auto_adjust=False)
            
            if history.empty:
                raise ValueError(f"No price data found for {ticker} on {date}")
            
            price_series = history['Close']
            last_valid_price = list(round(price_series.iloc[-1], 8))[0]
            
            return last_valid_price
            
        except Exception as e:
            Util.log(f"Error fetching price for {ticker} on {date}: {e}")
            return None
        
    @staticmethod
    def get_cash_balance():
        """
        Get the latest cash balance from the daily_cash table.
        
        With TWR (Time-Weighted Return), only the latest cash balance is needed
        for portfolio percentage calculations. Cash is excluded from TWR 
        calculations since it doesn't generate returns.
        
        Returns:
            float: The latest cash balance, or 0.0 if no records exist
        """
        with sqlite3.connect("portfolio.db") as db_conn:
            cash_balance = db_conn.execute("""
                SELECT ROUND(cash_balance, 2) 
                FROM daily_cash 
                WHERE date = (SELECT MAX(date) FROM daily_cash)
            """).fetchone()
            return cash_balance[0] if cash_balance else 0.0
    
    @staticmethod
    def get_cash_balance_on_date(date):
        with sqlite3.connect("portfolio.db") as db_conn:
            cash_balance = db_conn.execute("""
                SELECT cash_balance
                FROM daily_cash 
                WHERE date <= ?
                ORDER BY date DESC LIMIT 1
            """, (date,)).fetchone()
            return cash_balance[0] if cash_balance else 0.0

    @staticmethod
    def get_realized_gain(ticker, date):
        with sqlite3.connect("portfolio.db") as db_conn:
            # Get the realized gain for the ticker on or before the date
            query = """
                SELECT gain FROM realized_gains 
                WHERE ticker = ? AND date <= ?
                ORDER BY date DESC LIMIT 1
            """
            result = db_conn.execute(query, (ticker, date)).fetchone()
            if not result:
                return 0
            return result[0] 

    @staticmethod
    def delete_daily_price(date):
        with sqlite3.connect("portfolio.db") as db_conn:
            x = db_conn.execute("DELETE FROM daily_prices WHERE date = ?", (date,))
            if x.rowcount == 0:
                print(f"No daily prices found for date: {date}")
            else:
                print(f"Deleted {x.rowcount} daily prices for date: {date}")
            db_conn.commit()

    @staticmethod
    def get_twr(level, name, start_date, end_date):
        """
        Calculate Time-Weighted Return between two dates using period returns.
        
        TWR = (1+PR1) * (1+PR2) * ... * (1+PRn) - 1
        
        Args:
            level: 'ticker', 'category', or 'portfolio'
            name: ticker symbol, category name, or 'TOTAL'
            start_date: Start of period (e.g., '2024-01-01')
            end_date: End of period (e.g., '2024-12-31')
        
        Returns:
            TWR as a decimal (e.g., 0.15 for 15%), or None if no data
        """
        with sqlite3.connect("portfolio.db") as db_conn:
            # Get all period returns where end_date falls within the range
            query = """
                SELECT period_return 
                FROM period_returns 
                WHERE level = ? AND name = ? 
                AND end_date > ? AND end_date <= ?
                ORDER BY end_date ASC
            """
            results = db_conn.execute(query, (level, name, start_date, end_date)).fetchall()
            
            if not results:
                return None
            
            # Calculate TWR: (1+PR1) * (1+PR2) * ... * (1+PRn) - 1
            twr = 1.0
            for (pr,) in results:
                if pr is not None:
                    twr *= (1 + pr)
            
            return twr - 1
    
    @staticmethod
    def get_twr_with_current_value(level, name, start_date, end_date):
        """
        Calculate TWR that includes the return from the last transaction date to end_date.
        This is useful when end_date is the current date and there may not be a period_return
        record for the latest period.
        
        Args:
            level: 'ticker', 'category', or 'portfolio'
            name: ticker symbol, category name, or 'TOTAL'
            start_date: Start of period
            end_date: End of period (typically today)
        
        Returns:
            TWR as a decimal, or None if no data
        """
        with sqlite3.connect("portfolio.db") as db_conn:
            # First get the stored TWR
            stored_twr = DbAccessor.get_twr(level, name, start_date, end_date)
            
            # Get the last period return's end_date for this level/name
            query = """
                SELECT end_date, end_value
                FROM period_returns 
                WHERE level = ? AND name = ?
                ORDER BY end_date DESC LIMIT 1
            """
            last_record = db_conn.execute(query, (level, name)).fetchone()
            
            if not last_record:
                return stored_twr
            
            last_pr_date, last_value = last_record
            
            # If the last period return is already at or past end_date, just return stored TWR
            if last_pr_date >= end_date:
                return stored_twr
            
            # Otherwise, we need to calculate the additional return from last_pr_date to end_date
            # This requires getting current prices and calculating the return
            # For now, return the stored TWR (the dashboard will handle the final period)
            return stored_twr

    @staticmethod
    def get_mwr(level, name, start_date, end_date):
        """
        Calculate Money-Weighted Return between two dates using period returns.
        
        MWR = (end_value / (start_value + total_cash_flow)) - 1
        
        Args:
            level: 'ticker', 'category', or 'portfolio'
            name: ticker symbol, category name, or 'TOTAL'
            start_date: Start of period (e.g., '2024-01-01')
            end_date: End of period (e.g., '2024-12-31')
        
        Returns:
            MWR as a decimal (e.g., 0.15 for 15%), or None if no data
        """
        with sqlite3.connect("portfolio.db") as db_conn:
            # Get the first period to get initial start_value
            first_period_query = """
                SELECT start_value
                FROM period_returns 
                WHERE level = ? AND name = ? 
                AND end_date > ? AND end_date <= ?
                ORDER BY end_date ASC
                LIMIT 1
            """
            first_result = db_conn.execute(first_period_query, (level, name, start_date, end_date)).fetchone()
            
            if not first_result:
                return None
            
            initial_start_value = first_result[0] if first_result[0] else 0
            
            # Get the last period to get final end_value
            last_period_query = """
                SELECT end_value
                FROM period_returns 
                WHERE level = ? AND name = ? 
                AND end_date > ? AND end_date <= ?
                ORDER BY end_date DESC
                LIMIT 1
            """
            last_result = db_conn.execute(last_period_query, (level, name, start_date, end_date)).fetchone()
            
            if not last_result:
                return None
            
            final_end_value = last_result[0] if last_result[0] else 0
            
            # Sum all cash flows during the period
            cash_flow_query = """
                SELECT COALESCE(SUM(cash_flow), 0)
                FROM period_returns 
                WHERE level = ? AND name = ? 
                AND end_date > ? AND end_date <= ?
            """
            cash_flow_result = db_conn.execute(cash_flow_query, (level, name, start_date, end_date)).fetchone()
            total_cash_flow = cash_flow_result[0] if cash_flow_result and cash_flow_result[0] else 0
            
            # Calculate MWR: (end_value / (start_value + cash_flow)) - 1
            denominator = initial_start_value + total_cash_flow
            if denominator <= 0:
                return None
            
            mwr = (final_end_value / denominator) - 1
            return mwr

    @staticmethod
    def get_cash_flow_for_period(ticker, start_date, end_date):
        """
        Get the net cash flow (money invested) for a ticker during a period.
        
        Args:
            ticker: Ticker symbol
            start_date: Start of period (exclusive)
            end_date: End of period (inclusive)
        
        Returns:
            Net cash flow (positive = buy, negative = sell)
        """
        with sqlite3.connect("portfolio.db") as db_conn:
            query = """
                SELECT COALESCE(SUM(cost), 0)
                FROM transactions
                WHERE ticker = ? AND date > ? AND date <= ?
            """
            result = db_conn.execute(query, (ticker, start_date, end_date)).fetchone()
            return result[0] if result else 0