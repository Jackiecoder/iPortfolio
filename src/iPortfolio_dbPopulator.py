import sqlite3
from const import TRANSACTIONS_PATH
import csv
import os
from enum import Enum
from iPortfolio_util import Util

class ACTION(Enum):
    """Actions from CSV input"""
    BUY = "BUY"
    SELL = "SELL"
    FEE = "FEE"
    INCOME = "INCOME"  # Dividend or other income
    CASH = "CASH"  # Cash balance record

class TRANSACTIONS(Enum):
    """Internal transaction types for processing"""
    BUY = "buy"
    SELL = "sell"
    DIVIDEND = "dividend"
    TRANSACTION_FEE = "transaction_fee"  # Cash fee (increases cost basis)
    CRYPTO_FEE = "crypto_fee"  # Crypto fee (deducts from holdings)
    INVALID = "invalid"

class DbPopulator:
    def __init__(self, db_name="portfolio.db"):
        self.conn = sqlite3.connect(db_name)
        self._create_tables()
        self.stock_splits = self._load_stock_splits(f'{TRANSACTIONS_PATH}stock_split.csv')
        self.transactions = {}
        self.accumulated_cost_table = {} # {ticker: accumulated_cost}

    def _create_tables(self):
        with self.conn:

            # Create transactions table
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS transactions (
                    date TEXT,
                    ticker TEXT,
                    source TEXT,
                    cost REAL,
                    quantity REAL,
                    cost_basis REAL,
                    accumulated_cost REAL DEFAULT 0,
                    note TEXT,
                    PRIMARY KEY (date, ticker, source)
                )
            """)
            
            # Create daily_cash table
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS daily_cash (
                    date TEXT PRIMARY KEY,
                    cash_balance REAL
                )
            """)

            # Create daily_prices table
            '''
            Fetch data: read from Yahoo Finance.
            1. daily_prices: date, ticker, price
            '''
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS daily_prices (
                    date TEXT,
                    ticker TEXT,
                    price REAL,
                    PRIMARY KEY (date, ticker)
                )
            """)

            # Create stock_data table
            '''
            Output data: calculate cost_basis, total_quantity and store them.
            1. stock_data: date, ticker, cost_basis, total_quantity
            2. gains: date, realized_gain, unrealized_gain
            '''
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS stock_data (
                    date TEXT,
                    ticker TEXT,
                    cost_basis REAL,
                    total_quantity REAL,
                    PRIMARY KEY (date, ticker)
                )
            """)

            # Create realized_gains table
            self.conn.execute("""
            CREATE TABLE IF NOT EXISTS realized_gains (
                date TEXT,
                ticker TEXT,
                gain REAL,
                PRIMARY KEY (date, ticker)
                )
            """)
            
            # Create period_returns table for Time-Weighted Return (TWR) and Money-Weighted Return (MWR) calculation
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS period_returns (
                    start_date TEXT,
                    end_date TEXT,
                    level TEXT,
                    name TEXT,
                    start_value REAL,
                    end_value REAL,
                    cash_flow REAL,
                    period_return REAL,
                    PRIMARY KEY (end_date, level, name)
                )
            """)
            
            # Migration: Add cash_flow column if it doesn't exist (for existing databases)
            try:
                self.conn.execute("ALTER TABLE period_returns ADD COLUMN cash_flow REAL")
                print("Added cash_flow column to period_returns table")
            except sqlite3.OperationalError:
                # Column already exists, ignore
                pass
    
    def _load_stock_splits(self, file_path):
        stock_splits = {}
        with open(file_path, newline='') as csvfile:
            reader = csv.reader(csvfile)
            for row in reader:
                date, ticker, before_split, after_split = row
                if ticker not in stock_splits:
                    stock_splits[ticker] = []
                stock_splits[ticker].append((date, float(before_split), float(after_split)))
        #Util.log(f"Loaded stock splits: {stock_splits}")
        return stock_splits

    def _get_price_for_date(self, ticker, date):
        """
        Get price for a ticker on a specific date.
        First checks database, then fetches from Yahoo Finance if not found.
        Uses self.conn to avoid database locking issues.
        """
        # Check if price exists in database
        result = self.conn.execute(
            "SELECT price FROM daily_prices WHERE ticker = ? AND date <= ? ORDER BY date DESC LIMIT 1",
            (ticker, date)
        ).fetchone()
        if result:
            return result[0]
        
        # If not found, fetch from Yahoo Finance and save using our own connection
        from iPortfolio_dbAccessor import DbAccessor
        price = DbAccessor._fetch_price_only(ticker, date)
        
        if price is not None:
            # Save using our own connection to avoid "database is locked" error
            self.conn.execute(
                "INSERT OR REPLACE INTO daily_prices (date, ticker, price) VALUES (?, ?, ?)",
                (date, ticker, price)
            )
            self.conn.commit()
            print(f"  -> Saved price {price} for {ticker} on {date}")
        
        return price

    def _calculate_and_store_period_returns(self, current_date, prev_date):
        """
        Calculate period returns BEFORE applying transactions for current_date.
        
        Formula: 
        - TWR (Period Return): PR = (V_end - V_start) / V_start
        - MWR uses cash_flow: MWR = (V_end / (V_start + cash_flow)) - 1
        
        Where:
        - V_end = quantity * price at current_date (before any transactions on this day)
        - V_start = quantity * price at prev_date
        - cash_flow = net money invested on prev_date (buy transactions)
        
        Stores period returns at three levels:
        - ticker: Individual ticker period returns
        - category: Aggregated by category
        - portfolio: Total portfolio period return
        
        Note: Cash is EXCLUDED from TWR/MWR calculations.
        - Cash doesn't generate returns (no price changes)
        - Only investment holdings from stock_data table are included
        - Cash is only used for portfolio percentage display (latest balance)
        """
        if prev_date is None:
            # First transaction, no previous state to compare
            return
        
        # Get all tickers with holdings as of prev_date
        tickers_with_holdings = self.conn.execute("""
            SELECT DISTINCT ticker, total_quantity 
            FROM stock_data 
            WHERE date = ? AND total_quantity > 0
        """, (prev_date,)).fetchall()
        
        if not tickers_with_holdings:
            return
        
        # Get cash flows (net investment) on prev_date per ticker
        # Positive cost = buy (money invested), negative cost = sell (money withdrawn)
        ticker_cash_flows = {}
        cash_flow_results = self.conn.execute("""
            SELECT ticker, SUM(cost) as net_cost
            FROM transactions
            WHERE date = ?
            GROUP BY ticker
        """, (prev_date,)).fetchall()
        
        for ticker, net_cost in cash_flow_results:
            ticker_cash_flows[ticker] = net_cost if net_cost else 0
        
        # Calculate period returns for each ticker
        ticker_returns = {}  # {ticker: {'start_value': x, 'end_value': y, 'pr': z, 'cash_flow': w}}
        category_values = {}  # {category: {'start_value': x, 'end_value': y, 'cash_flow': z}}
        portfolio_start_value = 0
        portfolio_end_value = 0
        portfolio_cash_flow = 0
        
        for ticker, quantity in tickers_with_holdings:
            if quantity <= 0:
                continue
                
            # Get prices
            price_prev = self._get_price_for_date(ticker, prev_date)
            price_current = self._get_price_for_date(ticker, current_date)
            
            if price_prev is None or price_current is None or price_prev == 0:
                continue
            
            # Calculate values
            start_value = quantity * price_prev
            end_value = quantity * price_current
            cash_flow = ticker_cash_flows.get(ticker, 0)
            
            # Period return for this ticker (TWR)
            period_return = (end_value - start_value) / start_value if start_value > 0 else 0
            
            ticker_returns[ticker] = {
                'start_value': start_value,
                'end_value': end_value,
                'cash_flow': cash_flow,
                'period_return': period_return
            }
            
            # Store ticker-level period return with cash_flow
            self.conn.execute("""
                INSERT OR REPLACE INTO period_returns 
                (start_date, end_date, level, name, start_value, end_value, cash_flow, period_return)
                VALUES (?, ?, 'ticker', ?, ?, ?, ?, ?)
            """, (prev_date, current_date, ticker, start_value, end_value, cash_flow, period_return))
            
            # Aggregate by category
            try:
                category = Util.get_cat_for_ticker_include_deprecated(ticker)
            except ValueError:
                category = "Other"
            
            if category not in category_values:
                category_values[category] = {'start_value': 0, 'end_value': 0, 'cash_flow': 0}
            category_values[category]['start_value'] += start_value
            category_values[category]['end_value'] += end_value
            category_values[category]['cash_flow'] += cash_flow
            
            # Aggregate for portfolio
            portfolio_start_value += start_value
            portfolio_end_value += end_value
            portfolio_cash_flow += cash_flow
        
        # Store category-level period returns
        for category, values in category_values.items():
            if values['start_value'] > 0:
                cat_pr = (values['end_value'] - values['start_value']) / values['start_value']
                self.conn.execute("""
                    INSERT OR REPLACE INTO period_returns 
                    (start_date, end_date, level, name, start_value, end_value, cash_flow, period_return)
                    VALUES (?, ?, 'category', ?, ?, ?, ?, ?)
                """, (prev_date, current_date, category, values['start_value'], values['end_value'], values['cash_flow'], cat_pr))
        
        # Store portfolio-level period return
        if portfolio_start_value > 0:
            portfolio_pr = (portfolio_end_value - portfolio_start_value) / portfolio_start_value
            self.conn.execute("""
                INSERT OR REPLACE INTO period_returns 
                (start_date, end_date, level, name, start_value, end_value, cash_flow, period_return)
                VALUES (?, ?, 'portfolio', 'TOTAL', ?, ?, ?, ?)
            """, (prev_date, current_date, portfolio_start_value, portfolio_end_value, portfolio_cash_flow, portfolio_pr))
        
        self.conn.commit()
    
    def _adjust_quantity_for_splits(self, ticker, old_date, new_date, old_quantity, old_cost_basis):
        if ticker in self.stock_splits:
            for split_date, before_split, after_split in sorted(self.stock_splits[ticker]):
                if (old_date == 0 or old_date < split_date) and new_date >= split_date:
                    #Util.log(f"Adjusting quantity for split: {ticker}, {split_date}, {before_split}, {after_split}")
                    #Util.log(f"Old quantity: {old_quantity}, old cost basis: {old_cost_basis}, old date: {old_date}, new date: {new_date}")
                    old_quantity *= (after_split / before_split)
                    old_cost_basis /= (after_split / before_split)

        return old_quantity, old_cost_basis

    def _validate_transaction(self, cost, quantity):
        '''
            Update realized gains if the transaction has a negative value
            cost > 0, quantity > 0: buy, update cost, quantity, cost_basis
            cost < 0, quantity < 0: sell, update cost, quantity
            cost < 0, quantity = 0: dividend, update releaized gain
            cost > 0, quantity = 0: transaction fee, update cost, cost_basis
            cost == 0, quantity < 0: crypto fee, update quantity, cost_basis

            ------------------------------------------------------------------------------------------
                            |  cost > 0                 |  cost < 0    |   cost = 0
            ------------------------------------------------------------------------------------------
            quantity > 0     |    buy                   |     X        |    X
            ------------------------------------------------------------------------------------------
            quantity = 0     |    fee (paid by money)   |  dividend    |    X
            ------------------------------------------------------------------------------------------
            quantity < 0     |     X                    |    sell      |    crpto fee (paid by crypto)
        '''
        #Util.log(f"Checking transaction: {cost}, {quantity}")
        if cost > 0 and quantity > 0: 
            return TRANSACTIONS.BUY
        elif cost < 0 and quantity < 0:
            return TRANSACTIONS.SELL
        elif cost < 0 and quantity == 0:
            return TRANSACTIONS.DIVIDEND
        elif cost > 0 and quantity == 0:
            return TRANSACTIONS.TRANSACTION_FEE
        elif cost == 0 and quantity < 0:
            return TRANSACTIONS.CRYPTO_FEE
        else:
            return TRANSACTIONS.INVALID

    def _add_transaction(self, date, ticker, cost, quantity, source, note=""):
        # Since the caller already merge the transactions with same date, ticker and source,
        # we don't need to check for duplicates here.
        cost_basis = cost / quantity if quantity != 0 else 0
        self.accumulated_cost_table[ticker] = self.accumulated_cost_table.get(ticker, 0) + cost if cost > 0 else self.accumulated_cost_table.get(ticker, 0)
        self.conn.execute("""
            INSERT INTO transactions (date, ticker, source, cost, quantity, cost_basis, accumulated_cost, note)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (date, ticker, source, cost, quantity, cost_basis, self.accumulated_cost_table[ticker], note))

    def _update_stock_data(self, date, ticker, source, tran_cost, tran_quantity):
        transaction_type = self._validate_transaction(tran_cost, tran_quantity)

        if transaction_type == TRANSACTIONS.INVALID:
            raise ValueError(f"Invalid transaction: {date}, {ticker}, {source}, {tran_cost}, {tran_quantity}")

        row = self.conn.execute("SELECT cost_basis, total_quantity, date FROM stock_data WHERE ticker = ? AND date <= ? ORDER BY date DESC LIMIT 1",
                                (ticker, date)).fetchone()
        
        cost_basis, quantity, prev_date = 0, 0, 0 # 默认值
        if row:
            cost_basis, quantity, prev_date = row

        # Adjust quantity for splits
        quantity, cost_basis = self._adjust_quantity_for_splits(ticker=ticker, 
                                                   old_date=prev_date, 
                                                   new_date=date, 
                                                   old_quantity=quantity,
                                                   old_cost_basis=cost_basis)
        
        #Util.log(f"Adjusted quantity: {quantity}, cost basis: {cost_basis}")

        if transaction_type == TRANSACTIONS.BUY:
            # BUY, update total quantity, cost_basis 
            total_cost = round(cost_basis * quantity + tran_cost, 8)
            quantity += tran_quantity
            cost_basis = round(total_cost / quantity, 8) if quantity != 0 else 0
            # self.accumulated_cost_table[ticker] = self.accumulated_cost_table.get(ticker, 0) + tran_cost
            #Util.log(f"Process BUY operation. Total cost: {total_cost}, quantity: {quantity}")
        elif transaction_type == TRANSACTIONS.SELL:
            # SELL, update quantity 
            quantity += tran_quantity
            #Util.log(f"Process SELL operation. Quantity: {quantity}")
        elif transaction_type == TRANSACTIONS.DIVIDEND:
            # DIVIDEND, update realized_gain only
            pass
        elif transaction_type == TRANSACTIONS.TRANSACTION_FEE:
            # TRANSACTION FEE, update cost_basis and quantity
            total_cost = round(cost_basis * quantity + tran_cost, 8)
            quantity += tran_quantity
            cost_basis = round(total_cost / quantity, 8) if quantity != 0 else 0
            # self.accumulated_cost_table[ticker] = self.accumulated_cost_table.get(ticker, 0) + tran_cost
            #Util.log(f"Process TRANSACTION FEE operation. Total cost: {total_cost}, cost basis: {cost_basis}")
        elif transaction_type == TRANSACTIONS.CRYPTO_FEE:
            # CRYPTO FEE, update quantity and cost_basis
            total_cost = round(cost_basis * quantity + tran_cost, 8)
            quantity += tran_quantity
            cost_basis = round(total_cost / quantity, 8) if quantity != 0 else 0
            #Util.log(f"Process CRYPTO FEE operation. Quantity: {quantity}")
        else:
            raise ValueError(f"Invalid transaction: {date}, {ticker}, {tran_cost}, {tran_quantity}")
        
        # Update the stock_data tables
        if quantity < 0.00001:
            quantity = 0

        self.conn.execute("INSERT OR REPLACE INTO stock_data (date, ticker, cost_basis, total_quantity) VALUES (?, ?, ?, ?)",
                            (date, ticker, cost_basis, quantity))

    def _update_realized_gains(self, date, ticker, source, tran_cost, tran_quantity):
        transaction_type = self._validate_transaction(tran_cost, tran_quantity)
        if transaction_type == TRANSACTIONS.INVALID:
            raise ValueError(f"Invalid transaction: {date}, {ticker}, {source}, {tran_cost}, {tran_quantity}")

        if transaction_type not in (TRANSACTIONS.SELL, TRANSACTIONS.DIVIDEND):
            return
        
        cost_basis = 0
        if transaction_type == TRANSACTIONS.SELL:
            # Fetch the latest cost_basis from stock_data
            row = self.conn.execute("""
                SELECT cost_basis FROM stock_data 
                WHERE ticker = ? AND date <= ? 
                ORDER BY date DESC LIMIT 1
            """, (ticker, date)).fetchone()
            if not row:
                print("No cost basis found for the stock")
                return
            cost_basis = row[0]
        
        net_income = abs(tran_cost) - cost_basis * abs(tran_quantity)

        existing = self.conn.execute("""
            SELECT gain FROM realized_gains WHERE ticker = ? ORDER BY date DESC LIMIT 1
        """, (ticker,)).fetchone()

        net_income += existing[0] if existing else 0
        self.conn.execute("""
            INSERT OR REPLACE INTO realized_gains (date, ticker, gain)
            VALUES (?, ?, ?)
        """, (date, ticker, net_income))

    def _update_future_cost_basis_and_quantity(self, trans_date, ticker, trans_cost, trans_quantity):
        '''
        Update future cost_basis and total_quantity on stock_data after a transaction. 
        '''
        future_dates = self.conn.execute("SELECT date FROM stock_data WHERE ticker = ? AND date > ? ORDER BY date ASC",
                                         (ticker, trans_date)).fetchall()

        for future_date in future_dates:
            future_date = future_date[0]

            row = self.conn.execute("SELECT cost_basis, total_quantity FROM stock_data WHERE ticker = ? AND date = ?",
                                    (ticker, future_date)).fetchone()
            if not row:
                return
            cost_basis, quantity = row

            total_cost = round(cost_basis * quantity + trans_cost, 8)
            quantity += trans_quantity
            cost_basis = round(total_cost / quantity, 8) if quantity != 0 else 0

            self.conn.execute("UPDATE stock_data SET cost_basis = ?, total_quantity = ? WHERE date = ? AND ticker = ?",
                              (cost_basis, quantity, future_date, ticker))

    def _set_daily_cash(self, date, cash_balance):
        """
        设置某一天的现金余额。
        """
        with self.conn:
            self.conn.execute("""
                INSERT OR REPLACE INTO daily_cash (date, cash_balance) VALUES (?, ?)
            """, (date, cash_balance))
        # print(f"Cash balance for {date} set to {cash_balance}.")
        

    def _parse_csv_row(self, row):
        """
        Parse a CSV row in new format: date, ticker, action, amount, quantity, price, source, note
        
        Rules:
        - action: BUY, SELL, FEE, INCOME, CASH
        - amount, quantity, price: any 2 required; amount = price * quantity
        - If all 3 provided, ignore amount and recalculate from price * quantity
        - note: optional comment for the transaction
        
        Returns: (date, ticker, cost, quantity, source, note) or None for CASH action
        - BUY:    cost=+amount, quantity=+quantity
        - SELL:   cost=-amount, quantity=-quantity
        - FEE:    cost=+amount, quantity=0 (cash fee only)
        - INCOME: cost=-amount (negative = income), quantity=0 (updates realized gains)
        - CASH:   returns None (handled separately by load_daily_cash_from_csv)
        """
        date = row[0].strip()
        ticker = row[1].strip()
        action = row[2].strip().upper()
        source = row[6].strip() if len(row) > 6 else ""
        note = row[7].strip() if len(row) > 7 else ""
        
        # CASH action is handled separately - skip in transaction processing
        if action == ACTION.CASH.value:
            return None
        
        # Parse amount, quantity, price (handle empty strings)
        amount_str = row[3].strip() if len(row) > 3 else ""
        quantity_str = row[4].strip() if len(row) > 4 else ""
        price_str = row[5].strip() if len(row) > 5 else ""
        
        amount = float(amount_str) if amount_str else None
        quantity = float(quantity_str) if quantity_str else None
        price = float(price_str) if price_str else None
        
        # Calculate missing value: amount = price * quantity
        # If all 3 provided, ignore amount and use price * quantity
        if price is not None and quantity is not None:
            amount = price * quantity
        elif amount is not None and quantity is not None and quantity != 0:
            price = amount / quantity
        elif amount is not None and price is not None and price != 0:
            quantity = amount / price
        
        # For INCOME action, only amount is required
        if action == ACTION.INCOME.value:
            if amount is None:
                raise ValueError(f"INCOME action requires amount. Row: {row}")
            # INCOME: negative cost (income), no quantity change
            cost = -abs(amount)
            qty = 0
            return date, ticker, cost, qty, source, note
        
        # Validate we have the required values for other actions
        if amount is None and (price is None or quantity is None):
            raise ValueError(f"Insufficient data: need at least 2 of (amount, quantity, price). Row: {row}")
        
        # Convert action to internal cost/quantity representation
        if action == ACTION.BUY.value:
            # BUY: cost=+amount, quantity=+quantity
            cost = abs(amount) if amount else 0
            qty = abs(quantity) if quantity else 0
        elif action == ACTION.SELL.value:
            # SELL: cost=-amount, quantity=-quantity
            cost = -abs(amount) if amount else 0
            qty = -abs(quantity) if quantity else 0
        elif action == ACTION.FEE.value:
            # FEE: cash fee only (amount required)
            if amount and amount != 0:
                cost = abs(amount)
                qty = 0
            else:
                raise ValueError(f"FEE action requires amount. Row: {row}")
        else:
            raise ValueError(f"Unknown action: {action}. Expected BUY, SELL, FEE, INCOME, or CASH. Row: {row}")
        
        return date, ticker, cost, qty, source, note

    def load_transactions_from_csv(self, file_path):
        """
        Load transactions from CSV file in new format:
        date, ticker, action, amount, quantity, price, source, note
        
        Merges transactions with the same date, ticker, and source.
        Notes are concatenated with '; ' separator when merging.
        CASH actions are skipped (handled separately by load_daily_cash_from_csv).
        """
        try:
            with open(file_path, newline='') as csvfile:
                reader = csv.reader(csvfile)
                for row in reader:
                    if not row or len(row) < 3:
                        continue  # Skip empty or invalid rows
                    
                    result = self._parse_csv_row(row)
                    if result is None:
                        continue  # Skip CASH actions
                    
                    date, ticker, cost, quantity, source, note = result
                    key = (date, ticker, source)

                    # Merge transactions with the same date, ticker and source
                    if key in self.transactions:
                        self.transactions[key]['cost'] += cost
                        self.transactions[key]['quantity'] += quantity
                        # Concatenate notes if both exist
                        if note:
                            existing_note = self.transactions[key].get('note', '')
                            if existing_note:
                                self.transactions[key]['note'] = f"{existing_note}; {note}"
                            else:
                                self.transactions[key]['note'] = note
                    else:
                        self.transactions[key] = {'cost': cost, 'quantity': quantity, 'note': note}
        except Exception as e:
            exit(f"Error reading CSV file {file_path}: {e}")

    def populate_transaction_db(self):
        """
        Process all transactions, calculating period returns before each transaction date.
        
        Flow:
        1. Sort transactions by date (ascending)
        2. Group transactions by date
        3. For each date:
           - Calculate period returns BEFORE applying transactions
           - Apply all transactions for that date
        """
        transactions = self.transactions
        
        # Sort transactions by date
        sorted_transactions = sorted(transactions.items(), key=lambda x: x[0][0])
        
        # Group transactions by date
        transactions_by_date = {}
        for (date, ticker, source), data in sorted_transactions:
            if date not in transactions_by_date:
                transactions_by_date[date] = []
            transactions_by_date[date].append({
                'ticker': ticker,
                'source': source,
                'cost': data['cost'],
                'quantity': data['quantity'],
                'note': data.get('note', '')
            })
        
        # Process each date in order
        prev_date = None
        for date in sorted(transactions_by_date.keys()):
            # Calculate period returns BEFORE applying today's transactions
            if prev_date is not None:
                self._calculate_and_store_period_returns(date, prev_date)
            
            # Apply all transactions for this date
            for trans in transactions_by_date[date]:
                self._add_transaction(
                    date, 
                    trans['ticker'], 
                    trans['cost'], 
                    trans['quantity'], 
                    trans['source'], 
                    trans['note']
                )
                self._update_stock_data(
                    date, 
                    trans['ticker'], 
                    trans['source'], 
                    trans['cost'], 
                    trans['quantity']
                )
                self._update_realized_gains(
                    date, 
                    trans['ticker'], 
                    trans['source'], 
                    trans['cost'], 
                    trans['quantity']
                )
            
            prev_date = date

        print(f"Successfully loaded transactions with period returns")
        
    def load_daily_cash_from_csv(self, file_path):
        """
        Load daily cash balance from CSV file.
        New format: date, ticker, action, amount, quantity, price, source
        For cash entries: ticker should be 'CASH', action is 'BUY', amount is the balance
        """
        with open(file_path, newline='') as csvfile:
            reader = csv.reader(csvfile)
            for row in reader:
                if not row or len(row) < 4:
                    continue
                date = row[0].strip()
                # amount is in column 3 (index 3)
                amount_str = row[3].strip() if len(row) > 3 else ""
                cash_balance = float(amount_str) if amount_str else 0
                self._set_daily_cash(date, cash_balance)
        print(f"Successfully loaded daily cash from {file_path}")

    def load_transactions_from_folder(self, folder_path):
        """
        加载指定文件夹下的所有交易 CSV 文件并插入到数据库中
        """
        # 检查文件夹是否存在
        if not os.path.exists(folder_path):
            print(f"Folder {folder_path} does not exist.")
            return

        # 遍历文件夹中的所有 CSV 文件
        for file_name in os.listdir(folder_path):
            if file_name.endswith('.csv') and file_name != 'demo_msft.csv':
                file_path = os.path.join(folder_path, file_name)
                #Util.log(f"Loading transactions from file: {file_name}")
                self.load_transactions_from_csv(file_path)

    def clear_table(self, table_name):
        """
        清空指定的表数据。

        Parameters:
        - table_name (str): 需要清空的表的名称。
        """
        try:
            with self.conn:
                self.conn.execute(f"DROP TABLE IF EXISTS {table_name}")
            print(f"Table '{table_name}' has been dropped.")
        except sqlite3.Error as e:
            print(f"Error dropping table '{table_name}': {e}")

    def close(self):
        self.conn.close()

    def verify_table_size(self):
        with self.conn:
            cursor = self.conn.execute("SELECT COUNT(*) FROM transactions")
            count = cursor.fetchone()[0]
            print(f"Number of records in transactions table: {count}")
            cursor = self.conn.execute("SELECT COUNT(*) FROM stock_data")
            count = cursor.fetchone()[0]
            print(f"Number of records in stock_data table: {count}")
            cursor = self.conn.execute("SELECT COUNT(*) FROM daily_cash")
            count = cursor.fetchone()[0] 
            print(f"Number of records in daily_cash table: {count}")
            cursor = self.conn.execute("SELECT COUNT(*) FROM daily_prices")
            count = cursor.fetchone()[0]
            print(f"Number of records in daily_prices table: {count}")
            cursor = self.conn.execute("SELECT COUNT(*) FROM realized_gains")
            count = cursor.fetchone()[0]
            print(f"Number of records in realized_gains table: {count}")