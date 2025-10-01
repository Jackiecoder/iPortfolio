from iPortfolio_dbAccessor import DbAccessor
from datetime import datetime
from iPortfolio_util import Util
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

FILE_NAME = __file__

class AssetDashboard:
    def __init__(self):
        self.cost_prv = 0  # Initialize COST_PRV
        self.year = 0
        self.earliest_first_date = None  # Initialize earliest first date
    
    def _calc_annualized_return(self, ticker, start_date, end_date):
        pass

    def _default_row_schema(self):
        return {
            "Ticker": None,
            "Latest Price": None,
            "1d%": None,
            "1dp": None,
            "2d%": None,
            "2dp": None,
            "7d%": None,
            "7dp": None,
            "30d%": None,
            "30dp": None,
            "YTD%": None,
            "YTDp": None,
            "PRV%": None,
            "PRVp": None,
            "Ave Cost Basis": None,
            "Total Holding": None,
            "Total Value": None,
            "Total Cost": None,
            "Acumulated Cost": None,
            "Unrealized Gain": None,
            "Realized Gain": None,
            "Total Profit": None,
            "Long Term Profit": None,
            "Short Term Profit": None,
            "Rate of Return (%)": None,
            "Investment ror(%)": None,
            "Portfolio (%)": None,
            "First Date": None,
            "Last Date": None,
            "Annualized RoR (%)": None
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
        log = f"Ticker: {ticker}, Date: {previous_date}, Stock Price: {stock_price}, Profit: {profit}"
        # Util.log_to_file(FILE_NAME, inspect.currentframe().f_lineno, "INFO", log)

        return stock_price, profit

    def _db_processor(self, ticker: str, date: str) -> dict:
        quantity = DbAccessor.get_stock_quantity(ticker, date)
        cost_basis = DbAccessor.get_cost_basis(ticker, date)
        realized_gain = DbAccessor.get_realized_gain(ticker, date)
        acumulated_cost = DbAccessor.get_accumulated_cost(ticker, date)

        if quantity == 0:
            '''
            No holding for this ticker, return only realized gain and total profit
            '''
            row = self._default_row_schema()
            row["Ticker"] = ticker
            row["Realized Gain"] = round(realized_gain, 2)
            row["Total Profit"] = round(realized_gain, 2)
            row["Acumulated Cost"] = round(acumulated_cost, 2)
            row["Total Value"] = 0
            row["Total Cost"] = 0
            row["Unrealized Gain"] = 0
            return row
                        
        stock_price = DbAccessor.fetch_and_store_price(ticker, date)

        log = f"Ticker: {ticker}, Date: {date}, Stock Price: {stock_price}"
        # Util.log_to_file(FILE_NAME, inspect.currentframe().f_lineno, "INFO", log)
        
        stock_price_1d, profit_1d = self._date_before_stockprice_and_profit(ticker, date, 1)
        stock_price_2d, profit_2d = self._date_before_stockprice_and_profit(ticker, date, 2)
        stock_price_7d, profit_7d = self._date_before_stockprice_and_profit(ticker, date, 7)
        stock_price_30d, profit_30d = self._date_before_stockprice_and_profit(ticker, date, 30)
        year = int(date.split("-")[0])
        month = int(date.split("-")[1])
        day = int(date.split("-")[2])
        self.year = year  # Store the year for later use
        stock_price_prv, profit_prv = self._date_stockprice_and_profit(ticker, f'{year-1}-12-31')
        holding_prv = DbAccessor.get_stock_quantity(ticker, f"{year-1}-12-31")

        '''
        Otherwise, calculate the holding value, cost, profit, and rate of return
        '''
        cost = quantity * cost_basis
        holding_value = quantity * stock_price if stock_price else 0
        unrealized_gain = holding_value - cost
        profit = unrealized_gain + realized_gain
        ror = (profit / cost) * 100 if cost > 0 else None

        # long term profit and short term profit
        # long term profit is the unrealized gain until 1 year ago
        # short term profit is the unrealized gain from 1 year ago to today
        # long term profit + short term profit = unrealized gain 
        quantity_long_term = DbAccessor.get_stock_quantity(ticker, f"{year-1}-{month}-{day}")
        quantity_short_term = quantity - quantity_long_term
        cost_basis_long_term = DbAccessor.get_cost_basis(ticker, f"{year-1}-{month}-{day}")
        cost_long_term = quantity_long_term * cost_basis_long_term
        holding_value_long_term = quantity_long_term * stock_price if stock_price else 0
        unrealized_gain_long_term = holding_value_long_term - cost_long_term
        unrealized_gain_short_term = unrealized_gain - unrealized_gain_long_term

        # ytd profit
        profit_ytd_delta = profit - profit_prv
        cost_basis_prv = DbAccessor.get_cost_basis(ticker, f"{year-1}-12-31")
        cost_prv = holding_prv * cost_basis_prv
        self.cost_prv += cost_prv
        profit_ytd_rate = profit_ytd_delta / cost * 100

        # Previous benefit. Total - ytd
        ror_prv = (profit_prv / cost_prv) * 100 if cost_prv > 0 else None

        first_date, last_date = DbAccessor.get_start_end_date(ticker)
        duration_years = max((datetime.strptime(last_date, "%Y-%m-%d") \
                                      - datetime.strptime(first_date, "%Y-%m-%d")).days / 365.25, 1)
        annualized_return = ((holding_value / cost) ** (1 / duration_years) - 1) * 100

        # get row
        row = self._default_row_schema()
        row["Ticker"] = ticker
        row["Latest Price"] = round(stock_price, 2)
        row["1d%"] = round((stock_price - stock_price_1d) / stock_price_1d * 100, 2) if stock_price_1d else None
        row["1dp"] = round(profit - profit_1d, 2) if stock_price_1d else None
        row["2d%"] = round((stock_price - stock_price_2d) / stock_price_2d * 100, 2) if stock_price_2d else None
        row["2dp"] = round(profit - profit_2d, 2) if stock_price_2d else None
        row["7d%"] = round((stock_price - stock_price_7d) / stock_price_7d * 100, 2) if stock_price_7d else None
        row["7dp"] = round(profit - profit_7d, 2) if stock_price_7d else None
        row["30d%"] = round((stock_price - stock_price_30d) / stock_price_30d * 100, 2) if stock_price_30d else None
        row["30dp"] = round(profit - profit_30d, 2) if stock_price_30d else None
        # row["YTD%"] = round((stock_price - stock_price_ytd) / stock_price_ytd * 100, 2) if stock_price_ytd else None
        # row["YTDp"] = round(profit - profit_ytd, 2) if stock_price_ytd else None
        row["YTD%"] = round(profit_ytd_rate, 3) if profit_ytd_rate is not None and profit_ytd_rate < 10 else (round(profit_ytd_rate, 2) if profit_ytd_rate is not None and profit_ytd_rate >= 10 else None)
        row["YTDp"] = round(profit_ytd_delta, 2)
        row["PRV%"] = round(ror_prv, 3) if ror_prv is not None and ror_prv < 10 else (round(ror_prv, 2) if ror_prv is not None and ror_prv >= 10 else None)
        row["PRVp"] = round(profit_prv, 2) if profit_prv else None
        row["Ave Cost Basis"] = round(cost_basis, 3) if cost_basis is not None and cost_basis < 10 else (round(cost_basis, 2) if cost_basis is not None and cost_basis >= 10 else None)
        row["Total Holding"] = round(quantity, 3) if quantity is not None and quantity < 10 else (round(quantity, 2) if quantity is not None and quantity >= 10 else None)
        row["Total Value"] = round(holding_value, 2) if holding_value < 10 else round(holding_value, 0)
        row["Total Cost"] = round(cost, 2) if cost < 10 else round(cost, 0)
        row["Acumulated Cost"] = round(acumulated_cost, 2) if acumulated_cost < 10 else round(acumulated_cost, 0)
        row["Long Term Profit"] = round(unrealized_gain_long_term, 2)
        row["Quantity Long Term"] = round(quantity_long_term, 3)
        row["Cost Basis Long Term"] = round(cost_basis_long_term, 2)
        row["Quantity Short Term"] = round(quantity_short_term, 3)
        row["Short Term Profit"] = round(unrealized_gain_short_term, 2)
        row["Unrealized Gain"] = round(unrealized_gain, 2)
        row["Realized Gain"] = round(realized_gain, 2)
        row["Total Profit"] = round(profit, 2)
        row["Rate of Return (%)"] = round(ror, 2)
        row["Portfolio (%)"] = None
        row["First Date"] = first_date
        row["Last Date"] = last_date
        row["Annualized RoR (%)"] = round(annualized_return, 2) if annualized_return else None

        return row

    def _calc_cash_helper(self, date: str) -> dict:
        cash = DbAccessor.get_cash_balance_on_date(date)
        row = self._default_row_schema()
        row["Ticker"] = "Cash"
        row["Total Value"] = round(cash, 2)
        return row,cash

    def _populate_portfolio_percentage(self, data: list) -> list:
        # total_value = sum(item["Total Value"] for item in data if item["Total Value"] is not None)
        total_value = data[-1]["Total Value"]
        for item in data:
            if item["Total Value"] is not None:
                item["Portfolio (%)"] = round((item["Total Value"] / total_value) * 100, 2)
        return data

    def _populate_total_row(self, data: list, cash: float) -> dict:
        # 只统计非现金资产
        total_value = sum(item["Total Value"] for item in data if item["Total Value"] is not None)
        total_cost = sum(item["Total Cost"] for item in data if item["Total Cost"] is not None)
        total_profit = sum(item["Total Profit"] for item in data if item["Total Profit"] is not None)
        total_unrealized_gain = sum(item["Unrealized Gain"] for item in data if item["Unrealized Gain"] is not None)
        total_realized_gain = sum(item["Realized Gain"] for item in data if item["Realized Gain"] is not None)
        total_ror = (total_profit / (total_value - total_profit)) * 100 if total_cost > 0 else None
        total_1d = sum(item["1dp"] for item in data if item["1dp"] is not None)
        total_2d = sum(item["2dp"] for item in data if item["2dp"] is not None)
        total_7d = sum(item["7dp"] for item in data if item["7dp"] is not None)
        total_30d = sum(item["30dp"] for item in data if item["30dp"] is not None)
        total_ytd = sum(item["YTDp"] for item in data if item["YTDp"] is not None)
        total_prv = sum(item["PRVp"] for item in data if item["PRVp"] is not None)
        total_ytd_rate = total_ytd / total_cost * 100 if total_cost > 0 else None
        total_prv_rate = total_prv / self.cost_prv * 100 if self.cost_prv > 0 else None
        total_investment_ror = (total_profit / (total_value - cash - total_profit)) * 100 if total_cost > 0 else None
        total_long_term_profit = sum(item["Long Term Profit"] for item in data if item["Long Term Profit"] is not None)
        total_short_term_profit = sum(item["Short Term Profit"] for item in data if item["Short Term Profit"] is not None)

        row = self._default_row_schema()
        row["Ticker"] = "Total"
        row["Latest Price"] = None
        row["Ave Cost Basis"] = None
        row["Total Holding"] = None
        row["Total Value"] = round(total_value, 2)
        row["Total Cost"] = round(total_cost, 2)
        row["Unrealized Gain"] = round(total_unrealized_gain, 2)
        row["Realized Gain"] = round(total_realized_gain, 2)
        row["Total Profit"] = round(total_profit, 2)
        row["Rate of Return (%)"] = round(total_ror, 2)
        row["Investment ror(%)"] = round(total_investment_ror, 2) 
        row["Portfolio (%)"] = None
        row["First Date"] = None
        row["Last Date"] = None
        row["Annualized RoR (%)"] = None
        row["1dp"] = round(total_1d, 2)
        row["2dp"] = round(total_2d, 2)
        row["7dp"] = round(total_7d, 2)
        row["30dp"] = round(total_30d, 2)
        row["YTDp"] = round(total_ytd, 2)
        row["PRVp"] = round(total_prv, 2)
        row["YTD%"] = round(total_ytd_rate, 2) if total_ytd_rate is not None else None
        row["PRV%"] = round(total_prv_rate, 2) if total_prv_rate is not None else None
        row["Long Term Profit"] = round(total_long_term_profit, 2)
        row["Short Term Profit"] = round(total_short_term_profit, 2)

        return row

    def _convert_data_to_df(self, data: list) -> pd.DataFrame:
        df = pd.DataFrame(data)
        df["Total Profit"] = pd.to_numeric(df["Total Profit"], errors='coerce').fillna(0)
        sorted_df = pd.concat([
            df[df["Ticker"] != "Total"].sort_values(by="Total Profit", ascending=False),
            df[df["Ticker"] == "Total"]
        ], ignore_index=True)       

        return sorted_df

    def _populate_total_df(self, df: pd.DataFrame) -> pd.DataFrame:
        # Total DF
        total_df = df[["Ticker", 
                        "Latest Price",
                        "Ave Cost Basis",
                        "Total Holding",
                        "Total Value",
                        "Total Cost",
                        "Unrealized Gain",
                        "Realized Gain",
                        "Total Profit",
                        "Rate of Return (%)",
                        "Investment ror(%)",
                        "Portfolio (%)",
                        "First Date",
                        "Last Date",
                        "Annualized RoR (%)"]]      
        return total_df     

    def _populate_summary_df(self, df: pd.DataFrame) -> pd.DataFrame:
        # Summary DF  
        summary_df = df[["Ticker", 
                        "Portfolio (%)", 
                        "Total Value",
                        "Total Cost",
                        "Total Profit",
                        "Rate of Return (%)",
                        "Annualized RoR (%)"]]           
        other_df = summary_df[(summary_df["Total Cost"] == 0) & (summary_df["Total Value"] == 0)]
        if not other_df.empty:
            other_row = other_df.sum(numeric_only=True).round(2)
            other_row["Ticker"] = "Other"
            other_row["Rate of Return (%)"] = None
            other_row["Portfolio (%)"] = None
            other_row["Annualized RoR (%)"] = None
            summary_df = summary_df[(summary_df["Total Cost"] != 0) | (summary_df["Total Value"] != 0)]
            other_row_df = pd.DataFrame([other_row]).dropna(axis=1, how='all')  # 排除所有空或全为 NA 的列
            summary_df = pd.concat([summary_df, other_row_df], ignore_index=True)
    
        summary_df = pd.concat([
            summary_df[summary_df["Ticker"] != "Total"].sort_values(by="Portfolio (%)", ascending=False),
            summary_df[summary_df["Ticker"] == "Total"]
        ], ignore_index=True)

        return summary_df

    def _populate_category_df(self, df: pd.DataFrame) -> pd.DataFrame:
        cat_data = {}

        for row in df.itertuples(index=False):
            if row.Ticker == "Total" or row.Ticker == "Total":
                continue
            ticker = row.Ticker
            category = Util.get_cat_for_ticker(ticker)

            if category not in cat_data:
                cat_data[category] = {
                    "Portfolio (%)": 0,
                    "Total Value": 0,
                    "Total Cost": 0,
                    "Total Profit": 0,
                    "Rate of Return (%)": None,
                    "Annualized RoR (%)": None
                }

            cat_data[category]["Portfolio (%)"] += row._1 if row._1 else 0
            cat_data[category]["Total Value"] += row._2 if row._2 else 0
            cat_data[category]["Total Cost"] += row._3 if row._3 else 0
            cat_data[category]["Total Profit"] += row._4 if row._4 else 0

        # 保留两位小数
        for category, data in cat_data.items():
            for key in data:
                if data[key] is not None:
                    data[key] = round(data[key], 2)

        # 计算分类的收益率和年化收益率
        for category, data in cat_data.items():
            if data["Total Cost"] > 0:
                data["Rate of Return (%)"] = ((data["Total Value"] / data["Total Cost"]) - 1) * 100
                # data["Annualized RoR (%)"] = self.calculate_annualized_return(overall_first_date, overall_last_date, data["Total Value"], data["Total Cost"])

                data["Rate of Return (%)"] = round(data["Rate of Return (%)"], 2) if data["Rate of Return (%)"] is not None else None
                data["Annualized RoR (%)"] = round(data["Annualized RoR (%)"], 2) if data["Annualized RoR (%)"] is not None else None

        # 转换为 DataFrame
        cat_df = pd.DataFrame.from_dict(cat_data, orient='index').reset_index().rename(columns={"index": "Category"})

        # 按 Portfolio (%) 降序排序
        cat_df = cat_df.sort_values(by="Portfolio (%)", ascending=False).reset_index(drop=True)

        return cat_df        
  
    def _populate_compare_df(self, df: pd.DataFrame) -> pd.DataFrame:   
        compare_df = df[["Ticker", 
                        "Latest Price",
                        "Portfolio (%)", 
                        # "1d%",
                        # "1dp",
                        # "2d%",
                        # "2dp",
                        # "7d%",
                        # "7dp",
                        # "30d%",
                        # "30dp",
                        "YTD%",
                        "YTDp",
                        "PRV%",
                        "PRVp",
                        "Rate of Return (%)",
                        "Total Profit",
                        "Ave Cost Basis",
                        "Total Value",
                        "Total Cost",
                        "Annualized RoR (%)"]]       
        other_df = compare_df[(compare_df["Total Cost"] == 0) & (compare_df["Total Value"] == 0)]
        if not other_df.empty:
            other_row = other_df.sum(numeric_only=True).round(2)
            other_row["Ticker"] = "Other"
            other_row["Rate of Return (%)"] = None
            other_row["Portfolio (%)"] = None
            other_row["Annualized RoR (%)"] = None
            compare_df = compare_df[(compare_df["Total Cost"] != 0) | (compare_df["Total Value"] != 0)]
            other_row_df = pd.DataFrame([other_row]).dropna(axis=1, how='all')  # 排除所有空或全为 NA 的列
            compare_df = pd.concat([compare_df, other_row_df], ignore_index=True)
    
        compare_df = pd.concat([
            compare_df[compare_df["Ticker"] != "Total"].sort_values(by="Portfolio (%)", ascending=False),
            compare_df[compare_df["Ticker"] == "Total"]
        ], ignore_index=True)

        return compare_df

    def _populate_halloffame_df(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Returns a DataFrame of all tickers with holding = 0, displaying ticker, total profit, and total cost.
        """
        halloffame_df = df[df["Total Holding"].isna() & (df["Ticker"] != "Total") & (df["Ticker"] != "Cash")][["Ticker", "Total Profit", "Acumulated Cost"]]
        
        halloffame_df["HOF ror"] = halloffame_df.apply(
            lambda row: round(row["Total Profit"] / row["Acumulated Cost"] * 100, 2) if row["Acumulated Cost"] and row["Acumulated Cost"] != 0 else None,
            axis=1
        )
        halloffame_df = halloffame_df.sort_values(by="Total Profit", ascending=False).reset_index(drop=True)
        return halloffame_df

    def _populate_compare_df_new(self, df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()
        df['Category'] = df['Ticker'].apply(lambda x: Util.get_cat_for_ticker_include_deprecated(x) if x not in ["Total", "Total", "Other"] else x)
        df_ticker = df[df['Category'].isin(Util.get_categories_include_deprecated().keys())]

        # Filter out None/NaN before parsing dates
        if 'First Date' in df_ticker.columns:
            valid_dates = df_ticker['First Date'].dropna()
            self.earliest_first_date = min(valid_dates, key=lambda x: datetime.strptime(x, "%Y-%m-%d")) if not valid_dates.empty else None
        else:
            self.earliest_first_date = None

        # 按照 Category 分组
        category_rows = []
        for cat, group in df_ticker.groupby('Category'):
            # Util.log_to_file(FILE_NAME, inspect.currentframe().f_lineno, "INFO", f"Category: {cat}, Group Size: {len(group)}")
            # 合并 total value 为 0 的 ticker 为 Other
            nonzero_group = group[group['Total Value'] != 0]
            zero_group = group[group['Total Value'] == 0]
            new_rows_cat = []
            for _, ticker_row in nonzero_group.sort_values(by='Portfolio (%)', ascending=False).iterrows():
                new_rows_cat.append(ticker_row.to_dict())
            if not zero_group.empty:
                other_row = zero_group.sum(numeric_only=True).to_dict()
                other_row['Ticker'] = f"Other ({cat})"
                other_row['Category'] = cat
                # 其它字段补充
                for col in group.columns:
                    if col not in other_row:
                        other_row[col] = None
                # 将所有为0的cell变成空
                for col in group.columns:
                    if col in other_row and (other_row[col] == 0 or other_row[col] == 0.0):
                        other_row[col] = None 
                new_rows_cat.append(other_row)
            # 汇总行
            row = {
                'Ticker': f'Category: {cat}',
                'Category': cat,
                'Portfolio (%)': group['Portfolio (%)'].sum(),
                'YTDp': group['YTDp'].sum(),
                'PRVp': group['PRVp'].sum(),
                'Total Value': group['Total Value'].sum(),
                'Total Cost': group['Total Cost'].sum(),
                'Total Profit': group['Total Profit'].sum(),
                'Rate of Return (%)': (group['Total Value'].sum() / group['Total Cost'].sum() - 1) * 100 if group['Total Cost'].sum() > 0 else None,
                'Long Term Profit': group['Long Term Profit'].sum() if 'Long Term Profit' in group.columns else None,
                'Short Term Profit': group['Short Term Profit'].sum() if 'Short Term Profit' in group.columns else None,
                'Realized Gain': group['Realized Gain'].sum() if 'Realized Gain' in group.columns else None
            }
            category_rows.append((row, new_rows_cat))

        # 按category占比降序排序
        category_rows = sorted(category_rows, key=lambda x: x[0]['Portfolio (%)'], reverse=True)

        # 构造新DataFrame
        new_rows = []
        for cat_row, tickers_rows in category_rows:
            new_rows.append(cat_row)
            new_rows.extend(tickers_rows)

        # 其它特殊行（如Total、Cash、Other）
        special_rows = df[df['Category'].isin(["Total", "Total", "Other"])]
        for _, row in special_rows.iterrows():
            new_rows.append(row.to_dict())

        # 保留原compare_df的所有列
        columns = [
            "Ticker", 
            "Category", 
            "Latest Price", 
            "Portfolio (%)", 
            "YTD%", "YTDp", 
            "PRV%", "PRVp", 
            "Rate of Return (%)", 
            "Total Profit", 
            "Long Term Profit",
            "Quantity Long Term",
            "Cost Basis Long Term",
            "Short Term Profit",
            "Quantity Short Term",
            "Realized Gain",
            "Ave Cost Basis", 
            "Total Holding",
            "Total Value", 
            "Total Cost"
        ]
        # 只保留存在的列
        columns = [col for col in columns if col in df.columns or col == "Category"]
        result_df = pd.DataFrame(new_rows)[columns]
        return result_df

    def calculate_ror(self, date):
        tickers = DbAccessor.get_all_tickers()
        data = []

        # Iterate through each ticker and calculate the rate of return
        for ticker in tickers:
            data.append(self._db_processor(ticker, date))

        # add cash
        cash_row, cash = self._calc_cash_helper(date)
        data.append(cash_row)
        
        # Populate total row
        data.append(self._populate_total_row(data, cash))

        # Populate portfolio percentage
        data = self._populate_portfolio_percentage(data)

        #========== Convert into dataframe
        # Populate total dataframe
        df = self._convert_data_to_df(data)

        # Populate total DataFrame
        total_df = self._populate_total_df(df)

        # Populate summary DataFrame
        summary_df = self._populate_summary_df(df)

        # Populate category DataFrame
        cat_df = self._populate_category_df(summary_df)

        # Populate compare DataFrame
        compare_df = self._populate_compare_df_new(df)

        # Populate hall of fame DataFrame
        halloffame_df = self._populate_halloffame_df(df)

        return total_df, summary_df, cat_df, compare_df, halloffame_df

    def save_df_as_png(self, ori_df, filename, title=""):
        """
        将 DataFrame 保存为 PNG 文件。

        Parameters:
        - df (pd.DataFrame): 要保存的 DataFrame。
        - filename (str): 保存的 PNG 文件名。
        """

        df = ori_df.copy()
        for column in df.columns:
            if pd.api.types.is_numeric_dtype(df[column]):
                # 保留两位小数并添加千分位分隔符
                df[column] = df[column].apply(lambda x: f"{x:,.2f}" if pd.notnull(x) else "")

        # 创建 Matplotlib 表格
        fig, ax = plt.subplots(figsize=(12, len(df) * 0.5))  # 动态调整高度
        ax.axis('tight')
        ax.axis('off')
        table = plt.table(cellText=df.values,
                          colLabels=df.columns,
                          loc='center',
                          cellLoc='center')

        # set *d% columns
        percent_columns = [col for col in df.columns if col.endswith("d%")]
        percent_columns += ["Rate of Return (%)", "Total Profit", "YTD%", "YTDp", "Investment ror(%)", "PRV%", "PRVp"]
        percent_columns += [col for col in df.columns if col.endswith("dp")]
        # 检查列是否存在
        percent_columns = [col for col in percent_columns if col in df.columns]

        percent_indices = [df.columns.get_loc(col) for col in percent_columns]


        # # Set alternating row colors
        for (row, col), cell in table.get_celld().items():
            if row == 0:  # 跳过标题行
                cell.set_fontsize(12)
                cell.set_text_props(weight='bold')
            else:
                cell.set_fontsize(10)
                if col in percent_indices:  # 如果是 *d% 列
                    value = df.iloc[row - 1, col]  # 获取对应的值
                    if pd.notnull(value) and value != '':  # 确保值不是 NaN
                        try:
                            numeric_value = float(value.replace(",", ""))  # 移除逗号并转换为浮点数
                            if numeric_value > 0:
                                cell.set_text_props(color="green")  # 正值为绿色
                            elif numeric_value < 0:
                                cell.set_text_props(color="red")  # 负值为红色
                        except ValueError:
                            pass  # 如果转换失败，跳过
                # 设置交替行背景色
                if row % 2 == 0:
                    cell.set_facecolor('#f0f0f0')
                    # cell.set_facecolor('#d9d9d9')  # 浅灰色
                else:
                    cell.set_facecolor('#ffffff')

        # 调整字体大小
        table.auto_set_font_size(False)
        table.set_fontsize(10)
        table.auto_set_column_width(col=list(range(len(df.columns))))

        # Add title
        plt.title(title, fontsize=16, weight='bold')    

        # 保存为 PNG
        plt.savefig(filename, bbox_inches='tight', dpi=300)
        plt.close(fig)

    def save_compare_df_as_png(self, ori_df, filename, title="", col_rename_map=None):
        """
        将 DataFrame 保存为 PNG 文件。

        Parameters:
        - ori_df (pd.DataFrame): 要保存的 DataFrame。
        - filename (str): 保存的 PNG 文件名。
        - title (str): 标题。
        - col_rename_map (dict): 列名重命名映射，如 {"Total Profit": "总收益"}
        """

        df = ori_df.copy()
        col_rename_map = {
            "Quantity Long Term": "LT Quantity",
            "Quantity Short Term": "ST Quantity",
            "Rate of Return (%)": "RoR(%)",
            "Cost Basis Long Term": "LT Basis",
        }
        if col_rename_map:
            df.rename(columns=col_rename_map, inplace=True)

        # --- Calculate category percentage for each ticker row ---
        # Find category summary rows
        cat_rows = {}
        if "Category" in df.columns:
            for idx, row in df.iterrows():
                if str(row["Ticker"]).startswith("Category: "):
                    cat = row["Category"]
                    cat_rows[cat] = idx

        # Add per_in_cat column (portfolio% / category%) and format Portfolio (%)
        def format_portfolio_percent(row):
            ticker = str(row["Ticker"])
            # For category summary rows, round Portfolio (%) to 2 decimal places
            if ticker.startswith("Category: "):
                val = row["Portfolio (%)"]
                if val not in [None, "", np.nan]:
                    return round(val, 2)
                else:
                    return val
            if ticker in ["Total", "Other"]:
                return row["Portfolio (%)"]
            cat = row["Category"] if "Category" in row else None
            port_pct = row["Portfolio (%)"]
            cat_pct = None
            per_in_cat = None
            # Find category percentage
            if cat in cat_rows:
                cat_row = df.iloc[cat_rows[cat]]
                cat_pct = cat_row["Portfolio (%)"]
                # Avoid division by zero
                if cat_pct not in [None, "", 0, 0.0, np.nan]:
                    try:
                        per_in_cat = port_pct / cat_pct if cat_pct else None
                    except Exception:
                        per_in_cat = None
            # Format
            if port_pct not in [None, "", np.nan]:
                port_pct_str = f"{port_pct:.2f}%"
            else:
                port_pct_str = ""
            if cat_pct not in [None, "", np.nan]:
                cat_pct_str = f"{cat_pct:.2f}%"
            else:
                cat_pct_str = ""
            if per_in_cat not in [None, "", np.nan]:
                per_in_cat_str = f"{per_in_cat*100:.2f}%"
            else:
                per_in_cat_str = ""
            # Only show if all are available
            if port_pct_str and per_in_cat_str:
                return f"{port_pct_str} ({per_in_cat_str})"
            elif port_pct_str and cat_pct_str:
                return f"{port_pct_str}"
            else:
                return port_pct_str

        if "Portfolio (%)" in df.columns:
            df["Portfolio (%)"] = df.apply(format_portfolio_percent, axis=1)

        for column in df.columns:
            if pd.api.types.is_numeric_dtype(df[column]):
                df[column] = df[column].apply(lambda x: f"{x:,.2f}" if pd.notnull(x) else "")

        fig, ax = plt.subplots(figsize=(12, len(df) * 0.5))
        ax.axis('tight')
        ax.axis('off')
        table = plt.table(cellText=df.values,
                          colLabels=df.columns,
                          loc='center',
                          cellLoc='center')

        percent_columns = [col for col in df.columns if col.endswith("d%")]
        percent_columns += ["Rate of Return (%)", "Total Profit", "YTD%", "YTDp", "Investment ror(%)", "PRV%", "PRVp", "RoR(%)"]
        percent_columns += [col for col in df.columns if col.endswith("dp")]
        percent_columns = [col for col in percent_columns if col in df.columns]
        percent_indices = [df.columns.get_loc(col) for col in percent_columns]

        for (row, col), cell in table.get_celld().items():
            if row == 0:
                cell.set_fontsize(12)
                cell.set_text_props(weight='bold')
            else:
                cell.set_fontsize(10)
                if str(df.iloc[row-1]["Ticker"]).startswith("Category: "):
                    cell.set_facecolor("#f8e19b")
                    cell.set_text_props(weight='bold')
                    if col in percent_indices:
                        value = df.iloc[row - 1, col]
                        if pd.notnull(value) and value != '':
                            try:
                                numeric_value = float(str(value).replace("%","").replace(",", ""))
                                if numeric_value > 0:
                                    cell.set_text_props(color="green")
                                elif numeric_value < 0:
                                    cell.set_text_props(color="red")
                            except ValueError:
                                pass
                elif str(df.iloc[row-1]["Ticker"]) == "Total":
                    cell.set_facecolor("#fdfd3c")
                    cell.set_text_props(weight='bold')
                    if col in percent_indices:
                        value = df.iloc[row - 1, col]
                        if pd.notnull(value) and value != '':
                            try:
                                numeric_value = float(str(value).replace("%","").replace(",", ""))
                                if numeric_value > 0:
                                    cell.set_text_props(color="#008000")
                                elif numeric_value < 0:
                                    cell.set_text_props(color="#c00000")
                            except ValueError:
                                pass
                elif col in percent_indices:
                    value = df.iloc[row - 1, col]
                    if pd.notnull(value) and value != '':
                        try:
                            numeric_value = float(str(value).replace("%","").replace(",", ""))
                            if numeric_value > 0:
                                cell.set_text_props(color="green")
                            elif numeric_value < 0:
                                cell.set_text_props(color="red")
                        except ValueError:
                            pass
                if row % 2 == 0 and not str(df.iloc[row-1]["Ticker"]).startswith("Category: ") and str(df.iloc[row-1]["Ticker"]) != "Total":
                    cell.set_facecolor('#f0f0f0')
                elif not str(df.iloc[row-1]["Ticker"]).startswith("Category: ") and str(df.iloc[row-1]["Ticker"]) != "Total":
                    cell.set_facecolor('#ffffff')

        table.auto_set_font_size(False)
        table.set_fontsize(10)
        table.auto_set_column_width(col=list(range(len(df.columns))))

        plt.title(title, fontsize=16, weight='bold')    

        plt.subplots_adjust(top=0.93)
        comment = (
            f"Prev profit, Prev(%) is calculated from {self.earliest_first_date} to {self.year-1}-12-31.\n"
            f"The YTD(%) is calculated by YTD profit / Total Cost\n"
            f"Rate of Return (%) is calculated by Total Profit / Total invested amount, cash is not included."
        )
        plt.figtext(0.01, 0.89, comment, ha='left', va='top', fontsize=10, color='gray')
        
        plt.savefig(filename, bbox_inches='tight', dpi=300)
        plt.close(fig)

    def save_halloffame_df_as_png(self, ori_df, filename, title=""):
        """
        将 Hall of Fame DataFrame 保存为 PNG 文件。

        Parameters:
        - ori_df (pd.DataFrame): 要保存的 DataFrame。
        - filename (str): 保存的 PNG 文件名。
        - title (str): 标题。
        """

        df = ori_df.copy()
        for column in df.columns:
            if pd.api.types.is_numeric_dtype(df[column]):
                # 保留两位小数并添加千分位分隔符
                df[column] = df[column].apply(lambda x: f"{x:,.2f}" if pd.notnull(x) else "")

        # 创建 Matplotlib 表格
        fig, ax = plt.subplots(figsize=(12, len(df) * 0.5))  # 动态调整高度
        ax.axis('tight')
        ax.axis('off')
        table = plt.table(cellText=df.values,   
                          colLabels=df.columns,
                          loc='center',
                          cellLoc='center')
        for (row, col), cell in table.get_celld().items():
            if row == 0:  # 跳过标题行
                cell.set_fontsize(12)
                cell.set_text_props(weight='bold')
            else:
                cell.set_fontsize(10)
                # 设置交替行背景色
                if row % 2 == 0:
                    cell.set_facecolor('#f0f0f0')
                else:
                    cell.set_facecolor('#ffffff')   
        table.auto_set_font_size(False)
        table.set_fontsize(10)
        table.auto_set_column_width(col=list(range(len(df.columns))))
        plt.title(title, fontsize=16, weight='bold')
        plt.subplots_adjust(top=0.93)
        comment = (
            "Hall of Fame shows all tickers with holding = 0, "
            "displaying ticker, total profit, and accumulated cost.\n"
            "HOF ror is calculated by Total Profit / Acumulated Cost."
        )
        plt.figtext(0.01, 0.89, comment, ha='left', va='top', fontsize=10, color='gray')
        plt.savefig(filename, bbox_inches='tight', dpi=300)
        plt.close(fig)  