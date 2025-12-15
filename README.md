# iPortfolio

## Overview
This project aims to track and visualize the performance of a portfolio overtime by plotting the profit/loss curve based on local transaction data. 

## Features
- **Transactions Management**: Read transactions from a local CSV file and store them in a database for efficient querying and processing.

## Prerequisite
1. Create `transaction` directory
 ```
transactions/
  - exchange1/
    - stock1.csv
    - stock2.csv
  - exchange2/
    - stock1.csv
    - stock2.csv
  - cash/
    - cash.csv
 ```

2. All transactions MUST be formatted as
```
YYYY-MM-DD,STOCK,COST,QUANTITY
```

e.g.

```2024-10-01,MSFT,4206.9,10.00``` means buying 10 shares of MSFT at 2024-10-01, cost 4206.9 dollars

```2024-11-21,MSFT,-2064.35,-5.00``` means selling 5 shares of MSFT at 2024-11-21, earn 2064.35 dollars

```2025-03-13,MSFT,-83.00,0``` means receiving 83 dollars dividends from MSFT at 2025-03-13

## Execute 
`docker-compose build`

`docker-compose up -d`

`docker-compose exec app /bin/bash ./app.sh`

`docker-compose down`

`docker-compose exec app python3 ./src/app.py -d`

## TODO  
1. Total period should be the holding period. e.g. holding stock A from day1 to day10, and then from day100 to day110. Then total period should be 20 days, instead of 110 days. 


## Table design
### Transactions
| Date | Ticker | Source | Cost | Quantity | Cost Basis
| --- | ---     | -       | -     | -       |  -
| 2024-01-01 | MSFT | FilePath | 600 | 3 | 200
| 2024-01-10 | MSFT | FilePath | 500 | 2 | 250

### Daily Cash
| Date | Cash Balance
| --- | ---     | 
| 2024-01-01 | 5,000 | 

### Daily Prices
| Date | Ticker | Price |
| --- | ---     |  -- | 
| 2024-02-01 | MSFT | 210.00 | 

### Stock Data
| Date | Ticker | Cost Basis | Quantity | 
| -- | -- | -- | -- |
| 2024-01-01 | MSFT | FilePath | 200 | 3 
| 2024-01-10 | MSFT | FilePath | 220 | 2 

### Realized Gain
| Date | Ticker | Price |
| --- | ---     |  -- | 
| 2024-03-01 | XXX | 5000.00 | 

<!-- ## Calculation
### Definition
1. Total profit (current profit) 
```
total profit = total value - total invest 
```
2. Rate of Return (RoR)
```
ROR = total profit / total invest
```
3. Previous profit (PRV Profit), the return at the end of the last year
Previous investment (PRV Invest), the cost at the end of the last year
```
PRV Profit = Total value at end of the last year - total invest at end of the last year
```

4. Previous% , the rate of return before the beginning of this year
```
PRV% = PRV Profit / PRV Invest
```

4. YTD profit, the return during this year
```
YTD Profit = Total profit - PRV profit
```

YTD%, the rate of return during this year
```

```


### Output

1. 
```

```

2. PRV, 
```
PRV = (current value at end of last year / current invest at end of last year)
```

3. YTD, the return during this year

3.1 YTD profit, the profit during this year
```
YTD profit = 
``` -->