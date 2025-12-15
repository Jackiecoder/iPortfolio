from iPortfolio_dbAccessor import DbAccessor
from datetime import datetime
from iPortfolio_util import Util
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import inspect

FILE_NAME = __file__

class AssetDashboard:
    def __init__(self):
        self.cost_prv = 0  # Initialize COST_PRV
        self.year = 0
        self.current_date = None  # Store current date for TWR calculations
        self.earliest_first_date = None  # Initialize earliest first date
        self.category_totals = {}  # Store category totals for category% calculation
    
    def _calc_annualized_return(self, ticker, start_date, end_date):
        pass

    def _default_row_schema(self):
        return {
            "Ticker": None,
            "Category": None,
            "Latest Price": None,
            "Portfolio (%)": None,
            "Category (%)": None,
            "1D_twr%": None,
            "1D_mwr%": None,
            "1D Profit": None,
            "3D_twr%": None,
            "3D_mwr%": None,
            "3D Profit": None,
            "7D_twr%": None,
            "7D_mwr%": None,
            "7D Profit": None,
            "30D_twr%": None,
            "30D_mwr%": None,
            "30D Profit": None,
            "YTD_twr%": None,
            "YTD_mwr%": None,
            "YTD Profit": None,
            "YTD_start": None,
            "YTD_invest": None,
            "YTD_end": None,
            "30D_start": None,
            "30D_invest": None,
            "30D_end": None,
            "PRV_twr%": None,
            "PRV_mwr%": None,
            "PRV Profit": None,
            "Total_twr%": None,
            "Total_mwr%": None,
            "Ave Cost Basis": None,
            "Total Holding": None,
            "Total Value": None,
            "Total Cost": None,
            "Acumulated Cost": None,
            "Unrealized Gain": None,
            "Realized Gain": None,
            "Total Profit": None,
            "Rate of Return (%)": None,
            "First Date": None,
            "Last Date": None,
            "LT Profit": None,
            "LT Quantity": None,
            "LT Cost Basis": None,
            "ST Profit": None,
            "ST Quantity": None,
            "ST Cost Basis": None,
        }

    def _date_stockprice_and_profit(self, ticker: str, date: str):
        stock_price = DbAccessor.fetch_and_store_price(ticker, date)
        quantity = DbAccessor.get_stock_quantity(ticker, date)
        realized_gain = DbAccessor.get_realized_gain(ticker, date)
        cost_basis = DbAccessor.get_cost_basis(ticker, date)
        cost = quantity * cost_basis
        holding_value = quantity * stock_price if stock_price else 0
        unrealized_gain = holding_value - cost
        profit = unrealized_gain + realized_gain

        return stock_price, profit

    def _date_before_stockprice_and_profit(self, ticker: str, date: str, date_delta: int):
        previous_date = Util.get_date_before(date, date_delta)
        stock_price, profit = self._date_stockprice_and_profit(ticker, previous_date)
        return stock_price, profit

    def _db_processor(self, ticker: str, date: str) -> dict:
        quantity = DbAccessor.get_stock_quantity(ticker, date)
        cost_basis = DbAccessor.get_cost_basis(ticker, date)
        realized_gain = DbAccessor.get_realized_gain(ticker, date)
        acumulated_cost = DbAccessor.get_accumulated_cost(ticker, date)

        # Get category for ticker
        try:
            category = Util.get_cat_for_ticker_include_deprecated(ticker)
        except ValueError:
            category = "Other"

        if quantity == 0:
            '''
            No holding for this ticker, return only realized gain and total profit
            '''
            row = self._default_row_schema()
            row["Ticker"] = ticker
            row["Category"] = category
            row["Realized Gain"] = round(realized_gain, 2)
            row["Total Profit"] = round(realized_gain, 2)
            row["Acumulated Cost"] = round(acumulated_cost, 2)
            row["Total Value"] = 0
            row["Total Cost"] = 0
            row["Unrealized Gain"] = 0
            return row
                        
        stock_price = DbAccessor.fetch_and_store_price(ticker, date)
        
        # Get price/profit for different time periods (for profit calculations)
        stock_price_1d, profit_1d = self._date_before_stockprice_and_profit(ticker, date, 1)
        stock_price_3d, profit_3d = self._date_before_stockprice_and_profit(ticker, date, 3)
        stock_price_7d, profit_7d = self._date_before_stockprice_and_profit(ticker, date, 7)
        stock_price_30d, profit_30d = self._date_before_stockprice_and_profit(ticker, date, 30)
        
        year = int(date.split("-")[0])
        self.year = year  # Store the year for later use
        stock_price_prv, profit_prv = self._date_stockprice_and_profit(ticker, f'{year-1}-12-31')
        holding_prv = DbAccessor.get_stock_quantity(ticker, f"{year-1}-12-31")

        # Calculate the holding value, cost, profit, and rate of return
        cost = quantity * cost_basis
        holding_value = quantity * stock_price if stock_price else 0
        unrealized_gain = holding_value - cost
        profit = unrealized_gain + realized_gain
        ror = (profit / cost) * 100 if cost > 0 else None

        # YTD profit and values
        profit_ytd_delta = profit - profit_prv
        cost_basis_prv = DbAccessor.get_cost_basis(ticker, f"{year-1}-12-31")
        cost_prv = holding_prv * cost_basis_prv
        self.cost_prv += cost_prv
        
        # YTD start, invest, and end values
        ytd_start_value = holding_prv * stock_price_prv if stock_price_prv else 0
        ytd_invest = DbAccessor.get_cash_flow_for_period(ticker, f"{year-1}-12-31", date)
        ytd_end_value = holding_value  # Current value
        
        # 30D start, invest, and end values
        date_30d_str = Util.get_date_before(date, 30)
        holding_30d = DbAccessor.get_stock_quantity(ticker, date_30d_str)
        d30_start_value = holding_30d * stock_price_30d if stock_price_30d else 0
        d30_invest = DbAccessor.get_cash_flow_for_period(ticker, date_30d_str, date)
        d30_end_value = holding_value  # Current value

        # Previous benefit. Total - ytd
        ror_prv = (profit_prv / cost_prv) * 100 if cost_prv > 0 else None

        first_date, last_date = DbAccessor.get_start_end_date(ticker)
        
        # Calculate TWR-based percentage returns
        date_1d = Util.get_date_before(date, 1)
        date_3d = Util.get_date_before(date, 3)
        date_7d = Util.get_date_before(date, 7)
        date_30d = Util.get_date_before(date, 30)
        date_ytd_start = f"{year}-01-01"
        date_prv_start = first_date if first_date else f"{year-1}-01-01"
        date_prv_end = f"{year-1}-12-31"
        
        # Get TWR for each period (fallback to price-based calculation if TWR not available)
        twr_1d = DbAccessor.get_twr('ticker', ticker, date_1d, date)
        twr_3d = DbAccessor.get_twr('ticker', ticker, date_3d, date)
        twr_7d = DbAccessor.get_twr('ticker', ticker, date_7d, date)
        twr_30d = DbAccessor.get_twr('ticker', ticker, date_30d, date)
        twr_ytd = DbAccessor.get_twr('ticker', ticker, date_ytd_start, date)
        twr_prv = DbAccessor.get_twr('ticker', ticker, date_prv_start, date_prv_end)
        
        # TWR percentages (fallback to price-based calculation if TWR not available)
        twr_pct_1d = twr_1d * 100 if twr_1d is not None else (round((stock_price - stock_price_1d) / stock_price_1d * 100, 2) if stock_price_1d else None)
        twr_pct_3d = twr_3d * 100 if twr_3d is not None else (round((stock_price - stock_price_3d) / stock_price_3d * 100, 2) if stock_price_3d else None)
        twr_pct_7d = twr_7d * 100 if twr_7d is not None else (round((stock_price - stock_price_7d) / stock_price_7d * 100, 2) if stock_price_7d else None)
        twr_pct_30d = twr_30d * 100 if twr_30d is not None else (round((stock_price - stock_price_30d) / stock_price_30d * 100, 2) if stock_price_30d else None)
        twr_pct_ytd = twr_ytd * 100 if twr_ytd is not None else (profit_ytd_delta / cost * 100 if cost > 0 else None)
        twr_pct_prv = twr_prv * 100 if twr_prv is not None else ror_prv
        
        # MWR percentages: MWR = (end / (start + invest)) - 1
        # For short periods (1D, 3D, 7D), fallback to TWR since cash flows are less common
        mwr_pct_1d = twr_pct_1d  # Use TWR for 1D
        mwr_pct_3d = twr_pct_3d  # Use TWR for 3D
        mwr_pct_7d = twr_pct_7d  # Use TWR for 7D
        # 30D MWR = (30D_end / (30D_start + 30D_invest)) - 1
        d30_denominator = d30_start_value + d30_invest
        mwr_pct_30d = ((d30_end_value / d30_denominator) - 1) * 100 if d30_denominator > 0 else twr_pct_30d
        # YTD MWR = (YTD_end / (YTD_start + YTD_invest)) - 1
        ytd_denominator = ytd_start_value + ytd_invest
        mwr_pct_ytd = ((ytd_end_value / ytd_denominator) - 1) * 100 if ytd_denominator > 0 else twr_pct_ytd
        # PRV MWR - use TWR as fallback (PRV doesn't have start/invest/end in this context)
        mwr_pct_prv = twr_pct_prv
        
        # Long term vs Short term calculations
        # Long term: holdings from more than 1 year ago
        # Short term: holdings from less than 1 year ago
        month = int(date.split("-")[1])
        day = int(date.split("-")[2])
        one_year_ago = f"{year-1}-{month:02d}-{day:02d}"
        
        lt_quantity = DbAccessor.get_stock_quantity(ticker, one_year_ago)
        lt_cost_basis = DbAccessor.get_cost_basis(ticker, one_year_ago)
        lt_cost = lt_quantity * lt_cost_basis
        lt_value = lt_quantity * stock_price if stock_price else 0
        lt_profit = lt_value - lt_cost
        
        st_quantity = quantity - lt_quantity
        st_cost_basis = (cost - lt_cost) / st_quantity if st_quantity > 0 else 0
        st_value = st_quantity * stock_price if stock_price else 0
        st_profit = unrealized_gain - lt_profit

        # Build row
        row = self._default_row_schema()
        row["Ticker"] = ticker
        row["Category"] = category
        row["Latest Price"] = round(stock_price, 2) if stock_price else None
        # TWR columns
        row["1D_twr%"] = round(twr_pct_1d, 2) if twr_pct_1d is not None else None
        row["3D_twr%"] = round(twr_pct_3d, 2) if twr_pct_3d is not None else None
        row["7D_twr%"] = round(twr_pct_7d, 2) if twr_pct_7d is not None else None
        row["30D_twr%"] = round(twr_pct_30d, 2) if twr_pct_30d is not None else None
        row["YTD_twr%"] = round(twr_pct_ytd, 2) if twr_pct_ytd is not None else None
        row["PRV_twr%"] = round(twr_pct_prv, 2) if twr_pct_prv is not None else None
        row["Total_twr%"] = round(ror, 2) if ror else None
        # MWR columns
        row["1D_mwr%"] = round(mwr_pct_1d, 2) if mwr_pct_1d is not None else None
        row["3D_mwr%"] = round(mwr_pct_3d, 2) if mwr_pct_3d is not None else None
        row["7D_mwr%"] = round(mwr_pct_7d, 2) if mwr_pct_7d is not None else None
        row["30D_mwr%"] = round(mwr_pct_30d, 2) if mwr_pct_30d is not None else None
        row["YTD_mwr%"] = round(mwr_pct_ytd, 2) if mwr_pct_ytd is not None else None
        row["PRV_mwr%"] = round(mwr_pct_prv, 2) if mwr_pct_prv is not None else None
        row["Total_mwr%"] = round(ror, 2) if ror else None  # Same as TWR for individual tickers
        # Profit columns
        row["1D Profit"] = round(profit - profit_1d, 2) if stock_price_1d else None
        row["3D Profit"] = round(profit - profit_3d, 2) if stock_price_3d else None
        row["7D Profit"] = round(profit - profit_7d, 2) if stock_price_7d else None
        row["30D Profit"] = round(profit - profit_30d, 2) if stock_price_30d else None
        row["YTD Profit"] = round(profit_ytd_delta, 2)
        row["YTD_start"] = round(ytd_start_value, 2) if ytd_start_value else None
        row["YTD_invest"] = round(ytd_invest, 2) if ytd_invest else None
        row["YTD_end"] = round(ytd_end_value, 2) if ytd_end_value else None
        row["30D_start"] = round(d30_start_value, 2) if d30_start_value else None
        row["30D_invest"] = round(d30_invest, 2) if d30_invest else None
        row["30D_end"] = round(d30_end_value, 2) if d30_end_value else None
        row["PRV Profit"] = round(profit_prv, 2) if profit_prv else None
        # Other columns
        row["Ave Cost Basis"] = round(cost_basis, 3) if cost_basis is not None and cost_basis < 10 else (round(cost_basis, 2) if cost_basis is not None else None)
        row["Total Holding"] = round(quantity, 3) if quantity is not None and quantity < 10 else (round(quantity, 2) if quantity is not None else None)
        row["Total Value"] = round(holding_value, 2)
        row["Total Cost"] = round(cost, 2)
        row["Acumulated Cost"] = round(acumulated_cost, 2)
        row["Unrealized Gain"] = round(unrealized_gain, 2)
        row["Realized Gain"] = round(realized_gain, 2)
        row["Total Profit"] = round(profit, 2)
        row["Rate of Return (%)"] = round(ror, 2) if ror else None
        row["First Date"] = first_date
        row["Last Date"] = last_date
        # Long term / Short term fields
        row["LT Profit"] = round(lt_profit, 2)
        row["LT Quantity"] = round(lt_quantity, 4) if lt_quantity else None
        row["LT Cost Basis"] = round(lt_cost_basis, 2) if lt_cost_basis else None
        row["ST Profit"] = round(st_profit, 2)
        row["ST Quantity"] = round(st_quantity, 4) if st_quantity else None
        row["ST Cost Basis"] = round(st_cost_basis, 2) if st_cost_basis else None

        return row

    def _calc_cash_helper(self, date: str) -> dict:
        """
        Get cash for portfolio percentage calculation.
        
        Note: With TWR, we only need the latest cash balance for portfolio allocation.
        Cash is excluded from TWR calculations since it doesn't generate returns.
        """
        # Use latest cash balance for portfolio percentage display
        cash = DbAccessor.get_cash_balance()
        row = self._default_row_schema()
        row["Ticker"] = "Cash"
        row["Category"] = "Cash"
        row["Total Value"] = round(cash, 2)
        return row, cash

    def _populate_portfolio_and_category_percentage(self, data: list) -> list:
        """Calculate Portfolio% and Category% for each ticker"""
        # Get total value (last row is Total)
        total_value = data[-1]["Total Value"]
        
        # Calculate category totals first
        self.category_totals = {}
        for item in data:
            if item["Ticker"] not in ["Total", "Cash"] and item["Total Value"]:
                cat = item.get("Category", "Other")
                if cat not in self.category_totals:
                    self.category_totals[cat] = 0
                self.category_totals[cat] += item["Total Value"]
        
        # Calculate Portfolio% and Category%
        for item in data:
            if item["Total Value"] is not None and total_value > 0:
                item["Portfolio (%)"] = round((item["Total Value"] / total_value) * 100, 2)
            
            # Calculate Category% (ticker value / category total value)
            if item["Ticker"] not in ["Total", "Cash"] and item["Total Value"]:
                cat = item.get("Category", "Other")
                cat_total = self.category_totals.get(cat, 0)
                if cat_total > 0:
                    item["Category (%)"] = round((item["Total Value"] / cat_total) * 100, 2)
        
        return data

    def _populate_total_row(self, data: list, cash: float, date: str) -> dict:
        """Calculate totals for all tickers (excluding cash for investment metrics)"""
        # Filter out Cash from calculations - only include investment holdings
        investment_data = [item for item in data if item.get("Ticker") != "Cash"]
        
        total_value = sum(item["Total Value"] for item in investment_data if item["Total Value"] is not None)
        total_cost = sum(item["Total Cost"] for item in investment_data if item["Total Cost"] is not None)
        total_profit = sum(item["Total Profit"] for item in investment_data if item["Total Profit"] is not None)
        total_unrealized_gain = sum(item["Unrealized Gain"] for item in investment_data if item["Unrealized Gain"] is not None)
        total_realized_gain = sum(item["Realized Gain"] for item in investment_data if item["Realized Gain"] is not None)
        total_ror = (total_profit / total_cost) * 100 if total_cost > 0 else None
        
        total_1d = sum(item["1D Profit"] for item in investment_data if item["1D Profit"] is not None)
        total_3d = sum(item["3D Profit"] for item in investment_data if item["3D Profit"] is not None)
        total_7d = sum(item["7D Profit"] for item in investment_data if item["7D Profit"] is not None)
        total_30d = sum(item["30D Profit"] for item in investment_data if item["30D Profit"] is not None)
        total_ytd = sum(item["YTD Profit"] for item in investment_data if item["YTD Profit"] is not None)
        total_prv = sum(item["PRV Profit"] for item in investment_data if item["PRV Profit"] is not None)
        total_ytd_start = sum(item["YTD_start"] for item in investment_data if item["YTD_start"] is not None)
        total_ytd_invest = sum(item["YTD_invest"] for item in investment_data if item["YTD_invest"] is not None)
        total_ytd_end = sum(item["YTD_end"] for item in investment_data if item["YTD_end"] is not None)
        total_30d_start = sum(item["30D_start"] for item in investment_data if item["30D_start"] is not None)
        total_30d_invest = sum(item["30D_invest"] for item in investment_data if item["30D_invest"] is not None)
        total_30d_end = sum(item["30D_end"] for item in investment_data if item["30D_end"] is not None)
        
        # Get TWR and MWR for portfolio-level percentages
        year = int(date.split("-")[0])
        date_1d = Util.get_date_before(date, 1)
        date_3d = Util.get_date_before(date, 3)
        date_7d = Util.get_date_before(date, 7)
        date_30d = Util.get_date_before(date, 30)
        date_ytd_start = f"{year}-01-01"
        date_prv_end = f"{year-1}-12-31"
        
        # Get portfolio TWR for each period
        twr_1d = DbAccessor.get_twr('portfolio', 'TOTAL', date_1d, date)
        twr_3d = DbAccessor.get_twr('portfolio', 'TOTAL', date_3d, date)
        twr_7d = DbAccessor.get_twr('portfolio', 'TOTAL', date_7d, date)
        twr_30d = DbAccessor.get_twr('portfolio', 'TOTAL', date_30d, date)
        twr_ytd = DbAccessor.get_twr('portfolio', 'TOTAL', date_ytd_start, date)
        twr_prv = DbAccessor.get_twr('portfolio', 'TOTAL', "1900-01-01", date_prv_end)
        
        # TWR percentages (fallback to profit-based calculation if not available)
        twr_pct_1d = twr_1d * 100 if twr_1d is not None else (total_1d / (total_value - total_1d) * 100 if total_value > total_1d else None)
        twr_pct_3d = twr_3d * 100 if twr_3d is not None else (total_3d / (total_value - total_3d) * 100 if total_value > total_3d else None)
        twr_pct_7d = twr_7d * 100 if twr_7d is not None else (total_7d / (total_value - total_7d) * 100 if total_value > total_7d else None)
        twr_pct_30d = twr_30d * 100 if twr_30d is not None else (total_30d / (total_value - total_30d) * 100 if total_value > total_30d else None)
        twr_pct_ytd = twr_ytd * 100 if twr_ytd is not None else (total_ytd / total_cost * 100 if total_cost > 0 else None)
        twr_pct_prv = twr_prv * 100 if twr_prv is not None else (total_prv / self.cost_prv * 100 if self.cost_prv > 0 else None)
        
        # MWR percentages: MWR = (end / (start + invest)) - 1
        # For short periods (1D, 3D, 7D), use TWR
        mwr_pct_1d = twr_pct_1d
        mwr_pct_3d = twr_pct_3d
        mwr_pct_7d = twr_pct_7d
        # 30D MWR = (30D_end / (30D_start + 30D_invest)) - 1
        total_30d_denominator = total_30d_start + total_30d_invest
        mwr_pct_30d = ((total_30d_end / total_30d_denominator) - 1) * 100 if total_30d_denominator > 0 else twr_pct_30d
        # YTD MWR = (YTD_end / (YTD_start + YTD_invest)) - 1
        total_ytd_denominator = total_ytd_start + total_ytd_invest
        mwr_pct_ytd = ((total_ytd_end / total_ytd_denominator) - 1) * 100 if total_ytd_denominator > 0 else twr_pct_ytd
        # PRV MWR - use TWR
        mwr_pct_prv = twr_pct_prv

        row = self._default_row_schema()
        row["Ticker"] = "Total"
        row["Category"] = "Total"
        row["Total Value"] = round(total_value, 2)
        row["Total Cost"] = round(total_cost, 2)
        row["Unrealized Gain"] = round(total_unrealized_gain, 2)
        row["Realized Gain"] = round(total_realized_gain, 2)
        row["Total Profit"] = round(total_profit, 2)
        row["Total_twr%"] = round(total_ror, 2) if total_ror else None
        row["Total_mwr%"] = round(total_ror, 2) if total_ror else None  # For total row, MWR = TWR (same base)
        row["Rate of Return (%)"] = round(total_ror, 2) if total_ror else None
        # TWR columns
        row["1D_twr%"] = round(twr_pct_1d, 2) if twr_pct_1d is not None else None
        row["3D_twr%"] = round(twr_pct_3d, 2) if twr_pct_3d is not None else None
        row["7D_twr%"] = round(twr_pct_7d, 2) if twr_pct_7d is not None else None
        row["30D_twr%"] = round(twr_pct_30d, 2) if twr_pct_30d is not None else None
        row["YTD_twr%"] = round(twr_pct_ytd, 2) if twr_pct_ytd is not None else None
        row["PRV_twr%"] = round(twr_pct_prv, 2) if twr_pct_prv is not None else None
        # MWR columns
        row["1D_mwr%"] = round(mwr_pct_1d, 2) if mwr_pct_1d is not None else None
        row["3D_mwr%"] = round(mwr_pct_3d, 2) if mwr_pct_3d is not None else None
        row["7D_mwr%"] = round(mwr_pct_7d, 2) if mwr_pct_7d is not None else None
        row["30D_mwr%"] = round(mwr_pct_30d, 2) if mwr_pct_30d is not None else None
        row["YTD_mwr%"] = round(mwr_pct_ytd, 2) if mwr_pct_ytd is not None else None
        row["PRV_mwr%"] = round(mwr_pct_prv, 2) if mwr_pct_prv is not None else None
        # Profit columns
        row["1D Profit"] = round(total_1d, 2)
        row["3D Profit"] = round(total_3d, 2)
        row["7D Profit"] = round(total_7d, 2)
        row["30D Profit"] = round(total_30d, 2)
        row["YTD Profit"] = round(total_ytd, 2)
        row["YTD_start"] = round(total_ytd_start, 2) if total_ytd_start else None
        row["YTD_invest"] = round(total_ytd_invest, 2) if total_ytd_invest else None
        row["YTD_end"] = round(total_ytd_end, 2) if total_ytd_end else None
        row["30D_start"] = round(total_30d_start, 2) if total_30d_start else None
        row["30D_invest"] = round(total_30d_invest, 2) if total_30d_invest else None
        row["30D_end"] = round(total_30d_end, 2) if total_30d_end else None
        row["PRV Profit"] = round(total_prv, 2)

        return row

    def _convert_data_to_df(self, data: list) -> pd.DataFrame:
        df = pd.DataFrame(data)
        df["Total Profit"] = pd.to_numeric(df["Total Profit"], errors='coerce').fillna(0)
        sorted_df = pd.concat([
            df[df["Ticker"] != "Total"].sort_values(by="Total Profit", ascending=False),
            df[df["Ticker"] == "Total"]
        ], ignore_index=True)
        return sorted_df

    def _populate_ytd_investment_df(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Create YTD Investment Table with columns grouped by category:
        ticker, category, last_price, portfolio%, category%, YTD_twr%, YTD_mwr%, YTD_profit, 
        1D_twr%, 1D_mwr%, 1D_profit, 3D_twr%, 3D_mwr%, 3D_profit, etc.
        
        Structure:
        - Category summary row
        - Tickers under that category
        - Next category...
        - Total row at the end
        """
        # Filter out tickers with 0 holdings (except Total)
        ytd_df = df[(df["Total Holding"].notna()) | (df["Ticker"] == "Total")].copy()
        
        # Select and order columns for YTD table (MWR only, TWR hidden)
        columns = [
            "Ticker",
            "Category", 
            "Latest Price",
            "Portfolio (%)",
            "Category (%)",
            "YTD_mwr%",
            "YTD Profit",
            "YTD_start",
            "YTD_invest",
            "YTD_end",
            "30D_mwr%",
            "30D Profit",
            "30D_start",
            "30D_invest",
            "30D_end",
            "1D_mwr%",
            "1D Profit",
            "3D_mwr%",
            "3D Profit",
            "7D_mwr%",
            "7D Profit"
        ]
        
        # Only include columns that exist
        columns = [col for col in columns if col in ytd_df.columns]
        
        # Get tickers (exclude Total and Cash - cash is only for pie chart)
        ticker_df = ytd_df[~ytd_df["Ticker"].isin(["Total", "Cash"])].copy()
        total_row = ytd_df[ytd_df["Ticker"] == "Total"].copy()
        
        # Group by category
        categories = ticker_df["Category"].unique()
        new_rows = []
        
        for cat in sorted(categories, key=lambda x: ticker_df[ticker_df["Category"] == x]["Total Value"].sum() if "Total Value" in ticker_df.columns else 0, reverse=True):
            cat_tickers = ticker_df[ticker_df["Category"] == cat].copy()
            
            # Calculate category totals
            cat_total_value = cat_tickers["Total Value"].sum() if "Total Value" in cat_tickers.columns else 0
            cat_total_cost = cat_tickers["Total Cost"].sum() if "Total Cost" in cat_tickers.columns else 0
            
            cat_ytd_profit = cat_tickers["YTD Profit"].sum() if "YTD Profit" in cat_tickers.columns else 0
            cat_ytd_start = cat_tickers["YTD_start"].sum() if "YTD_start" in cat_tickers.columns else 0
            cat_ytd_invest = cat_tickers["YTD_invest"].sum() if "YTD_invest" in cat_tickers.columns else 0
            cat_ytd_end = cat_tickers["YTD_end"].sum() if "YTD_end" in cat_tickers.columns else 0
            cat_30d_profit = cat_tickers["30D Profit"].sum() if "30D Profit" in cat_tickers.columns else 0
            cat_30d_start = cat_tickers["30D_start"].sum() if "30D_start" in cat_tickers.columns else 0
            cat_30d_invest = cat_tickers["30D_invest"].sum() if "30D_invest" in cat_tickers.columns else 0
            cat_30d_end = cat_tickers["30D_end"].sum() if "30D_end" in cat_tickers.columns else 0
            cat_1d_profit = cat_tickers["1D Profit"].sum() if "1D Profit" in cat_tickers.columns else 0
            cat_3d_profit = cat_tickers["3D Profit"].sum() if "3D Profit" in cat_tickers.columns else 0
            cat_7d_profit = cat_tickers["7D Profit"].sum() if "7D Profit" in cat_tickers.columns else 0
            
            # Get TWR and MWR for category-level percentages
            date = self.current_date
            if date:
                date_1d = Util.get_date_before(date, 1)
                date_3d = Util.get_date_before(date, 3)
                date_7d = Util.get_date_before(date, 7)
                date_30d = Util.get_date_before(date, 30)
                date_ytd_start = f"{self.year}-01-01"
                
                # Get TWR
                twr_1d = DbAccessor.get_twr('category', cat, date_1d, date)
                twr_3d = DbAccessor.get_twr('category', cat, date_3d, date)
                twr_7d = DbAccessor.get_twr('category', cat, date_7d, date)
                twr_30d = DbAccessor.get_twr('category', cat, date_30d, date)
                twr_ytd = DbAccessor.get_twr('category', cat, date_ytd_start, date)
                
            else:
                twr_1d = twr_3d = twr_7d = twr_30d = twr_ytd = None
            
            # Fallback: Calculate percentages from profit if TWR not available
            def calc_pct(profit, value):
                base = value - profit
                if base > 0:
                    return round(profit / base * 100, 2)
                return None
            
            # TWR percentages
            twr_pct_1d = twr_1d * 100 if twr_1d is not None else calc_pct(cat_1d_profit, cat_total_value)
            twr_pct_3d = twr_3d * 100 if twr_3d is not None else calc_pct(cat_3d_profit, cat_total_value)
            twr_pct_7d = twr_7d * 100 if twr_7d is not None else calc_pct(cat_7d_profit, cat_total_value)
            twr_pct_30d = twr_30d * 100 if twr_30d is not None else calc_pct(cat_30d_profit, cat_total_value)
            twr_pct_ytd = twr_ytd * 100 if twr_ytd is not None else (calc_pct(cat_ytd_profit, cat_total_value) if cat_total_cost > 0 else None)
            
            # MWR percentages: MWR = (end / (start + invest)) - 1
            # For short periods (1D, 3D, 7D), use TWR
            mwr_pct_1d = twr_pct_1d
            mwr_pct_3d = twr_pct_3d
            mwr_pct_7d = twr_pct_7d
            # 30D MWR = (30D_end / (30D_start + 30D_invest)) - 1
            cat_30d_denominator = cat_30d_start + cat_30d_invest
            mwr_pct_30d = ((cat_30d_end / cat_30d_denominator) - 1) * 100 if cat_30d_denominator > 0 else twr_pct_30d
            # YTD MWR = (YTD_end / (YTD_start + YTD_invest)) - 1
            cat_ytd_denominator = cat_ytd_start + cat_ytd_invest
            mwr_pct_ytd = ((cat_ytd_end / cat_ytd_denominator) - 1) * 100 if cat_ytd_denominator > 0 else twr_pct_ytd
            
            # Create category summary row
            cat_summary = {
                "Ticker": f"▶ {cat}",
                "Category": cat,
                "Latest Price": None,
                "Portfolio (%)": round(cat_tickers["Portfolio (%)"].sum(), 2) if "Portfolio (%)" in cat_tickers.columns else None,
                "Category (%)": None,
                "YTD_twr%": round(twr_pct_ytd, 2) if twr_pct_ytd is not None else None,
                "YTD_mwr%": round(mwr_pct_ytd, 2) if mwr_pct_ytd is not None else None,
                "YTD Profit": round(cat_ytd_profit, 2),
                "YTD_start": round(cat_ytd_start, 2) if cat_ytd_start else None,
                "YTD_invest": round(cat_ytd_invest, 2) if cat_ytd_invest else None,
                "YTD_end": round(cat_ytd_end, 2) if cat_ytd_end else None,
                "30D_twr%": round(twr_pct_30d, 2) if twr_pct_30d is not None else None,
                "30D_mwr%": round(mwr_pct_30d, 2) if mwr_pct_30d is not None else None,
                "30D Profit": round(cat_30d_profit, 2),
                "30D_start": round(cat_30d_start, 2) if cat_30d_start else None,
                "30D_invest": round(cat_30d_invest, 2) if cat_30d_invest else None,
                "30D_end": round(cat_30d_end, 2) if cat_30d_end else None,
                "1D_twr%": round(twr_pct_1d, 2) if twr_pct_1d is not None else None,
                "1D_mwr%": round(mwr_pct_1d, 2) if mwr_pct_1d is not None else None,
                "1D Profit": round(cat_1d_profit, 2),
                "3D_twr%": round(twr_pct_3d, 2) if twr_pct_3d is not None else None,
                "3D_mwr%": round(mwr_pct_3d, 2) if mwr_pct_3d is not None else None,
                "3D Profit": round(cat_3d_profit, 2),
                "7D_twr%": round(twr_pct_7d, 2) if twr_pct_7d is not None else None,
                "7D_mwr%": round(mwr_pct_7d, 2) if mwr_pct_7d is not None else None,
                "7D Profit": round(cat_7d_profit, 2),
            }
            
            new_rows.append(cat_summary)
            
            # Add tickers sorted by Portfolio% descending
            for _, row in cat_tickers.sort_values(by="Portfolio (%)", ascending=False).iterrows():
                new_rows.append(row.to_dict())
        
        # Note: Cash is excluded from YTD table (only shown in pie chart)
        
        # Add Total row at the end
        if not total_row.empty:
            for _, row in total_row.iterrows():
                new_rows.append(row.to_dict())
        
        result_df = pd.DataFrame(new_rows)
        
        # Select only needed columns
        result_df = result_df[[col for col in columns if col in result_df.columns]]
        
        return result_df

    def _populate_previous_investment_df(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Create Previous Investment Table with columns grouped by category:
        ticker, Total_twr%, Total_mwr%, total_profit, value, cost, holding, PRV_twr%, PRV_mwr%, PRV_profit, LT/ST fields, realized gain, cost basis
        
        Structure:
        - Category summary row
        - Tickers under that category
        - Next category...
        - Total row at the end
        """
        # Filter out tickers with 0 holdings (except Total)
        prv_df = df[(df["Total Holding"].notna()) | (df["Ticker"] == "Total")].copy()
        
        # Columns for PRV table (MWR only, TWR hidden)
        columns = [
            "Ticker",
            "Category",
            "Total_mwr%",
            "Total Profit",
            "Total Value",
            "Total Cost",
            "Total Holding",
            "PRV_mwr%",
            "PRV Profit",
            "LT Profit",
            "LT Quantity",
            "LT Cost Basis",
            "ST Profit",
            "ST Quantity",
            "ST Cost Basis",
            "Realized Gain",
            "Ave Cost Basis",
        ]
        
        # Only include columns that exist
        columns = [col for col in columns if col in prv_df.columns]
        
        # Get tickers (exclude Total and Cash - cash is only for pie chart)
        ticker_df = prv_df[~prv_df["Ticker"].isin(["Total", "Cash"])].copy()
        total_row = prv_df[prv_df["Ticker"] == "Total"].copy()
        
        # Group by category
        categories = ticker_df["Category"].unique()
        new_rows = []
        
        for cat in sorted(categories, key=lambda x: ticker_df[ticker_df["Category"] == x]["Total Value"].sum(), reverse=True):
            cat_tickers = ticker_df[ticker_df["Category"] == cat].copy()
            
            # Calculate category totals
            cat_total_value = cat_tickers["Total Value"].sum() if "Total Value" in cat_tickers.columns else 0
            cat_total_cost = cat_tickers["Total Cost"].sum() if "Total Cost" in cat_tickers.columns else 0
            cat_prv_profit = cat_tickers["PRV Profit"].sum() if "PRV Profit" in cat_tickers.columns else 0
            cat_total_profit = cat_tickers["Total Profit"].sum() if "Total Profit" in cat_tickers.columns else 0
            
            # Get TWR and MWR for PRV%
            date_prv_end = f"{self.year-1}-12-31"
            twr_prv = DbAccessor.get_twr('category', cat, "1900-01-01", date_prv_end)
            mwr_prv = DbAccessor.get_mwr('category', cat, "1900-01-01", date_prv_end)
            
            # Fallback calculation
            def calc_pct(profit, value):
                base = value - profit
                if base > 0:
                    return round(profit / base * 100, 2)
                return None
            
            twr_pct_prv = twr_prv * 100 if twr_prv is not None else (calc_pct(cat_prv_profit, cat_total_value - (cat_total_profit - cat_prv_profit)) if cat_total_cost > 0 else None)
            mwr_pct_prv = mwr_prv * 100 if mwr_prv is not None else twr_pct_prv
            
            # Create category summary row
            # Calculate Total% for category
            cat_total_ror = (cat_total_profit / cat_total_cost * 100) if cat_total_cost > 0 else None
            
            cat_summary = {
                "Ticker": f"▶ {cat}",
                "Category": cat,
                "Total_twr%": round(cat_total_ror, 2) if cat_total_ror is not None else None,
                "Total_mwr%": round(cat_total_ror, 2) if cat_total_ror is not None else None,  # Same for category totals
                "Total Profit": round(cat_total_profit, 2),
                "Total Value": round(cat_total_value, 2),
                "Total Cost": round(cat_total_cost, 2),
                "Total Holding": None,
                "PRV_twr%": round(twr_pct_prv, 2) if twr_pct_prv is not None else None,
                "PRV_mwr%": round(mwr_pct_prv, 2) if mwr_pct_prv is not None else None,
                "PRV Profit": round(cat_prv_profit, 2),
                "LT Profit": round(cat_tickers["LT Profit"].sum(), 2) if "LT Profit" in cat_tickers.columns else None,
                "LT Quantity": None,
                "LT Cost Basis": None,
                "ST Profit": round(cat_tickers["ST Profit"].sum(), 2) if "ST Profit" in cat_tickers.columns else None,
                "ST Quantity": None,
                "ST Cost Basis": None,
                "Realized Gain": round(cat_tickers["Realized Gain"].sum(), 2) if "Realized Gain" in cat_tickers.columns else None,
                "Ave Cost Basis": None,
            }
            
            new_rows.append(cat_summary)
            
            # Add tickers sorted by Total Profit descending
            for _, row in cat_tickers.sort_values(by="Total Profit", ascending=False).iterrows():
                new_rows.append(row.to_dict())
        
        # Note: Cash is excluded from PRV table (only shown in pie chart)
        
        # Add Total row at the end
        if not total_row.empty:
            for _, row in total_row.iterrows():
                new_rows.append(row.to_dict())
        
        result_df = pd.DataFrame(new_rows)
        
        # Select only needed columns
        result_df = result_df[[col for col in columns if col in result_df.columns]]
        
        return result_df

    def _populate_halloffame_df(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Returns a DataFrame of all tickers with holding = 0, displaying ticker, total profit, and total cost.
        """
        halloffame_df = df[df["Total Holding"].isna() & (df["Ticker"] != "Total") & (df["Ticker"] != "Cash")][["Ticker", "Total Profit", "Acumulated Cost"]]
        
        halloffame_df = halloffame_df.copy()
        halloffame_df["HOF RoR (%)"] = halloffame_df.apply(
            lambda row: round(row["Total Profit"] / row["Acumulated Cost"] * 100, 2) if row["Acumulated Cost"] and row["Acumulated Cost"] != 0 else None,
            axis=1
        )
        halloffame_df = halloffame_df.sort_values(by="Total Profit", ascending=False).reset_index(drop=True)
        return halloffame_df

    def calculate_ror(self, date):
        """
        Calculate rate of return and generate three DataFrames:
        1. YTD Investment Table
        2. Previous Investment Table  
        3. Hall of Fame Table
        """
        self.current_date = date  # Store date for TWR calculations
        tickers = DbAccessor.get_all_tickers()
        data = []

        # Iterate through each ticker and calculate the rate of return
        for ticker in tickers:
            data.append(self._db_processor(ticker, date))

        # Add cash row
        cash_row, cash = self._calc_cash_helper(date)
        data.append(cash_row)
        
        # Populate total row
        data.append(self._populate_total_row(data, cash, date))

        # Populate portfolio and category percentage
        data = self._populate_portfolio_and_category_percentage(data)

        # Convert to dataframe
        df = self._convert_data_to_df(data)

        # Find earliest first date for display purposes
        valid_dates = df['First Date'].dropna()
        self.earliest_first_date = min(valid_dates, key=lambda x: datetime.strptime(x, "%Y-%m-%d")) if not valid_dates.empty else None

        # Generate the three output DataFrames
        ytd_df = self._populate_ytd_investment_df(df)
        prv_df = self._populate_previous_investment_df(df)
        halloffame_df = self._populate_halloffame_df(df)

        return ytd_df, prv_df, halloffame_df

    def save_ytd_df_as_png(self, ori_df, filename, title=""):
        """
        Save YTD Investment DataFrame as PNG file with category grouping.
        """
        df = ori_df.copy()
        
        for column in df.columns:
            if pd.api.types.is_numeric_dtype(df[column]):
                df[column] = df[column].apply(lambda x: f"{x:,.2f}" if pd.notnull(x) else "")

        # Create table
        fig_height = max(4, len(df) * 0.5)
        fig, ax = plt.subplots(figsize=(18, fig_height))
        ax.axis('tight')
        ax.axis('off')
        table = plt.table(cellText=df.values,
                          colLabels=df.columns,
                          loc='center',
                          cellLoc='center')

        # Identify percent/profit columns for coloring (positive/negative values)
        # Note: YTD_invest and 30D_invest are excluded - they should be black
        value_columns = ["YTD_mwr%", "YTD Profit",
                         "30D_mwr%", "30D Profit",
                         "1D_mwr%", "1D Profit",
                         "3D_mwr%", "3D Profit",
                         "7D_mwr%", "7D Profit"]
        value_columns = [col for col in value_columns if col in df.columns]
        value_indices = [df.columns.get_loc(col) for col in value_columns]
        
        # Define column groups for header coloring (TWR hidden)
        ytd_cols = ["YTD_mwr%", "YTD Profit", "YTD_start", "YTD_invest", "YTD_end"]
        d30_cols = ["30D_mwr%", "30D Profit", "30D_start", "30D_invest", "30D_end"]
        d1_cols = ["1D_mwr%", "1D Profit"]
        d3_cols = ["3D_mwr%", "3D Profit"]
        d7_cols = ["7D_mwr%", "7D Profit"]
        
        # Header colors for each time period
        header_colors = {
            "base": "#2F5496",      # Dark blue for Ticker, Category, Price, Portfolio%, Category%
            "ytd": "#7030A0",       # Purple for YTD
            "1d": "#00B050",        # Green for 1D
            "3d": "#0070C0",        # Blue for 3D
            "7d": "#C65911",        # Orange for 7D
            "30d": "#833C0C"        # Brown for 30D
        }

        for (row, col), cell in table.get_celld().items():
            col_name = df.columns[col] if col < len(df.columns) else ""
            
            if row == 0:  # Header row
                cell.set_fontsize(10)
                cell.set_text_props(weight='bold', color='white')
                # Color header based on column group
                if col_name in ytd_cols:
                    cell.set_facecolor(header_colors["ytd"])
                elif col_name in d1_cols:
                    cell.set_facecolor(header_colors["1d"])
                elif col_name in d3_cols:
                    cell.set_facecolor(header_colors["3d"])
                elif col_name in d7_cols:
                    cell.set_facecolor(header_colors["7d"])
                elif col_name in d30_cols:
                    cell.set_facecolor(header_colors["30d"])
                else:
                    cell.set_facecolor(header_colors["base"])
            else:
                cell.set_fontsize(8)
                ticker = str(df.iloc[row - 1]["Ticker"])
                
                # Color Total row - bright gold
                if ticker == "Total":
                    cell.set_facecolor('#FFD700')
                    cell.set_text_props(weight='bold')
                # Color Category rows - distinct teal/cyan color
                elif ticker.startswith("▶"):
                    cell.set_facecolor('#48D1CC')  # Medium turquoise
                    cell.set_text_props(weight='bold', color='#1a1a1a')
                # Alternating row colors for regular tickers
                elif row % 2 == 0:
                    cell.set_facecolor('#F0F0F0')  # Light gray
                else:
                    cell.set_facecolor('#ffffff')
                
                # Color positive/negative values
                if col in value_indices:
                    value = df.iloc[row - 1, col]
                    if pd.notnull(value) and value != '':
                        try:
                            numeric_value = float(str(value).replace(",", ""))
                            if numeric_value > 0:
                                cell.set_text_props(color="#006400")  # Dark green
                            elif numeric_value < 0:
                                cell.set_text_props(color="#DC143C")  # Crimson red
                        except ValueError:
                            pass

        table.auto_set_font_size(False)
        table.set_fontsize(8)
        table.auto_set_column_width(col=list(range(len(df.columns))))

        plt.title(title, fontsize=14, weight='bold')
        plt.subplots_adjust(top=0.94)
        
        comment = f"YTD% is calculated using TWR. Cash excluded (see pie chart for allocation)."
        plt.figtext(0.01, 0.97, comment, ha='left', va='top', fontsize=9, color='gray')

        plt.savefig(filename, bbox_inches='tight', dpi=300)
        plt.close(fig)

    def save_prv_df_as_png(self, ori_df, filename, title=""):
        """
        Save Previous Investment DataFrame as PNG file with category grouping.
        """
        df = ori_df.copy()
        
        for column in df.columns:
            if pd.api.types.is_numeric_dtype(df[column]):
                df[column] = df[column].apply(lambda x: f"{x:,.2f}" if pd.notnull(x) else "")

        # Create table
        fig_height = max(4, len(df) * 0.5)
        fig, ax = plt.subplots(figsize=(20, fig_height))
        ax.axis('tight')
        ax.axis('off')
        table = plt.table(cellText=df.values,
                          colLabels=df.columns,
                          loc='center',
                          cellLoc='center')

        # Identify percent/profit columns for coloring (positive/negative values)
        value_columns = ["PRV_mwr%", "PRV Profit", "Total_mwr%", "Total Profit", "LT Profit", "ST Profit", "Realized Gain"]
        value_columns = [col for col in value_columns if col in df.columns]
        value_indices = [df.columns.get_loc(col) for col in value_columns]
        
        # Define column groups for header coloring (TWR hidden)
        total_cols = ["Total_mwr%", "Total Profit", "Total Value", "Total Cost", "Total Holding"]
        prv_cols = ["PRV_mwr%", "PRV Profit"]
        lt_cols = ["LT Profit", "LT Quantity", "LT Cost Basis"]
        st_cols = ["ST Profit", "ST Quantity", "ST Cost Basis"]
        holdings_cols = ["Realized Gain", "Ave Cost Basis"]
        
        # Header colors for each group
        header_colors = {
            "base": "#375623",      # Dark green for Ticker, Category
            "prv": "#7030A0",       # Purple for PRV columns
            "total": "#1F4E79",     # Dark blue for Total columns
            "lt": "#0070C0",        # Blue for Long Term
            "st": "#C65911",        # Orange for Short Term
            "holdings": "#2F5496"   # Dark blue for holdings info
        }

        for (row, col), cell in table.get_celld().items():
            col_name = df.columns[col] if col < len(df.columns) else ""
            
            if row == 0:  # Header row
                cell.set_fontsize(10)
                cell.set_text_props(weight='bold', color='white')
                # Color header based on column group
                if col_name in total_cols:
                    cell.set_facecolor(header_colors["total"])
                elif col_name in prv_cols:
                    cell.set_facecolor(header_colors["prv"])
                elif col_name in lt_cols:
                    cell.set_facecolor(header_colors["lt"])
                elif col_name in st_cols:
                    cell.set_facecolor(header_colors["st"])
                elif col_name in holdings_cols:
                    cell.set_facecolor(header_colors["holdings"])
                else:
                    cell.set_facecolor(header_colors["base"])
            else:
                cell.set_fontsize(8)
                ticker = str(df.iloc[row - 1]["Ticker"])
                
                # Color Total row - bright gold
                if ticker == "Total":
                    cell.set_facecolor('#FFD700')
                    cell.set_text_props(weight='bold')
                # Color Category rows - distinct teal/cyan color
                elif ticker.startswith("▶"):
                    cell.set_facecolor('#48D1CC')  # Medium turquoise
                    cell.set_text_props(weight='bold', color='#1a1a1a')
                # Alternating row colors for regular tickers
                elif row % 2 == 0:
                    cell.set_facecolor('#F0F0F0')  # Light gray
                else:
                    cell.set_facecolor('#ffffff')
                
                # Color positive/negative values
                if col in value_indices:
                    value = df.iloc[row - 1, col]
                    if pd.notnull(value) and value != '':
                        try:
                            numeric_value = float(str(value).replace(",", ""))
                            if numeric_value > 0:
                                cell.set_text_props(color="#006400")  # Dark green
                            elif numeric_value < 0:
                                cell.set_text_props(color="#DC143C")  # Crimson red
                        except ValueError:
                            pass

        table.auto_set_font_size(False)
        table.set_fontsize(8)
        table.auto_set_column_width(col=list(range(len(df.columns))))

        plt.title(title, fontsize=14, weight='bold')
        plt.subplots_adjust(top=0.94)
        
        comment = f"PRV% calculated using TWR. LT = Long Term (>1yr), ST = Short Term (<1yr). Cash excluded."
        plt.figtext(0.01, 0.97, comment, ha='left', va='top', fontsize=9, color='gray')

        plt.savefig(filename, bbox_inches='tight', dpi=300)
        plt.close(fig)

    def save_halloffame_df_as_png(self, ori_df, filename, title=""):
        """
        Save Hall of Fame DataFrame as PNG file.
        """
        df = ori_df.copy()
        
        for column in df.columns:
            if pd.api.types.is_numeric_dtype(df[column]):
                df[column] = df[column].apply(lambda x: f"{x:,.2f}" if pd.notnull(x) else "")

        # Create table
        fig_height = max(3, len(df) * 0.5)
        fig, ax = plt.subplots(figsize=(10, fig_height))
        ax.axis('tight')
        ax.axis('off')
        table = plt.table(cellText=df.values,
                          colLabels=df.columns,
                          loc='center',
                          cellLoc='center')
        
        for (row, col), cell in table.get_celld().items():
            if row == 0:  # Header row
                cell.set_fontsize(11)
                cell.set_text_props(weight='bold')
                cell.set_facecolor('#7030A0')
                cell.set_text_props(color='white', weight='bold')
            else:
                cell.set_fontsize(9)
                # Alternating row colors
                if row % 2 == 0:
                    cell.set_facecolor('#E4DFEC')
                else:
                    cell.set_facecolor('#ffffff')
        
        table.auto_set_font_size(False)
        table.set_fontsize(9)
        table.auto_set_column_width(col=list(range(len(df.columns))))
        
        plt.title(title, fontsize=14, weight='bold')
        plt.subplots_adjust(top=0.92)
        
        comment = "Hall of Fame shows all sold positions (holding = 0). HOF RoR = Total Profit / Accumulated Cost."
        plt.figtext(0.01, 0.96, comment, ha='left', va='top', fontsize=9, color='gray')
        
        plt.savefig(filename, bbox_inches='tight', dpi=300)
        plt.close(fig)

    def save_portfolio_pie_chart(self, ori_df, filename, title=""):
        """
        Create a pie chart showing portfolio allocation by category and cash.
        Uses current values (YTD_end if available, otherwise Total Value) for each ticker.
        """
        df = ori_df.copy()
        
        # Get current value by category (excluding Total and category summary rows)
        category_values = {}
        
        for _, row in df.iterrows():
            ticker = str(row.get("Ticker", ""))
            category = row.get("Category", "")
            
            # Skip Total row and category summary rows (▶)
            if ticker == "Total" or ticker.startswith("▶") or ticker == "Cash":
                continue
            
            # Use YTD_end (current value) if available, otherwise Total Value
            current_value = row.get("YTD_end", None) or row.get("Total Value", 0) or 0
            
            if category and current_value > 0:
                if category not in category_values:
                    category_values[category] = 0
                category_values[category] += current_value
        
        # Get latest cash balance directly from database
        cash_value = DbAccessor.get_cash_balance()
        
        # Prepare data for pie chart
        labels = list(category_values.keys())
        values = list(category_values.values())
        
        # Add cash if there's any
        if cash_value > 0:
            labels.append("Cash")
            values.append(cash_value)
        
        if not values or sum(values) == 0:
            return
        
        # Calculate percentages
        total = sum(values)
        percentages = [v / total * 100 for v in values]
        
        # Define colors for categories
        color_palette = [
            '#4472C4',  # Blue
            '#ED7D31',  # Orange
            '#A5A5A5',  # Gray
            '#FFC000',  # Gold
            '#5B9BD5',  # Light Blue
            '#70AD47',  # Green
            '#7030A0',  # Purple
            '#C65911',  # Brown
            '#264478',  # Dark Blue
            '#9E480E',  # Dark Orange
            '#636363',  # Dark Gray
            '#997300',  # Dark Gold
        ]
        
        # Assign colors (cycle if more categories than colors)
        colors = []
        for i in range(len(labels)):
            if labels[i] == "Cash":
                colors.append('#90EE90')  # Light green for cash
            else:
                colors.append(color_palette[i % len(color_palette)])
        
        # Create pie chart
        fig, ax = plt.subplots(figsize=(10, 8))
        
        # Custom autopct function to show both percentage and value
        def make_autopct(values):
            def autopct(pct):
                val = pct / 100 * sum(values)
                return f'{pct:.1f}%\n(${val:,.0f})'
            return autopct
        
        wedges, texts, autotexts = ax.pie(
            values,
            labels=labels,
            colors=colors,
            autopct=make_autopct(values),
            startangle=90,
            pctdistance=0.75,
            explode=[0.02] * len(values),  # Slightly separate each slice
        )
        
        # Style the labels
        for text in texts:
            text.set_fontsize(11)
            text.set_fontweight('bold')
        
        for autotext in autotexts:
            autotext.set_fontsize(9)
            autotext.set_color('white')
            autotext.set_fontweight('bold')
        
        # Add a circle at the center to make it a donut chart
        centre_circle = plt.Circle((0, 0), 0.50, fc='white')
        ax.add_patch(centre_circle)
        
        # Add total value in the center
        ax.text(0, 0, f'Total\n${total:,.0f}', ha='center', va='center', 
                fontsize=14, fontweight='bold', color='#333333')
        
        ax.set_title(title, fontsize=14, fontweight='bold', pad=20)
        
        # Equal aspect ratio ensures that pie is drawn as a circle
        ax.axis('equal')
        
        plt.tight_layout()
        plt.savefig(filename, bbox_inches='tight', dpi=300, facecolor='white')
        plt.close(fig)
