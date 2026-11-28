"""Data layer: company facts from SEC EDGAR and prices from Yahoo Finance, with a disk cache.

- edgar: the raw annual facts of one company (FinancialHistory).
- prices: daily closes of one Yahoo symbol (PriceHistory).
- fundamentals: the valuation inputs (Fundamentals) from the two.
"""
